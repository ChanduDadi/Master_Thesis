"""Supervisor plots 1 + 2 (meeting 17 Nov 2026): AUROC vs model size, untrained vs LoRA, two families.

One figure, three panels (dev real code, CWE holdout, private industrial set), shared y axis.
Colour = family (Qwen blue, Phi orange); hollow markers + dashed line = untrained (zero-shot),
filled markers + solid line = fine-tuned (QLoRA, unchanged recipe, seed 42). Thin vertical bars =
95% bootstrap CIs. Extra 7B fine-tuned seeds (43, 44) are small dots. The 72B point is the
general Qwen2.5-72B-Instruct (no 72B Coder exists) and is drawn as a square.
AUROCs are recomputed from the score files, so the figure is reproducible.

    python scripts/plots/model_size_plot.py [--out results/v3/figures/model_size_auroc]
Writes <out>.png and <out>.pdf plus <out>.csv (the numbers behind the figure = table view).
The private panel shows only aggregate AUROCs (allowed by the private-data rule).
"""
from __future__ import annotations

import argparse
import csv
import json
import os

import numpy as np
from scipy.stats import rankdata

QWEN, PHI = "#2a78d6", "#eb6834"          # categorical slots 1-2 of the dataviz default palette
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3de"

# (family, trained, size in B params, tag)
POINTS = [
    ("Qwen", False, 0.5, "base_qwencoder_0_5b"),
    ("Qwen", False, 1.5, "base_qwencoder_1_5b"),
    ("Qwen", False, 3, "base_qwencoder_3b"),
    ("Qwen", False, 7, "base_qwen_v3"),
    ("Qwen", False, 14, "base_qwencoder_14b"),
    ("Qwen", False, 32, "base_qwencoder_32b"),
    ("Qwen", False, 72, "base_qwen72b"),          # general model, not Coder
    ("Qwen", True, 7, "ft_qwen_v3_full1ep"),
    ("Qwen", True, 14, "ft_qwencoder14b_v3"),
    ("Phi", False, 3.8, "base_phi_v3"),
    ("Phi", False, 14, "base_phi4_14b"),
    ("Phi", True, 3.8, "ft_phi_v3_full1ep"),
    ("Phi", True, 14, "ft_phi4_14b_v3"),
]
EXTRA_SEEDS = [("Qwen", True, 7, "ft_qwen_v3_full1ep_s43"), ("Qwen", True, 7, "ft_qwen_v3_full1ep_s44")]
PANELS = [("dev", "Dev set, real code (n=596)"), ("holdout", "CWE holdout, Juliet (n=116)"),
          ("private", "Private industrial code (n=288)")]
BAG = {"dev": 0.654, "holdout": 0.622, "private": 0.627}  # token-bag (logbook; bag private file is on Colab only)


def auc(y, s):
    r = rankdata(s); p = int(y.sum()); n = len(y) - p
    return (r[y == 1].sum() - p * (p + 1) / 2) / (p * n)


def load(tag, split):
    path = f"private/results/scores_{tag}_private.json" if split == "private" else f"results/v3/scores_{tag}_{split}.json"
    rows = json.load(open(path))
    if split == "dev":
        rows = [r for r in rows if r["source"] != "juliet"]
    return np.array([r["ground_truth_violation"] for r in rows], int), np.array([r["score"] for r in rows], float)


def auc_ci(tag, split, n_boot=2000):
    y, s = load(tag, split)
    rng = np.random.default_rng(0); b = []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            b.append(auc(y[i], s[i]))
    lo, hi = np.percentile(b, [2.5, 97.5])
    return auc(y, s), lo, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/v3/figures/model_size_auroc")
    a = ap.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    res = {(t, sp): auc_ci(t, sp) for *_, t in POINTS + EXTRA_SEEDS for sp, _ in PANELS}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["family", "trained", "size_b", "tag", "split", "auroc", "ci_lo", "ci_hi"])
        for fam, tr, size, tag in POINTS + EXTRA_SEEDS:
            for sp, _ in PANELS:
                v, lo, hi = res[(tag, sp)]
                w.writerow([fam, tr, size, tag, sp, f"{v:.3f}", f"{lo:.3f}", f"{hi:.3f}"])

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9), sharey=True)
    ticks = [0.5, 1.5, 3, 7, 14, 32, 72]
    for ax, (sp, title) in zip(axes, PANELS):
        ax.set_xscale("log")
        ax.set_xticks(ticks); ax.set_xticklabels([f"{t:g}" for t in ticks]); ax.minorticks_off()
        ax.set_xlim(0.38, 95); ax.set_ylim(0.38, 0.95)
        ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.axhline(0.5, color=MUTED, lw=1, ls=":")
        ax.axhline(BAG[sp], color=MUTED, lw=1, ls=(0, (6, 3)))
        for fam, col, mk in (("Qwen", QWEN, "o"), ("Phi", PHI, "D")):
            for trained in (False, True):
                pts = sorted((size, tag) for f_, tr, size, tag in POINTS if f_ == fam and tr == trained)
                xs = [p[0] for p in pts]; ys = [res[(p[1], sp)][0] for p in pts]
                los = [res[(p[1], sp)][1] for p in pts]; his = [res[(p[1], sp)][2] for p in pts]
                ax.plot(xs, ys, color=col, lw=2, ls="-" if trained else (0, (4, 2)), zorder=2)
                ax.vlines(xs, los, his, color=col, lw=1, alpha=0.55, zorder=1)
                for x, y_, tag in zip(xs, ys, [p[1] for p in pts]):
                    m = "s" if tag == "base_qwen72b" else mk
                    ax.scatter([x], [y_], s=42, marker=m, zorder=3, linewidths=1.6, edgecolors=col,
                               facecolors=col if trained else "white")
        for *_, size, tag in EXTRA_SEEDS:
            ax.scatter([size * 1.06], [res[(tag, sp)][0]], s=12, color=QWEN, zorder=3)
        ax.set_title(title, fontsize=9.5, color=INK, loc="left")
        ax.set_xlabel("parameters (billions, log scale)")
    axes[0].set_ylabel("AUROC (95% bootstrap CI)")

    # direct labels on the first panel (end of each line)
    ax = axes[0]
    for fam, col, trained, tag, dy in (("Qwen", QWEN, True, "ft_qwencoder14b_v3", -0.035),
                                       ("Phi", PHI, True, "ft_phi4_14b_v3", +0.02),
                                       ("Qwen", QWEN, False, "base_qwen72b", +0.03),
                                       ("Phi", PHI, False, "base_phi4_14b", -0.075)):
        x = 14 if tag != "base_qwen72b" else 72
        y_ = res[(tag, "dev")][0]
        lab = f"{fam} {'fine-tuned' if trained else 'untrained'}"
        ax.annotate(lab, (x, y_), xytext=(x * (1.12 if x < 72 else 0.55), y_ + dy), fontsize=7.5, color=INK,
                    ha="left" if x < 72 else "right")
    axes[2].annotate("72B = general\nQwen2.5 (no Coder)", (72, res[("base_qwen72b", "private")][0]),
                     xytext=(20, 0.43), fontsize=7, color=MUTED,
                     arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.7))

    from matplotlib.lines import Line2D
    handles = [Line2D([], [], color=QWEN, marker="o", lw=2, label="Qwen2.5-Coder, fine-tuned"),
               Line2D([], [], color=QWEN, marker="o", mfc="white", lw=2, ls=(0, (4, 2)), label="Qwen2.5-Coder, untrained"),
               Line2D([], [], color=PHI, marker="D", lw=2, label="Phi-4 family, fine-tuned"),
               Line2D([], [], color=PHI, marker="D", mfc="white", lw=2, ls=(0, (4, 2)), label="Phi-4 family, untrained"),
               Line2D([], [], color=QWEN, marker="o", ms=4, lw=0, label="Qwen 7B fine-tuned, seeds 43/44"),
               Line2D([], [], color=MUTED, lw=1, ls=(0, (6, 3)), label="token-bag baseline"),
               Line2D([], [], color=MUTED, lw=1, ls=":", label="chance (0.5)")]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=8, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("Detection AUROC vs model size: untrained models stay near 0.55 on real code at any size; "
                 "fine-tuning lifts every model", x=0.01, ha="left", fontsize=10.5, color=INK)
    fig.tight_layout(rect=(0, 0.11, 1, 0.95))
    fig.savefig(a.out + ".png", dpi=200, bbox_inches="tight")
    fig.savefig(a.out + ".pdf", bbox_inches="tight")
    print("wrote", a.out + ".{png,pdf,csv}")


if __name__ == "__main__":
    main()
