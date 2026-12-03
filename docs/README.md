# Master Thesis — QLoRA Fine-Tuning of Open-Source LLMs for Embedded C Code Quality & Security Review

Fine-tuning Phi-4-mini-instruct (3.8B) and Qwen2.5-Coder-7B-Instruct on MISRA C:2012 /
CERT C / CWE (NIST Juliet) data, to detect and explain embedded-C violations and security
vulnerabilities, compare against static analyzers (cppcheck, clang-tidy, Flawfinder), and
measure the quality/latency/memory trade-off of GGUF quantization (FP16/INT8/INT4) for
local deployment. Full plan, timeline, and locked constraints: [`PLAN.md`](PLAN.md).
Day-by-day work log: [`logbook.md`](logbook.md) (all numbers and decisions; newest at the bottom).

## Research questions

- **RQ1 (Detection):** Does QLoRA fine-tuning improve violation/vulnerability detection
  over the base model, at equal parameter count?
- **RQ2 (Explanation):** Are fine-tuned explanations more accurate/useful than
  base-model ones? (LLM-as-judge + small human study)
- **RQ3 (Actionability):** Do suggested fixes actually remove the violation without
  introducing new ones? (automatic patch → compile → re-analyze loop — the novelty chapter)
- **RQ4 (Deployability):** Quality/latency/memory trade-off at FP16 vs INT8 vs INT4, and
  the minimum hardware for local deployment.
- **RQ5 (Complementarity):** Where do the LLM and static analyzers disagree — does the
  LLM catch things cppcheck/clang-tidy miss, and vice versa?

## Status (2026-12-01)

All training runs are finished. Data v3 (leak-free, file-grouped split) is current; v1/v2 numbers are superseded.
Main metric: AUROC of the verdict-token score with 95% bootstrap CIs; models are compared with paired bootstrap.
Test sets: dev real code (n=596), CWE holdout (Juliet, n=116, optimistic), private industrial code (n=288,
aggregate numbers only) and the large test split (real code n=2,166, used once at the end).

- **RQ1 detection.** 19 models from 6 families (Qwen-Coder, Phi-4, Llama, Mistral, Granite, DeepSeek-Coder;
  1.3B-72B) with the same QLoRA recipe (`train_cp_os60x4`, 2 epochs). Untrained models are near chance on real
  code at every size (~0.50-0.57). Fine-tuning lifts every model to 0.77-0.82 on dev real code; size and family
  hardly matter above ~3B. Test split: Qwen 7B LoRA 0.807, Phi-4 14B LoRA 0.783. Full fine-tuning (ablation)
  is not better than LoRA on real code and makes Phi-4 forget the untrained CWEs.
- **RQ2 explanations.** Explain adapter (template targets): rule id exact 0.165 vs 0 for the base model, more
  flagged-line references; no AUROC dilution. Human study (60 blind A/B items) built, waiting for raters.
- **RQ3 fixes.** Fix verifier (splice, re-analyze, compile, sanity checks, controls) built. Correct fixes on 300
  dev cases: base Qwen 0.060, self-trained fix adapter 0.083 (penalty-free decoding). Second annotator pending.
- **RQ4 quantization.** GGUF: Q8_0 to Q4_K_M are lossless (Q4_K_M 3.3x smaller), Q3_K_M starts to lose, Q2_K breaks.
- **RQ5 complementarity.** Analyzers and the fine-tuned LLM find different bugs on Juliet; analyzer-first then LLM
  ranking finds 57/59 holdout bugs in 76 inspections. The verdict threshold does not transfer between code bases.

Details and every number: `logbook.md`. Graphs: `notebooks/04_graphs.ipynb`.

## Repo layout (FAU Alex cluster copy, `$HPCVAULT/thesis`)

```
CLAUDE.md                 short context file (setup, recipe, current results)
docs/                     PLAN.md, README.md (this), logbook.md, my_questions.md
src/
  harvest/                run cppcheck (+MISRA addon), clang-tidy, flawfinder on repos; CERT C scraper
  dataset/                builds the data, one folder per step:
    extract_windows/      findings -> 13-line windows, clean windows, sanitizing
    build_sets/           dev set, Juliet training part, CWE holdout
    split_and_clean/      dedup / balance / file-grouped split, post-processing
    final_balance/        final training data: clean-label cleaning, fix pairs, rare-rule oversampling
    context_31_lines/     experiment with larger (+-15-line) windows
  train/qlora_train.py    QLoRA (and full-FT ablation) training, PEFT + TRL, completion-only loss
  eval/                   tests the models:
    prompt_and_answer/    the prompt, the answer format, reading the answer
    scoring/              load a model, verdict-token AUROC, metrics, paired bootstrap
    fix_check/            automatic fix verifier (RQ3)
scripts/
  slurm/                  sbatch jobs: train, score, score_test, explain, fix, rq4_gguf, train_full
  rq2/ rq3/ rq4/ rq5/     one folder per research question
notebooks/                00 job status, 01 explore scores, 02 train/monitor, 03 oversampling, 04 thesis graphs
data/, results/           datasets and score files (rebuildable variants git-ignored)
models/, private/         adapters / full models / GGUF and the private industrial data (git-ignored, never published)
writing/                  LaTeX thesis
```

## Workflow

Code is edited on the cluster login node (VS Code) and run as Slurm jobs on A100 GPUs (`scripts/slurm/`);
light CPU work (bootstrap, plots, notebooks) runs on the login node. The GitHub repo (branch `alex`) is the
shared copy with the laptop. Early work (until early Nov 2026) ran in Google Colab; the token-bag
baseline scores from then are in `results/v3/dev/baseline/` and `results/v3/holdout/baseline/`.

## Models

Main models: **Qwen/Qwen2.5-Coder-7B-Instruct** and **microsoft/Phi-4-mini-instruct** (3.8B), plus Phi-4 14B and
the size/family study models listed in `logbook.md` (Days 36-46). Training: 4-bit NF4 QLoRA, rank 16, alpha 32,
all linear layers, LR 2e-4, seed 42; one adapter per base model (23M parameters for Phi-4-mini, 40M for Qwen 7B).
Deployment variants: GGUF F16 to Q2_K via llama.cpp (RQ4).
