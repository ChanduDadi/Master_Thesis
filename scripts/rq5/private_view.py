"""RQ5 extra: the real-code views A (by labelling tool) and B (by rule family) on the private industrial set.

Aggregate numbers only; output stays in private/results/ (never committed, never published per project).
    python scripts/rq5/private_view.py   -> private/results/rq5/rq5_private_view.txt
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/rq5"))
sys.path.insert(0, str(ROOT / "scripts/rq3"))
sys.path.insert(0, str(ROOT))
from real_code_view import auc, boot_auc, family, tool_of  # noqa: E402
from src.eval.scoring.score_eval import find_score_file  # noqa: E402

P = ROOT / "private"
QW = ("ft_qwen_v3_full1ep", "ft_qwen_v3_full1ep_s43", "ft_qwen_v3_full1ep_s44")
OTHER = {"Phi ft": "ft_phi_v3_full1ep", "Qwen base": "base_qwen_v3"}


def main() -> None:
    recs = [json.loads(l) for l in open(P / "industrial_eval_v1.jsonl")]
    S = {t: {x["sample_id"]: x["score"] for x in json.load(open(find_score_file(t, "private")))}
         for t in (*QW, *OTHER.values())}
    sc = lambda t, rows: np.array([S[t][r["sample_id"]] for r in rows], float)  # noqa: E731
    qmean = lambda rows: np.mean([sc(t, rows) for t in QW], axis=0)             # noqa: E731
    viol = [r for r in recs if str(r["ground_truth_violation"]) == "True"]
    clean = [r for r in recs if str(r["ground_truth_violation"]) != "True"]
    lines = [f"private set: {len(viol)} violation, {len(clean)} clean windows (two projects pooled)",
             f"clean windows flagged by the verdict: Qwen ft {np.mean([(sc(t, clean) >= 0).mean() for t in QW]):.2f}, "
             f"Phi ft {(sc(OTHER['Phi ft'], clean) >= 0).mean():.2f}"]

    def table(title, groups, min_n):
        lines.append(f"\n{title}\n{'group':40s} {'n':>4s}  {'Qwen ft AUROC (3 seeds) [95% CI]':34s} {'flagged':>8s} {'Phi ft':>7s} {'Qwen base':>10s}")
        for g, rows in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            if len(rows) < min_n:
                continue
            a = np.mean([auc(sc(t, rows), sc(t, clean)) for t in QW])
            lo, hi = boot_auc(qmean(rows), qmean(clean))
            lines.append(f"{g:40s} {len(rows):4d}  {a:.3f} [{lo:.2f}, {hi:.2f}]{'':16s} {np.mean([(sc(t, rows) >= 0).mean() for t in QW]):8.2f} "
                         f"{auc(sc(OTHER['Phi ft'], rows), sc(OTHER['Phi ft'], clean)):7.3f} {auc(sc(OTHER['Qwen base'], rows), sc(OTHER['Qwen base'], clean)):10.3f}")

    g = collections.defaultdict(list)
    for r in viol:
        g[tool_of(r["source"])].append(r)
    table("A. by labelling tool", g, 5)
    g = collections.defaultdict(list)
    for r in viol:
        g[family(str(r["ground_truth_rule_id"]))].append(r)
    table("B. by rule family (n >= 8)", g, 8)
    text = "\n".join(lines) + "\n"
    (P / "results/rq5/rq5_private_view.txt").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
