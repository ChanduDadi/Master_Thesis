"""RQ3: compare manual-review labels with the verifier outcome (after labelling is finished).

    python scripts/rq3/analyze_review.py [--review manual_review_v2 --scheme v2]
Reads results/v3/rq3/manual_review/{labels.csv,key.jsonl} and verified_<tag>.jsonl for the stratum sizes.
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import wilson  # noqa: E402

D = ROOT / "results/v3/rq3"
import argparse

SCHEMES = {"v1": ("strict_pass", "normal_pass_only", "fail"), "v2": ("v2_pass", "strict_pass_v2_fail", "fail")}


def stratum(r: dict, scheme: str) -> str:
    if r["status"] != "ok":
        return "no_attempt"
    if scheme == "v2":
        return "v2_pass" if r.get("v2_success") else "strict_pass_v2_fail" if r["strict_success"] else "fail"
    return "strict_pass" if r["strict_success"] else "normal_pass_only" if r["success"] else "fail"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", default="manual_review")
    ap.add_argument("--scheme", choices=list(SCHEMES), default="v1")
    args = ap.parse_args()
    STRATA = SCHEMES[args.scheme]
    labels = {r["review_id"]: r for r in csv.DictReader(open(D / args.review / "labels.csv"))}
    key = [json.loads(l) for l in open(D / args.review / "key.jsonl")]
    if any(not labels[k["review_id"]]["label"].strip() for k in key):
        sys.exit("labels.csv is not complete")
    tab = collections.defaultdict(collections.Counter)
    for k in key:
        tab[k["outcome"]][labels[k["review_id"]]["label"].strip().upper()] += 1
    print(f"{'verifier outcome':18s}  {'C':>3s} {'B':>3s} {'N':>3s} {'U':>3s}  n   share correct [Wilson 95%]")
    for s in STRATA:
        t = tab[s]
        n = sum(t[x] for x in "CBN")  # U excluded
        lo, hi = wilson(t["C"], n)
        print(f"{s:18s}  {t['C']:3d} {t['B']:3d} {t['N']:3d} {t['U']:3d} {sum(t.values()):3d}   "
              f"{t['C'] / n:.2f} [{lo:.2f}, {hi:.2f}]")

    # how many fixes fall in each stratum (both models), to weight the sample back to all 600 fixes
    tags = sorted({k["tag"] for k in key})
    size = collections.Counter()
    for tag in tags:
        for l in open(D / f"verified_{tag}.jsonl"):
            size[stratum(json.loads(l), args.scheme)] += 1
    total = sum(size.values())
    correct = sum(size[s] * tab[s]["C"] / max(1, sum(tab[s][x] for x in "CBN")) for s in STRATA)
    print(f"\nfixes per stratum ({', '.join(tags)}): {dict(size)}")
    print(f"estimated truly correct fixes: {correct:.0f}/{total} = {correct / total:.3f} "
          f"(no_attempt counted as not correct)")
    top = STRATA[0]
    found = size[top] * tab[top]["C"] / max(1, sum(tab[top][x] for x in "CBN"))
    print(f"share of the correct fixes that '{top}' finds (recall): {found / correct:.2f}")

    print("\nper item (outcome, label, model, rule, note) for disagreements:")
    for k in key:
        lab = labels[k["review_id"]]["label"].strip().upper()
        if (k["outcome"] == top) != (lab == "C"):
            print(f"  {k['review_id']} {k['outcome']:17s} {lab} {k['tag']:9s} {k['case_id'].rsplit(':', 1)[1][:40]:40s} "
                  f"{labels[k['review_id']]['note'][:70]}")


if __name__ == "__main__":
    main()
