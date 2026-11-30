#!/bin/bash
# Usage: sbatch --time=01:00:00 scripts/slurm/fix.sbatch <model_id> <tag> <adapter_dir|none> [generate_fixes args]
#SBATCH --job-name=fix
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=01:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; TAG="$2"; ADAPTER="${3:-none}"; shift 3 || true
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
cd $V/thesis
AD=(); [ "$ADAPTER" != "none" ] && AD=(--adapter "$ADAPTER")
echo "job $SLURM_JOB_ID on $(hostname), model=$MODEL tag=$TAG"
python scripts/rq3/generate_fixes.py --model-id "$MODEL" "${AD[@]}" --tag "$TAG" "$@"
