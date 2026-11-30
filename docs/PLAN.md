# Master Thesis Plan — Fine-Tuning Open-Source LLMs for Embedded C Code Quality & Security

**Start:** 17 Sep 2026 · **Submission:** 28 Feb 2027 (target hand-in **26 Feb**) · **~23 weeks, full-time**

---

## 0. Locked constraints (from kickoff)

| Item | Decision |
|---|---|
| Compute | **Google Colab (T4 free tier / Pro)** for model loading, training, quantization. Local machine for harvesting/dataset scripting + writing (no GPU needed there) |
| Data | **Open-source only.** No Hilti source code — data-protection restriction |
| Static-analysis baseline | cppcheck (+ MISRA addon), clang-tidy, Flawfinder, optional CodeQL. **Axivion Bauhaus: out of scope** (decision 17 Sep, see below) |
| Models | Phi-4-mini (3.8B) and Qwen2.5-Coder-7B-Instruct |
| Human eval | 2–3 developers only → must be supplemented by LLM-as-judge + automatic fix-verification |
| Mid presentation | ~mid Nov 2026 |

### Scope change to clear with supervisor in Week 0
The proposal promises evaluation on **industrial code** with **Axivion Bauhaus** as reference.
Neither is available. Proposed wording, to be approved in writing:

> "Static analysis reference = cppcheck MISRA addon + clang-tidy + Flawfinder on open-source
> embedded C (FreeRTOS, Zephyr, STM32 HAL, Contiki-NG, mbedTLS) and the NIST Juliet Test Suite.
> Axivion Bauhaus is discussed qualitatively as industrial state of the art but is not used
> experimentally. No proprietary source code is used at any stage."

**Do not start data work before this is confirmed.**

### Why Axivion is out of scope (decided 17 Sep — keep for the Limitations chapter)
Running Axivion on *public* code on a company laptop is technically trivial and leaks nothing.
It was dropped for these reasons:

1. **Licence / publication terms.** Commercial analyzers commonly restrict published benchmark
   or comparison results naming the product, and commercial seats are licensed for company
   business use rather than academic work. Clearing this takes weeks of procurement time for a
   result that is not load-bearing.
2. **A thesis is an external disclosure.** It is submitted to the university examination board
   and normally archived there. "Internal to Hilti" does not hold without a formal
   confidentiality clause (*Sperrvermerk*), which brings its own constraints.
3. **Results must be machine-readable.** Precision/recall over hundreds of findings requires a
   scriptable export (CSV/JSON). Manual transcription — e.g. from screenshots — is not
   reproducible, not verifiable by an examiner, and would not survive review. Working around an
   export restriction is also a policy problem regardless of file format.
4. **Setup cost.** Axivion integrates with a real build (compiler wrapper / compilation
   database), so Zephyr or FreeRTOS would have to be built under it — days of work.
5. **Reproducibility.** Open tools let the examiner re-run the entire evaluation. A commercial,
   licence-gated tool does not. Open tools are the scientifically stronger choice here.

If a supervisor or examiner asks "why not a commercial tool?", points 1, 3 and 5 are the answer.
Related Work should still cover Axivion and commercial analyzers properly — it is the industrial
baseline this work is motivated by, it is just not run experimentally.

---

## 1. Research questions (make them explicit — the thesis is graded on these)

- **RQ1 (Detection):** Does QLoRA fine-tuning on MISRA/CERT/Juliet data improve violation & vulnerability detection (precision/recall/F1) over the base model, at equal parameter count?
- **RQ2 (Explanation):** Are fine-tuned explanations more accurate and useful than base-model explanations? (LLM-as-judge + small human study)
- **RQ3 (Actionability):** Do suggested fixes actually remove the violation without introducing new ones? (**automatically measurable** — see §3)
- **RQ4 (Deployability):** What is the quality/latency/memory trade-off at FP16 vs INT8 vs INT4 (GGUF), and what is the minimum hardware for local deployment?
- **RQ5 (Complementarity):** Where do the LLM and the static analyzer disagree — does the LLM catch things cppcheck misses, and vice versa?

RQ3 + RQ5 are your novelty. Emphasize them.

---

## 2. Two golden rules

1. **Build the evaluation harness before you fine-tune anything.** The most common way this kind of thesis fails is 4 months of training with no trustworthy way to measure improvement. Baseline numbers by end of Week 2.
2. **Freeze results on 23 Jan 2027.** Everything after that is writing. No new experiments.

---

## 3. Key methodological ideas (these make the thesis strong)

- **Automatic fix verification loop** (the headline contribution): take the model's suggested fix → apply patch → compile with GCC/clang → re-run cppcheck/clang-tidy → check (a) original violation gone, (b) no new violations, (c) still compiles, (d) for Juliet: the "bad" test case no longer triggers the sanitizer. This gives an objective *actionability* score without needing many humans.
- **Contamination control:** Juliet is almost certainly in the pretraining data of both models. Do **not** random-split it. Split by **CWE class and test-case family**; hold out entire CWEs. Report a contamination check (does the base model reproduce Juliet filenames/comments verbatim?). This will impress the examiner.
- **Negative sampling:** for every violating snippet include compliant snippets, otherwise the model learns to always say "violation found" and precision collapses.
- **Balanced eval set is non-negotiable:** ~50% clean code. Report precision, recall, F1 *and* false-positive rate on clean code.
- **Judge model ≠ trained model family.** Use a strong third model as judge; validate the judge against your 2–3 humans on ~100 samples and report agreement (Cohen's κ).

---

## 4. Timeline

### Phase 0 — Kickoff · 17–20 Sep ✅ DONE (completed 18 Sep, via Google Colab instead of local WSL2)
- [x] Set up environment: Colab notebook (`notebooks/colab_phase0_setup.ipynb`) — GPU confirmed, Drive mounted, packages installed (transformers/peft/trl/datasets/bitsandbytes/unsloth, cppcheck/clang-tidy).
- [x] Download & run inference with both base models (Phi-4-mini, Qwen2.5-Coder-7B-Instruct) on a test MISRA/security prompt — both correctly flagged the `strcpy` buffer overflow; Qwen also proposed a fix. Toolchain confirmed end to end.
- [x] cppcheck sanity check run — default checkers caught only style issues (unused function, non-const pointer param), **missed the buffer overflow and divide-by-zero that both LLMs caught**. First concrete real-world evidence for RQ5 (LLM vs static-analyzer complementarity) — logged.
- [ ] Email supervisor with the scope change (§0) and the RQ list (§1); request confirmation. *(User is handling this separately.)*
- [ ] Create Git repo + directory skeleton (§6) on the local machine for harvesting scripts, dataset code, and thesis writing.
- [ ] Set up Zotero/BibTeX and a LaTeX thesis template.
- [ ] Start `notes/logbook.md` — one entry per day. Day 1 entry: models confirmed working, cppcheck default-vs-MISRA gap observed (18 Sep).

### Phase 1 — Literature + evaluation harness · 21 Sep – 4 Oct (W1–W2) ✅ BASELINE DONE (28 Sep, ahead of schedule)
Goal for this phase: understand what real MISRA/CWE findings look like, get a small labeled dev set, and have baseline numbers for both models by 4 Oct.

1. **Real MISRA findings (Colab, Section 6 of the notebook):** ✅ DONE (24–28 Sep)
   - Clone FreeRTOS (small, fast) and/or Zephyr sample module.
   - Run `cppcheck --addon=misra --enable=all` on real source files — compare to the default-checkers run from Phase 0.
   - Also run `clang-tidy` with a relevant check set for a second signal source. *(not yet done — deferred, cppcheck default-vs-MISRA comparison alone gave a strong RQ5 result: 42 vs 513 findings)*
   - Save raw findings (file, line, rule ID, message) as JSON/CSV — this is the seed of your dataset format. ✅ `data/freertos_tasks_c_findings.json`
2. **Juliet Test Suite:** ✅ DONE (28 Sep)
   - Download the NIST Juliet Test Suite for C/C++.
   - Manually inspect ~5–10 test cases across different CWEs to understand the good/bad function-pair structure and file naming (needed later for the contamination-check design in §3). *(inspected 1 CWE121 case by hand; convention confirmed — `_bad`/`_goodG2B`/`_goodB2G`)*
3. **Literature review (~40 papers), written continuously, not batched at the end:** 🔄 ONGOING, in background
   - LoRA / QLoRA, code-LLM security benchmarks (SecurityEval, CyberSecEval, SVEN, PrimeVul, CWE-Bench-Java), LLM-as-judge, LLM + static-analysis hybrids, MISRA automation.
   - Draft the Related Work chapter section-by-section as you read — do not leave it for February.
4. **Evaluation harness (`src/eval/`):** ✅ DONE (28 Sep)
   - Prompt templates for the {code, context} → {verdict, rule_id, explanation, fixed_code} task. ✅ `src/eval/prompts.py`
   - JSON-schema-constrained output + parser. ✅ `src/eval/schema.py`, `src/eval/parser.py`
   - Metric computation (precision/recall/F1, false-positive rate on clean code). ✅ `src/eval/metrics.py`
   - Compile + re-analyze pipeline stub (full automatic fix-verification loop comes in Phase 5, but scaffold it now). *(not yet scaffolded — carry into Phase 2/5)*
   - Simple HTML/markdown report generator. *(not yet done — low priority, results currently just saved as JSON)*
5. **Small dev set (~200 samples):** 🔶 PARTIAL — only 108 samples assembled, not 200, and skewed violation-heavy (84 violation / 24 clean) rather than the targeted ~50/50. `src/dataset/build_dev_set.py` matched fewer Juliet/cppcheck samples than expected; revisit sizing/balance in Phase 2.
- **Deliverable W2 (by 4 Oct): baseline precision/recall/F1 for Phi-4-mini and Qwen2.5-Coder-7B on the dev set** ✅ DONE 28 Sep (6 days early):
  | Model | Precision | Recall | F1 | FPR | Parse failures |
  |---|---|---|---|---|---|
  | Phi-4-mini-instruct | 0.806 | 0.595 | 0.685 | 0.50 | 0/108 |
  | Qwen2.5-Coder-7B-Instruct | 0.811 | 0.714 | 0.759 | 0.58 | 8/108 |

  plus the cppcheck-vs-clang-tidy-vs-LLM finding comparison from step 1 *(clang-tidy run still outstanding — only cppcheck default-vs-MISRA done so far)*.

### Phase 2 — Dataset construction · 5 Oct – 1 Nov (W3–W6) ← CURRENT PHASE (started 28 Sep, ahead of schedule)
Biggest time sink. Budget the full 4 weeks.
- Harvest repos: FreeRTOS, Zephyr, STM32 HAL/CMSIS, Contiki-NG, RIOT, mbedTLS, lwIP, TinyUSB.
- Run cppcheck (MISRA addon), clang-tidy, Flawfinder over them → violation records (file, line, rule ID, message).
- ⚠️ **Licensing:** MISRA C:2012 rule *texts* are copyrighted. cppcheck's MISRA addon requires you to supply the rule-text file yourself. Use **rule IDs + your own paraphrased explanations** in the dataset and thesis. Note this in the Limitations section.
- Juliet: extract bad/good function pairs per CWE, keep the metadata, hold out entire CWEs for testing.
- CERT C: scrape the public wiki's compliant/non-compliant example pairs — this is the cleanest source of *explanation* text.
- Convert to instruction pairs: `{code, question} → {verdict, rule_id, explanation, fixed_code}` in a strict JSON schema.
- Deduplicate (MinHash), filter, balance. Target **8k–20k** high-quality examples; quality > quantity.
- **Deliverable W6:** dataset card, train/val/test splits, contamination analysis. ✅ DONE (2 Oct, ahead of schedule) — **dataset v1.0 frozen**: 118,008 raw instruction pairs → 17,670 after dedup (MinHash) + 50/50 violation/clean balancing (8,835 each). Split train=14,132 / val=1,763 / test=1,775. Sources: juliet 9,829, cppcheck-misra 7,432, cppcheck 247, clang-tidy 78, cert-c 42, flawfinder 42. CWE-holdout routing (`CWE369_Divide_by_Zero`, `CWE476_NULL_Pointer_Dereference`) excluded entirely from training-set assembly per design. All samples currently carry a flagged placeholder explanation (rule ID + tool message, not human prose) — refinement tracked as follow-up, not hidden. See `notes/logbook.md` Day 8 for the full bug chain (CERT C wiki migration, held-out contamination-filter fix) hit along the way.

### Phase 3 — Quantization study + first training run · 2–15 Nov (W7–W8) ✅ pipeline done (19 Oct); detection results re-measured after a data audit on 23 Oct — see below
- [x] Convert both models to GGUF; produce FP16 / Q8_0 / Q4_K_M variants via llama.cpp.
- [x] Measure on the eval harness: task metrics, tokens/s, RAM/VRAM — on GPU ("workstation", a Colab
  A100 this run, not the T4 originally assumed) **and** CPU-only ("laptop" proxy — no local Python env
  exists on this machine, so `n_gpu_layers=0` inside Colab stands in for a GPU-less laptop; disclosed as
  a proxy, not a literal laptop benchmark, in the write-up). CPU results (n=40 subset, full dev set would
  take hours per variant at this generation length): ~13-20x slower than the A100 across every
  model/variant; fine-tuned Qwen Q4_K_M still clearly beats both base models (f1 0.683 vs 0.438/0.500) on
  the same subset, confirming the fine-tuning gain isn't a GPU-execution artifact. Headline number: the
  fine-tuned, Q4_K_M 7B model needs ~5.8GB RAM at ~5.8 tok/s fully offline on CPU. (Note: llama-cpp-python's
  CUDA build reports ~1.4-2GB "VRAM" even at `n_gpu_layers=0` — a CUDA-context-init artifact, not a real
  deployment cost; don't quote it as "0 VRAM needed.") Full detail: `notes/logbook.md` Day 15.
- [x] First QLoRA run on Phi-4-mini — exceeded "get it working, not perfect": three full Phi-4-mini
  adapters trained and AUROC-compared (`v2_cl`, `v3_verdict`, `v4_mix`), not just one smoke test.
- [x] Also already into Phase 4 scope ahead of schedule: Qwen2.5-Coder-7B-Instruct fine-tuned and
  quantized once, as a first check of the "does INT4 destroy fine-tuned gains" risk (§7). That check was
  made on the first adapter and the shortcut-affected dev set; repeat it on the final adapter.
- **Results, re-measured on 23 Oct after a data audit (supersedes the 28 Sep – 19 Oct numbers, which were
  computed on data with label shortcuts: C++ Juliet files, non-defect labels such as missing includes,
  project-wide MISRA rules 2.5/8.4/8.6 that a 13-line window cannot show, and a Juliet safe-branch message
  that sat in 27% of clean vs 1.3% of violation training samples; see `notes/logbook.md` Day 17).**
  Dev = 420 samples (8 repos + Juliet), CWE holdout = 116, AUROC; 95% bootstrap CIs about ±0.05 (dev) and
  ±0.09 (holdout):
  | model | dev, all | dev, Juliet | dev, real code | holdout |
  |---|---|---|---|---|
  | Phi-4-mini base | 0.540 | 0.599 | 0.560 | 0.708 |
  | Phi-4-mini fine-tuned (4,000 samples) | 0.618 | 0.866 | 0.558 | 0.740 |
  | Qwen7B base | 0.530 | 0.576 | 0.555 | 0.705 |
  | Qwen7B fine-tuned (4,000 samples) | 0.669 | 0.884 | 0.611 | 0.751 |
  | **Qwen7B fine-tuned (full train split, seed 42)** | **0.764** | **0.926** | **0.721** | 0.638 |
  | token-bag LR baseline (no LLM) | 0.696 | 0.844 | 0.674 | 0.618 |
  Paired bootstrap on the same samples: the fine-tuning gain on Juliet is significant (Phi +0.27, Qwen
  +0.31), but the token-bag baseline reaches 0.844 there, so it is learnable from surface patterns. On real
  code the gain is small and not significant (Phi +0.00, Qwen +0.056 [-0.015, +0.127]); the baseline is
  ahead (0.674). On the unseen CWEs the gains are +0.03 / +0.05 (CIs cross 0), but both models are above
  the baseline (0.74-0.75 vs 0.618, overlapping CIs). **The earlier headline "Qwen beats the token-bag
  baseline on both splits" is withdrawn.** Caveats: single runs (R7 adds a seed), Phi trained in fp16 on a
  T4 and Qwen in bf16 on an A100, real-code labels are tool-derived ("clean" = no tool finding).
  **Quantization:** the deployability numbers stand (Q4_K_M 7B: about 5.2GB VRAM vs 14.5GB at FP16, about
  5.8GB RAM at roughly 6 tok/s on CPU). The F1-vs-quantization comparison (flat across FP16/Q8_0/Q4_K_M)
  needs repeating with the final adapter on the cleaned dev set.
  **R7 result (25 Oct), Qwen on the full train split (4x the data, 1 epoch):** real-code AUROC +0.110 over
  the 4,000-sample run (paired CI +0.059 to +0.161; +0.166 over the untuned base) to 0.721, a gain spread over
  most repos; Juliet +0.04; but the unseen-CWE holdout falls -0.113 (CI -0.195 to -0.027), driven by CWE476
  (0.81 -> 0.61) while CWE369 rises (0.73 -> 0.80). More in-distribution data helps in-distribution detection
  and costs generalization to an unseen vulnerability class (hypothesis: Juliet buffer/format/integer
  families, 52% of the data, overwrite what the base model knew about null pointers; untested).
  **Against the token-bag baseline on the same samples (it also trained on the full split):** Qwen R7 is
  +0.068 on the dev set [+0.025, +0.112], +0.046 on real code [-0.001, +0.095] (borderline) and +0.020 on the
  holdout [-0.081, +0.124] (tie). It is the first model to beat the baseline on dev, but it lost the holdout
  edge the 4,000-sample runs had (Qwen R6 +0.133, Phi R6 +0.122 over the baseline).
  **Phi R7 (1 Nov, full train split, fp16 on a T4, from scratch):** same pattern as Qwen. Dev 0.723 (+0.105
  over Phi R6 [+0.055, +0.148]), real code 0.668 (+0.109 [+0.057, +0.159]; +0.108 over base), Juliet 0.893;
  holdout 0.625 (-0.114 vs R6 [-0.222, -0.005]). Against the token-bag baseline Phi R7 is level (dev +0.027
  [-0.018, +0.073], real -0.007, holdout +0.007), so Phi does not beat it. Qwen R7 - Phi R7: dev +0.041
  [+0.010, +0.073], real +0.053 [+0.015, +0.090], holdout tie. Holdout by CWE: Phi CWE476 0.84 (base) ->
  0.75 (R6) -> 0.71 (R7), CWE369 0.62 -> 0.71 -> 0.69; the CWE476 decline repeats in both models, so it is
  not a one-run accident, but the cause is still untested.
  **R8, lower Juliet share (1 Nov, Phi, T4, 9,700 samples = all real code + ~1,940 Juliet, 20% Juliet):
  the Juliet-overwrites-prior-knowledge hypothesis is NOT supported.** Dev 0.704, Juliet 0.818, real code
  0.688, holdout 0.544. Versus R7: real +0.020 [-0.009, +0.049] (no real gain from more real code or less
  Juliet), Juliet -0.076 [-0.134, -0.032], holdout -0.081 [-0.148, -0.016] (worse, not better). CWE476 is
  unchanged (0.713 vs 0.708) and CWE369 collapses to 0.400 (below chance, 0.687 in R7). The holdout is
  Juliet-only code, so less Juliet exposure hurts it. Versus the bag: level on dev/real, behind on the
  holdout (-0.074, n.s.).
  **Data v3 and leak audit (2-4 Nov).** Audit of the preprocessing found file-level leakage between train and
  dev (32% of dev windows within 13 lines of a train window from the same file). Rebuilt as v3: file-grouped
  split (no shared source file in any pair of sets), rule 5.5 dropped, seven more permissive repos (threadx,
  mcuboot, freertos_plus_tcp, mqtt_c, nuttx, rt_thread, cmsis_rtx; 15 repos total, GPL repos skipped), then a
  clean-up pass (`src/dataset/postprocess.py`: asm windows, duplicates, cross-duplicates, nbsp, analyzer
  meta-findings such as `misra-config`, a gap in the earlier non-defect filter). Final sizes: train 19,854 /
  val 2,635 / test 3,220 / dev 668 (596 real, 72 Juliet) / holdout 116. Known limits: clean-window supply
  caps balancing in several repos; stm32_hal, contiki_ng and mqtt_c have almost no training windows;
  Juliet near-duplicates are 43% of val/test (judge on real code and the holdout); repo commit hashes were
  not recorded at harvest time (a drift check on 60 findings per repo showed no measurable line shift).
  **Bag learning curve (real train windows -> dev real AUROC):** 500: 0.598, 1k: 0.622, 2k: 0.638, 4k: 0.651,
  8k: 0.663, all 11.6k: 0.667; about +0.013 per doubling, flattening. A Juliet-only bag scores 0.42 on real
  code. So more data helps slowly and Juliet does not transfer to real code.
  **R10, existing v2-trained adapters on the leak-free dev v3:** dev real code: bag 0.654 [0.607, 0.698],
  Phi 0.705 [0.663, 0.750], Qwen 0.747 [0.708, 0.786]; holdout: bag 0.622, Phi 0.625, Qwen 0.638 (no
  separation, CIs about +-0.10). The models still beat the bag on real code with the leak removed.
  **R11, Phi trained on v3 with 2,000 samples (125 steps, T4):** real code 0.557 (below the bag), holdout 0.696
  [0.597, 0.782], private set 0.559. Too little real data (about 1,040 windows); says nothing about data quality.
  **Private industrial evaluation (evaluation only, never trained on, not published; reported as aggregate
  numbers only).** Two proprietary projects, 288 windows (161 violation / 127 clean) after dropping analyzer
  meta-findings and duplicates. AUROC: Qwen ft 0.783 [0.725, 0.838], Phi ft 0.688 [0.621, 0.750], bag 0.627
  [0.562, 0.692], Qwen base 0.660, Phi base 0.526. Fine-tuned Qwen is about +0.16 above the bag on code from
  outside the open-source repos. Workflow in `notebooks/colab_private_eval.ipynb`; data under the git-ignored
  `private/` folder on Drive.
  **Next:** a Qwen run on v3 with a real-code-heavy mix (e.g. `real_fraction` 0.85, 8,000+ samples) on a
  stronger GPU, scored on dev v3, the holdout and the private set; the CWE476 decline is still unexplained;
  mid-term slides; RQ3 fix-verifier scaffold.
- **~13 Nov: mid-term presentation** — not yet prepared; have baselines, dataset, quantization
  results, and now fine-tuning results for both models, so the material exceeds what this milestone
  originally asked for. Still need to turn this into slides/figures.

### Phase 4 — Fine-tuning experiments · 16 Nov – 13 Dec (W9–W12)
- QLoRA both models. Use Unsloth for the 7B on 24 GB.
- Grid (keep it small and justified): rank r ∈ {16, 32, 64}, LR ∈ {1e-4, 2e-4}, 2–3 epochs, seq len 2048–4096, target all linear layers. Log everything to Weights & Biases.
- Ablations for the thesis: (a) data-mixture ablation — MISRA only vs Juliet only vs combined; (b) detection-only vs detection+explanation+fix; (c) LoRA rank.
- Merge adapters → export to GGUF → verify the fine-tuned model *still works after INT4 quantization* (this often degrades; it's a real finding worth reporting).
- **Deliverable W12: final model checkpoints.**

### Phase 5 — Evaluation + human study · 14 Dec – 3 Jan (W13–W15, holidays)
- Full evaluation: base vs fine-tuned vs quantized fine-tuned vs static analyzers, on held-out open-source code + held-out Juliet CWEs.
- Run the automatic fix-verification pipeline (§3).
- LLM-as-judge on explanations; validate judge vs humans.
- **Prepare the human study early:** 2–3 developers, ~60–80 samples max, blind A/B comparison with a 1–5 Likert scale on *correctness*, *clarity*, *usefulness of fix*. Ship it to them **before the Christmas break** — chasing colleagues for survey responses in January is a classic schedule killer.
- Expect low throughput over the holidays; this is intentional slack.

### Phase 6 — Analysis, gap-filling, buffer · 4–23 Jan (W16–W18)
- Error analysis / qualitative case studies (the part examiners actually read).
- Re-run whatever broke. Fill missing ablations.
- **23 Jan: RESULTS FREEZE.**

### Phase 7 — Writing · 25 Jan – 21 Feb (W19–W22)
Chapter drafts should already exist from continuous writing; this is assembly + polish.
- W19: Intro, Background, Related Work (polish existing drafts)
- W20: Methodology, Dataset, Implementation
- W21: Results, Discussion, Limitations, Future Work, Conclusion → **full draft to supervisor ~12 Feb**
- W22: incorporate feedback, figures, tables, abstract, formatting, plagiarism check, reproducibility appendix

### Phase 8 — Submission · 22–26 Feb (W23)
- Final proofread, PDF/A, bibliography check, code+data artifact archive (Zenodo DOI if allowed).
- **Hand in 26 Feb.** Two days of buffer before the 28th deadline. Never submit on the deadline day.

---

## 5. Milestones (put these in your calendar)

| Date | Milestone |
|---|---|
| 20 Sep | Scope change approved, environment working |
| 4 Oct | Eval harness + baseline numbers |
| 1 Nov | Dataset v1.0 frozen — ✅ done 2 Oct, ahead of schedule |
| 13 Nov | Mid-term presentation |
| 13 Dec | Final model checkpoints |
| 20 Dec | Human study sent out |
| 23 Jan | **Results freeze** |
| 12 Feb | Full draft to supervisor |
| 26 Feb | Submission |

---

## 6. Repo skeleton

```
thesis/
  data/           raw/  interim/  processed/  splits/
  src/
    harvest/      repo cloning, cppcheck/clang-tidy/flawfinder runners
    juliet/       Juliet parsing, good/bad pair extraction
    dataset/      instruction-pair builder, dedup, balancing, cards
    train/        qlora_train.py, configs/
    quantize/     gguf export, quant sweep
    eval/         prompts, runners, metrics, fix_verifier, judge
  models/         adapters/  merged/  gguf/
  results/        runs/  figures/  tables/
  thesis/         LaTeX, refs.bib
  notes/          logbook.md, meeting notes, reading notes
```

---

## 7. Risks & mitigations

| Risk | Mitigation |
|---|---|
| cppcheck MISRA addon needs rule texts you can't publish | Use rule IDs + own paraphrases; document in Limitations. Confirm early whether the university has a MISRA licence |
| Examiner asks why no commercial analyzer was used | Answer ready in §0: licence/publication terms, no scriptable export, reproducibility. Cover Axivion properly in Related Work |
| Juliet contamination inflates results | Hold out whole CWEs; run explicit contamination check; add a real-CVE eval slice (e.g. from PrimeVul / CVEfixes, C subset) |
| Static-analyzer labels are noisy (false positives become training labels) | Manually verify a 200-sample subset; report label noise rate |
| 7B QLoRA OOM on 24 GB | Unsloth + gradient checkpointing + seq 2048 + batch 1 with grad accum; fall back to cloud for the final run |
| INT4 destroys fine-tuned gains | Test early (W7–W8), not in January. Report it as a finding if so |
| Only 2–3 human evaluators | Frame as a *qualitative* study; lead with LLM-as-judge + automatic fix verification; report κ against humans |
| Dataset work eats the whole thesis | Hard stop 1 Nov. Ship dataset v1.0 even if imperfect; improvements are Future Work |

---

## 8. Must-have vs nice-to-have (cut list if you fall behind)

**Must have:** eval harness · one dataset · both models fine-tuned once · base vs fine-tuned vs cppcheck comparison · INT4 vs FP16 · written thesis.

**Cut first, in this order:** CodeQL baseline → LoRA-rank ablation → data-mixture ablation → real-CVE eval slice → second model (report Phi-4-mini only, justify by hardware).

---

## 9. What to do in the next 3 days

1. Send the scope-change email to Dr. Yamshchikov (§0) — blocking, do it first.
2. Install WSL2 + CUDA + the Python stack; run `phi-4-mini` and `qwen2.5-coder-7b` inference locally.
3. `git init` the skeleton in §6; set up the LaTeX template and `refs.bib`.
4. Clone FreeRTOS + Zephyr, run cppcheck with the MISRA addon on one module, look at the raw output — this tells you what your data actually looks like before you design anything.
5. Download the Juliet Test Suite for C/C++ and open 5 test cases by hand.
6. Start `notes/logbook.md`.
