# CLAUDE.md — context for Claude Code sessions (laptop or FAU Alex cluster)

Read `docs/PLAN.md` (plan, RQs, timeline), `docs/README.md` (status) and the latest entries of
`docs/logbook.md` (day-by-day log, newest at the bottom) before doing anything substantial.
On the laptop these files are `PLAN.md`, `README.md`, `notes/logbook.md`.

## The thesis in short
Master's thesis (start 17 Sep 2026, results freeze 23 Jan 2027, hand-in 26 Feb 2027): QLoRA
fine-tuning of Phi-4-mini-instruct (3.8B) and Qwen2.5-Coder-7B-Instruct to detect MISRA C / CERT C /
CWE violations in ~13-line windows of embedded C, compared with the base models, a token-bag
logistic-regression baseline and static analyzers (cppcheck + MISRA addon, clang-tidy, Flawfinder).
RQ1 detection, RQ2 explanation quality, RQ3 fix actionability (automatic fix verification — the
novelty), RQ4 GGUF quantization trade-off, RQ5 LLM vs analyzer complementarity.
Main metric: AUROC of the verdict-token probability, 95% bootstrap CIs, paired bootstrap for
comparisons (`src/eval/compare_cli.py`). Judge models on dev real code, the CWE holdout and the
private set; Juliet scores are optimistic (near-duplicates).

## Rules
- The user is a master's student; explain cluster things simply and go step by step.
- Never quote v1 numbers; v2 numbers are first-generation; v3 data (leak-free, file-grouped) is current.
- Private industrial data (`private/`): two proprietary projects, evaluation only, never trained on,
  never published, report aggregate numbers only, neutral names (ind_a, ind_b). Never commit it.
- Keep the existing training recipe unless the user agrees to change it: 4-bit NF4 QLoRA, rank 16,
  LR 2e-4, 1 epoch, `--target-mode verdict`, seed 42, max_val 200. bf16 LoRA (`--no-4bit`) only as a
  labelled ablation.
- Log every result in the logbook (laptop `notes/logbook.md` is the master copy).

## FAU Alex cluster
- Account b195ab22, Slurm account b195ab (QoS normal). Login node alex1; jump host csnhr.nhr.fau.de.
- The login node is shared and has no GPU: edit, copy, submit only. ALL GPU work goes through `sbatch`.
  Light CPU work (paired bootstrap, file checks) on the login node is fine.
- Paths: `$HPCVAULT=/home/vault/b195ab/b195ab22` (1 TB, everything lives here);
  `$HOME=/home/hpc/b195ab/b195ab22` (105 GB, job logs in `~/jobs/`); avoid `$WORK` (shared group quota).
- Project: `$HPCVAULT/thesis/{src,scripts,data,private,models,results,docs}`.
  Data: `data/splits_v3/{train,val,test}.jsonl`, `data/dev_set_v3.jsonl`, `data/cwe_holdout_v3.jsonl`,
  `private/industrial_eval_v1.jsonl`. Adapters: `models/adapters/<run>/final_adapter`.
  Scores: `results/v3/scores_<tag>_{dev,holdout}.json`, private ones in `private/results/`;
  Colab-era scores (v2 adapters, bag) in `results/v3/colab/` and `private/results/colab/`
  (bag = `scores_bag_*`; `scores_token_bag_*` is an outdated pre-clean file).
- Env: `source $HPCVAULT/envs/thesis/bin/activate` (uv venv, python 3.12, torch 2.11+cu128,
  transformers 5.22, peft 0.21, trl 1.17, bitsandbytes 0.50). HF cache `$HPCVAULT/hf_cache`
  (both models downloaded); compute nodes are offline (`HF_HUB_OFFLINE=1`).
- Jobs (`scripts/slurm/`), submit from `~/jobs`:
  - `sbatch --time=02:00:00 $HPCVAULT/thesis/scripts/slurm/train.sbatch <model_id> <run_name> [qlora_train args]`
  - `sbatch --time=01:00:00 $HPCVAULT/thesis/scripts/slurm/score.sbatch <model_id> <tag> <adapter_dir|none>`
  - Use short `--time` (<= 2 h): the a100 partition is busy and short jobs start much sooner.
    Training resumes from the latest checkpoint if the same run name is resubmitted.
  - Speed (A100-40GB, 4-bit, batch 2 x accum 8): Qwen ~4.3 s/step, Phi ~3.4 s/step; full v3 split =
    1,241 steps (Qwen ~1.5 h, Phi ~1.2 h). Scoring ~5-10 min.
  - Check: `squeue --me`, `sacct -u $USER -S <date> -X`, logs `~/jobs/<name>_<jobid>.log`
    (progress bars use \r: `tr '\r' '\n' < log | grep -E "it\]|eval_loss"`).
- `module` only works in login shells (`bash -lc`). Available: python/3.12-base, uv, cuda 12.8/12.9,
  llvm/22.1.2 (clang-tidy), gcc 11.5 system, cmake/3.31.9. cppcheck is NOT installed.
- Code sync: the laptop repo (GitHub ChanduDadi/Master_Thesis) is the master copy; the cluster copy
  was scp'd. If you edit code here, tell the user so the laptop copy gets updated.

## Results so far on v3 (AUROC [95% CI])
| model | dev real (n=596) | holdout (n=116) | private (n=288) |
|---|---|---|---|
| Qwen base | 0.553 | 0.705 | 0.659 |
| Qwen ft v3 real85 (9k, 85% real) | 0.723 | 0.602 | 0.767 |
| Qwen ft v3 full split, seed 42 | 0.743 [0.706, 0.782] | 0.712 [0.606, 0.804] | 0.760 [0.704, 0.821] |
| Qwen ft v2 full split (Colab) | 0.747 | 0.638 | 0.783 |
| Phi ft v2 full split (Colab) | 0.705 | 0.625 | 0.688 |
| token-bag | 0.654 | 0.622 | 0.627 |
Paired: every Qwen adapter beats the bag on real code (+0.07 to +0.09, CI > 0); v3 full = v2 full on
real/private but +0.073 [+0.018, +0.140] on the holdout; real85 vs full holdout -0.109 (less Juliet
lowers the Juliet-only holdout, as in R8).

## In flight (as of 13 Nov 2026)
- Training: 4991351 Phi full v3 seed 42 (`phi4mini_v3_full1ep`), 4991352 Qwen full v3 seed 43
  (`qwen7b_v3_full1ep_s43`).
- Scoring: 4991690 (Phi v3, tag `ft_phi_v3_full1ep`, after 4991351), 4991691 (Qwen s43, tag
  `ft_qwen_v3_full1ep_s43`, after 4991352), 4991692 (Phi base, tag `base_phi_v3`).
- Then: paired tests — Phi v3 vs Phi base / Phi v2 (`results/v3/colab/scores_ft_phi_full1ep_*`,
  `private/results/colab/scores_ft_phi_full1ep.json`) / bag / Qwen v3; Qwen s43 vs s42. Log in logbook.
  Note: earlier Phi runs were fp16 on a T4; this one is bf16 compute on an A100.

## Next: RQ3 (fix verification)
- `src/eval/fix_verifier.py` is complete (splice fix into the original file, rerun the same analyzer,
  check finding removed / no new findings / still compiles / not degenerate; controls: identity and
  delete-flagged-line). It needs the real tools and the full original source files.
- The v3 training data has NO `fixed_code` targets (all empty), so no adapter can produce fixes yet.
- Plan agreed in principle, not started:
  1. Build cppcheck 2.13 (same version as Colab) into `$HPCVAULT/tools`; clang-tidy via `module load
     llvm/22.1.2` (newer than Colab's — note it); clone the 15 repos into `$HPCVAULT/repos`
     (URLs in `src/harvest/repo_configs.py`; dev-set paths are `/content/repos/<repo>/...`).
  2. Fix cases only from dev-set files (never trained): rerun analyzers there, sample ~15-20 per repo.
  3. Control patches on CPU (a100mig partition): identity must be 0% success.
  4. Zero-shot fixes from base Phi and base Qwen -> success rate with Wilson CIs.
  5. Optional (decide after 4): verifier-filtered fix training data (keep only verified fixes from
     train files), fine-tune, compare success before/after on the same dev cases (paired).
