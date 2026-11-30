#!/bin/bash
# Usage: sbatch [sbatch opts] scripts/slurm/train.sbatch <model_id> <run_name> [extra qlora_train args...]
# Example: sbatch scripts/slurm/train.sbatch microsoft/Phi-4-mini-instruct phi4_smoke --no-4bit --max-steps 20
#SBATCH --job-name=train
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=23:30:00
#SBATCH --signal=B:USR1@300
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; RUN="$2"; shift 2
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
cd $V/thesis
echo "job $SLURM_JOB_ID on $(hostname), model=$MODEL run=$RUN args=$*"
python -m src.train.qlora_train \
  --model-id "$MODEL" \
  --train-path data/splits_v3/train.jsonl \
  --val-path data/splits_v3/val.jsonl \
  --out-dir models/adapters/$RUN "$@"
