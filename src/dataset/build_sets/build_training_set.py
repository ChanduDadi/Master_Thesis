"""Build the Juliet part of the training data, and the CWE holdout set.

Uses the same extraction as build_dev_set.py, but takes (almost) everything available.
  assemble_juliet_training_set   4 CWE classes: 121, 122, 134, 190
  assemble_cwe_holdout_set       2 CWE classes that are NEVER trained on: 369 (divide by zero) and
                                 476 (NULL pointer); the current file is data/cwe_holdout_v3.jsonl
Both drop every sample that comes from a file used by the dev set (src/dataset/build_sets/held_out.py).

Needs the Juliet test suite on disk (it is not on the cluster; the v3 data was built in Colab).

Usage (CLI, training part only):
    python -m src.dataset.build_sets.build_training_set --juliet-root <juliet>/C/testcases \\
        --dev-set-path <dev_set.jsonl> --out <juliet_training.jsonl>
"""
from __future__ import annotations

import argparse
from pathlib import Path

from src.dataset.build_sets.build_dev_set import DEFAULT_CWE_CLASSES, load_juliet_samples, save_dev_set
from src.dataset.build_sets.held_out import (
    filter_out_held_out,
    filter_out_held_out_files,
    load_held_out_files,
    load_held_out_ids,
)

# Entirely excluded from training -- reserved for the CWE-level contamination /
# generalization check described in PLAN.md §3. Do not add samples from these two
# CWEs to any training split.
HELD_OUT_CWE_CLASSES = [
    "CWE369_Divide_by_Zero",
    "CWE476_NULL_Pointer_Dereference",
]

TRAINING_CWE_CLASSES = [c for c in DEFAULT_CWE_CLASSES if c not in HELD_OUT_CWE_CLASSES]

# Training wants volume, not a small capped dev-set-style sample -- effectively
# "take everything available" per CWE (Juliet rarely has more than a few hundred
# test-case files per CWE, so this cap is just a safety ceiling).
DEFAULT_MAX_PER_CWE = 5000


def assemble_juliet_training_set(
    juliet_root: str,
    dev_set_path: str | None = None,
    cwe_classes: list[str] | None = None,
    max_per_cwe: int = DEFAULT_MAX_PER_CWE,
    seed: int = 42,
) -> list:
    """Extract Juliet bad/good samples at training scale for `cwe_classes` (defaults
    to `TRAINING_CWE_CLASSES`, i.e. excluding the held-out CWEs), then drop any sample
    whose code also appears in the frozen dev set at `dev_set_path` (if given)."""
    cwe_classes = cwe_classes or TRAINING_CWE_CLASSES
    for cwe in cwe_classes:
        if cwe in HELD_OUT_CWE_CLASSES:
            raise ValueError(
                f"{cwe} is reserved as a held-out CWE for contamination testing and "
                "must not be used in the training set."
            )

    samples = load_juliet_samples(juliet_root, cwe_classes=cwe_classes, max_per_cwe=max_per_cwe, seed=seed)

    if dev_set_path is not None and Path(dev_set_path).exists():
        held_out_ids = load_held_out_ids(dev_set_path)
        samples = filter_out_held_out(samples, held_out_ids)
        # Also drop every other function from the same Juliet files (bad/good siblings of
        # dev samples are near-duplicates with the label flipped).
        samples = filter_out_held_out_files(samples, load_held_out_files(dev_set_path))

    n_violation = sum(1 for s in samples if s.ground_truth_violation)
    print(f"[build_training_set] Assembled {len(samples)} Juliet training samples "
          f"({n_violation} violation / {len(samples) - n_violation} clean) "
          f"across {len(cwe_classes)} CWE classes; "
          f"{len(HELD_OUT_CWE_CLASSES)} CWE classes held out entirely: {HELD_OUT_CWE_CLASSES}")
    return samples


def assemble_cwe_holdout_set(
    juliet_root: str,
    dev_set_path: str | None = None,
    max_per_cwe: int = 100,
    seed: int = 42,
) -> list:
    """Juliet samples from the HELD-OUT CWE classes only (never seen in training), for
    the generalisation check in PLAN.md §3. Same sanitized extraction as everything
    else; files already used by the dev set are excluded so the two eval sets are disjoint.

    (`data/splits/test.jsonl` does NOT contain these: the training builder refuses to
    emit held-out CWEs, so the held-out test set has to be built here.)"""
    samples = load_juliet_samples(
        juliet_root, cwe_classes=HELD_OUT_CWE_CLASSES, max_per_cwe=max_per_cwe, seed=seed
    )
    if dev_set_path is not None and Path(dev_set_path).exists():
        samples = filter_out_held_out(samples, load_held_out_ids(dev_set_path))
        samples = filter_out_held_out_files(samples, load_held_out_files(dev_set_path))
    n_violation = sum(1 for s in samples if s.ground_truth_violation)
    print(f"[build_training_set] CWE-holdout set: {len(samples)} samples "
          f"({n_violation} violation / {len(samples) - n_violation} clean) from {HELD_OUT_CWE_CLASSES}")
    return samples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--juliet-root", required=True, help="Path to juliet .../C/testcases")
    parser.add_argument("--dev-set-path", default=None,
                         help="Frozen dev_set_v1.jsonl to exclude from training (recommended)")
    parser.add_argument("--max-per-cwe", type=int, default=DEFAULT_MAX_PER_CWE)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", required=True, help="Output JSONL path")
    args = parser.parse_args()

    samples = assemble_juliet_training_set(
        juliet_root=args.juliet_root,
        dev_set_path=args.dev_set_path,
        max_per_cwe=args.max_per_cwe,
        seed=args.seed,
    )
    save_dev_set(samples, args.out)  # same JSONL shape, name kept generic in save_dev_set


if __name__ == "__main__":
    main()
