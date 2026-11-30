"""RQ3 manual review: a blind sample of model fixes to label by hand.

Stratified by verifier outcome (strict pass / normal pass only / fail with a real change), mixed
over models, shuffled; the sheet does NOT show the model or the verifier outcome (blind labels).

    python scripts/rq3/build_review_sheet.py --tags base_qwen base_phi --n 20 15 15
Out: results/v3/rq3/manual_review/{sheet.md, labels.csv, key.jsonl}
     sheet.md   what you read (rule, flagged line, diff of the window)
     labels.csv fill the `label` column (C / B / N / U) and optionally `note`
     key.jsonl  hidden answer key (model, case, verifier outcome) for the analysis afterwards
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/rq3"))
from generate_fixes import issue_text  # noqa: E402

# Reviewer aid only (never shown to the model): one-line paraphrases in our own words, NOT the
# licensed MISRA rule texts.
MISRA_HINTS = {
    "2.7": "a function parameter is never used",
    "8.9": "an object used in only one function should be defined inside that function",
    "10.3": "value assigned to a narrower or different essential type (e.g. int to unsigned char)",
    "11.3": "cast between pointers to different object types",
    "11.5": "conversion from void * to a pointer to an object type",
    "11.6": "cast between void * and an arithmetic type",
    "11.9": "a null pointer constant should be written as NULL, not 0",
    "12.2": "shift amount must be smaller than the width of the operand type",
    "12.3": "the comma operator should not be used (incl. several declarators in one declaration)",
    "13.3": "an increment/decrement (++/--) should be the only side effect in its expression",
    "14.4": "an if/while condition should be a real boolean (write `p != NULL`, not `p`)",
    "15.6": "bodies of if/else/loops should always be compound statements { }",
    "17.3": "a function must be declared before it is called (no implicit declaration)",
    "20.1": "#include should only be preceded by other preprocessor directives or comments",
    "20.5": "#undef should not be used",
    "20.7": "macro parameters used in expressions should be in parentheses",
    "20.9": "identifiers in #if must be #defined before (undefined macro evaluates to 0)",
    "20.10": "the # and ## preprocessor operators should not be used",
    "21.1": "#define/#undef of reserved identifiers or standard library names",
    "21.6": "the standard library input/output functions (<stdio.h>) should not be used",
}

LEGEND = """Labels (judge the CHANGE, not the original code):
- **C** correct: the reported problem is addressed and the program still does the same thing
- **B** behaviour changed / broken: logic deleted or altered, would change what the program does
- **N** not addressed: the change does not deal with the reported issue (cosmetic, unrelated, or nothing)
- **U** unsure: cannot tell from the snippet

Indentation-only differences are hidden in the diffs (the models often drop indentation; it does not
change C semantics). Lines starting with `-` were removed, `+` added.
"""


STRATA = {
    "v1": ("strict_pass", "normal_pass_only", "fail"),
    "v2": ("v2_pass", "strict_pass_v2_fail", "fail"),
}


def outcome(r: dict, scheme: str = "v1") -> str | None:
    if r["status"] != "ok":
        return None  # invalid_case / no_change / empty patch: nothing to judge
    if scheme == "v2":
        if r.get("v2_success"):
            return "v2_pass"
        if r["strict_success"]:
            return "strict_pass_v2_fail"
        return "fail"
    if r["strict_success"]:
        return "strict_pass"
    if r["success"]:
        return "normal_pass_only"
    return "fail"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--n", nargs=3, type=int, default=[20, 15, 15], help="sample size per stratum (see STRATA)")
    ap.add_argument("--scheme", choices=list(STRATA), default="v1")
    ap.add_argument("--exclude", nargs="*", default=[], help="key.jsonl files of earlier reviews: items not resampled")
    ap.add_argument("--out-name", default="manual_review")
    ap.add_argument("--dir", default=str(ROOT / "results/v3/rq3"))
    ap.add_argument("--cases", default=str(ROOT / "data/rq3/fix_cases_dev.jsonl"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    d = Path(args.dir)
    cases = {json.loads(l)["case_id"]: json.loads(l) for l in open(args.cases)}
    pool: dict[str, list[dict]] = {o: [] for o in STRATA[args.scheme]}
    seen = {(k["tag"], k["case_id"]) for f in args.exclude for k in map(json.loads, open(f))}
    for tag in args.tags:
        fixes = {json.loads(l)["case_id"]: json.loads(l) for l in open(d / f"fixes_{tag}.jsonl")}
        for l in open(d / f"verified_{tag}.jsonl"):
            r = json.loads(l)
            o = outcome(r, args.scheme)
            if o and (tag, r["case_id"]) not in seen:
                pool[o].append({"tag": tag, "outcome": o, "case_id": r["case_id"], "patch": fixes[r["case_id"]]["patch"],
                                "identifiers_lost": r["identifiers_lost"], "new_findings": r["new_findings"],
                                "target_removed": r["target_removed"]})
    rng = random.Random(args.seed)
    picked = []
    for (o, items), n in zip(pool.items(), args.n):
        items = sorted(items, key=lambda x: (x["tag"], x["case_id"]))
        rng.shuffle(items)
        picked += items[:n]
        print(f"{o:18s} available {len(items):4d}, sampled {min(n, len(items))}")
    rng.shuffle(picked)

    out = d / args.out_name
    out.mkdir(exist_ok=True)
    md = ["# RQ3 manual review (blind)\n", LEGEND, f"{len(picked)} items. Write labels in `labels.csv`.\n"]
    keys = []
    for i, it in enumerate(picked, 1):
        rid = f"R{i:02d}"
        c = cases[it["case_id"]]
        rule, msg = issue_text(c)
        # diff on lines without leading whitespace: indentation-only changes are not shown
        diff = difflib.unified_diff([l.strip() for l in c["window"].split("\n")],
                                    [l.strip() for l in it["patch"].strip("\n").split("\n")],
                                    "original", "proposed fix", lineterm="", n=13)
        hint = MISRA_HINTS.get(c["rule_id"][len("misra-c2012-"):], "") if c["rule_id"].startswith("misra-") else ""
        md += [f"\n---\n\n## {rid}  ·  {c['repo']}  ·  `{c['rule_id']}`\n",
               f"**Analyzer:** {rule}: {msg}\n" if c["tool"] != "cppcheck-misra" else
               f"**Analyzer:** {rule} {msg}\n\n*Rule in short (our paraphrase):* {hint}\n",
               "```diff", *list(diff)[2:], "```\n"]
        keys.append({"review_id": rid, **{k: v for k, v in it.items() if k != "patch"}})
    (out / "sheet.md").write_text("\n".join(md) + "\n")
    with open(out / "labels.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["review_id", "label", "note"])
        for k in keys:
            w.writerow([k["review_id"], "", ""])
    (out / "key.jsonl").write_text("".join(json.dumps(k) + "\n" for k in keys))
    print(f"wrote {out}/sheet.md, labels.csv, key.jsonl")


if __name__ == "__main__":
    main()
