#!/bin/bash
# Usage: sbatch scripts/slurm/score.sbatch <model_id> <tag> <adapter_dir|none>
#SBATCH --job-name=score
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=04:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; TAG="$2"; ADAPTER="${3:-none}"
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
cd $V/thesis
AD=(); [ "$ADAPTER" != "none" ] && AD=(--adapter "$ADAPTER")
python -m src.eval.score_cli --model-id "$MODEL" "${AD[@]}" --tag "$TAG" \
  --dev data/dev_set_v3.jsonl --holdout data/cwe_holdout_v3.jsonl \
  --private private/industrial_eval_v1.jsonl --out-dir results/v3
