"""RQ5 extra: analyzer first, LLM as ranked second opinion (Juliet, tool-independent ground truth).

A reviewer inspects samples in a given order; we count the real bugs found after k inspections.
Orders:  analyzer only   - samples with a CWE-matching analyzer finding first, the rest in random order (expected value)
         LLM only        - all samples by descending LLM score
         analyzer + LLM  - analyzer-flagged samples first, then the rest by descending LLM score
         random          - expected value
Also: quality of the LLM ranking on the samples the analyzers did NOT flag (the "second opinion" part).

    python scripts/rq5/ranked_combination.py   -> stdout, results/v3/rq5/ranked_combination.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/rq5"))
sys.path.insert(0, str(ROOT))
from complementarity import MODELS, TARGETED, TOOLS  # noqa: E402
from src.eval.scoring.score_eval import find_score_file  # noqa: E402

D = ROOT / "results/v3"


def auc(pos, neg):
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    d = pos[:, None] - neg[None, :]
    return float(((d > 0) + 0.5 * (d == 0)).mean()) if len(pos) and len(neg) else float("nan")


def found_curve(order_labels: list[bool]) -> np.ndarray:
    return np.cumsum(order_labels)


def avg_precision(labels: list[bool]) -> float:
    c = np.cumsum(labels)
    return float(np.mean([c[i] / (i + 1) for i, y in enumerate(labels) if y])) if any(labels) else 0.0


def main() -> None:
    rows = [json.loads(l) for l in open(D / "rq5/juliet_findings.jsonl")]
    for r in rows:
        tgt = TARGETED[r["cwe_id"]]
        r["flag"] = any(f["id"] in tgt or any(p in tgt for p in f["id"].split(",")) for t in TOOLS for f in r[t])
    out = {}
    for part, title in (("holdout", "CWE holdout (unseen CWEs)"), ("dev_juliet", "dev Juliet (6 CWEs)")):
        R = [r for r in rows if r["set"] == part]
        n, nb = len(R), sum(r["violation"] for r in R)
        fl = [r for r in R if r["flag"]]
        rest = [r for r in R if not r["flag"]]
        fb, rb = sum(r["violation"] for r in fl), sum(r["violation"] for r in rest)
        ks = [min(k, n) for k in (len(fl), len(fl) + 10, len(fl) + 20, len(fl) + 40)]
        print(f"\n=== {title}: {n} samples, {nb} bugs. Analyzers flag {len(fl)} ({fb} bugs, {len(fl) - fb} false alarms); "
              f"{rb} bugs remain among the {len(rest)} unflagged samples (base rate {rb / len(rest):.2f})")
        print(f"{'order':28s}" + "".join(f"{'bugs@' + str(k):>10s}" for k in ks) + f"{'avg precision':>15s}")
        rand = [k * nb / n for k in ks]
        an = [fb + (k - len(fl)) * rb / len(rest) for k in ks]
        print(f"{'random (expected)':28s}" + "".join(f"{x:10.1f}" for x in rand) + f"{nb / n:15.2f}")
        print(f"{'analyzer only (expected)':28s}" + "".join(f"{x:10.1f}" for x in an))
        res = {"flagged": len(fl), "flagged_bugs": fb, "rest": len(rest), "rest_bugs": rb, "ks": ks, "models": {}}
        for name, tag in MODELS.items():
            s = {}
            for p in ("holdout", "dev"):
                s.update({x["sample_id"]: x["score"] for x in json.load(open(find_score_file(tag, p)))})
            key = lambda r: -s[r["sample_id"]]  # noqa: E731
            llm = [r["violation"] for r in sorted(R, key=key)]
            comb = [r["violation"] for r in sorted(fl, key=key)] + [r["violation"] for r in sorted(rest, key=key)]
            rest_sorted = [r["violation"] for r in sorted(rest, key=key)]
            a_rest = auc([s[r["sample_id"]] for r in rest if r["violation"]], [s[r["sample_id"]] for r in rest if not r["violation"]])
            print(f"{name + ': LLM only':28s}" + "".join(f"{found_curve(llm)[k - 1]:10d}" for k in ks) + f"{avg_precision(llm):15.2f}")
            print(f"{name + ': analyzer + LLM':28s}" + "".join(f"{found_curve(comb)[k - 1]:10d}" for k in ks) + f"{avg_precision(comb):15.2f}"
                  f"   | unflagged rest: AUROC {a_rest:.2f}, bugs in top 10 / 20: {sum(rest_sorted[:10])} / {sum(rest_sorted[:20])}")
            res["models"][name] = {"llm_only": [int(found_curve(llm)[k - 1]) for k in ks], "combined": [int(found_curve(comb)[k - 1]) for k in ks],
                                   "ap_llm": avg_precision(llm), "ap_combined": avg_precision(comb), "rest_auroc": a_rest,
                                   "rest_top10": int(sum(rest_sorted[:10])), "rest_top20": int(sum(rest_sorted[:20]))}
        out[part] = res
    (D / "rq5/ranked_combination.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
