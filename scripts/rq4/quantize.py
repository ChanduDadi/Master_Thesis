"""RQ4: quantize an F16 GGUF into the standard llama.cpp types (same as the `llama-quantize` tool), gguf env.

    python scripts/rq4/quantize.py --inp models/gguf/qwen7b_v3_os60x4/F16.gguf --types Q8_0 Q6_K Q5_K_M Q4_K_M Q3_K_M Q2_K
Writes <dir of inp>/<TYPE>.gguf. No importance matrix (plain quantization, as most users run it).
"""
from __future__ import annotations

import argparse
import ctypes
import os
import time

import llama_cpp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inp", required=True)
    ap.add_argument("--types", nargs="+", default=["Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"])
    ap.add_argument("--threads", type=int, default=8)
    a = ap.parse_args()
    out_dir = os.path.dirname(a.inp)
    for t in a.types:
        out = os.path.join(out_dir, f"{t}.gguf")
        if os.path.exists(out):
            print("exists", out); continue
        p = llama_cpp.llama_model_quantize_default_params()
        p.ftype = getattr(llama_cpp, f"LLAMA_FTYPE_MOSTLY_{t}")
        p.nthread = a.threads
        t0 = time.time()
        rc = llama_cpp.llama_model_quantize(a.inp.encode(), out.encode(), ctypes.byref(p))
        if rc != 0:
            raise SystemExit(f"quantize {t} failed (rc={rc})")
        print(f"{t}: {os.path.getsize(out) / 2**30:.2f} GiB in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
