"""Supervisor item (17 Nov meeting): do the token-bag baseline and the fine-tuned LLM make
different mistakes, and does a simple untuned combination help?

No weights or thresholds are fitted on the evaluated set:
  - ensemble = mean of the two models' within-set rank percentiles (equal weights);
  - error overlap uses each model's top-k flags with k = number of true violations in the set
    (both models flag the same number of windows, so their errors are directly comparable).
Paired bootstrap (2000 resamples) for ensemble - LLM AUROC.

    python scripts/rq5/bag_llm_ensemble.py --bag results/v3/dev/baseline/scores_bag_dev.json \
        --llm results/v3/dev/original_v3/scores_ft_qwen_v3_full1ep_dev.json [--family real|juliet|all]
"""
from __future__ import annotations

import argparse
import json

import numpy as np
from scipy.stats import rankdata


def roc_auc_score(y, s):
    """Mann-Whitney AUROC (ties count half); scikit-learn is not in the venv."""
    r = rankdata(s)
    p = int(y.sum()); n = len(y) - p
    return (r[y == 1].sum() - p * (p + 1) / 2) / (p * n)


def load(path):
    return {r["sample_id"]: r for r in json.load(open(path))}


def pct_rank(s):
    return (rankdata(s) - 0.5) / len(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bag", required=True)
    ap.add_argument("--llm", nargs="+", required=True, help="one or more seeds; scores are rank-averaged")
    ap.add_argument("--family", default="real", choices=["real", "juliet", "all"])
    ap.add_argument("--n-boot", type=int, default=2000)
    a = ap.parse_args()

    bag = load(a.bag)
    llms = [load(p) for p in a.llm]
    ids = [i for i in bag if all(i in l for l in llms)]
    if a.family != "all":
        ids = [i for i in ids if (bag[i]["source"] == "juliet") == (a.family == "juliet")]
    y = np.array([bag[i]["ground_truth_violation"] for i in ids], dtype=int)
    s_bag = pct_rank(np.array([bag[i]["score"] for i in ids]))
    s_llm = np.mean([pct_rank(np.array([l[i]["score"] for i in ids])) for l in llms], axis=0)
    s_ens = (s_bag + s_llm) / 2
    n, k = len(y), int(y.sum())
    print(f"family={a.family}  n={n}  violations={k}  llm seeds={len(llms)}")

    rng = np.random.default_rng(0)
    boot = {"bag": [], "llm": [], "ens": [], "ens-llm": [], "ens-bag": []}
    for _ in range(a.n_boot):
        b = rng.integers(0, n, n)
        if y[b].min() == y[b].max():
            continue
        ab, al, ae = (roc_auc_score(y[b], s[b]) for s in (s_bag, s_llm, s_ens))
        boot["bag"].append(ab); boot["llm"].append(al); boot["ens"].append(ae)
        boot["ens-llm"].append(ae - al); boot["ens-bag"].append(ae - ab)
    point = {"bag": roc_auc_score(y, s_bag), "llm": roc_auc_score(y, s_llm), "ens": roc_auc_score(y, s_ens)}
    point["ens-llm"] = point["ens"] - point["llm"]; point["ens-bag"] = point["ens"] - point["bag"]
    for key, v in point.items():
        lo, hi = np.percentile(boot[key], [2.5, 97.5])
        print(f"  AUROC {key:8s} {v:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    print(f"  Spearman(bag, llm) = {np.corrcoef(rankdata(s_bag), rankdata(s_llm))[0, 1]:.3f}  "
          f"(within violations {np.corrcoef(rankdata(s_bag[y == 1]), rankdata(s_llm[y == 1]))[0, 1]:.3f}, "
          f"within clean {np.corrcoef(rankdata(s_bag[y == 0]), rankdata(s_llm[y == 0]))[0, 1]:.3f})")

    # error overlap at matched flag budget (top-k, k = #violations)
    def flags(s):
        f = np.zeros(n, bool); f[np.argsort(-s, kind="stable")[:k]] = True; return f
    fb, fl = flags(s_bag), flags(s_llm)
    eb, el = fb != y.astype(bool), fl != y.astype(bool)
    print(f"  top-{k} flags: errors bag {eb.sum()}, llm {el.sum()}, both {np.sum(eb & el)}, "
          f"only bag {np.sum(eb & ~el)}, only llm {np.sum(el & ~eb)}")
    dis = fb != fl
    print(f"  disagreements: {dis.sum()} / {n}; llm right in {np.sum(dis & ~el)}, bag right in {np.sum(dis & ~eb)}")
    agree = ~dis
    print(f"  accuracy where they agree: {np.mean(~el[agree]):.3f} (n={agree.sum()}); "
          f"llm accuracy where they disagree: {np.mean(~el[dis]):.3f}")
    oracle = ~(eb & el)
    print(f"  oracle (either right): {oracle.mean():.3f}; llm alone {np.mean(~el):.3f}; bag alone {np.mean(~eb):.3f}")


if __name__ == "__main__":
    main()
