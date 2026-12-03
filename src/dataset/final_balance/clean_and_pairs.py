"""Two cheap data fixes for the 13-line training split (CPU, ~1 min).

1. Clean-label cleaning: drop real-code CLEAN training windows that contain an analyzer finding of the rerun on
   Alex (data/rq3/train_file_findings.jsonl: cppcheck, cppcheck MISRA addon, clang-tidy). Their label "clean" is
   wrong. (Files without rerun findings and flawfinder findings cannot be checked.)
2. Contrastive pairs: for every verified fix of a TRAIN-file case (RQ3 fix SFT data r1 + r2, r2 preferred), add
     - the fixed window as a CLEAN example, if no other rerun finding lies inside the window, and
     - the original window as a VIOLATION example (rule = the fixed finding), unless the training set already
       has a violation record at the same file and line.
   Both are cut and cleaned exactly like the training windows (comment-masked file lines + sanitize_snippet).
   Only in-place fixes are used (same number of code lines, no new preprocessor lines), so fixes that hide a
   finding (#if wrapping, deleting the flagged line) are not taught as "clean".
   Fixes are analyzer-verified (finding removed, no new findings), which is the same definition of "clean" as
   the labels themselves.

    python src/dataset/final_balance/clean_and_pairs.py --out data/splits_v3/cp_os60x4/train_cp.jsonl
Then oversample as usual:  python src/dataset/final_balance/oversample_rules.py --train data/splits_v3/cp_os60x4/train_cp.jsonl ...
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.dataset.split_and_clean.postprocess import ASM_RE  # noqa: E402
from src.dataset.extract_windows.sanitize import read_code_lines, sanitize_snippet  # noqa: E402
from src.eval.prompt_and_answer.prompts import REVIEW_PROMPT_TEMPLATE  # noqa: E402

VAULT_REPOS = "/home/vault/b195ab/b195ab22/repos/"
FENCE = re.compile(r"```(?:c|C)?\n(.*?)```", re.S)


def to_content(path: str) -> str:
    return path.replace(VAULT_REPOS, "/content/repos/")


def norm(code: str) -> list[str]:
    return [" ".join(l.split()) for l in code.splitlines() if l.strip()]


def mask_text(text: str) -> str:
    """Comment-mask a window the same way read_code_lines masks a file (line count kept)."""
    from src.dataset.extract_windows.sanitize import mask_comments
    return mask_comments(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="data/splits_v3/train.jsonl")
    ap.add_argument("--findings", default="data/rq3/train_file_findings.jsonl")
    ap.add_argument("--cases", default="data/rq3/fix_cases_train.jsonl")
    ap.add_argument("--fixes", nargs="+", default=["data/rq3/fix_sft_train.jsonl", "data/rq3/fix_sft_val.jsonl",
                                                    "data/rq3/fix_sft_r2_train.jsonl", "data/rq3/fix_sft_r2_val.jsonl"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-clean-filter", action="store_true")
    ap.add_argument("--no-pairs", action="store_true")
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.train)]
    flagged: dict[str, set[int]] = collections.defaultdict(set)
    for l in open(a.findings):
        f = json.loads(l)
        flagged[to_content(f["file"])].add(int(f["line"]))
    stats = collections.Counter()

    # 1. clean-label cleaning
    out = []
    for r in rows:
        m = r.get("metadata") or {}
        if (not a.no_clean_filter and r["source"] != "juliet" and not r["target"]["has_violation"]
                and m.get("file") in flagged):
            s = int(m["line"])                       # clean windows: line = first line of the window
            if any(s <= fl < s + 13 for fl in flagged[m["file"]]):
                stats["clean_dropped_contains_finding"] += 1
                continue
        out.append(r)

    # 2. contrastive pairs
    if not a.no_pairs:
        cases = {c["case_id"]: c for c in map(json.loads, open(a.cases))}
        fixes = {}
        for f in a.fixes:                             # later files (r2) overwrite earlier ones (r1)
            for l in open(f):
                x = json.loads(l)
                fixes[x["case_id"]] = x
        have_viol = {(r["metadata"]["file"], int(r["metadata"]["line"])) for r in rows
                     if r["source"] != "juliet" and r["target"]["has_violation"] and r.get("metadata")}
        tmpl_clean = next(r for r in rows if r["source"] != "juliet" and not r["target"]["has_violation"] and r.get("metadata"))
        tmpl_viol = next(r for r in rows if r["source"] == "cppcheck-misra")
        lines_cache: dict[str, list[str]] = {}
        for cid, fx in sorted(fixes.items()):
            c = cases.get(cid)
            if c is None:
                stats["pair_no_case"] += 1; continue
            # fix cases: start is 0-based, end exclusive (lines[start:end]), line is 1-based
            path, start, end, line = c["file"], int(c["start"]), int(c["end"]), int(c["line"])
            m = FENCE.search(fx["completion"])
            if not m:
                stats["pair_no_code_block"] += 1; continue
            if path not in lines_cache:
                lines_cache[path] = read_code_lines(path)
            lines = lines_cache[path]
            orig = sanitize_snippet("\n".join(lines[start:end]))
            fixed = sanitize_snippet("\n".join(mask_text(m.group(1)).splitlines()))
            if norm(orig) == norm(fixed) or not fixed.strip():
                stats["pair_no_code_change"] += 1; continue
            if ASM_RE.search(orig) or ASM_RE.search(fixed):
                stats["pair_asm"] += 1; continue
            # keep only in-place fixes: same number of code lines, no new preprocessor lines. Drops fixes that
            # hide a finding (wrapping code in #if, deleting the flagged line) instead of fixing it.
            no, nf = norm(orig), norm(fixed)
            if len(no) != len(nf) or sum(l.startswith("#") for l in nf) > sum(l.startswith("#") for l in no):
                stats["pair_not_in_place"] += 1; continue
            others = [fl for fl in flagged[to_content(path)] if start < fl <= end and fl != line]
            repo, cfile = c["repo"], to_content(path)
            if not others:
                nr = json.loads(json.dumps(tmpl_clean))
                nr.update(code=fixed, question=REVIEW_PROMPT_TEMPLATE.format(code=fixed.strip()),
                          source=f"{repo}-fixed-pair")
                nr["target"] = {"has_violation": False, "rule_id": None,
                                "explanation": "No violation found; code appears compliant.", "fixed_code": None}
                nr["metadata"] = {"tool": "verified-fix", "repo": repo, "file": cfile, "line": start + 1, "case_id": cid}
                out.append(nr); stats["pair_clean_added"] += 1
            else:
                stats["pair_clean_skipped_other_findings"] += 1
            if (cfile, line) in have_viol:
                stats["pair_violation_already_in_train"] += 1
            else:
                nv = json.loads(json.dumps(tmpl_viol))
                nv.update(code=orig, question=REVIEW_PROMPT_TEMPLATE.format(code=orig.strip()),
                          source="cppcheck-misra" if c["tool"] == "cppcheck-misra" else c["tool"])
                nv["target"] = {"has_violation": True, "rule_id": c["rule_id"],
                                "explanation": f"This code violates {c['rule_id']}.", "fixed_code": None}
                nv["metadata"] = {"tool": c["tool"], "repo": repo, "file": cfile, "line": line, "case_id": cid,
                                  "severity": None, "scan_path": "pair"}
                out.append(nv); stats["pair_violation_added"] += 1

    with open(a.out, "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    real = [r for r in out if r["source"] != "juliet"]
    nv = sum(r["target"]["has_violation"] for r in real)
    info = {"rows_in": len(rows), "rows_out": len(out), "real_violation": nv, "real_clean": len(real) - nv, **stats}
    json.dump(info, open(a.out.replace(".jsonl", "_summary.json"), "w"), indent=1)
    print(json.dumps(info))


if __name__ == "__main__":
    main()
