"""Main metric of the thesis (RQ1): AUROC of the has_violation decision, without a threshold.

Why: generation + JSON parsing only shows the model's final answer. A fine-tuned adapter can rank
samples well (real signal) yet still say "no violation" too often (bad threshold), or have no signal
at all; an F1 score cannot tell those apart. Here the prompt is continued up to `{"has_violation":`
and the score is logit(" true") - logit(" false") at the next token. AUROC is reported with 95%
bootstrap intervals, overall and separately for Juliet and real code (pooled_report).

Command line: src/eval/scoring/score_cli.py (Slurm: scripts/slurm/score.sbatch, score_test.sbatch).
Comparing two models: src/eval/scoring/compare_cli.py (paired bootstrap).

Usage (import, e.g. in a notebook):
    from src.eval.scoring.score_eval import auroc, auroc_ci
"""
from __future__ import annotations

import json

from src.eval.scoring.metrics import breakdown_by, compute_detection_metrics
from src.eval.prompt_and_answer.prompts import build_review_prompt
from src.eval.scoring.run_baseline_eval import _load_dev_set, _load_model

DECISION_PREFIX = '{"has_violation":'


def _decision_token_ids(tokenizer) -> tuple[list[int], int, int]:
    """Return (prefix_ids, true_token_id, false_token_id), verified against the
    tokenizer's own segmentation of the training-format string."""
    prefix_ids = tokenizer.encode(DECISION_PREFIX, add_special_tokens=False)
    ids_true = tokenizer.encode(DECISION_PREFIX + " true", add_special_tokens=False)
    ids_false = tokenizer.encode(DECISION_PREFIX + " false", add_special_tokens=False)
    if ids_true[: len(prefix_ids)] != prefix_ids or ids_false[: len(prefix_ids)] != prefix_ids:
        raise RuntimeError("Decision prefix is not a token-prefix of the true/false encodings.")
    tok_true, tok_false = ids_true[len(prefix_ids)], ids_false[len(prefix_ids)]
    if tok_true == tok_false:
        raise RuntimeError("true/false share their first token; cannot score them apart.")
    return prefix_ids, tok_true, tok_false


def load_scorer(model_id: str, adapter_path: str | None = None, load_in_4bit: bool = True):
    model, tokenizer = _load_model(model_id, adapter_path=adapter_path, load_in_4bit=load_in_4bit)
    return model, tokenizer, _decision_token_ids(tokenizer)


def score_code(model, tokenizer, decision, code: str) -> float:
    """Higher = more likely has_violation=true."""
    import torch

    prefix_ids, tok_true, tok_false = decision
    inputs = tokenizer.apply_chat_template(
        build_review_prompt(code), add_generation_prompt=True, return_tensors="pt", return_dict=True
    )
    ids = torch.cat(
        [inputs["input_ids"], torch.tensor([prefix_ids], dtype=inputs["input_ids"].dtype)], dim=1
    ).to(model.device)
    with torch.no_grad():
        logits = model(input_ids=ids).logits[0, -1].float()
    return float(logits[tok_true] - logits[tok_false])


def score_file(model, tokenizer, decision, path: str, max_samples: int | None = None) -> list[dict]:
    """Score every sample (or a fixed-seed random `max_samples` subset); rows are shaped
    like `run_baseline` per-sample results (plus `score`), so `breakdown_by` works on
    them once `predicted_violation` is set."""
    import random

    rows = []
    samples = _load_dev_set(path)
    if max_samples is not None and len(samples) > max_samples:
        random.Random(42).shuffle(samples)
        samples = samples[:max_samples]
    for i, s in enumerate(samples):
        rows.append({
            "sample_id": s["sample_id"],
            "source": s["source"],
            "cwe_id": s.get("cwe_id"),
            "ground_truth_violation": bool(s["ground_truth_violation"]),
            "score": score_code(model, tokenizer, decision, s["code"]),
        })
        if (i + 1) % 25 == 0 or (i + 1) == len(samples):
            print(f"[score_eval] {i + 1}/{len(samples)} scored")
    return rows


def auroc(rows: list[dict]) -> float | None:
    """P(score of a random violation > score of a random clean sample); ties count 0.5."""
    pos = [r["score"] for r in rows if r["ground_truth_violation"]]
    neg = [r["score"] for r in rows if not r["ground_truth_violation"]]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def best_threshold(rows: list[dict]) -> float:
    """Threshold maximising balanced accuracy on `rows` (use the val set)."""
    best_t, best_ba = 0.0, -1.0
    pos = [r for r in rows if r["ground_truth_violation"]]
    neg = [r for r in rows if not r["ground_truth_violation"]]
    for t in sorted({r["score"] for r in rows}):
        tpr = sum(r["score"] >= t for r in pos) / max(len(pos), 1)
        tnr = sum(r["score"] < t for r in neg) / max(len(neg), 1)
        if (tpr + tnr) / 2 > best_ba:
            best_ba, best_t = (tpr + tnr) / 2, t
    return best_t


def report_at_threshold(title: str, rows: list[dict], threshold: float, group_keys=("source",)) -> None:
    for r in rows:
        r["predicted_violation"] = r["score"] >= threshold
    m = compute_detection_metrics(
        [r["predicted_violation"] for r in rows],
        [r["ground_truth_violation"] for r in rows],
        [False] * len(rows),
    )
    acc = (m.true_positives + m.true_negatives) / max(m.n_samples, 1)
    print(f"\n=== {title}: AUROC={auroc(rows):.3f} | threshold={threshold:+.2f} -> "
          f"acc={acc:.3f} P={m.precision:.3f} R={m.recall:.3f} F1={m.f1:.3f} FPR={m.false_positive_rate:.3f}")
    for key in group_keys:
        groups: dict[str, list[dict]] = {}
        for r in rows:
            groups.setdefault(str(r.get(key)), []).append(r)
        for g, rs in sorted(groups.items()):
            a = auroc(rs)
            print(f"   AUROC by {key}={g:<28} n={len(rs):<4} "
                  f"{'n/a (one class)' if a is None else f'{a:.3f}'}")
    breakdown_by(rows, group_keys[0])


def auroc_ci(rows: list[dict], n_boot: int = 1000, seed: int = 0):
    """(auroc, lo, hi) with a percentile bootstrap 95% interval; None if one class only."""
    import numpy as np

    y = np.array([bool(r["ground_truth_violation"]) for r in rows])
    s = np.array([r["score"] for r in rows], dtype=float)
    if y.all() or not y.any():
        return None

    from scipy.stats import rankdata

    def _auc(yy, ss):  # Mann-Whitney via mid-ranks = pairwise AUROC with ties as 0.5, O(n log n)
        r = rankdata(ss)
        npos = yy.sum()
        return float((r[yy].sum() - npos * (npos + 1) / 2) / (npos * (len(yy) - npos)))

    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].any() and not y[idx].all():
            boots.append(_auc(y[idx], s[idx]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return _auc(y, s), float(lo), float(hi)


def pooled_report(label: str, rows: list[dict]) -> None:
    """AUROC with bootstrap CI overall and for the two source families (Juliet vs
    real code). Real-code violation and clean windows have different `source` names,
    so grouping by raw source would give 'one class' for each."""
    def fmt(r):
        return "n/a" if r is None else f"{r[0]:.3f} [{r[1]:.3f}, {r[2]:.3f}]"

    print(f"  {label:<28} all: {fmt(auroc_ci(rows))}")
    for fam in ("juliet", "real-code"):
        sub = [r for r in rows if (r["source"] == "juliet") == (fam == "juliet")]
        if sub:
            print(f"  {'':<28} {fam:<10} n={len(sub):<4}{fmt(auroc_ci(sub))}")


def find_score_file(tag: str, split: str) -> str:
    """Path of the score file of one model; split = dev, holdout, test or private. The files are sorted into
    subfolders, so all of them are searched; if a tag was scored again, the newest file wins."""
    import glob
    import os
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / ("private/results" if split == "private" else "results/v3")
    name = f"scores_{tag}_{split}.json"
    hits = glob.glob(f"{root}/**/{name}", recursive=True)
    return max(hits, key=os.path.getmtime) if hits else f"{root}/{name}"


def save_rows(rows: list[dict], path: str) -> None:
    with open(path, "w") as f:
        json.dump(rows, f, indent=2)
