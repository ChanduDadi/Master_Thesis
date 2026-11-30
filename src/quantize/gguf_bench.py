"""Benchmark a GGUF model variant on the eval harness: task metrics (precision/
recall/F1, reusing `src/eval/metrics.py` + `parser.py` + `prompts.py` so base-model,
fine-tuned, and quantized runs are all scored identically) plus deployability
metrics -- tokens/s, peak process RAM, peak GPU VRAM -- per PLAN.md RQ4
("quality/latency/memory trade-off at FP16 vs INT8 vs INT4").

Uses `llama-cpp-python` for inference (NOT `transformers`) since the whole point is
measuring the GGUF/llama.cpp deployment path, not a quantization-aware `transformers`
load. Needs `pip install llama-cpp-python` (built with CUDA flags to use the GPU --
see the Colab notebook's Phase 3 setup cell); pass `n_gpu_layers=0` to force a
CPU-only run (e.g. when benchmarking "on ... the laptop" per PLAN.md).

Usage (import):
    from src.quantize.gguf_bench import run_quant_bench
    result = run_quant_bench(
        gguf_path=".../model-q4_k_m.gguf",
        dev_set_path=".../dev_set_v2.jsonl",
        out_path=".../results/quant_phi4mini_q4_k_m.json",
        variant_label="q4_k_m",
        model_label="phi4mini",
    )

Usage (CLI):
    python -m src.quantize.gguf_bench \\
        --gguf-path .../model-q4_k_m.gguf --dev-set .../dev_set_v1.jsonl \\
        --out .../results/quant_phi4mini_q4_k_m.json --variant-label q4_k_m
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from src.eval.metrics import compute_detection_metrics
from src.eval.parser import parse_review_response
from src.eval.prompts import REVIEW_PROMPT_TEMPLATE, SYSTEM_PROMPT


def _load_dev_set(path: str) -> list[dict]:
    samples = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                samples.append(json.loads(line))
    return samples


def _process_rss_mb() -> float:
    import psutil

    return psutil.Process().memory_info().rss / (1024 * 1024)


def _gpu_memory_used_mb() -> float | None:
    """Best-effort current GPU memory via nvidia-smi; returns None if no GPU/
    nvidia-smi is available (e.g. running this bench on a CPU-only laptop, which is
    an explicit PLAN.md Phase 3 goal: "measure ... on workstation *and* laptop")."""
    import shutil

    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        return float(out.stdout.strip().splitlines()[0])
    except Exception:
        return None


def load_gguf_model(gguf_path: str, n_gpu_layers: int = -1, n_ctx: int = 4096):
    """Load a .gguf file with llama-cpp-python. `n_gpu_layers=-1` offloads every
    layer to GPU (use 0 for a CPU-only run, e.g. on the laptop)."""
    from llama_cpp import Llama

    return Llama(
        model_path=gguf_path,
        n_gpu_layers=n_gpu_layers,
        n_ctx=n_ctx,
        verbose=False,
    )


def generate_verdict_gguf(llm, code: str, max_new_tokens: int = 300):
    """Run one chat completion and return (ReviewVerdict, tokens_generated, elapsed_seconds)."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": REVIEW_PROMPT_TEMPLATE.format(code=code.strip())},
    ]
    start = time.monotonic()
    completion = llm.create_chat_completion(
        messages=messages,
        max_tokens=max_new_tokens,
        temperature=0.0,
    )
    elapsed = time.monotonic() - start

    raw_text = completion["choices"][0]["message"]["content"]
    tokens_generated = completion.get("usage", {}).get("completion_tokens", 0)
    verdict = parse_review_response(raw_text)
    return verdict, tokens_generated, elapsed


def run_quant_bench(
    gguf_path: str,
    dev_set_path: str,
    out_path: str,
    variant_label: str,
    model_label: str = "",
    n_gpu_layers: int = -1,
    n_ctx: int = 4096,
    max_new_tokens: int = 300,
    max_samples: int | None = None,
) -> dict:
    """Load `gguf_path`, run every dev-set sample through it, and save aggregate
    task metrics + tokens/s + RAM/VRAM to `out_path`. Mirrors
    `src/eval/run_baseline_eval.py`'s result shape (precision/recall/f1/...), plus
    deployability fields (`avg_tokens_per_second`, `peak_process_rss_mb`,
    `peak_gpu_memory_used_mb`) for RQ4.

    `max_samples`: fixed-seed-shuffled subset size, for the CPU-only ("laptop") leg
    where `max_new_tokens`-length generation is slow enough that the full dev set
    would take hours -- not needed (and not used) for the GPU runs.
    """
    import random

    dev_set = _load_dev_set(dev_set_path)
    if max_samples is not None and len(dev_set) > max_samples:
        random.Random(42).shuffle(dev_set)
        dev_set = dev_set[:max_samples]
    print(f"[gguf_bench] Loaded {len(dev_set)} dev-set samples")

    load_start = time.monotonic()
    llm = load_gguf_model(gguf_path, n_gpu_layers=n_gpu_layers, n_ctx=n_ctx)
    load_seconds = time.monotonic() - load_start

    predictions, ground_truths, parse_failed = [], [], []
    per_sample_results = []
    total_tokens, total_seconds = 0, 0.0
    peak_rss_mb = _process_rss_mb()
    peak_gpu_mb = _gpu_memory_used_mb()

    for i, sample in enumerate(dev_set):
        verdict, tokens_generated, elapsed = generate_verdict_gguf(
            llm, sample["code"], max_new_tokens=max_new_tokens
        )
        failed = verdict.explanation.startswith("[PARSE_FAILED")
        predictions.append(verdict.has_violation)
        ground_truths.append(sample["ground_truth_violation"])
        parse_failed.append(failed)
        total_tokens += tokens_generated
        total_seconds += elapsed

        rss_mb = _process_rss_mb()
        peak_rss_mb = max(peak_rss_mb, rss_mb)
        gpu_mb = _gpu_memory_used_mb()
        if gpu_mb is not None:
            peak_gpu_mb = max(peak_gpu_mb or 0.0, gpu_mb)

        per_sample_results.append({
            "sample_id": sample["sample_id"],
            "source": sample["source"],
            "cwe_id": sample.get("cwe_id"),
            "ground_truth_violation": sample["ground_truth_violation"],
            "predicted_violation": verdict.has_violation,
            "predicted_rule_id": verdict.rule_id,
            "parse_failed": failed,
            "tokens_generated": tokens_generated,
            "seconds": elapsed,
        })

        if (i + 1) % 10 == 0 or (i + 1) == len(dev_set):
            print(f"[gguf_bench] {i + 1}/{len(dev_set)} done")

    metrics = compute_detection_metrics(predictions, ground_truths, parse_failed)
    avg_tokens_per_second = (total_tokens / total_seconds) if total_seconds > 0 else 0.0

    result = {
        "model_label": model_label,
        "variant": variant_label,
        "gguf_path": gguf_path,
        "dev_set_path": dev_set_path,
        "n_gpu_layers": n_gpu_layers,
        "model_load_seconds": load_seconds,
        "gguf_file_size_mb": Path(gguf_path).stat().st_size / (1024 * 1024),
        "metrics": {
            "precision": metrics.precision,
            "recall": metrics.recall,
            "f1": metrics.f1,
            "false_positive_rate": metrics.false_positive_rate,
            "parse_failures": metrics.parse_failures,
            "n_samples": metrics.n_samples,
        },
        "deployability": {
            "avg_tokens_per_second": avg_tokens_per_second,
            "peak_process_rss_mb": peak_rss_mb,
            "peak_gpu_memory_used_mb": peak_gpu_mb,
        },
        "per_sample_results": per_sample_results,
    }

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(f"[gguf_bench] Saved results to {out}")
    print(f"[gguf_bench] {model_label} [{variant_label}]: precision={metrics.precision:.3f} "
          f"recall={metrics.recall:.3f} f1={metrics.f1:.3f} "
          f"tokens/s={avg_tokens_per_second:.1f} peak_rss={peak_rss_mb:.0f}MB "
          f"peak_vram={peak_gpu_mb if peak_gpu_mb is not None else 'n/a'}")
    return result


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf-path", required=True)
    parser.add_argument("--dev-set", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--variant-label", required=True)
    parser.add_argument("--model-label", default="")
    parser.add_argument("--n-gpu-layers", type=int, default=-1)
    parser.add_argument("--n-ctx", type=int, default=4096)
    args = parser.parse_args()

    run_quant_bench(
        gguf_path=args.gguf_path,
        dev_set_path=args.dev_set,
        out_path=args.out,
        variant_label=args.variant_label,
        model_label=args.model_label,
        n_gpu_layers=args.n_gpu_layers,
        n_ctx=args.n_ctx,
    )


if __name__ == "__main__":
    main()
