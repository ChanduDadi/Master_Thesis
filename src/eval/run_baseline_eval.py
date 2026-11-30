"""Run a baseline (no fine-tuning) evaluation of a HF causal LM against the dev set.

For each sample: build the review prompt, generate, parse the JSON verdict, compare
has_violation against ground truth. Saves per-sample raw results + aggregate
precision/recall/F1 (RQ1 in PLAN.md).

Meant to run in Colab (needs a GPU + `transformers`/`bitsandbytes`). Requires this repo's
`src/` folder to be importable (e.g. `sys.path.append("/content/src")` after copying/
cloning it in) -- see notebooks/colab_phase0_setup.ipynb Section 8 for a worked example.

Usage (CLI):
    python -m src.eval.run_baseline_eval \\
        --model-id microsoft/Phi-4-mini-instruct \\
        --dev-set /content/drive/MyDrive/thesis_embedded_c_llm/data/dev_set_v1.jsonl \\
        --out /content/drive/MyDrive/thesis_embedded_c_llm/results/baseline_phi4mini.json

Usage (import):
    from src.eval.run_baseline_eval import run_baseline
    run_baseline(model_id="microsoft/Phi-4-mini-instruct", dev_set_path=..., out_path=...)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .metrics import compute_detection_metrics
from .parser import parse_review_response
from .prompts import build_review_prompt


def _load_dev_set(path: str) -> list[dict]:
    """Load a dev-set JSONL. Also accepts instruction-pair JSONL (train/val/test splits
    from `dedup_balance_split.py`), which are normalized to the dev-set field names."""
    samples = []
    with open(path) as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            sample = json.loads(line)
            if "ground_truth_violation" not in sample and "target" in sample:
                sample["ground_truth_violation"] = bool(sample["target"]["has_violation"])
                sample["ground_truth_rule_id"] = sample["target"].get("rule_id")
                sample.setdefault("sample_id", f"{sample.get('source', 'sample')}:{i}")
            sample.setdefault("source", "unknown")
            samples.append(sample)
    return samples


def _load_model(model_id: str, adapter_path: str | None = None, load_in_4bit: bool = True):
    """Import transformers lazily so this module stays importable in non-GPU contexts
    (e.g. for unit-testing the metrics/parsing logic without pulling in torch).

    If `adapter_path` is given, a trained LoRA adapter (from `src/train/qlora_train.py`)
    is loaded on top of the 4-bit base model; the base model is otherwise identical to
    the baseline run, so base vs fine-tuned numbers are directly comparable."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    if load_in_4bit:
        model = AutoModelForCausalLM.from_pretrained(
            model_id, quantization_config=bnb_config, device_map="auto"
        )
    else:  # e.g. a fully fine-tuned model (saved in bf16): score it as trained, no 4-bit
        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.bfloat16, device_map="cuda")
    if adapter_path:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter_path)
    model.eval()
    return model, tokenizer


def generate_verdict(model, tokenizer, code: str, max_new_tokens: int = 300):
    import torch

    messages = build_review_prompt(code)
    # return_dict=True is required here: some chat templates (e.g. Phi-4-mini's) make
    # apply_chat_template return a BatchEncoding instead of a plain tensor even when
    # return_tensors="pt" is set, which has no .shape attribute and breaks slicing below.
    inputs = tokenizer.apply_chat_template(
        messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
    ).to(model.device)

    with torch.no_grad():
        output = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )
    input_len = inputs["input_ids"].shape[-1]
    new_tokens = output[0][input_len:]
    raw_text = tokenizer.decode(new_tokens, skip_special_tokens=True)
    return parse_review_response(raw_text)


def run_baseline(model_id: str, dev_set_path: str, out_path: str, max_new_tokens: int = 300,
                 adapter_path: str | None = None) -> dict:
    dev_set = _load_dev_set(dev_set_path)
    print(f"[run_baseline_eval] Loaded {len(dev_set)} dev-set samples")

    model, tokenizer = _load_model(model_id, adapter_path=adapter_path)

    predictions, ground_truths, parse_failed = [], [], []
    per_sample_results = []

    for i, sample in enumerate(dev_set):
        verdict = generate_verdict(model, tokenizer, sample["code"], max_new_tokens=max_new_tokens)
        failed = verdict.explanation.startswith("[PARSE_FAILED")
        predictions.append(verdict.has_violation)
        ground_truths.append(sample["ground_truth_violation"])
        parse_failed.append(failed)

        per_sample_results.append({
            "sample_id": sample["sample_id"],
            "source": sample["source"],
            "cwe_id": sample.get("cwe_id"),
            "ground_truth_violation": sample["ground_truth_violation"],
            "ground_truth_rule_id": sample.get("ground_truth_rule_id"),
            "predicted_violation": verdict.has_violation,
            "predicted_rule_id": verdict.rule_id,
            "explanation": verdict.explanation,
            "parse_failed": failed,
        })

        if (i + 1) % 10 == 0 or (i + 1) == len(dev_set):
            print(f"[run_baseline_eval] {i + 1}/{len(dev_set)} done")

    metrics = compute_detection_metrics(predictions, ground_truths, parse_failed)
    result = {
        "model_id": model_id,
        "adapter_path": adapter_path,
        "dev_set_path": dev_set_path,
        "metrics": {
            "precision": metrics.precision,
            "recall": metrics.recall,
            "f1": metrics.f1,
            "false_positive_rate": metrics.false_positive_rate,
            "true_positives": metrics.true_positives,
            "false_positives": metrics.false_positives,
            "true_negatives": metrics.true_negatives,
            "false_negatives": metrics.false_negatives,
            "parse_failures": metrics.parse_failures,
            "n_samples": metrics.n_samples,
        },
        "per_sample_results": per_sample_results,
    }

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(f"[run_baseline_eval] Saved results to {out}")
    print(f"[run_baseline_eval] precision={metrics.precision:.3f} recall={metrics.recall:.3f} "
          f"f1={metrics.f1:.3f} parse_failures={metrics.parse_failures}/{metrics.n_samples}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--dev-set", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=300)
    parser.add_argument("--adapter-path", default=None,
                        help="Optional LoRA adapter dir to evaluate on top of --model-id")
    args = parser.parse_args()

    run_baseline(args.model_id, args.dev_set, args.out, max_new_tokens=args.max_new_tokens,
                 adapter_path=args.adapter_path)


if __name__ == "__main__":
    main()
