"""CLI wrapper around score_eval for the cluster: score dev v3, the CWE holdout and
(optionally) the private industrial set with a base model or a base + LoRA adapter.

    python -m src.eval.scoring.score_cli --model-id Qwen/Qwen2.5-Coder-7B-Instruct \
        --adapter models/adapters/RUN/final_adapter --tag ft_qwen_v3_real \
        --dev data/dev_set_v3.jsonl --holdout data/cwe_holdout_v3.jsonl \
        --private private/industrial_eval_v1.jsonl --out-dir results/v3
"""
from __future__ import annotations

import argparse
import os

from src.eval.scoring.score_eval import load_scorer, pooled_report, save_rows, score_file


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model-id", required=True)
    p.add_argument("--adapter", default=None)
    p.add_argument("--tag", required=True)
    p.add_argument("--dev", default=None)
    p.add_argument("--test", default=None, help="e.g. data/splits_v3/test.jsonl (final exam, used once at the end)")
    p.add_argument("--holdout", default=None)
    p.add_argument("--private", default=None)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--private-out-dir", default="private/results")
    p.add_argument("--no-4bit", action="store_true", help="load in bf16 (fully fine-tuned model dir as --model-id)")
    p.add_argument("--max-samples", type=int, default=None, help="smoke test: random subset per split")
    a = p.parse_args()

    model, tok, dec = load_scorer(a.model_id, adapter_path=a.adapter, load_in_4bit=not a.no_4bit)
    for split, path, out_dir in (
        ("dev", a.dev, a.out_dir),
        ("test", a.test, a.out_dir),
        ("holdout", a.holdout, a.out_dir),
        ("private", a.private, a.private_out_dir),
    ):
        if not path:
            continue
        os.makedirs(out_dir, exist_ok=True)
        rows = score_file(model, tok, dec, path, max_samples=a.max_samples)
        save_rows(rows, f"{out_dir}/scores_{a.tag}_{split}.json")
        pooled_report(f"{a.tag} / {split}", rows)


if __name__ == "__main__":
    main()
