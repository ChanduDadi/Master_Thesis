"""Paired bootstrap of the AUROC difference between two score files (rows from
score_eval.save_rows, matched by sample_id). Both models are scored on the same
resampled samples each round, so the CI reflects the difference, not two separate
intervals.

    python -m src.eval.scoring.compare_cli A.json B.json [--family real-code|juliet|all]
prints AUROC(A), AUROC(B), A-B and its 95% CI.
"""
from __future__ import annotations

import argparse
import json

import numpy as np


def _auc(y: np.ndarray, s: np.ndarray) -> float:
    """Pairwise AUROC (ties count 0.5), computed via mid-ranks (Mann-Whitney) in O(n log n)."""
    from scipy.stats import rankdata

    r = rankdata(s)
    npos = y.sum()
    return float((r[y].sum() - npos * (npos + 1) / 2) / (npos * (len(y) - npos)))


def paired_auroc_diff(rows_a, rows_b, family="all", n_boot=2000, seed=0):
    b_by_id = {r["sample_id"]: r for r in rows_b}
    pairs = [(r, b_by_id[r["sample_id"]]) for r in rows_a if r["sample_id"] in b_by_id]
    if family != "all":
        pairs = [p for p in pairs if (p[0]["source"] == "juliet") == (family == "juliet")]
    y = np.array([bool(a["ground_truth_violation"]) for a, _ in pairs])
    if any(bool(a["ground_truth_violation"]) != bool(b["ground_truth_violation"]) for a, b in pairs):
        raise ValueError("labels differ between the two files")
    sa = np.array([a["score"] for a, _ in pairs], dtype=float)
    sb = np.array([b["score"] for _, b in pairs], dtype=float)
    auc_a, auc_b = _auc(y, sa), _auc(y, sb)
    rng = np.random.default_rng(seed)
    diffs = []
    n = len(y)
    while len(diffs) < n_boot:
        i = rng.integers(0, n, n)
        if y[i].all() or not y[i].any():
            continue
        diffs.append(_auc(y[i], sa[i]) - _auc(y[i], sb[i]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return n, auc_a, auc_b, auc_a - auc_b, float(lo), float(hi)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--family", default="all", choices=["all", "real-code", "juliet"])
    p.add_argument("--n-boot", type=int, default=2000)
    a = p.parse_args()
    rows_a, rows_b = json.load(open(a.a)), json.load(open(a.b))
    n, x, y, d, lo, hi = paired_auroc_diff(rows_a, rows_b, a.family, a.n_boot)
    print(f"n={n} {a.family}: A={x:.3f} B={y:.3f} A-B={d:+.3f} [{lo:+.3f}, {hi:+.3f}]")


if __name__ == "__main__":
    main()
