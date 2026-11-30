#!/bin/bash
# Smoke test of the full fine-tuning pipeline (minutes, not hours):
#   1) 10 steps on 200 examples (eval + checkpoint), 2) rerun to 15 steps = resume from the checkpoint,
#   3) final bf16 model saved, 4) score 100 dev windows with it (bf16, no 4-bit).
# Usage: sbatch --gres=gpu:a100:<N> --constraint=a100_80 scripts/slurm/smoke_full.sbatch <model_id> <run_name> <grad_accum>
#SBATCH --job-name=smoke_full
#SBATCH --partition=a100
#SBATCH --time=01:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; RUN="$2"; ACC="$3"
V=/home/vault/b195ab/b195ab22
source $V/envs/thesis/bin/activate
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1 OMP_NUM_THREADS=8
cd $V/thesis
NGPU=$(nvidia-smi -L | wc -l)
echo "job $SLURM_JOB_ID on $(hostname), $NGPU GPUs, model=$MODEL run=$RUN grad_accum=$ACC"
COMMON=(--model-id "$MODEL" --train-path data/splits_v3/train_cp_os60x4.jsonl --val-path data/splits_v3/val.jsonl
        --out-dir models/full/$RUN --full-ft --target-mode verdict --seed 42 --learning-rate 1e-5
        --batch-size 2 --grad-accum $ACC --max-train-samples 200 --max-val-samples 20 --eval-steps 5)
echo "=== SMOKE 1/4: train 10 steps"
torchrun --standalone --nproc_per_node=$NGPU -m src.train.qlora_train "${COMMON[@]}" --max-steps 10
ls models/full/$RUN
echo "=== SMOKE 2/4: resume to 15 steps"
torchrun --standalone --nproc_per_node=$NGPU -m src.train.qlora_train "${COMMON[@]}" --max-steps 15
echo "=== SMOKE 3/4: saved model"
ls -la models/full/$RUN/final_model; du -sh models/full/$RUN/*
echo "=== SMOKE 4/4: score 100 dev windows in bf16"
python -m src.eval.score_cli --model-id models/full/$RUN/final_model --no-4bit --tag smoke_$RUN \
  --dev data/dev_set_v3.jsonl --max-samples 100 --out-dir results/v3/smoke
python - <<PY
import json
r = json.load(open("results/v3/smoke/scores_smoke_${RUN}_dev.json"))
s = [x["score"] for x in r]
print(f"SMOKE scores: n={len(s)} distinct={len(set(s))} min={min(s):.2f} max={max(s):.2f}")
assert len(set(s)) > 3, "scores look broken (all identical)"  # an almost untrained model has a narrow score range
print("SMOKE TEST PASSED")
PY
