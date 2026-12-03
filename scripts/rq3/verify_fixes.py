"""RQ3 step 4: verify model-proposed fixes (CPU, login node is fine).

    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis;
              python scripts/rq3/verify_fixes.py --tag base_qwen'
In:  results/v3/rq3/fixes_<tag>.jsonl, data/rq3/fix_cases_dev.jsonl
Out: results/v3/rq3/verified_<tag>.jsonl, verified_<tag>_summary.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import FixCase, FixResult, cached_analyze, summarize, verify_fix  # noqa: E402

CASE_FIELDS = {f.name for f in fields(FixCase)}
RESULT_FIELDS = {f.name for f in fields(FixResult)}


def run(item: tuple[dict, dict]) -> dict:
    rec, fix = item
    case = FixCase(**{k: v for k, v in rec.items() if k in CASE_FIELDS})
    res = verify_fix(case, fix["patch"], analyze=cached_analyze)
    return {"repo": rec["repo"], "tool": case.tool, "rule_id": case.rule_id, **res.to_dict()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cases", default=str(ROOT / "data/rq3/fix_cases_dev.jsonl"))
    ap.add_argument("--dir", default=str(ROOT / "results/v3/rq3"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    for exe in ("cppcheck", "clang-tidy", "gcc"):
        if shutil.which(exe) is None:
            sys.exit(f"{exe} not on PATH (see module docstring)")
    d = Path(args.dir)
    cases = {json.loads(l)["case_id"]: json.loads(l) for l in open(args.cases)}
    fixes = [json.loads(l) for l in open(d / f"fixes_{args.tag}.jsonl")]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(run, [(cases[f["case_id"]], f) for f in fixes]))
    (d / f"verified_{args.tag}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = [FixResult(**{k: v for k, v in r.items() if k in RESULT_FIELDS}) for r in rows]
    summary = {"all": summarize(res)}
    for tool in sorted({r["tool"] for r in rows}):
        summary[tool] = summarize([x for x, r in zip(res, rows) if r["tool"] == tool])
    (d / f"verified_{args.tag}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    def fmt(s: dict) -> str:
        return f"{s['k']:3d}/{s['n']:3d} = {s['rate']:.3f} [{s['ci'][0]:.3f}, {s['ci'][1]:.3f}]"
    s = summary["all"]
    print(f"== {args.tag}: {s['cases']} cases, {s['invalid_cases']} invalid")
    for k in ("success", "strict_success", "v2_success", "compile_worse", "structure_changed", "cxx_tokens",
              "window_identifiers_lost", "target_removed", "identifiers_lost", "no_change", "window_emptied",
              "introduced_new_findings", "syntax_broken", "compile_failed", "compile_unknown"):
        print(f"  {k:24s} {fmt(s[k])}")
    for tool in sorted(summary):
        if tool != "all":
            print(f"  [{tool:15s}] success {fmt(summary[tool]['success'])}  strict {fmt(summary[tool]['strict_success'])}  v2 {fmt(summary[tool]['v2_success'])}")


if __name__ == "__main__":
    main()
