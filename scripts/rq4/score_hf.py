"""RQ4 reference: score a merged HF model in plain bf16 (no 4-bit), same prompt and verdict-token score as score_cli.

    python scripts/rq4/score_hf.py --model models/merged/qwen7b_v3_os60x4 --tag rq4_qwen7b_os60x4_bf16
Writes results/v3/rq4/scores_<tag>_{dev,holdout}.json and private/results/rq4/scores_<tag>_private.json.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import torch  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

from src.eval.scoring.score_eval import _decision_token_ids, pooled_report, save_rows, score_file  # noqa: E402

SPLITS = (("dev", "data/dev_set_v3.jsonl", "results/v3/rq4"),
          ("holdout", "data/cwe_holdout_v3.jsonl", "results/v3/rq4"),
          ("private", "private/industrial_eval_v1.jsonl", "private/results/rq4"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", required=True)
    a = ap.parse_args()
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda").eval()
    dec = _decision_token_ids(tok)
    for split, path, out_dir in SPLITS:
        os.makedirs(out_dir, exist_ok=True)
        t0 = time.time()
        rows = score_file(model, tok, dec, path)
        print(f"[time] {split}: {len(rows)} samples in {time.time() - t0:.1f} s")
        save_rows(rows, f"{out_dir}/scores_{a.tag}_{split}.json")
        pooled_report(f"{a.tag} / {split}", rows)


if __name__ == "__main__":
    main()
