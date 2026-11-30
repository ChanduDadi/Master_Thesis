"""Assemble the ~200-sample baseline dev set from three labeled sources:

1. Juliet Test Suite bad/good function pairs (violation=True / violation=False),
   sampled across a fixed list of CWE classes. Code is sanitized (neutral names, no
   comments, no `static`) -- see src/dataset/sanitize.py for why.
2. Real cppcheck --addon=misra findings on FreeRTOS (violation=True), extracted as a
   small code window around each flagged line.
3. Clean FreeRTOS windows (no finding nearby, violation=False) from the same files, so
   "real code" is not a synonym for "violation".

Per PLAN.md §3, Juliet is likely in both models' pretraining data, so CWE classes are
picked explicitly (not randomly) and the `cwe_id` field is kept on every Juliet sample
so a later contamination check / holdout split can filter by CWE class.

Usage (CLI, run locally or in Colab once FreeRTOS-Kernel + Juliet are on disk):
    python -m src.dataset.build_dev_set \\
        --juliet-root /content/juliet/C/testcases \\
        --findings-json /content/drive/MyDrive/thesis_embedded_c_llm/data/freertos_tasks_c_findings.json \\
        --freertos-root /content/FreeRTOS-Kernel \\
        --out /content/drive/MyDrive/thesis_embedded_c_llm/data/dev_set_v1.jsonl

Usage (import):
    from src.dataset.build_dev_set import assemble_dev_set
    samples = assemble_dev_set(juliet_root=..., findings_json=..., freertos_root=...)
"""
from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

from src.dataset.clean_windows import pick_clean_windows, preproc_bucket
from src.dataset.sanitize import (
    has_label_literal,
    is_trivial_dispatch,
    read_code_lines,
    sanitize_juliet_function,
    sanitize_snippet,
)
from src.eval.schema import DevSetSample

# Fixed, explicit CWE selection -- do NOT pick randomly (contamination-control requirement).
# A small, diverse spread of embedded-relevant memory/integer/format bug classes.
DEFAULT_CWE_CLASSES = [
    "CWE121_Stack_Based_Buffer_Overflow",
    "CWE122_Heap_Based_Buffer_Overflow",
    "CWE134_Uncontrolled_Format_String",
    "CWE190_Integer_Overflow",
    "CWE369_Divide_by_Zero",
    "CWE476_NULL_Pointer_Dereference",
]

# A Juliet function is "bad" (vulnerable) or "good" (patched), identified by the last
# `_`-separated token of its name (`..._bad`, `..._badSink`, `goodG2B`, `good1`,
# `..._goodG2BSink`, ...). Label comes from the name, but the name is REMOVED from the
# snippet by `sanitize_juliet_function` -- see src/dataset/sanitize.py for why.
_FUNC_DEF_RE = re.compile(
    r"^[A-Za-z_][\w \*]*\b(\w*(?:bad|good)\w*)\s*\([^;{]*\)\s*\n?\s*\{",
    re.MULTILINE,
)


def _classify_juliet_function(func_name: str) -> bool | None:
    """True = violation, False = clean, None = skip.

    Skipped: `*_good` (dispatcher that only calls the real `goodG2B()/good1()` helpers,
    always labelled clean and carrying no code -- a pure label shortcut) and `*Source`
    functions (they only produce the tainted/benign value; the flaw is in the sink)."""
    tail = func_name.rsplit("_", 1)[-1].lower()
    if tail == "good" or tail.endswith("source"):
        return None
    if tail.startswith("bad"):
        return True
    if tail.startswith("good"):
        return False
    return None


def _extract_function_body(source: str, start_idx: int) -> str:
    """Given the index of a function's opening '{', return the full function text
    (signature + body) by matching braces. Best-effort; assumes no braces in string
    literals/comments span across the tracked count in a way that breaks matching --
    fine for Juliet's synthetic, uniformly formatted test code."""
    brace_start = source.index("{", start_idx)
    depth = 0
    for i in range(brace_start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start_idx:i + 1]
    return source[start_idx:brace_start + 1]  # unmatched -- return what we have


def load_juliet_samples(
    juliet_root: str,
    cwe_classes: list[str] | None = None,
    max_per_cwe: int = 8,
    seed: int = 42,
    include_cpp: bool = False,
) -> list[DevSetSample]:
    """Walk the given CWE folders under `juliet_root`, pull matched bad/good function
    bodies out of each .c/.cpp file, and return a shuffled, capped-per-CWE sample list.
    """
    cwe_classes = cwe_classes or DEFAULT_CWE_CLASSES
    rng = random.Random(seed)
    root = Path(juliet_root)
    samples: list[DevSetSample] = []

    for cwe_name in cwe_classes:
        cwe_dirs = list(root.glob(f"{cwe_name}*"))
        if not cwe_dirs:
            print(f"[build_dev_set] WARNING: no folder found for {cwe_name}, skipping")
            continue

        per_cwe: list[DevSetSample] = []
        seen_code: dict[str, bool] = {}
        conflicting: set[str] = set()
        for cwe_dir in cwe_dirs:
            # Juliet's .cpp files are C++ tests (new/delete, classes, references); this
            # project is embedded C, so they are skipped unless asked for.
            juliet_files = list(cwe_dir.rglob("*.c"))
            if include_cpp:
                juliet_files += list(cwe_dir.rglob("*.cpp"))
            for src_file in sorted(juliet_files):
                try:
                    text = src_file.read_text(errors="ignore")
                except OSError:
                    continue

                for match in _FUNC_DEF_RE.finditer(text):
                    func_name = match.group(1)
                    is_bad = _classify_juliet_function(func_name)
                    if is_bad is None:
                        continue
                    raw_body = _extract_function_body(text, match.start())
                    if len(raw_body) < 20 or len(raw_body) > 6000:
                        continue  # skip degenerate / oversized extracts
                    if has_label_literal(raw_body):
                        continue  # e.g. dead-branch "Benign, fixed string": only in good variants
                    # Remove label-bearing names/comments BEFORE the sample is stored.
                    body = sanitize_juliet_function(raw_body, func_name)
                    if is_trivial_dispatch(body):
                        continue
                    # Identical code after renaming: keep once; drop if labels disagree.
                    if body in seen_code:
                        if seen_code[body] != is_bad:
                            conflicting.add(body)
                        continue
                    seen_code[body] = is_bad
                    per_cwe.append(
                        DevSetSample(
                            sample_id=f"juliet:{cwe_name}:{src_file.stem}:{func_name}",
                            code=body,
                            source="juliet",
                            ground_truth_violation=is_bad,
                            ground_truth_rule_id=cwe_name.split("_")[0] if is_bad else None,
                            cwe_id=cwe_name.split("_")[0],
                            metadata={"file": str(src_file.relative_to(root))},
                        )
                    )

        if conflicting:
            per_cwe = [s for s in per_cwe if s.code not in conflicting]
        rng.shuffle(per_cwe)
        # try to keep roughly half bad / half good within the per-CWE cap
        bad = [s for s in per_cwe if s.ground_truth_violation][: max_per_cwe // 2]
        good = [s for s in per_cwe if not s.ground_truth_violation][: max_per_cwe // 2]
        samples.extend(bad + good)
        print(f"[build_dev_set] {cwe_name}: {len(bad)} bad + {len(good)} good samples")

    return samples


def load_cppcheck_samples(
    findings_json: str,
    freertos_root: str,
    max_samples: int = 60,
    context_lines: int = 6,
) -> list[DevSetSample]:
    """Turn real cppcheck --addon=misra findings into violation=True dev-set samples,
    each a small code window around the flagged line. Prefers covering distinct rule
    IDs before adding duplicates of the same rule.
    """
    findings_path = Path(findings_json)
    if not findings_path.exists():
        print(f"[build_dev_set] WARNING: {findings_json} not found, skipping cppcheck samples")
        return []

    data = json.loads(findings_path.read_text())
    from src.dataset.instruction_pairs import is_context_dependent_finding

    misra_findings = [
        f for f in data.get("misra", [])
        if f.get("id", "").startswith("misra-") and not is_context_dependent_finding(f)
    ]

    # One pass to prefer rule-id diversity: sort so first occurrence of each id comes first.
    seen_ids: set[str] = set()
    ordered: list[dict] = []
    leftovers: list[dict] = []
    for finding in misra_findings:
        rule_id = finding.get("id")
        if rule_id not in seen_ids:
            seen_ids.add(rule_id)
            ordered.append(finding)
        else:
            leftovers.append(finding)
    ordered.extend(leftovers)

    root = Path(freertos_root)
    samples: list[DevSetSample] = []
    for finding in ordered:
        if len(samples) >= max_samples:
            break
        file_field = finding.get("file")
        line = finding.get("line")
        if not file_field or not line:
            continue

        # finding["file"] is an absolute path from the original (Colab) run, e.g.
        # /content/FreeRTOS-Kernel/tasks.c -- remap to the local/current FreeRTOS root
        # by taking everything after the last "FreeRTOS-Kernel/" segment.
        marker = "FreeRTOS-Kernel/"
        rel = file_field.split(marker, 1)[-1] if marker in file_field else Path(file_field).name
        src_path = root / rel
        if not src_path.exists():
            continue

        lines = read_code_lines(src_path)
        start = max(0, line - 1 - context_lines)
        end = min(len(lines), line + context_lines)
        snippet = sanitize_snippet("\n".join(lines[start:end]))
        if not snippet.strip():
            continue

        samples.append(
            DevSetSample(
                sample_id=f"cppcheck-freertos:{rel}:{line}:{finding['id']}",
                code=snippet,
                source="cppcheck-freertos",
                ground_truth_violation=True,
                ground_truth_rule_id=finding["id"],
                cwe_id=None,
                metadata={"file": rel, "line": line, "message": finding.get("message")},
            )
        )

    print(f"[build_dev_set] cppcheck-freertos: {len(samples)} samples "
          f"({len(seen_ids)} distinct rule IDs available)")
    return samples


def load_cppcheck_clean_samples(
    findings_json: str,
    freertos_root: str,
    max_samples: int = 60,
    context_lines: int = 6,
    margin: int = 6,
    seed: int = 42,
    violation_samples: list[DevSetSample] | None = None,
) -> list[DevSetSample]:
    """Clean (violation=False) FreeRTOS windows from the same files as the violation
    windows, staying >= `margin` lines away from ANY finding (default cppcheck or MISRA).
    Without these, every real-code dev sample was a violation, so code style alone
    predicted the label (see src/dataset/clean_windows.py).

    If `violation_samples` is given, clean windows are drawn to match their
    preprocessor-share distribution (MISRA findings sit mostly on `#define`/`#if` blocks,
    so otherwise 'looks like a macro block' predicts the label)."""
    findings_path = Path(findings_json)
    if not findings_path.exists():
        print(f"[build_dev_set] WARNING: {findings_json} not found, skipping clean samples")
        return []

    data = json.loads(findings_path.read_text())
    all_findings = list(data.get("no_misra", [])) + list(data.get("misra", []))

    marker = "FreeRTOS-Kernel/"
    flagged_by_file: dict[str, set[int]] = {}
    for f in all_findings:
        file_field, line = f.get("file"), f.get("line")
        if not file_field or not line:
            continue
        rel = file_field.split(marker, 1)[-1] if marker in file_field else Path(file_field).name
        flagged_by_file.setdefault(rel, set()).add(int(line))

    rng = random.Random(seed)
    root = Path(freertos_root)
    oversample = 8 if violation_samples else 1
    per_file = max(1, -(-max_samples * oversample // max(1, len(flagged_by_file))))  # ceil
    samples: list[DevSetSample] = []
    for rel, flagged in sorted(flagged_by_file.items()):
        src_path = root / rel
        if not src_path.exists():
            continue
        lines = read_code_lines(src_path)
        for start_line, snippet in pick_clean_windows(
            lines, flagged, per_file, context_lines=context_lines, margin=margin, rng=rng
        ):
            samples.append(
                DevSetSample(
                    sample_id=f"cppcheck-freertos-clean:{rel}:{start_line}",
                    code=snippet,
                    source="cppcheck-freertos-clean",
                    ground_truth_violation=False,
                    ground_truth_rule_id=None,
                    cwe_id=None,
                    metadata={"file": rel, "line": start_line},
                )
            )

    if violation_samples:
        wanted = Counter(preproc_bucket(s.code) for s in violation_samples)
        total = sum(wanted.values())
        by_bucket: dict[str, list[DevSetSample]] = {}
        for s in samples:
            by_bucket.setdefault(preproc_bucket(s.code), []).append(s)
        matched: list[DevSetSample] = []
        for bucket, count in sorted(wanted.items()):
            want = round(count / total * max_samples)
            pool = by_bucket.get(bucket, [])
            rng.shuffle(pool)
            if len(pool) < want:
                print(f"[build_dev_set] WARNING: only {len(pool)} clean windows in bucket "
                      f"{bucket} (violations have {count}, wanted {want})")
            matched.extend(pool[:want])
        samples = matched
    else:
        samples = samples[:max_samples]
    print(f"[build_dev_set] cppcheck-freertos-clean: {len(samples)} clean samples "
          f"(no finding within {margin} lines)")
    return samples


def load_multi_repo_samples(
    all_findings: list[dict],
    exclude_repos: set[str] | None = None,
    max_per_repo: int = 20,
    context_lines: int = 6,
    margin: int = 6,
    seed: int = 42,
) -> tuple[list[DevSetSample], list[DevSetSample]]:
    """Real-code violation + clean samples from every harvested repo in `all_findings`
    EXCEPT `exclude_repos` (FreeRTOS already has its own dedicated, hand-tuned samples
    from `load_cppcheck_samples`/`load_cppcheck_clean_samples` above -- this adds the
    *other* harvested repos so dev's real-code portion is not FreeRTOS-only, matching
    the multi-repo training set R3 builds from the same `all_findings`). Caps samples
    per repo so no single repo (Zephyr dwarfs the others in raw finding count) swamps
    the rest.

    Violation windows come from `attach_code_snippets` (the function R3 uses for the
    training set, which also drops non-defect findings such as missing includes). Needs
    the repos still on disk (same Colab session as the harvest), same requirement as it."""
    from src.dataset.instruction_pairs import attach_code_snippets

    exclude_repos = exclude_repos or set()
    rng = random.Random(seed)

    by_repo: dict[str, list[dict]] = {}
    for f in all_findings:
        repo = f.get("repo")
        if repo and repo not in exclude_repos:
            by_repo.setdefault(repo, []).append(f)

    violation_samples: list[DevSetSample] = []
    clean_samples: list[DevSetSample] = []
    for repo, findings in sorted(by_repo.items()):
        attached = attach_code_snippets(findings, context_lines=context_lines)
        # Prefer rule-id diversity within this repo (same approach as load_cppcheck_samples).
        seen_ids: set[str] = set()
        ordered: list[dict] = []
        leftovers: list[dict] = []
        for rec in attached:
            rid = rec.get("id")
            if rid not in seen_ids:
                seen_ids.add(rid)
                ordered.append(rec)
            else:
                leftovers.append(rec)
        rng.shuffle(leftovers)
        picked = (ordered + leftovers)[:max_per_repo]
        for rec in picked:
            violation_samples.append(DevSetSample(
                sample_id=f"{repo}:{rec.get('file')}:{rec.get('line')}:{rec.get('id')}",
                code=rec["code"],
                source=f"{repo}-{rec.get('tool', 'misra')}",
                ground_truth_violation=True,
                ground_truth_rule_id=rec.get("id"),
                cwe_id=None,
                metadata={"repo": repo, "file": rec.get("file"), "line": rec.get("line"),
                          "message": rec.get("message")},
            ))

        # Clean windows from the same files, >= `margin` lines from EVERY finding in the
        # file -- not just the picked ones: a Zephyr file carries hundreds of findings, so
        # staying clear of only the 20 picked would label unpicked-violation windows
        # "clean". Matched to this repo's violation windows on preprocessor share, as the
        # FreeRTOS dev samples are (macro-block windows otherwise predict the label).
        flagged_by_file: dict[str, set[int]] = {}
        for f in findings:
            if f.get("file") and f.get("line"):
                flagged_by_file.setdefault(f["file"], set()).add(int(f["line"]))
        pool: list[tuple[str, int, str]] = []
        for path in sorted({rec["file"] for rec in picked}):
            try:
                lines = read_code_lines(path)
            except OSError:
                continue
            for start_line, snippet in pick_clean_windows(
                lines, flagged_by_file.get(path, set()), 6,
                context_lines=context_lines, margin=margin, rng=rng,
            ):
                pool.append((path, start_line, snippet))
        by_bucket: dict[str, list[tuple[str, int, str]]] = {}
        for item in pool:
            by_bucket.setdefault(preproc_bucket(item[2]), []).append(item)
        for bucket, want in sorted(Counter(preproc_bucket(r["code"]) for r in picked).items()):
            items = by_bucket.get(bucket, [])
            rng.shuffle(items)
            if len(items) < want:
                print(f"[build_dev_set] WARNING: {repo}: only {len(items)} clean windows in "
                      f"bucket {bucket} (violations have {want})")
            for path, start_line, snippet in items[:want]:
                clean_samples.append(DevSetSample(
                    sample_id=f"{repo}:{path}:{start_line}:clean",
                    code=snippet,
                    source=f"{repo}-clean-window",
                    ground_truth_violation=False,
                    ground_truth_rule_id=None,
                    cwe_id=None,
                    metadata={"repo": repo, "file": path, "line": start_line},
                ))

    print(f"[build_dev_set] multi-repo: {len(violation_samples)} violation + "
          f"{len(clean_samples)} clean samples across {len(by_repo)} repos "
          f"(excluded: {sorted(exclude_repos)})")
    return violation_samples, clean_samples


def assemble_dev_set(
    juliet_root: str,
    findings_json: str,
    freertos_root: str,
    target_size: int = 200,
    cwe_classes: list[str] | None = None,
    seed: int = 42,
    juliet_max_per_cwe: int = 12,
    clean_cppcheck_samples: int = 60,
    multi_repo_findings: list[dict] | None = None,
    multi_repo_exclude: set[str] | None = None,
    multi_repo_max_per_repo: int = 20,
) -> list[DevSetSample]:
    juliet_samples = load_juliet_samples(
        juliet_root, cwe_classes=cwe_classes, max_per_cwe=juliet_max_per_cwe, seed=seed
    )
    cppcheck_samples = load_cppcheck_samples(findings_json, freertos_root)
    clean_samples = load_cppcheck_clean_samples(
        findings_json, freertos_root, max_samples=clean_cppcheck_samples, seed=seed,
        violation_samples=cppcheck_samples,
    )

    combined = juliet_samples + cppcheck_samples + clean_samples

    if multi_repo_findings:
        exclude = multi_repo_exclude or {"freertos"}
        mr_viol, mr_clean = load_multi_repo_samples(
            multi_repo_findings, exclude_repos=exclude,
            max_per_repo=multi_repo_max_per_repo, seed=seed,
        )
        combined += mr_viol + mr_clean

    rng = random.Random(seed)
    rng.shuffle(combined)
    combined = combined[:target_size]

    n_violation = sum(1 for s in combined if s.ground_truth_violation)
    print(f"[build_dev_set] Assembled {len(combined)} samples "
          f"({n_violation} violation / {len(combined) - n_violation} clean)")
    return combined


def save_dev_set(samples: list[DevSetSample], out_path: str) -> None:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for s in samples:
            record = {
                "sample_id": s.sample_id,
                "code": s.code,
                "source": s.source,
                "ground_truth_violation": s.ground_truth_violation,
                "ground_truth_rule_id": s.ground_truth_rule_id,
                "cwe_id": s.cwe_id,
                "metadata": s.metadata,
            }
            f.write(json.dumps(record) + "\n")
    print(f"[build_dev_set] Saved {len(samples)} samples to {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--juliet-root", required=True, help="Path to juliet .../C/testcases")
    parser.add_argument("--findings-json", required=True, help="freertos_tasks_c_findings.json path")
    parser.add_argument("--freertos-root", required=True, help="Path to cloned FreeRTOS-Kernel")
    parser.add_argument("--out", required=True, help="Output JSONL path")
    parser.add_argument("--target-size", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    samples = assemble_dev_set(
        juliet_root=args.juliet_root,
        findings_json=args.findings_json,
        freertos_root=args.freertos_root,
        target_size=args.target_size,
        seed=args.seed,
    )
    save_dev_set(samples, args.out)


if __name__ == "__main__":
    main()
