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
comparisons (`src/eval/scoring/compare_cli.py`). Judge models on dev real code, the CWE holdout and the
private set; Juliet scores are optimistic (near-duplicates).

## Status 1 Dec 2026 (read this first; the dated sections further down are history)
- All training is finished. Study recipe (agreed with the user, Day 41): same QLoRA settings as below, but data
  `data/splits_v3/cp_os60x4/train_cp_os60x4.jsonl` (clean-label cleaning + contrastive fix pairs + rare-rule oversampling) and
  `--epochs 2`; run names `<model>_v3_cp_os60x4_2ep`. The 1-epoch `train.jsonl` recipe is the earlier main recipe.
- RQ1: 19 models / 6 families (1.3B-72B): base ~0.50-0.57 on dev real at every size; fine-tuned 0.77-0.82; size/family
  hardly matter above 3B. Test split (real n=2,166, `score_test.sbatch`): Qwen 7B LoRA 0.807, Phi-4 14B LoRA 0.783.
  Full fine-tuning ablation (`--full-ft`, `train_full.sbatch`, `models/full/`): no consistent gain over LoRA; Phi forgets
  the holdout CWEs. RQ4: GGUF Q8_0-Q4_K_M lossless, Q2_K breaks (Qwen 7B and Phi-4 14B).
- Waiting for people: RQ2 human study (`results/v3/rq2/human_study/`), RQ3 second annotator (`spot_check_supervisor`).
- Graphs for the thesis: `notebooks/04_graphs.ipynb` (real code only, no holdout).
- 1 Dec: the user is learning the whole project part by part (data -> training -> eval -> RQs); explain simply,
  with code locations. Old Colab GGUF code `src/quantize/` removed (replaced by `scripts/rq4/`).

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
  `private/industrial_eval_v1.jsonl`. Adapters: `models/adapters/<group>/<run>/final_adapter`
  (grouped by training data; final study models in `cp_os60x4_2ep/`; new runs land directly in `models/adapters/`).
  Scores: `results/v3/{dev,holdout,test}/<group>/scores_<tag>_<split>.json`, private ones in `private/results/<group>/`
  (same groups as the adapters; find one with `score_eval.find_score_file(tag, split)`; new scores land directly in
  `results/v3/` and `private/results/`);
  Token-bag baseline: `results/v3/{dev,holdout}/baseline/scores_bag_*` (cannot be rebuilt here, keep). Private scores of
  the old Colab models: `private/results/colab/`.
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
  llvm/22.1.2 (clang-tidy), gcc 11.5 system, cmake/3.31.9. cppcheck 2.13 is self-built in `$HPCVAULT/tools`.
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

## Latest (13 Nov 2026)
- Done: Phi full v3 (`phi4mini_v3_full1ep`, tag `ft_phi_v3_full1ep`), Qwen full v3 seed 43
  (`qwen7b_v3_full1ep_s43`, tag `ft_qwen_v3_full1ep_s43`), Phi base rescored (tag `base_phi_v3`).
  Results and paired tests in the logbook, Day 32. Summary (dev real / holdout / private):
  Phi base 0.547 / 0.708 / 0.529; Phi ft v3 0.718 / 0.640 / 0.652; Qwen ft v3 s43 0.742 / 0.723 / 0.700.
  Both models' fine-tuning gains on real and private code are significant; both beat the bag on real
  code; Qwen > Phi on holdout and private. Seeds agree on real code and holdout, but the private set
  moves by 0.06 between seeds -> report private as a seed average.
- No jobs in flight. Possible next jobs: a third Qwen seed (for the private-set average), RQ3 below.

## Next: RQ3 (fix verification)
- `src/eval/fix_check/fix_verifier.py` is complete (splice fix into the original file, rerun the same analyzer,
  check finding removed / no new findings / still compiles / not degenerate; controls: identity and
  delete-flagged-line). It needs the real tools and the full original source files.
- The v3 training data has NO `fixed_code` targets (all empty), so no adapter can produce fixes yet.
- Plan agreed in principle, not started:
  1. DONE (13 Nov): cppcheck 2.13.0 at `$HPCVAULT/tools/cppcheck-2.13/bin/cppcheck` (MISRA addon ok);
     clang-tidy via `module load llvm/22.1.2`; flawfinder in the venv. 15 repos in `$HPCVAULT/repos/<repo>`
     pinned to the last commit before 3 Nov (`data/rq3/repo_manifest.json`); dev paths
     `/content/repos/<repo>/X` -> `$HPCVAULT/repos/<repo>/X` (FreeRTOS dev paths are repo-relative);
     all 596 real dev windows match (`scripts/rq3/check_windows.py`).
  2. DONE (13 Nov): 300 fix cases (20/repo, 99 rules; 203 MISRA, 50 cppcheck, 47 clang-tidy) from the
     155 dev-set files, all reproducible: `data/rq3/fix_cases_dev.jsonl` (`scripts/rq3/build_fix_cases.py`).
     Tool PATH: `module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH`.
  3. DONE (13 Nov): controls on 300 cases: identity 0/300 success (ok); delete-flagged-line 132/300 = 0.44
     "success" (mostly deletes real code) -> the success criterion is gameable; needs a behaviour-preservation
     proxy (decision pending). Verifier bug fixed (header findings; `fix_verifier.py` edited on Alex).
     gcc compile status unknown for 80% of cases (originals do not compile without board headers).
  4. Zero-shot fixes DONE (13 Nov): strict success base Qwen 0.127 [0.094, 0.169], base Phi 0.090
     [0.063, 0.128] (delete-line floor 0.080). Strict check added to the verifier. Manual review sheet (50 blind
     items) in `results/v3/rq3/manual_review/`, labelled by Claude (LLM, user's request; needs human spot-check):
     only 45% [26, 66] of strict passes are correct fixes, ~5% of all base-model fixes correct. Verifier v2
     (compile errors not increasing, structure balance, no C++ tokens, window identifiers) BUILT (`v2_success`).
     Review 2 (fresh 46, LLM-labelled): v2 pass precision 0.56 [0.33, 0.77]. All 28 v2 passes reviewed ->
     verified+correct: base Qwen 14/300 = 0.047, base Phi 4/300 = 0.013 (McNemar p = 0.006).
     Metric proposal: v2 screen + review of every v2 pass. Human spot-check of LLM labels still pending.
  5. DONE (16 Nov): fix adapter from verifier-filtered data. 4,171 train-file cases (`data/rq3/fix_cases_train.jsonl`),
     6 sampled base-Qwen candidates each, minimal-edit rebuild + v2 verifier (`scripts/rq3/build_fix_train.py`) ->
     488 cases with a verified fix (`data/rq3/fix_sft_{train,val}.jsonl`, 438/50). Adapter `qwen7b_fix_v1_1ep`
     (usual recipe, `--target-mode fix`, 28 steps), dev fixes tag `ft_qwen_fix_v1`. Same 300 dev cases: v2 pass
     48 (base 21); v2 pass + judged correct 28/300 = 0.093 [0.065, 0.132] vs base Qwen 14/300 = 0.047; McNemar
     16 vs 2, p = 0.0013. Precision of a v2 pass 0.58 (base 0.67): not improved. Review 3 in
     `results/v3/rq3/manual_review_ft1/` (LLM-labelled, not blind to model). Logbook Day 33-35.
  3-epoch ablation (16 Nov, `qwen7b_fix_v1_3ep`, tag `ft_qwen_fix_v1_3ep`): v2 pass 57, correct 28/300 (same as 1 ep;
  6 vs 6, p = 1.0), pass precision 0.49; eval loss rises after epoch 1 -> keep 1 epoch.
  Round 2 (16 Nov): candidates from the r1 adapter + extra training filters (`build_fix_train.py --extra-filters`) ->
  787 cases (`data/rq3/fix_sft_r2_*`), adapter `qwen7b_fix_r2_1ep`, tag `ft_qwen_fix_r2`: v2 pass 52, correct 29/300
  (r1 28; 7 vs 6, p = 1.0; vs base 18 vs 3, p = 0.0015). Plateau at ~9-10%: more epochs / another round do not help.
  Spot check (16 Nov, `results/v3/rq3/spot_check/`): the user labelled 20 items but is not experienced in C (15 C,
  5 U, kappa 0.00) -> NOT a validation; a C-experienced second annotator is still needed (same sheet can be reused).
  `scripts/rq3/compile_evidence.py`: gcc evidence for 16/76 reviewed passes (5 B confirmed broken, no C broken).
  Open: second annotator; training targets unreviewed (noisy); one fix-training seed.
- vault file quota (200k files): repos were reduced to C sources/headers on 16 Nov (187k entries now); the removed
  files are in `$HPCVAULT/repos_archive/<repo>.non_c.tar.gz`. Do not clone more repos or create many small files.

## RQ5 (complementarity) - started 16 Nov
Part A DONE: analyzers vs LLMs on Juliet snippets (labels independent of the tools; on real code the labels are
analyzer findings, so that comparison would be circular). `scripts/rq5/{analyze_juliet,complementarity}.py`,
results in `results/v3/rq5/`. Holdout: any analyzer recall 35/59 = 0.59 at 1/57 false alarms (null deref 28/30,
div-by-zero 7/29); Qwen ft verdict recall 0.56-0.76 at 0.33-0.42 false alarms (flags all CWE369 good and bad,
misses most CWE476); union recall 0.97 but false alarms 0.35. Trained CWEs in dev Juliet: Qwen ft 23/24 at 0/24,
analyzers ~0 (flawfinder 16/24 at 10/24). Part B DONE (`scripts/rq5/real_code_view.py`): Qwen ft AUROC by labelling tool cppcheck 0.717, MISRA addon 0.769; by rule family
best MISRA 21 std library 0.955, worst MISRA 7 / 8 / 12 (0.58-0.65; need context outside the window); no clear effect of
tool agreement; 13/281 clean windows contain a rerun finding and are flagged twice as often (n small). Logbook Day 35.
Extras DONE: `ranked_combination.py` (holdout: analyzer first then Qwen ft ranking finds 57/59 bugs in 76 inspections vs 47
analyzer-only; top 10 of the unflagged rest holds 5-8 bugs at base rate 0.30; base models rank the rest at chance);
`private_view.py` (aggregates in `private/results/rq5/rq5_private_view.txt`: ranking ok, verdict flags only 3-18% of
violations). Cross-cutting: the verdict threshold (score >= 0) does not transfer between code bases / CWEs -> use the
score as a ranking or calibrate per code base. RQ5 is complete for the chapter.

## Third Qwen seed (14 Nov)
`qwen7b_v3_full1ep_s44` / `ft_qwen_v3_full1ep_s44`: 0.748 / 0.679 / 0.751 (dev real / holdout / private).
Mean of 3 seeds: 0.744 [0.706, 0.780] / 0.705 [0.614, 0.789] / 0.737 [0.679, 0.790]; seed sd 0.003 / 0.023 / 0.032.
Mean vs Qwen base: real +0.192 [+0.139, +0.247], holdout -0.001, private +0.078 [+0.004, +0.150].
Report the private set as the 3-seed mean. Bag private score file is missing on Alex.

## RQ2 (explanation quality) - started 16 Nov
Training explanations were placeholders. User chose option 1: template explanations = our own rule paraphrase
(`scripts/rq2/rule_texts.py`, LLM-written, not the official MISRA text; needs a check against the standard) + analyzer
message + flagged line (`scripts/rq2/build_explanations.py` -> `data/rq2/{train,val}_expl.jsonl`, `dev_reference.jsonl`;
flagged line found for 98.6% of real training violations). New `--target-mode explain` (verdict + rule + explanation).
Jobs submitted 16 Nov: 5017013 train `qwen7b_expl_v1_1ep`; 5017015 / 5017016 base-Qwen explanations on dev real / private
(`scripts/rq2/generate_explanations.py`, `scripts/slurm/explain.sbatch` <model> <tag> <adapter|none> [--real-only] [--data ..
--out-dir ..]; outputs `results/v3/rq2/explanations_<tag>.jsonl`, private in `private/results/rq2/`).
Next: generate with the adapter (tag `ft_qwen_expl_v1`), score its verdict AUROC (check for dilution vs 0.743), write
`scripts/rq2/explanation_metrics.py` (rule-id accuracy, flagged-line localisation), then the human-study sheet (out before 20 Dec).

RQ2 first result (16 Nov, penalty off; dev real, 315 violations, base Qwen vs `ft_qwen_expl_v1`): detected 93 vs 159; rule exact 0 vs 52
(0.165); rule family 4 vs 70; quotes flagged line 0 vs 77/313; mentions flagged-line identifier 8 vs 56 of 231; all p < 0.0001.
Private: detected 40 vs 22, false alarms 17 vs 1 of 127, rule exact 0 vs 13. Explain adapter AUROC 0.754 / 0.699 / 0.762 = no
dilution vs verdict adapter. Metrics: `scripts/rq2/explanation_metrics.py --tags base_qwen ft_qwen_expl_v1 [--private]`.
Next for RQ2: human-study sheet (before 20 Dec), optionally Phi in explain mode and an LLM judge.

## Repetition-penalty confound (found 16 Nov) - IMPORTANT for all generation
Qwen's `generation_config.json` sets repetition_penalty 1.1 (+ top_k 20); `generate()` applies it even with do_sample=False.
It biases generated verdicts to "true" and discourages copying code. AUROC scores (logits) are NOT affected. Always pass
`--repetition-penalty 1.0` (default in `generate_explanations.py`; `generate_fixes.py` default still inherits for
reproducibility of old tags). (The penalised first RQ2 run, `*.rp11.*`, was deleted on 3 Dec.)
RQ3 with penalty off (tags `base_qwen_rp1`, `ft_qwen_fix_v1_rp1`, review `manual_review_rp1/`): correct fixes base 18/300 = 0.060,
r1 adapter 25/300 = 0.083, McNemar 9 vs 2, p = 0.065 (with penalty: 14 vs 29 after one label correction, p = 0.0007).
The "doubling" holds only under default decoding -> report both; primary setting and a retrain on penalty-free candidates
are open decisions for the user.
