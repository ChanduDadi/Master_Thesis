"""Show, step by step, what happens to ONE fix case (for looking at it yourself; CPU, login node is fine).

    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis;
              python scripts/rq3/show_case.py --tag base_qwen --case tcpip.h:341'

    --tag      which model's answers (base_qwen, ft_qwen_fix_v1, base_qwen_rp1, ...)
    --case     any part of the case id (first match is shown); --list prints all case ids
    --control  delete_line | identity: instead of the model's answer, use a control "fix"

Steps printed: 1 the prompt the model received, 2 the model's raw text answer, 3 the code block taken
from it, 4 diff original vs patched window, 5 the analyzer run LIVE on a temporary copy of the file
before and after, 6 the verifier's verdict. The original repo file is never modified.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "rq3"))
from src.eval.fix_check.fix_verifier import (FixCase, build_fix_prompt, delete_flagged_line_patch,  # noqa: E402
                                   identity_patch, verify_fix)
from generate_fixes import issue_text  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="base_qwen")
    ap.add_argument("--case", default="")
    ap.add_argument("--control", choices=["delete_line", "identity"], default=None)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    cases = [json.loads(l) for l in open(ROOT / "data/rq3/fix_cases_dev.jsonl")]
    if args.list:
        print("\n".join(c["case_id"] for c in cases))
        return
    c = next(c for c in cases if args.case in c["case_id"])
    case = FixCase(**{k: v for k, v in c.items() if k in FixCase.__dataclass_fields__})
    bar = lambda t: print(f"\n{'=' * 20} {t} {'=' * 20}")  # noqa: E731

    print(f"case {c['case_id']}\nfile {c['file']}  lines {int(c['start']) + 1}-{c['end']}, flagged line {c['line']}")
    rule, msg = issue_text(c)
    bar("1. prompt sent to the model (text only, no file access)")
    for m in build_fix_prompt(c["window"], rule, msg):
        print(f"[{m['role']}]\n{m['content']}\n")

    if args.control:
        patch = delete_flagged_line_patch(case) if args.control == "delete_line" else identity_patch(case)
        bar(f"2./3. control '{args.control}' used instead of a model answer")
    else:
        fix = next(json.loads(l) for l in open(ROOT / f"results/v3/rq3/fixes_{args.tag}.jsonl")
                   if json.loads(l)["case_id"] == c["case_id"])
        bar(f"2. raw answer of the model ({args.tag}), exactly as generated")
        print(fix["response"])
        bar("3. code block taken from the answer (our script, not the model)")
        print(fix["patch"])
        patch = fix["patch"]

    bar("4. diff: original window -> patched window")
    orig = c["window"].split("\n")
    print("\n".join(difflib.unified_diff(orig, patch.split("\n"), "original", "patched", lineterm="")) or "(no change)")

    bar("5./6. analyzer rerun on temporary copies (original vs patched) and verdict")
    res = verify_fix(case, patch).to_dict()
    print(f"original finding reproduced on the unmodified copy: {res['target_reproduced']}")
    print(f"original finding gone after the patch:              {res['target_removed']}")
    print(f"new findings introduced by the patch:              {res['new_findings'] or 'none'}")
    print(f"syntax broken: {res['syntax_broken']}   compile errors before/after: "
          f"{res['compile_errors_before']}/{res['compile_errors_after']}")
    print(f"identifiers lost: {res['window_identifiers_lost'] or 'none'}   structure changed: "
          f"{res['structure_changed'] or 'none'}")
    print(f"\nVERDICT  success={res['success']}  strict={res['strict_success']}  v2={res['v2_success']}  "
          f"(status {res['status']})")


if __name__ == "__main__":
    main()
