#!/bin/bash
# FULL fine-tuning ablation (all weights, FSDP over several GPUs). Output: models/full/<run>/final_model (bf16 HF model).
# Usage: sbatch --gres=gpu:a100:<N> --constraint=a100_80 --time=.. scripts/slurm/train_full.sbatch <model_id> <run_name> [qlora_train args...]
# The number of GPUs is taken from the allocation. Resubmitting the same run name resumes from the last checkpoint.
#SBATCH --job-name=train_full
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:2
#SBATCH --time=12:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; RUN="$2"; shift 2
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1 OMP_NUM_THREADS=8
cd $V/thesis
NGPU=$(nvidia-smi -L | wc -l)
echo "job $SLURM_JOB_ID on $(hostname), $NGPU GPUs, model=$MODEL run=$RUN args=$*"
torchrun --standalone --nproc_per_node=$NGPU -m src.train.qlora_train \
  --model-id "$MODEL" \
  --train-path data/splits_v3/train.jsonl \
  --val-path data/splits_v3/val.jsonl \
  --out-dir models/full/$RUN --full-ft "$@"
