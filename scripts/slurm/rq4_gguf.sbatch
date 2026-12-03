#!/bin/bash -l
# RQ4 pipeline for one adapter: merge -> score bf16 -> GGUF F16 -> quantize -> score every GGUF on the GPU.
# Usage: sbatch scripts/slurm/rq4_gguf.sbatch <model_id> <adapter_run> <short_name> [quant types...]
# e.g.   sbatch scripts/slurm/rq4_gguf.sbatch Qwen/Qwen2.5-Coder-7B-Instruct qwen7b_v3_os60x4 qwen7b_os60x4
# Steps whose output already exists are skipped, so a resubmit continues where it stopped.
#SBATCH --job-name=rq4_gguf
#SBATCH --partition=a100
#SBATCH --gres=gpu:a100:1
#SBATCH --time=02:00:00
#SBATCH --output=%x_%j.log
#SBATCH --export=NONE
unset SLURM_EXPORT_ENV
set -euo pipefail
MODEL="$1"; RUN="$2"; NAME="$3"; shift 3
TYPES=("$@"); [ ${#TYPES[@]} -eq 0 ] && TYPES=(Q8_0 Q6_K Q5_K_M Q4_K_M Q3_K_M Q2_K)
V=/home/vault/b195ab/b195ab22
T=$V/thesis
MERGED=$T/models/merged/$RUN
GG=$T/models/gguf/$RUN
ADAPTER=$(find $T/models/adapters -type d -path "*/$RUN/final_adapter")   # adapters are grouped in subfolders
export HF_HOME=$V/hf_cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
cd $T
mkdir -p $GG results/v3/rq4 private/results/rq4
echo "job $SLURM_JOB_ID on $(hostname): $MODEL / $RUN -> $NAME, types ${TYPES[*]}"

# 1-3: thesis env (torch, peft)
source $V/envs/thesis/bin/activate
[ -f $MERGED/config.json ] || python scripts/rq4/merge_adapter.py --model-id "$MODEL" \
    --adapter "$ADAPTER" --out $MERGED
[ -f results/v3/rq4/scores_rq4_${NAME}_bf16_dev.json ] || python scripts/rq4/score_hf.py --model $MERGED --tag rq4_${NAME}_bf16
[ -f $GG/F16.gguf ] || PYTHONPATH=$HOME/tools/llama.cpp/gguf-py python $HOME/tools/llama.cpp/convert_hf_to_gguf.py \
    $MERGED --outtype f16 --outfile $GG/F16.gguf
deactivate

# safety check: the GGUF must carry the model's rope base (transformers 5 configs hide it; llama.cpp would use 10,000)
PYTHONPATH=$HOME/tools/llama.cpp/gguf-py $V/envs/thesis/bin/python - "$GG/F16.gguf" "$MERGED/config.json" <<'EOF'
import json, sys
from gguf import GGUFReader
r = GGUFReader(sys.argv[1])
f = next((v for k, v in r.fields.items() if k.endswith(".rope.freq_base")), None)
cfg = json.load(open(sys.argv[2]))
want = cfg.get("rope_theta") or (cfg.get("rope_parameters") or {}).get("rope_theta")
got = float(f.parts[f.data[0]][0]) if f else None
print(f"rope freq_base in GGUF = {got}, config = {want}")
sys.exit(0 if got is not None and abs(got - float(want)) < 1 else "rope base missing or wrong in GGUF")
EOF

# 4-5: gguf env (llama-cpp-python with CUDA)
module load cuda/12.8.1
source $HOME/envs/gguf/bin/activate
python scripts/rq4/quantize.py --inp $GG/F16.gguf --types "${TYPES[@]}"
for Q in F16 "${TYPES[@]}"; do
  [ -f results/v3/rq4/summary_rq4_${NAME}_${Q}.json ] && continue
  python scripts/rq4/score_gguf.py --gguf $GG/$Q.gguf --tokenizer $MERGED --tag rq4_${NAME}_${Q}
done
ls -la $GG
