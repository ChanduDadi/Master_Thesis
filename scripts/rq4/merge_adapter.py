"""RQ4 step 1: merge a LoRA adapter into its base model (bf16) and save a plain HF model directory.

The adapter was trained on the 4-bit NF4 base; here it is merged into the bf16 base weights (the usual way to
export a QLoRA model). The merged bf16 model is the starting point for all GGUF conversions, and it is scored as
its own reference (`score_hf.py`), so the effect of "NF4 base -> bf16 base" is measured separately from GGUF.

    python scripts/rq4/merge_adapter.py --model-id Qwen/Qwen2.5-Coder-7B-Instruct \
        --adapter models/adapters/os60x4/qwen7b_v3_os60x4/final_adapter --out models/merged/qwen7b_v3_os60x4
"""
from __future__ import annotations

import argparse

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-id", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.model_id)
    model = AutoModelForCausalLM.from_pretrained(a.model_id, torch_dtype=torch.bfloat16, device_map="cpu")
    model = PeftModel.from_pretrained(model, a.adapter)
    model = model.merge_and_unload()
    model.save_pretrained(a.out, safe_serialization=True, max_shard_size="5GB")
    tok.save_pretrained(a.out)
    fix_config(a.out)
    print("merged ->", a.out)


def fix_config(out: str) -> None:
    """transformers 5 writes rope settings into `rope_parameters`; the llama.cpp converter (b6100) only reads the
    old top-level `rope_theta` and otherwise silently falls back to 10,000 (Qwen2.5 uses 1,000,000), which
    changes the model's position encoding. Copy the value to the top level."""
    import json
    p = f"{out}/config.json"
    cfg = json.load(open(p))
    rp = cfg.get("rope_parameters") or {}
    if "rope_theta" not in cfg and "rope_theta" in rp:
        cfg["rope_theta"] = rp["rope_theta"]
        json.dump(cfg, open(p, "w"), indent=2)
        print("config: copied rope_theta =", rp["rope_theta"], "to the top level")


if __name__ == "__main__":
    main()
