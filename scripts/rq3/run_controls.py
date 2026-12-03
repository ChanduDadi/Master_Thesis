"""RQ3 step 3: control patches through the fix verifier (validates the verifier itself).

  identity             the unchanged window   -> must NEVER succeed (status no_change, finding still there)
  delete_flagged_line  drop the flagged line  -> how easily a destructive "fix" satisfies the analyzer

Needs the same tool PATH as build_fix_cases.py:
    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis;
              python scripts/rq3/run_controls.py'

Outputs: results/v3/rq3/controls_dev.jsonl (one row per case and control),
         results/v3/rq3/controls_dev_summary.json (rates with Wilson 95% CIs, overall and per tool).
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import (  # noqa: E402
    FixCase, FixResult, cached_analyze, delete_flagged_line_patch, identity_patch, summarize, verify_fix,
)

CONTROLS = {"identity": identity_patch, "delete_flagged_line": delete_flagged_line_patch}
CASE_FIELDS = {f.name for f in fields(FixCase)}


def run_case(rec: dict) -> list[dict]:
    case = FixCase(**{k: v for k, v in rec.items() if k in CASE_FIELDS})
    rows = []
    for name, make_patch in CONTROLS.items():
        res = verify_fix(case, make_patch(case), analyze=cached_analyze)
        rows.append({"control": name, "repo": rec["repo"], "tool": case.tool, "rule_id": case.rule_id,
                     **res.to_dict()})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(ROOT / "data/rq3/fix_cases_dev.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "results/v3/rq3/controls_dev.jsonl"))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    for exe in ("cppcheck", "clang-tidy", "gcc"):
        if shutil.which(exe) is None:
            sys.exit(f"{exe} not on PATH (see module docstring)")

    recs = [json.loads(l) for l in open(args.cases)]
    rows: list[dict] = []
    with ProcessPoolExecutor(args.workers) as pool:
        for i, r in enumerate(pool.map(run_case, recs), 1):
            rows.extend(r)
            if i % 50 == 0:
                print(f"  {i}/{len(recs)} cases", flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))

    result_keys = {f.name for f in fields(FixResult)}
    summary = {}
    for name in CONTROLS:
        sub = [r for r in rows if r["control"] == name]
        res = [FixResult(**{k: v for k, v in r.items() if k in result_keys}) for r in sub]
        summary[name] = {"all": summarize(res)}
        for tool in sorted({r["tool"] for r in sub}):
            summary[name][tool] = summarize([x for x, r in zip(res, sub) if r["tool"] == tool])
    Path(str(out).replace(".jsonl", "_summary.json")).write_text(json.dumps(summary, indent=2) + "\n")

    def fmt(d: dict) -> str:
        return f"{d['k']:3d}/{d['n']:3d} = {d['rate']:.3f} [{d['ci'][0]:.3f}, {d['ci'][1]:.3f}]"

    for name in CONTROLS:
        s = summary[name]["all"]
        print(f"\n== {name}: {s['cases']} cases, {s['invalid_cases']} invalid")
        for k in ("success", "strict_success", "v2_success", "compile_worse", "structure_changed", "cxx_tokens", "window_identifiers_lost", "identifiers_lost", "target_removed", "no_change", "window_emptied", "introduced_new_findings",
                  "syntax_broken", "compile_failed", "compile_unknown"):
            print(f"  {k:24s} {fmt(s[k])}")
        for tool, st in summary[name].items():
            if tool != "all":
                print(f"  [{tool:15s}] success {fmt(st['success'])}  strict {fmt(st['strict_success'])}  v2 {fmt(st['v2_success'])}")
    inv = collections.Counter(r["repo"] for r in rows if r["status"] == "invalid_case" and r["control"] == "identity")
    if inv:
        print("\ninvalid cases per repo:", dict(inv))


if __name__ == "__main__":
    main()
