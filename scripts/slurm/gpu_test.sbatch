#!/bin/bash
#SBATCH --job-name=gpu_test
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=00:10:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
source /home/vault/b195ab/b195ab22/envs/thesis/bin/activate
nvidia-smi --query-gpu=name,memory.total --format=csv
python - <<'PY'
import torch
print("cuda:", torch.cuda.is_available(), torch.cuda.get_device_name(0))
print("bf16:", torch.cuda.is_bf16_supported(), "cc:", torch.cuda.get_device_capability(0))
x = torch.randn(4096, 4096, device="cuda", dtype=torch.bfloat16)
torch.cuda.synchronize(); print("matmul ok", (x @ x).float().mean().item())
import bitsandbytes as bnb; print("bnb", bnb.__version__)
PY
