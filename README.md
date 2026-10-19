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

## Status (2026-10-19)

**Phase 3 (quantization study + first training run) is done, ~4 weeks ahead of its
15 Nov deadline** — and has already gone beyond its own scope into Phase 4 territory
(Qwen fine-tuned, not just Phi). See `PLAN.md`'s Phase 3 section for the full writeup;
headline results:

**AUROC (threshold-free detection quality), dev set vs. CWE holdout:**

| model | dev AUROC | holdout AUROC |
|---|---|---|
| Phi-4-mini base | 0.489 | 0.684 |
| Phi-4-mini v2_cl (fine-tuned) | 0.626 | 0.735 |
| Phi-4-mini v3_verdict (fine-tuned) | 0.689 | 0.623 |
| Phi-4-mini v4_mix (fine-tuned) | 0.678 | 0.725 |
| Qwen7B base | 0.541 | 0.710 |
| **Qwen7B v1_mix (fine-tuned)** | **0.797** | **0.789** |
| token-bag logistic regression (no LLM) | 0.750 | 0.760 |

Qwen7B's fine-tuned adapter is the only model — base or fine-tuned, either architecture —
that beats the simple bag-of-words baseline on both splits. A 3.8B model's best QLoRA
adapter still loses to it; the 7B code-specialized model's does not.

**Quantization (GGUF via llama.cpp, GPU + CPU-only):** fine-tuning gains survive INT4
quantization fully intact (F1 stays ~0.73–0.74 across FP16/Q8_0/Q4_K_M for fine-tuned
Qwen, vs. 0.46–0.48 for the un-fine-tuned base model), at identical VRAM to the base model.
The fine-tuned, Q4_K_M-quantized 7B model needs just 5.2GB VRAM (GPU) or ~5.8GB RAM at
~5.8 tok/s fully offline on CPU — a concrete answer to RQ4's minimum-hardware question.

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
