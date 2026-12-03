# My questions and simple answers

Questions I asked while working on the thesis, with the short answer that made it clear.
Newest additions at the end of each section. (Laptop copy: `notes/my_questions.md`.)

---

## 1. Data: files, windows, splits

**What is a "file" and what is a "window"?**
A file is one C source file (e.g. `uart.c`, 300 lines). A window is a 13-line piece cut out of a file
(the flagged line +- 6 lines). The model only ever sees windows. One file gives many windows.

**Why exactly 13 lines (+-6)?**
It was the original choice. We tested a bigger window (+-15 lines = 31 lines) and it was clearly worse on
dev real (-0.052). So 13 lines now also has an experimental reason.

**What if the violation is at the very start or end of a file, so +-6 lines do not exist?**
The window is simply cut shorter at the file edge; the violation line is always inside. It almost never
happens (1 of 5,718 violation windows is in the first 6 lines of a file). Many windows have fewer than
13 lines anyway, because comments and empty lines are removed afterwards - for violation and clean windows
alike, so the length gives no hint about the label.

**What is the difference between the dev set and the test split? Why do we always use dev real?**
- *File vs window:* a file gives many windows (e.g. `uart.c` lines 40-52, 48-60, 120-132).
- *Old way (v1/v2), split by window:* windows of the same file were shuffled into train and test.
  Window 40-52 in TRAIN and window 48-60 in TEST share 5 lines, the same names and style -> the model had
  already "seen" the test -> too high scores. Like an exam with questions from the page you memorised.
- *Dev-set way, split by file:* the whole file goes to one side only (`uart.c` -> TEST only,
  `spi.c` -> TRAIN only). The model never saw any line of `uart.c` -> fair test.
- Correction: the v2 dev set was only file-separated for Juliet and FreeRTOS. An audit (logbook, before the v3
  rebuild) found that for 7 of 8 repos its windows came from files that were also in training. Since v3, all
  sets (train/val/test/dev) are split by file, with 0 shared files.
- Since v3 the test split is also split by file, so it is fair now too. We kept dev real only to keep all
  results comparable. Plan: score the final models once on the test split at the end, as an honest final exam
  (we never chose anything by looking at it).

**Why "dev *real*" and not the whole dev set?**
The Juliet part is synthetic and full of near-duplicates, so its scores are always high and say little.
Real code is what the thesis is about.

**How many samples are in each dataset?**
| dataset | samples | % of train | Juliet | real code |
|---|---|---|---|---|
| train | 19,854 | 100% | 8,443 | 11,411 |
| val | 2,635 | 13.3% | 1,064 | 1,571 |
| test | 3,220 | 16.2% | 1,054 | 2,166 |
| dev | 668 | 3.4% | 72 | 596 (= "dev real") |
| holdout | 116 | 0.6% | 116 | 0 |
| private | 288 | 1.5% | 0 | 288 |
Train/val/test = 77% / 10% / 13%. All sets are about 50% violation / 50% clean.

---

## 2. The three test sets: what each one tells us

**Dev real vs holdout vs private?**
- **Dev real:** new files, but from the same 15 repos as training -> "did it learn the task?"
- **Holdout:** Juliet code with CWE types that were never in training (CWE-476 NULL pointer, CWE-369 divide by zero).
- **Private:** two industrial code bases the model never saw -> the only test on completely new code bases.

**How can the model find violations in the holdout if it never saw those bug types?**
Mostly not from our training. The base models already know these bugs from pre-training (they already
score 0.70-0.86 on the holdout). Part of it is shortcuts: the fine-tuned Qwen flags every division as
divide-by-zero, buggy or not. Fine-tuning often makes the holdout *worse* (Qwen 14B 0.858 -> 0.748).

**Why don't we measure "general bug knowledge" with base vs fine-tuned on dev real?**
Same comparison, different question:
- Base vs fine-tuned on **dev real** = did it **learn** the trained rules? (base ~0.55 = no knowledge to keep; gain comes from training)
- Base vs fine-tuned on **holdout** = did it **keep** what it already knew about *untrained* bugs? (base already good -> something to lose)
Thesis story: dev real = learning, holdout = forgetting, private = transfer to new code bases.

---

## 3. Model and training

**Is the rule id an input? How does the model learn to predict it?**
No. The input is only the code (plus the fixed instruction). The rule id is part of the *answer* the model
is trained to write (`{"has_violation": true, "rule_id": "MISRA 15.5"}`), so it learns it like any output.

**What is AUROC and what is a good value?**
The chance that a random violation gets a higher "violation" score than a random clean window.
0.5 = guessing, 1.0 = perfect. Rough guide: 0.7-0.8 acceptable, 0.8-0.9 excellent. We compare against
the base model (~0.55) and the token-bag baseline (0.654).

**What does "significant" mean in our comparisons?**
We resample the test set many times (bootstrap) and compute the difference each time. If the 95% interval
of the difference does not include 0, the difference is significant (not just luck).

**What do the recipe names mean?**
- **original:** normal training set (19,854).
- **oversampled (os60x4):** rare MISRA rules repeated up to 60 examples (max 4x) + the same number of extra clean windows.
- **control (random):** same number of extra examples as oversampling, but picked at random, not the rare rules.
  A check: is the gain from balancing rare rules or just from more real code? -> mostly just more real code.
- **real x2:** every real-code example twice. Too much (holdout dropped).
- **cp = clean + pairs:** (1) removed 297 "clean" windows that actually contain a violation (wrong labels);
  (2) contrastive pairs from the RQ3 fixes: the same window once *with* the violation and once *after a verified fix*,
  so the model learns to look at the exact spot.
- **cp + os:** cp data, then oversampled. Data of our best runs.

**Do more epochs help?**
No. Phi-4 14B 1/2/3/4 epochs: dev real 0.796 / 0.816 / 0.799 / 0.819 - a zig-zag = noise. The eval loss is
lowest after 1 epoch (more = overfitting). Keep 2 epochs.

**Does a bigger model help?**
Barely, on real code. After fine-tuning, all 9 models (3B-32B, 5 families) are between 0.786 and 0.818 on
dev real, none significantly different from Qwen 7B. Size helps mostly the Juliet holdout. Untrained, all
are near chance on real code. -> Fine-tuning matters, size hardly does.

**Why no Phi 32B / 70B?**
They do not exist. The biggest Phi is Phi-4 (14B). For the large sizes we used Qwen2.5-Coder (up to 32B)
and Qwen2.5-72B (a general model, not a coder).

---

## 4. Quantization (RQ4)

**What are GGUF and quantization?**
A 7B model = 7.6 billion numbers; in 16 bit that is ~15 GB, too big for a normal PC.
**Quantization** stores every number with fewer bits (like rounding 3.4712 -> 3.47): 8 bit ~8 GB,
4 bit ~4.7 GB, 2 bit ~3 GB, with some loss of accuracy. **GGUF** is the file format of llama.cpp
(used by Ollama / LM Studio) to run models locally on a laptop CPU - how a company would run code review
on its own machines. RQ4: how far can we compress before detection gets worse?
(Different from QLoRA: there 4 bit was only to save memory *during training*.)

---

## 5. The cluster

**Does training continue if I close my laptop?**
Yes. `sbatch` hands the job to the cluster; it runs on a GPU node independent of your laptop or VS Code.

**Why does my job wait (PENDING)?**
The GPUs are shared. Reasons: `Priority` (others first), `Resources` (no free GPU), `Dependency` (waits for
another job). Shorter `--time` jobs usually start sooner.

**Why not run training in the notebook?**
The login node (where VS Code / the notebook runs) has no GPU and is shared. All GPU work goes through `sbatch`.

**Does a big job (e.g. 72B) slow down my other jobs?**
No, every job gets its own GPU. Only indirectly: using a lot of GPU time lowers your queue priority a bit
for later jobs.

**A job shows TIMEOUT / FAILED - is the training lost?**
Not necessarily. Check whether `models/adapters/<run>/final_adapter` exists (finished runs are sorted into subfolders) and the log says "Saved adapter".
Sometimes the process hangs *after* saving. If it really stopped early, resubmit the same run name and it
continues from the last checkpoint.
