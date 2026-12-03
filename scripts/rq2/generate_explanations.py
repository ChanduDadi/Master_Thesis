"""RQ2 step 2: generate the full review answer (verdict + rule + explanation) for a set of samples (GPU).

Same canonical review prompt as every other evaluation (src.eval.prompt_and_answer.prompts.build_review_prompt), greedy
decoding, 4-bit NF4, batched with left padding. The raw response is stored; parsing happens later.

    python scripts/rq2/generate_explanations.py --model-id Qwen/Qwen2.5-Coder-7B-Instruct --tag base_qwen
Output: <out-dir>/explanations_<tag>.jsonl  {sample_id, response}
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.prompt_and_answer.prompts import build_review_prompt  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-id", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--data", default=str(ROOT / "data/dev_set_v3.jsonl"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/v3/rq2"))
    ap.add_argument("--real-only", action="store_true", help="skip Juliet samples")
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--max-new-tokens", type=int, default=400)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--repetition-penalty", type=float, default=1.0,
                    help="1.0 = off. Qwen's generation_config.json sets 1.1, which generate() applies silently: it "
                         "penalises tokens from the prompt ('false' in the system prompt, quoted code lines).")
    args = ap.parse_args()

    import torch
    from src.eval.scoring.run_baseline_eval import _load_model

    rows = [json.loads(l) for l in open(args.data)]
    if args.real_only:
        rows = [r for r in rows if r["source"] != "juliet"]
    rows = rows[: args.limit]
    model, tok = _load_model(args.model_id, adapter_path=args.adapter)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    out = Path(args.out_dir) / f"explanations_{args.tag}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(out, "w") as fh:
        for i in range(0, len(rows), args.batch_size):
            batch = rows[i:i + args.batch_size]
            texts = [tok.apply_chat_template(build_review_prompt(r["code"]), add_generation_prompt=True,
                                             tokenize=False) for r in batch]
            enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
            with torch.no_grad():
                gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, do_sample=False,
                                     repetition_penalty=args.repetition_penalty, pad_token_id=tok.pad_token_id)
            for r, g in zip(batch, gen[:, enc["input_ids"].shape[1]:]):
                fh.write(json.dumps({"sample_id": r["sample_id"],
                                     "response": tok.decode(g, skip_special_tokens=True)}) + "\n")
            fh.flush()
            print(f"  {min(i + args.batch_size, len(rows))}/{len(rows)}, {time.time() - t0:.0f} s", flush=True)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
