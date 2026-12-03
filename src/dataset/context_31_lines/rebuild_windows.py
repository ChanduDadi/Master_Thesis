"""Rebuild the real-code windows with a larger context (flagged line +- N lines instead of +- 6).

For every real-code record (source != juliet) of a JSONL file (train/val split or the dev set):
  1. find its source file in the pinned repo checkouts ($HPCVAULT/repos/<repo>/...),
  2. locate the OLD 13-line window in the file (comment-masked lines, same cleaning as the original
     builder) and check that it reproduces the stored code exactly (after whitespace normalisation),
  3. cut the NEW window: violation = flagged line +- N; clean = centre of the old window +- N,
  4. drop the record if the new window
       - is a clean window that now contains a known finding (analyzer rerun findings of that file
         + all violation lines of the data set itself), or
       - contains inline assembly (same filter as src/dataset/split_and_clean/postprocess.py).
Records whose old window cannot be found are dropped too (counted).
With --topup-clean (train/val only), every dropped clean window is replaced by a NEW clean window of the new size
from the same file (no known finding inside, no overlap with kept clean windows, no asm), so violation vs clean
stays balanced and the file-grouped split is unchanged. Dev is never topped up (keeps the sample ids). Juliet records (whole functions)
are copied unchanged. The `question` field of training records is rebuilt with the same template.

    python src/dataset/context_31_lines/rebuild_windows.py --context 15 \
        --inp data/splits_v3/train.jsonl --out data/ctx15/train.jsonl \
        --findings data/rq3/train_file_findings.jsonl
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from src.dataset.extract_windows.clean_windows import pick_clean_windows  # noqa: E402
from src.dataset.split_and_clean.postprocess import ASM_RE  # noqa: E402
from src.dataset.extract_windows.sanitize import read_code_lines, sanitize_snippet  # noqa: E402
from src.eval.prompt_and_answer.prompts import REVIEW_PROMPT_TEMPLATE  # noqa: E402

REPOS = Path(os.environ.get("HPCVAULT", "/home/vault/b195ab/b195ab22")) / "repos"
OLD_CONTEXT = 6
SEARCH = 25


def local_file(rec: dict) -> Path | None:
    m = rec.get("metadata") or {}
    f = m.get("file") or ""
    if f.startswith("/content/repos/"):
        return REPOS / f[len("/content/repos/"):]
    if f.startswith(str(REPOS)):
        return Path(f)
    if rec["source"].startswith("cppcheck-freertos") and f:
        return REPOS / "freertos" / f
    return None


def norm(code: str) -> list[str]:
    return [" ".join(l.replace("\xa0", " ").split()) for l in code.splitlines() if l.strip()]


def is_violation(rec: dict) -> bool:
    if "target" in rec:
        return bool(rec["target"]["has_violation"])
    return bool(rec["ground_truth_violation"])


_cache: dict[Path, list[str]] = {}


def file_lines(path: Path) -> list[str]:
    if path not in _cache:
        _cache[path] = read_code_lines(path)
    return _cache[path]


def find_old_window(lines: list[str], rec: dict) -> int | None:
    """0-based start of the old 13-line window that reproduces rec['code'], or None."""
    target = norm(rec["code"])
    line = int((rec.get("metadata") or {})["line"])
    size = 2 * OLD_CONTEXT + 1
    expected = line - 1 - OLD_CONTEXT if is_violation(rec) else line - 1
    for d in sorted(range(-SEARCH, SEARCH + 1), key=abs):
        s = expected + d
        if s < 0 or s >= len(lines):
            continue
        for e in (s + size, len(lines)):          # windows at the end of a file are shorter
            if norm(sanitize_snippet("\n".join(lines[max(0, s):min(e, len(lines))]))) == target:
                return s
        # windows at the start of a file were cut at 0
    if expected < 0 and norm(sanitize_snippet("\n".join(lines[0:line + OLD_CONTEXT]))) == target:
        return 0
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--context", type=int, default=15)
    ap.add_argument("--findings", default=None, help="analyzer rerun findings (file, line) for the clean check")
    ap.add_argument("--topup-clean", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.inp)]
    flagged: dict[str, set[int]] = collections.defaultdict(set)
    if a.findings:
        for l in open(a.findings):
            f = json.loads(l)
            flagged[str(Path(f["file"]))].add(int(f["line"]))
    for r in rows:                                  # violation lines of the data set itself
        if r["source"] != "juliet" and is_violation(r) and local_file(r) is not None:
            flagged[str(local_file(r))].add(int(r["metadata"]["line"]))

    out, stats = [], collections.Counter()
    dropped_clean: dict[Path, list[dict]] = collections.defaultdict(list)
    used: dict[Path, list[tuple[int, int]]] = collections.defaultdict(list)
    for r in rows:
        if r["source"] == "juliet":
            out.append(r); stats["juliet_kept"] += 1; continue
        path = local_file(r)
        if path is None or not path.exists():
            stats["dropped_no_file"] += 1; continue
        lines = file_lines(path)
        s_old = find_old_window(lines, r)
        if s_old is None:
            stats["dropped_old_window_not_found"] += 1; continue
        centre = int(r["metadata"]["line"]) - 1 if is_violation(r) else s_old + OLD_CONTEXT
        s, e = max(0, centre - a.context), min(len(lines), centre + a.context + 1)
        code = sanitize_snippet("\n".join(lines[s:e]))
        if ASM_RE.search(code):
            stats["dropped_asm"] += 1
            if not is_violation(r): dropped_clean[path].append(r)
            continue
        if not is_violation(r) and any(s < fl <= e for fl in flagged[str(path)]):
            stats["dropped_clean_now_contains_finding"] += 1; dropped_clean[path].append(r); continue
        if not is_violation(r):
            used[path].append((s, e))
        nr = dict(r)
        nr["code"] = code
        if "question" in nr:
            nr["question"] = REVIEW_PROMPT_TEMPLATE.format(code=code.strip())
        nr["metadata"] = dict(r["metadata"], ctx_window=[s + 1, e], context=a.context)
        out.append(nr)
        stats["violation_kept" if is_violation(r) else "clean_kept"] += 1

    if a.topup_clean:
        import random
        rng = random.Random(a.seed)
        for path, recs in sorted(dropped_clean.items(), key=lambda kv: str(kv[0])):
            lines = file_lines(path)
            new = []
            for start1, snippet in pick_clean_windows(lines, flagged[str(path)], 4 * len(recs),
                                                      context_lines=a.context, margin=0, rng=rng):
                s0, e0 = start1 - 1, start1 - 1 + 2 * a.context + 1
                if ASM_RE.search(snippet) or any(not (e0 <= u0 or s0 >= u1) for u0, u1 in used[path]):
                    continue
                used[path].append((s0, e0))
                new.append((start1, snippet))
                if len(new) == len(recs):
                    break
            for tmpl, (start1, snippet) in zip(recs, new):
                nr = dict(tmpl)
                nr["code"] = snippet
                if "question" in nr:
                    nr["question"] = REVIEW_PROMPT_TEMPLATE.format(code=snippet.strip())
                nr["metadata"] = dict(tmpl["metadata"], line=start1, ctx_window=[start1, start1 + 2 * a.context],
                                      context=a.context, topup=True)
                out.append(nr)
            stats["clean_topped_up"] += len(new)
            stats["clean_topup_missing"] += len(recs) - len(new)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    lens = [len(r["code"].splitlines()) for r in out if r["source"] != "juliet"]
    info = {"inp": a.inp, "context": a.context, "rows_in": len(rows), "rows_out": len(out), **stats,
            "real_window_lines_median": sorted(lens)[len(lens) // 2] if lens else None}
    json.dump(info, open(a.out.replace(".jsonl", "_summary.json"), "w"), indent=1)
    print(json.dumps(info))


if __name__ == "__main__":
    main()
