"""Export a HF causal LM to GGUF (FP16) and quantize it into a sweep of variants
(Q8_0, Q4_K_M by default), per PLAN.md Phase 3 ("Convert both models to GGUF;
produce FP16 / Q8_0 / Q4_K_M variants via llama.cpp").

Usage (import, in Colab):
    from src.quantize.gguf_export import export_quant_sweep
    variants = export_quant_sweep(
        model_id="microsoft/Phi-4-mini-instruct",
        out_dir="/content/drive/MyDrive/thesis_embedded_c_llm/models/gguf/phi4mini",
        llama_cpp_dir="/content/llama.cpp",
    )
    # variants == {"fp16": Path(...), "q8_0": Path(...), "q4_k_m": Path(...)}

Usage (CLI):
    python -m src.quantize.gguf_export \\
        --model-id microsoft/Phi-4-mini-instruct \\
        --out-dir /content/drive/MyDrive/thesis_embedded_c_llm/models/gguf/phi4mini
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .llama_cpp_setup import ensure_llama_cpp

DEFAULT_QUANT_TYPES = ["Q8_0", "Q4_K_M"]


def _run(cmd: list[str]) -> None:
    print(f"[gguf_export] $ {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def merge_adapter_for_export(model_id: str, adapter_path: str, out_dir: str) -> str:
    """Load `model_id` at full precision (not 4-bit -- merging a LoRA adapter needs
    dequantized weights), apply the adapter at `adapter_path`, merge it into the base
    weights, and save the merged full model + tokenizer to `out_dir` so it can be fed
    to `convert_to_gguf_fp16`/`export_quant_sweep` via `hf_snapshot_dir`.

    Idempotent -- skips the merge if `out_dir` already has files, since this is a
    slow step and `/content` is wiped on every Colab runtime restart."""
    out_dir_path = Path(out_dir)
    if out_dir_path.exists() and any(out_dir_path.iterdir()):
        print(f"[gguf_export] Using existing merged model at {out_dir_path}")
        return str(out_dir_path)

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_id)
    base_model = AutoModelForCausalLM.from_pretrained(model_id, dtype=torch.bfloat16, device_map="auto")
    model = PeftModel.from_pretrained(base_model, adapter_path)
    model = model.merge_and_unload()

    out_dir_path.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_dir_path))
    tokenizer.save_pretrained(str(out_dir_path))
    print(f"[gguf_export] Merged adapter into base model, saved to {out_dir_path}")
    return str(out_dir_path)


def _snapshot_model(model_id: str, local_dir: str) -> str:
    """Download the full HF model repo (weights + tokenizer + config) to a local
    directory, if not already present. `convert_hf_to_gguf.py` needs a real local
    checkout, not just a cached `transformers` model object."""
    from huggingface_hub import snapshot_download

    dest = Path(local_dir)
    if dest.exists() and any(dest.iterdir()):
        print(f"[gguf_export] Using existing local snapshot at {dest}")
        return str(dest)
    print(f"[gguf_export] Downloading {model_id} to {dest} ...")
    snapshot_download(repo_id=model_id, local_dir=str(dest))
    return str(dest)


def convert_to_gguf_fp16(
    model_id: str,
    out_dir: str,
    llama_cpp_dir: str = "/content/llama.cpp",
    hf_snapshot_dir: str | None = None,
) -> Path:
    """Download `model_id` (if needed) and convert it to a single FP16 .gguf file."""
    paths = ensure_llama_cpp(llama_cpp_dir)
    out_dir_path = Path(out_dir)
    out_dir_path.mkdir(parents=True, exist_ok=True)
    fp16_path = out_dir_path / "model-fp16.gguf"
    if fp16_path.exists():
        print(f"[gguf_export] FP16 GGUF already exists at {fp16_path}, skipping conversion")
        return fp16_path

    hf_snapshot_dir = hf_snapshot_dir or f"/content/hf_snapshots/{model_id.replace('/', '__')}"
    local_model_dir = _snapshot_model(model_id, hf_snapshot_dir)

    _run([
        "python", paths["convert_script"], local_model_dir,
        "--outfile", str(fp16_path),
        "--outtype", "f16",
    ])
    if not fp16_path.exists():
        raise FileNotFoundError(f"Conversion finished but {fp16_path} wasn't created")
    return fp16_path


def quantize_gguf(
    fp16_path: str,
    out_dir: str,
    quant_types: list[str] | None = None,
    llama_cpp_dir: str = "/content/llama.cpp",
) -> dict[str, Path]:
    """Quantize an existing FP16 .gguf into each of `quant_types` (default Q8_0,
    Q4_K_M). Returns {quant_type.lower(): output_path}."""
    paths = ensure_llama_cpp(llama_cpp_dir)
    quant_types = quant_types or DEFAULT_QUANT_TYPES
    out_dir_path = Path(out_dir)
    out_dir_path.mkdir(parents=True, exist_ok=True)

    results: dict[str, Path] = {}
    for quant_type in quant_types:
        out_path = out_dir_path / f"model-{quant_type.lower()}.gguf"
        if not out_path.exists():
            _run([paths["quantize_bin"], str(fp16_path), str(out_path), quant_type])
        results[quant_type.lower()] = out_path
    return results


def export_quant_sweep(
    model_id: str,
    out_dir: str,
    llama_cpp_dir: str = "/content/llama.cpp",
    quant_types: list[str] | None = None,
    hf_snapshot_dir: str | None = None,
) -> dict[str, Path]:
    """Full pipeline: download model (or use `hf_snapshot_dir` if given, e.g. a
    locally merged adapter from `merge_adapter_for_export`), convert to FP16 GGUF,
    quantize to each of `quant_types`. Returns {"fp16": path, "q8_0": path,
    "q4_k_m": path, ...}."""
    fp16_path = convert_to_gguf_fp16(model_id, out_dir, llama_cpp_dir=llama_cpp_dir,
                                      hf_snapshot_dir=hf_snapshot_dir)
    quantized = quantize_gguf(str(fp16_path), out_dir, quant_types=quant_types,
                               llama_cpp_dir=llama_cpp_dir)
    variants = {"fp16": fp16_path}
    variants.update(quantized)
    for name, path in variants.items():
        size_mb = Path(path).stat().st_size / (1024 * 1024)
        print(f"[gguf_export] {model_id} [{name}]: {path} ({size_mb:.0f} MB)")
    return variants


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--llama-cpp-dir", default="/content/llama.cpp")
    parser.add_argument("--quant-types", nargs="*", default=DEFAULT_QUANT_TYPES)
    args = parser.parse_args()

    export_quant_sweep(args.model_id, args.out_dir, llama_cpp_dir=args.llama_cpp_dir,
                        quant_types=args.quant_types)


if __name__ == "__main__":
    main()
