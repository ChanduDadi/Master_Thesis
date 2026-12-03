#!/bin/bash
# Usage: sbatch scripts/slurm/score.sbatch <model_id> <tag> <adapter_dir|none|bf16> [dev_jsonl]
# dev_jsonl defaults to data/dev_set_v3.jsonl (e.g. data/ctx15/dev_set.jsonl for the larger-context windows)
#SBATCH --job-name=score
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=04:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; TAG="$2"; ADAPTER="${3:-none}"; DEV="${4:-data/dev_set_v3.jsonl}"
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
cd $V/thesis
# ADAPTER: none = base model in 4-bit (as always); bf16 = load MODEL (hub id or a fully fine-tuned model dir) in bf16;
# anything else = LoRA adapter dir on the 4-bit base
if [ "$ADAPTER" = "none" ]; then AD=(); elif [ "$ADAPTER" = "bf16" ]; then AD=(--no-4bit); else AD=(--adapter "$ADAPTER"); fi
python -m src.eval.scoring.score_cli --model-id "$MODEL" "${AD[@]}" --tag "$TAG" \
  --dev "$DEV" --holdout data/cwe_holdout_v3.jsonl \
  --private private/industrial_eval_v1.jsonl --out-dir results/v3
