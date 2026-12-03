"""RQ4: score a GGUF model with llama.cpp (llama-cpp-python), same prompt and same verdict-token score.

The prompt tokens are built with the HF tokenizer of the merged model (apply_chat_template + '{"has_violation":'),
exactly as in src/eval/scoring/score_eval.py, and fed to llama.cpp as token ids, so only the weights differ between the
HF and GGUF runs. Score = logit(" true") - logit(" false") at the next position.
Also records wall time per sample (prompt evaluation only, batch 1) on GPU or CPU.

Run with the gguf env ($HOME/envs/gguf):
    python scripts/rq4/score_gguf.py --gguf models/gguf/qwen7b_v3_os60x4/Q4_K_M.gguf \
        --tokenizer models/merged/qwen7b_v3_os60x4 --tag rq4_qwen7b_os60x4_Q4_K_M [--cpu --threads 16]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import llama_cpp  # noqa: E402
import numpy as np  # noqa: E402
from llama_cpp import Llama  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

from src.eval.prompt_and_answer.prompts import build_review_prompt  # noqa: E402
from src.eval.scoring.run_baseline_eval import _load_dev_set  # noqa: E402
from src.eval.scoring.score_eval import _decision_token_ids, auroc  # noqa: E402

SPLITS = (("dev", "data/dev_set_v3.jsonl", "results/v3/rq4"),
          ("holdout", "data/cwe_holdout_v3.jsonl", "results/v3/rq4"),
          ("private", "private/industrial_eval_v1.jsonl", "private/results/rq4"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gguf", required=True)
    ap.add_argument("--tokenizer", required=True, help="merged HF model dir (for the chat template)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cpu", action="store_true", help="run on CPU only (n_gpu_layers=0)")
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--splits", nargs="+", default=["dev", "holdout", "private"])
    ap.add_argument("--max-samples", type=int, default=None, help="only the first N samples per split (speed runs)")
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.tokenizer)
    prefix_ids, tok_true, tok_false = _decision_token_ids(tok)
    llm = Llama(model_path=a.gguf, n_ctx=4096, n_batch=4096, n_ubatch=4096, n_gpu_layers=0 if a.cpu else -1,
                n_threads=a.threads, logits_all=False, verbose=False)
    n_vocab = llm.n_vocab()
    print(f"[gguf] {a.gguf} ({os.path.getsize(a.gguf) / 2**30:.2f} GiB), device={'cpu' if a.cpu else 'gpu'}")

    summary = {"tag": a.tag, "gguf": a.gguf, "size_gib": os.path.getsize(a.gguf) / 2**30,
               "device": "cpu" if a.cpu else "gpu", "threads": a.threads}
    for split, path, out_dir in SPLITS:
        if split not in a.splits:
            continue
        samples = _load_dev_set(path)[: a.max_samples]
        rows, times, ntok = [], [], 0
        for i, s in enumerate(samples):
            ids = tok.apply_chat_template(build_review_prompt(s["code"]), add_generation_prompt=True,
                                          tokenize=True, return_dict=True)["input_ids"]
            ids = list(ids) + prefix_ids
            t0 = time.perf_counter()
            llm.reset()
            llm.eval(ids)
            # llama-cpp-python >= 0.3 no longer copies logits into llm.scores unless logits_all=True,
            # so read the logits of the last position straight from the context
            logits = np.ctypeslib.as_array(llama_cpp.llama_get_logits_ith(llm._ctx.ctx, -1), shape=(n_vocab,))
            times.append(time.perf_counter() - t0)
            ntok += len(ids)
            rows.append({"sample_id": s["sample_id"], "source": s["source"], "cwe_id": s.get("cwe_id"),
                         "ground_truth_violation": bool(s["ground_truth_violation"]),
                         "score": float(logits[tok_true] - logits[tok_false])})
            if (i + 1) % 100 == 0:
                print(f"[score_gguf] {split} {i + 1}/{len(samples)}")
        if len({r["score"] for r in rows}) < 2:
            raise SystemExit(f"all {len(rows)} scores are identical - logits were not read correctly")
        os.makedirs(out_dir, exist_ok=True)
        if a.max_samples is None:
            json.dump(rows, open(f"{out_dir}/scores_{a.tag}_{split}.json", "w"))
        real = [r for r in rows if r["source"] != "juliet"] if split == "dev" else rows
        summary[split] = {"n": len(rows), "auroc": auroc(real), "sec_per_sample": sum(times) / len(times),
                          "tokens_per_sec": ntok / sum(times)}
        print(f"[score_gguf] {split}: AUROC {summary[split]['auroc']:.3f}  "
              f"{summary[split]['sec_per_sample'] * 1000:.0f} ms/sample  {summary[split]['tokens_per_sec']:.0f} tok/s")
    if "private" in summary:                       # keep private numbers out of the public results folder
        os.makedirs("private/results/rq4", exist_ok=True)
        json.dump({"tag": a.tag, "private": summary.pop("private")},
                  open(f"private/results/rq4/summary_{a.tag}.json", "w"), indent=1)
    json.dump(summary, open(f"results/v3/rq4/summary_{a.tag}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
