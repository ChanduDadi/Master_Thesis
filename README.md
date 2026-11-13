# Master Thesis — QLoRA Fine-Tuning of Open-Source LLMs for Embedded C Code Quality & Security Review

Fine-tuning Phi-4-mini-instruct (3.8B) and Qwen2.5-Coder-7B-Instruct on MISRA C:2012 /
CERT C / CWE (NIST Juliet) data, to detect and explain embedded-C violations and security
vulnerabilities, compare against static analyzers (cppcheck, clang-tidy, Flawfinder), and
measure the quality/latency/memory trade-off of GGUF quantization (FP16/INT8/INT4) for
local deployment. Full plan, timeline, and locked constraints: [`PLAN.md`](PLAN.md).
Day-by-day work log: [`notes/logbook.md`](notes/logbook.md).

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

## Status (2026-11-04)

**The training and quantization pipeline works end to end, but the first round of detection results
rested on label shortcuts and is superseded.** A data audit on 23 Oct (reading random samples from every
split) found C++ code in the Juliet samples, non-defect labels (missing includes, parser errors), MISRA
rules that cannot be decided from a 13-line window (rule 2.5 alone was 33% of real-code violations), and
a message string in Juliet's safe branches that sat in 27% of clean vs 1.3% of violation training
samples. All of it was removed, the dataset was rebuilt, and both models were retrained and scored again.
The numbers behind every claim below are in `notes/logbook.md` (Day 17).

**AUROC on the cleaned data** (dev = 420 samples from 8 repos + Juliet, CWE holdout = 116; 95% CIs are
about ±0.05 on dev and ±0.09 on the holdout):

| model | dev, all | dev, Juliet | dev, real code | holdout |
|---|---|---|---|---|
| Phi-4-mini base | 0.540 | 0.599 | 0.560 | 0.708 |
| Phi-4-mini fine-tuned (4,000 samples) | 0.618 | 0.866 | 0.558 | 0.740 |
| Qwen7B base | 0.530 | 0.576 | 0.555 | 0.705 |
| Qwen7B fine-tuned (4,000 samples) | 0.669 | 0.884 | 0.611 | 0.751 |
| **Qwen7B fine-tuned (full train split)** | **0.764** | **0.926** | **0.721** | 0.638 |
| Phi-4-mini fine-tuned (full train split) | 0.723 | 0.893 | 0.668 | 0.625 |
| token-bag logistic regression (no LLM) | 0.696 | 0.844 | 0.674 | 0.618 |

What this supports (4,000-sample runs): fine-tuning significantly improves detection on Juliet (paired bootstrap: Phi +0.27,
Qwen +0.31), but a bag-of-words baseline matches the models there (0.844), so that gain is learnable from
surface patterns. On real embedded code the gain is small and not significant (Phi +0.00, Qwen +0.06) and
the baseline is ahead (0.674). On unseen CWEs the models are ahead of the baseline, with overlapping
confidence intervals. The earlier claim that the fine-tuned Qwen beats the baseline on both splits does
not survive the cleaning. Phi was trained in fp16, Qwen in bf16.

Training Qwen on the whole train split (4x the data, 1 epoch, seed 42) changes two things. Real-code AUROC rises by +0.11 over the 4,000-sample run (paired CI +0.06 to +0.16) to 0.721, and the gain is spread over most repos. Against the bag-of-words baseline on the same samples (the baseline also trained on the full split), the full-data Qwen is ahead by +0.07 on the dev set (CI +0.03 to +0.11), +0.05 on real code (CI -0.00 to +0.10, borderline) and level on the unseen CWEs (+0.02, CI -0.08 to +0.12). But the score on the unseen CWEs falls by 0.11 (CI -0.20 to -0.03): null-pointer detection (CWE476) drops from 0.81 to 0.61 while divide-by-zero (CWE369) rises from 0.73 to 0.80. More in-distribution training helps in-distribution detection and can cost generalization to an unseen vulnerability class.

**Quantization (GGUF via llama.cpp, GPU + CPU-only):** the deployability measurements stand. The Q4_K_M
7B model needs about 5.2GB VRAM (14.5GB at FP16) and about 5.8GB RAM, running at roughly 6 tok/s on CPU.
The F1-versus-quantization comparison (flat across FP16/Q8_0/Q4_K_M) was measured on the first adapter and
the earlier, shortcut-affected dev set, and has to be repeated on the final adapter.

**Phi-4-mini on the full train split (1 Nov, fp16 on a T4):** dev 0.723, Juliet 0.893, real code 0.668, holdout 0.625. Real code is +0.109 over its 4,000-sample run (CI +0.057 to +0.159) and the holdout is -0.114 (CI -0.222 to -0.005), the same trade-off as Qwen; CWE476 falls 0.84 (base) -> 0.75 -> 0.71. Phi is level with the bag-of-words baseline (dev +0.03, real -0.01, holdout +0.01); Qwen is ahead of Phi on dev (+0.04) and real code (+0.05) and tied on the holdout.

**Lower Juliet share (Phi, 20% Juliet instead of 48%, T4):** the idea that Juliet crowds out prior knowledge is not supported. Real code 0.688 (vs 0.668, n.s.), Juliet 0.818 (-0.08), holdout 0.544 (-0.08 vs the full run, CI -0.15 to -0.02). CWE476 stays at 0.71 and CWE369 drops to 0.40. The holdout is Juliet-only code, so less Juliet training lowers it; the CWE476 decline is not explained by the Juliet share.

**Data v3 and a leak audit (2-4 Nov).** A second audit of the preprocessing found real file-level leakage: 32% of the dev windows lay within 13 lines of a training window from the same source file. The data was rebuilt as v3: files are split as groups (train, val, test and dev share no source file, checked for all pairs), MISRA rule 5.5 is dropped as undecidable from a window, and seven more permissively licensed repos were added (15 in total; GPL repos were skipped on purpose). A final clean-up pass (`src/dataset/postprocess.py`) removes inline-assembly windows (cppcheck cannot read asm, so they were labelled clean 3:1), exact duplicates, train/dev cross-duplicates, non-breaking spaces and records whose rule id is an analyzer meta-message (`misra-config`, which was a bug in the earlier non-defect filter). Result: train 19,854 / val 2,635 / test 3,220 / dev 668 (596 real code, 72 Juliet) / holdout 116. The token-bag baseline barely moved (dev 0.670), so the leak had not inflated it much. Juliet scores stay optimistic: 43% of Juliet val/test windows are near-duplicates (flow variants) of a training window, so judge the models on real code and the holdout. The older tables above were measured on the v2 dev set and are first-generation numbers.

**AUROC on the leak-free v3 dev set** (the two adapters below were trained on v2 data, so they have not seen v3 dev):

| model | dev, all | dev, real code (n=596) | holdout |
|---|---|---|---|
| token-bag logistic regression | 0.670 | 0.654 [0.607, 0.698] | 0.622 |
| Phi-4-mini fine-tuned (full v2 train split) | 0.733 | 0.705 [0.663, 0.750] | 0.625 |
| **Qwen7B fine-tuned (full v2 train split)** | **0.771** | **0.747 [0.708, 0.786]** | 0.638 |

Removing the leak did not lower the Qwen figures (dev 0.764 -> 0.771, real code 0.721 -> 0.747, measured on a different and larger dev sample), so the leak did not inflate them and the earlier conclusions hold: on real code the fine-tuned models are ahead of the bag (Qwen +0.09, Phi +0.05), and on unseen CWEs nothing separates from the baseline (all within +-0.10).

**Private industrial evaluation (evaluation only, not part of the dataset).** Two proprietary embedded-C projects are used only to score the trained models; they are never trained on, not in any split or the published dataset, and are reported here as aggregate numbers only. After removing analyzer meta-findings and duplicates the set has 288 windows (161 violation, 127 clean), labelled by the same tools. AUROC: Qwen fine-tuned 0.783 [0.725, 0.838], Phi fine-tuned 0.688 [0.621, 0.750], token-bag 0.627 [0.562, 0.692], Qwen base 0.660, Phi base 0.526. Code the models and the baseline have never seen, from outside the open-source repos, puts the fine-tuned Qwen about +0.16 above the bag; the Phi fine-tune is +0.06 above it with overlapping intervals.

**A small Phi run on v3 (4 Nov, 2,000 samples, T4)** scored below the bag on real code (0.557) and on the private set (0.559). Its mix held only about 1,040 real windows plus 960 Juliet, which is too little: it shows the budget is too small, not that the cleaned data is worse. A bag trained only on Juliet scores 0.42 on real code, and the bag's learning curve on real windows rises slowly (0.60 at 500, 0.62 at 1k, 0.66 at 8k, 0.667 at all 11.6k).

**In progress:** a Qwen run on v3 with a real-code-heavy mix (most of the 11.4k real windows) on a stronger GPU, scored on dev v3, the holdout and the private set. After that: mid-term presentation material (13 Nov), the fix-verification scaffold for RQ3, and explanation and fix targets for RQ2.

## Repo layout

```
Master_Thesis/
  PLAN.md                     full thesis plan: phases, timeline, RQs, milestones, risks
  notes/logbook.md            day-by-day work log (what was done, what broke, what's next)
  notebooks/
    colab_phase0_setup.ipynb  the actual runnable pipeline — Colab notebook, ~100 cells,
                               sectioned by phase (harvesting, dataset build, QLoRA
                               training, AUROC scoring, GGUF quantization + benchmarking)
  src/
    harvest/      repo cloning + cppcheck/clang-tidy/Flawfinder/CERT-C scraper runners
    dataset/      instruction-pair builder, leak sanitization, dedup, balancing, splits
    train/        qlora_train.py — QLoRA SFT (PEFT + TRL), completion-only loss
    quantize/     llama_cpp_setup.py / gguf_export.py / gguf_bench.py — GGUF export +
                   quantization sweep + task-metric/latency/memory benchmarking
    eval/         prompts, JSON-schema parser, metrics, score_eval.py (AUROC scoring)
  Thesis_proposal/
```

`data/`, `models/` (adapters + GGUF exports), and `results/` are **not** in this repo —
they live on Google Drive (`thesis_embedded_c_llm/`), mounted both inside Colab
(`drive.mount`) and locally via Google Drive for Desktop, since model checkpoints and
GGUF exports run into multiple GB. `src.zip` at the repo root is a build artifact (zipped
`src/`, re-uploaded to Drive after each local edit) that lets the Colab notebook import
this repo's code without a git remote inside Colab.

## Workflow

This is a **Colab-only execution environment** — no local Python environment runs or
tests anything. Local work (this machine) is: editing `src/`, the notebook, and docs, then
re-zipping `src/` to `src.zip` and syncing it to Drive; all actual execution (harvesting,
training, quantization, benchmarking) happens in Colab against a GPU runtime (currently an
A100-40GB). See `notes/logbook.md` for the exact bugs hit getting this split workflow
to work reliably (CUDA multi-architecture build times, Drive sync-timing races, GPU-memory
measurement artifacts).

## Models

- **microsoft/Phi-4-mini-instruct** (3.8B)
- **Qwen/Qwen2.5-Coder-7B-Instruct** (7B)

Both loaded 4-bit (NF4, bitsandbytes) for training/eval; GGUF FP16/Q8_0/Q4_K_M variants
exported via llama.cpp for the deployment/quantization study (RQ4).
