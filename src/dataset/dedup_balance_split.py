"""Deduplicate (MinHash/LSH), balance, and split the assembled instruction-pair
dataset into train/val/test, per PLAN.md Phase 2 deliverable ("dataset card,
train/val/test splits, contamination analysis").

Splitting strategy (PLAN.md §3 contamination control):
    - Any sample whose `cwe_id` is in a held-out CWE class (see
      `src/dataset/build_training_set.py:HELD_OUT_CWE_CLASSES`) is routed entirely to
      `test`, never to `train`/`val` -- this is the CWE-level holdout, not a random
      split, so contamination can be checked per PLAN.md §3.
    - Everything else is split randomly (seeded) train/val/test by the given ratios,
      stratified best-effort by (source, has_violation) so both splits keep a similar
      violation/clean balance and source mix.

Dedup uses MinHash + LSH via the `datasketch` package (`pip install datasketch` --
not part of the Phase 0/1 install list yet, add it to the Colab install cell before
running this). Falls back to exact-duplicate-only removal (hash of normalized code)
if `datasketch` is not installed, with a warning -- near-duplicate Juliet variants
(which differ only in variable names/line spacing) will NOT be caught by the fallback.

Usage (CLI):
    python -m src.dataset.dedup_balance_split \\
        --in data/processed/instruction_pairs_v1.jsonl \\
        --out-dir data/splits \\
        --held-out-cwe CWE369_Divide_by_Zero CWE476_NULL_Pointer_Dereference

Usage (import):
    from src.dataset.dedup_balance_split import build_dataset_v1
    build_dataset_v1("data/processed/instruction_pairs_v1.jsonl", "data/splits")
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

from src.dataset.clean_windows import preproc_bucket

DEFAULT_HELD_OUT_CWES = ["CWE369_Divide_by_Zero", "CWE476_NULL_Pointer_Dereference"]
DEFAULT_SPLIT_RATIOS = {"train": 0.8, "val": 0.1, "test": 0.1}
MINHASH_NUM_PERM = 128
MINHASH_JACCARD_THRESHOLD = 0.85


def _normalize_code(code: str) -> str:
    return "\n".join(line.strip() for line in code.strip().splitlines() if line.strip())


def _exact_hash(code: str) -> str:
    return hashlib.sha256(_normalize_code(code).encode("utf-8")).hexdigest()


def _shingles(code: str, k: int = 5) -> set[str]:
    tokens = _normalize_code(code).split()
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i:i + k]) for i in range(len(tokens) - k + 1)}


def deduplicate(records: list[dict]) -> list[dict]:
    """Remove exact duplicates always; remove near-duplicates via MinHash+LSH if
    `datasketch` is importable, otherwise warn and only do exact dedup."""
    seen_exact: set[str] = set()
    exact_deduped = []
    for r in records:
        h = _exact_hash(r["code"])
        if h in seen_exact:
            continue
        seen_exact.add(h)
        exact_deduped.append(r)

    n_exact_dropped = len(records) - len(exact_deduped)
    print(f"[dedup] Exact-duplicate removal: dropped {n_exact_dropped}/{len(records)}")

    try:
        from datasketch import MinHash, MinHashLSH
    except ImportError:
        print("[dedup] WARNING: `datasketch` not installed -- skipping near-duplicate "
              "(MinHash) removal. Run `pip install datasketch` before this step for a "
              "real Phase 2 dataset build; near-duplicate Juliet variants will leak "
              "across splits otherwise.")
        return exact_deduped

    lsh = MinHashLSH(threshold=MINHASH_JACCARD_THRESHOLD, num_perm=MINHASH_NUM_PERM)
    kept = []
    for i, r in enumerate(exact_deduped):
        mh = MinHash(num_perm=MINHASH_NUM_PERM)
        for shingle in _shingles(r["code"]):
            mh.update(shingle.encode("utf-8"))
        key = f"sample_{i}"
        if lsh.query(mh):
            continue  # near-duplicate of something already kept
        lsh.insert(key, mh)
        kept.append(r)

    n_near_dropped = len(exact_deduped) - len(kept)
    print(f"[dedup] Near-duplicate (MinHash) removal: dropped {n_near_dropped}/{len(exact_deduped)}")
    return kept


def _balance_group(record: dict) -> str:
    """Balancing group: Juliet, CERT C, or the real-code repo. Balancing inside each group
    (instead of only globally) stops 'looks like Juliet' or 'looks like repo X' from
    predicting the label; a global 50/50 can still hide e.g. 83% clean Juliet next to
    72% violating real code."""
    if record.get("source") in ("juliet", "cert-c"):
        return record["source"]
    repo = (record.get("metadata") or {}).get("repo") or "real-other"
    # Also stratify by preprocessor share: violation windows are mostly macro blocks.
    return f"{repo}/{preproc_bucket(record['code'])}"


def balance(records: list[dict], seed: int = 42, by_group: bool = True) -> list[dict]:
    """Undersample the majority class (per PLAN.md: 'negative sampling ... otherwise
    precision collapses') so has_violation True/False are 50/50 -- within every group
    (see `_balance_group`) when `by_group`, else only overall.
    Undersampling (not oversampling) avoids inflating exact-duplicate-like near
    copies back into the training set after dedup just removed them."""
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[_balance_group(r) if by_group else "all"].append(r)

    balanced: list[dict] = []
    for name, recs in sorted(groups.items()):
        violations = [r for r in recs if r["target"]["has_violation"]]
        clean = [r for r in recs if not r["target"]["has_violation"]]
        rng.shuffle(violations)
        rng.shuffle(clean)
        n = min(len(violations), len(clean))
        print(f"[balance] group {name:<14} {len(violations):>6} violation / {len(clean):>6} clean "
              f"-> kept {n} + {n}" + ("  (group dropped: a class is empty)" if n == 0 else ""))
        balanced += violations[:n] + clean[:n]

    if not balanced:
        print("[balance] WARNING: nothing left after balancing. Returning records unchanged.")
        return records
    rng.shuffle(balanced)
    print(f"[balance] total {len(balanced)} balanced samples")
    return balanced


def _file_group(record: dict) -> str | None:
    """Source file a record was cut from ("repo::path"), or None (CERT C examples).
    Windows from one file overlap or neighbour each other, and a Juliet file holds a bad
    function and its good siblings (near-duplicates with the label flipped), so a split
    that scatters one file over train and val/test leaks."""
    meta = record.get("metadata") or {}
    path = meta.get("file")
    if not path:
        return None
    repo = meta.get("repo") or record.get("source")
    return f"{repo}::{str(path).replace(chr(92), '/')}"


def _group_split(group: str, ratios: dict[str, float], seed: int) -> str:
    """Deterministic file -> split assignment from a hash, so the same file always lands
    in the same split regardless of record order."""
    u = int(hashlib.sha256(f"{seed}|{group}".encode("utf-8")).hexdigest()[:12], 16) / 16 ** 12
    if u < ratios["train"]:
        return "train"
    return "val" if u < ratios["train"] + ratios["val"] else "test"


def split_dataset(
    records: list[dict],
    held_out_cwes: list[str] | None = None,
    ratios: dict[str, float] | None = None,
    seed: int = 42,
    group_by_file: bool = True,
) -> dict[str, list[dict]]:
    """Route held-out-CWE samples entirely to test. With `group_by_file`, every record
    cut from the same source file goes to the same split (hash of the file path), so no
    file contributes to both train and val/test; records without a file (CERT C) and
    `group_by_file=False` fall back to a stratified-random split by (source, has_violation)."""
    held_out_cwes = set(held_out_cwes or DEFAULT_HELD_OUT_CWES)
    ratios = ratios or DEFAULT_SPLIT_RATIOS
    rng = random.Random(seed)

    forced_test = [r for r in records if r.get("cwe_id") in held_out_cwes]
    remaining = [r for r in records if r.get("cwe_id") not in held_out_cwes]

    splits: dict[str, list[dict]] = {"train": [], "val": [], "test": list(forced_test)}
    if group_by_file:
        ungrouped = []
        for r in remaining:
            group = _file_group(r)
            if group is None:
                ungrouped.append(r)
            else:
                splits[_group_split(group, ratios, seed)].append(r)
        remaining = ungrouped

    buckets: dict[tuple, list[dict]] = defaultdict(list)
    for r in remaining:
        key = (r.get("source"), r["target"]["has_violation"])
        buckets[key].append(r)

    for key, bucket in buckets.items():
        rng.shuffle(bucket)
        n = len(bucket)
        n_train = int(n * ratios["train"])
        n_val = int(n * ratios["val"])
        splits["train"].extend(bucket[:n_train])
        splits["val"].extend(bucket[n_train:n_train + n_val])
        splits["test"].extend(bucket[n_train + n_val:])

    for name, subset in splits.items():
        rng.shuffle(subset)

    print(f"[split] train={len(splits['train'])} val={len(splits['val'])} "
          f"test={len(splits['test'])} (of which {len(forced_test)} are forced "
          f"CWE-holdout test samples from {held_out_cwes})")
    return splits


def write_dataset_card(records: list[dict], splits: dict[str, list[dict]], out_path: Path) -> None:
    by_source: dict[str, int] = defaultdict(int)
    for r in records:
        by_source[r.get("source", "unknown")] += 1

    placeholder_explanations = sum(1 for r in records if r.get("explanation_is_placeholder"))

    card = {
        "total_samples": len(records),
        "splits": {name: len(subset) for name, subset in splits.items()},
        "samples_by_source": dict(by_source),
        "placeholder_explanations": placeholder_explanations,
        "placeholder_explanations_note": (
            "These samples have a mechanically-generated explanation (rule ID + tool "
            "message), not human-quality prose. See instruction_pairs.py docstring. "
            "Flagged for a follow-up refinement pass before final training."
        ),
    }
    out_path.write_text(json.dumps(card, indent=2))
    print(f"[dataset_card] Wrote {out_path}")


def build_dataset_v1(
    in_path: str,
    out_dir: str,
    held_out_cwes: list[str] | None = None,
    ratios: dict[str, float] | None = None,
    seed: int = 42,
    do_balance: bool = True,
) -> dict[str, list[dict]]:
    records = [json.loads(line) for line in Path(in_path).read_text().splitlines() if line.strip()]
    print(f"[build_dataset_v1] Loaded {len(records)} raw instruction pairs")

    records = deduplicate(records)
    if do_balance:
        records = balance(records, seed=seed)
    splits = split_dataset(records, held_out_cwes=held_out_cwes, ratios=ratios, seed=seed)

    out_dir_path = Path(out_dir)
    out_dir_path.mkdir(parents=True, exist_ok=True)
    for name, subset in splits.items():
        out_file = out_dir_path / f"{name}.jsonl"
        with out_file.open("w") as f:
            for r in subset:
                f.write(json.dumps(r) + "\n")
        print(f"[build_dataset_v1] Wrote {len(subset)} samples to {out_file}")

    write_dataset_card(records, splits, out_dir_path / "dataset_card.json")
    return splits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", dest="in_path", required=True, help="instruction_pairs_v1.jsonl path")
    parser.add_argument("--out-dir", required=True, help="Directory to write train/val/test.jsonl + card")
    parser.add_argument("--held-out-cwe", nargs="*", default=DEFAULT_HELD_OUT_CWES)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-balance", action="store_true", help="Skip class balancing")
    args = parser.parse_args()

    build_dataset_v1(
        args.in_path,
        args.out_dir,
        held_out_cwes=args.held_out_cwe,
        seed=args.seed,
        do_balance=not args.no_balance,
    )


if __name__ == "__main__":
    main()
