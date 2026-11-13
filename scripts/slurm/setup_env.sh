#!/bin/bash
# One-time env setup on FAU Alex (run on a login node). Env lives in $HPCVAULT.
set -euo pipefail
module load python/3.12-base uv
export UV_CACHE_DIR="$HPCVAULT/.cache/uv"
ENV="$HPCVAULT/envs/thesis"
mkdir -p "$HPCVAULT/envs" "$UV_CACHE_DIR"
uv venv --python 3.12 "$ENV"
source "$ENV/bin/activate"
# PyTorch CUDA 12.8 wheels (bundle their own CUDA runtime)
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
uv pip install transformers accelerate peft trl datasets bitsandbytes \
    datasketch flawfinder psutil huggingface_hub
uv pip freeze > "$HPCVAULT/envs/thesis-freeze.txt"
python -c "import torch,transformers,peft,trl;print('torch',torch.__version__,'transformers',transformers.__version__,'peft',peft.__version__,'trl',trl.__version__)"
