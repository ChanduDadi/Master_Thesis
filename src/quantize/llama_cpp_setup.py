"""Clone + build llama.cpp (GGUF conversion/quantization tooling), per PLAN.md
Phase 3 ("Convert both models to GGUF ... via llama.cpp").

Building from source (not just pip-installing `llama-cpp-python`) is needed because
the HF->GGUF conversion script (`convert_hf_to_gguf.py`) and the `llama-quantize`
binary live in the llama.cpp repo itself, not in the Python bindings package. The
Python bindings (`llama-cpp-python`, installed separately -- see `gguf_bench.py`)
are only used later for *inference* on the resulting .gguf files.

Usage (import, in Colab):
    from src.quantize.llama_cpp_setup import ensure_llama_cpp
    paths = ensure_llama_cpp("/content/llama.cpp")
    # paths == {"repo_dir": ..., "convert_script": ..., "quantize_bin": ...}

Requires `cmake` + a build tool (ninja or make) to already be installed on the
machine running this -- see the Colab notebook's Phase 3 setup cell for the
`apt-get install cmake ninja-build` step.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

LLAMA_CPP_REPO_URL = "https://github.com/ggml-org/llama.cpp.git"


def _run(cmd: list[str], cwd: str | None = None) -> None:
    print(f"[llama_cpp_setup] $ {' '.join(cmd)}")
    subprocess.run(cmd, cwd=cwd, check=True)


def ensure_llama_cpp(llama_cpp_dir: str = "/content/llama.cpp", use_cuda: bool = True,
                     cuda_arch: str | None = None) -> dict:
    """Clone llama.cpp (shallow) if not already present, then build it with CMake if
    the `llama-quantize` binary isn't already built. Returns a dict of paths:
    {"repo_dir", "convert_script", "quantize_bin"}.

    Idempotent -- safe to call again in a later cell/session; skips the clone/build
    steps whose output already exists (important since `/content` is wiped on every
    Colab runtime restart, but re-cloning+rebuilding llama.cpp is slow).
    """
    repo_dir = Path(llama_cpp_dir)
    if not repo_dir.exists():
        _run(["git", "clone", "--depth", "1", LLAMA_CPP_REPO_URL, str(repo_dir)])

    convert_script = repo_dir / "convert_hf_to_gguf.py"
    if not convert_script.exists():
        raise FileNotFoundError(
            f"{convert_script} not found -- llama.cpp repo layout may have changed; "
            "check for a renamed conversion script."
        )

    build_dir = repo_dir / "build"
    quantize_bin = build_dir / "bin" / "llama-quantize"
    if not quantize_bin.exists():
        cmake_args = ["cmake", "-B", str(build_dir), "-S", str(repo_dir), "-DCMAKE_BUILD_TYPE=Release"]
        if use_cuda and shutil.which("nvcc"):
            cmake_args.append("-DGGML_CUDA=ON")
            if cuda_arch:
                cmake_args.append(f"-DCMAKE_CUDA_ARCHITECTURES={cuda_arch}")
        _run(cmake_args)
        _run(["cmake", "--build", str(build_dir), "--config", "Release", "-j",
              "--target", "llama-quantize"])

    if not quantize_bin.exists():
        raise FileNotFoundError(
            f"Build finished but {quantize_bin} still missing -- check the cmake/build "
            "output above for errors."
        )

    return {
        "repo_dir": str(repo_dir),
        "convert_script": str(convert_script),
        "quantize_bin": str(quantize_bin),
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llama-cpp-dir", default="/content/llama.cpp")
    parser.add_argument("--no-cuda", action="store_true")
    args = parser.parse_args()

    paths = ensure_llama_cpp(args.llama_cpp_dir, use_cuda=not args.no_cuda)
    print(paths)


if __name__ == "__main__":
    main()
