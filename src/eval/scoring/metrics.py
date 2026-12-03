"""Detection metrics: precision / recall / F1 / false-positive rate.

Usage:
    from src.eval.scoring.metrics import compute_detection_metrics
    metrics = compute_detection_metrics(predictions, ground_truths)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DetectionMetrics:
    precision: float
    recall: float
    f1: float
    false_positive_rate: float  # on clean (non-violating) samples
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    parse_failures: int
    n_samples: int


def compute_detection_metrics(
    predictions: list[bool],
    ground_truths: list[bool],
    parse_failed: list[bool] | None = None,
) -> DetectionMetrics:
    """All three lists must be the same length and index-aligned.

    parse_failed[i] = True means the model's output could not be parsed for sample i;
    such samples are counted as negative predictions but tracked separately so the
    parse-failure rate itself is reportable (a robustness metric in its own right).
    """
    assert len(predictions) == len(ground_truths), "predictions/ground_truths length mismatch"
    n = len(predictions)
    parse_failed = parse_failed or [False] * n

    tp = fp = tn = fn = 0
    for pred, gt in zip(predictions, ground_truths):
        if pred and gt:
            tp += 1
        elif pred and not gt:
            fp += 1
        elif not pred and not gt:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return DetectionMetrics(
        precision=precision,
        recall=recall,
        f1=f1,
        false_positive_rate=fpr,
        true_positives=tp,
        false_positives=fp,
        true_negatives=tn,
        false_negatives=fn,
        parse_failures=sum(parse_failed),
        n_samples=n,
    )


def breakdown_by(per_sample_results: list[dict], key: str = "source") -> dict[str, dict]:
    """Detection metrics per group (`key` = "source" or "cwe_id") from the
    `per_sample_results` list saved by `run_baseline`. Prints a table and returns it.

    Use this to see WHERE a model is good: an aggregate F1 can hide e.g. perfect Juliet
    scores next to chance-level real-code scores."""
    groups: dict[str, list[dict]] = {}
    for r in per_sample_results:
        groups.setdefault(str(r.get(key)), []).append(r)

    table: dict[str, dict] = {}
    print(f"{key:<26}{'n':>5}{'viol':>6}{'clean':>6}{'prec':>7}{'rec':>7}{'f1':>7}{'fpr':>7}")
    for name, rows in sorted(groups.items()):
        m = compute_detection_metrics(
            [r["predicted_violation"] for r in rows],
            [r["ground_truth_violation"] for r in rows],
            [r.get("parse_failed", False) for r in rows],
        )
        n_viol = sum(1 for r in rows if r["ground_truth_violation"])
        table[name] = {"n": len(rows), "violation": n_viol, "clean": len(rows) - n_viol,
                       "precision": m.precision, "recall": m.recall, "f1": m.f1,
                       "false_positive_rate": m.false_positive_rate}
        print(f"{name:<26}{len(rows):>5}{n_viol:>6}{len(rows) - n_viol:>6}"
              f"{m.precision:>7.3f}{m.recall:>7.3f}{m.f1:>7.3f}{m.false_positive_rate:>7.3f}")
    return table
