#!/bin/bash
# Score one model on the v3 TEST split only (3,220 windows; final exam, never used for choices).
# Usage: sbatch scripts/slurm/score_test.sbatch <model_id> <tag> <adapter_dir|none|bf16>
# Output: results/v3/scores_<tag>_test.json
#SBATCH --job-name=score_test
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=01:30:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; TAG="$2"; ADAPTER="${3:-none}"
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
cd $V/thesis
if [ "$ADAPTER" = "none" ]; then AD=(); elif [ "$ADAPTER" = "bf16" ]; then AD=(--no-4bit); else AD=(--adapter "$ADAPTER"); fi
python -m src.eval.scoring.score_cli --model-id "$MODEL" "${AD[@]}" --tag "$TAG" --test data/splits_v3/test.jsonl --out-dir results/v3
