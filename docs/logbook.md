# Thesis Logbook

One entry per working day. Keep entries short: what you did, what you found, what's next.
This is raw material for the Methodology/Implementation chapters later — don't skip days.

---

## 2026-09-17 (Day 1)
- Kickoff. Defined scope with supervisor input needed on: dropping Axivion Bauhaus /
  industrial-code evaluation (data-protection restriction — no Hilti code or Axivion
  output can be used). Replacement: cppcheck (+MISRA addon), clang-tidy, Flawfinder on
  open-source embedded C + NIST Juliet Test Suite.
- Wrote full thesis plan (`PLAN.md`): 8 phases, 17 Sep – 26 Feb, RQ1–RQ5 defined.
- Decision: use Google Colab (not local WSL2) for model loading/training/quantization,
  given available cloud credits. Local machine reserved for harvesting scripts + writing.

## 2026-09-18 (Day 2)
- Phase 0 environment smoke test in Colab (`notebooks/colab_phase0_setup.ipynb`):
  GPU confirmed (T4), Google Drive mounted, core ML stack installed
  (transformers/peft/trl/datasets/bitsandbytes/unsloth), cppcheck + clang-tidy installed.
- Loaded Phi-4-mini and Qwen2.5-Coder-7B-Instruct (4-bit) and ran a test MISRA/security
  review prompt on a deliberately vulnerable `strcpy` snippet. Both models correctly
  identified the buffer overflow; Qwen additionally proposed a concrete `strncpy`-based
  fix with null-termination — i.e. both models already do detect+explain+fix out of the box.
- Ran cppcheck (default checkers, no MISRA addon) on the same snippet:
  **it did NOT flag the buffer overflow or a divide-by-zero in a second test function** —
  only style issues (unused function, non-const pointer parameter).
  → First concrete evidence for RQ5 (LLM vs static-analyzer complementarity): default
  cppcheck checkers miss things both LLMs catch immediately. Need to re-test with
  `--addon=misra --enable=all` before drawing conclusions (Phase 1).
- Phase 0 complete. Moving to Phase 1 (literature + eval harness).

## 2026-09-21 (Day 3)
- Starting Phase 1: real MISRA findings on FreeRTOS/Zephyr, Juliet Test Suite download,
  eval harness scaffolding (`src/eval/`), literature review start.

## 2026-09-24 (Day 4)
- Cloned FreeRTOS-Kernel and tried to run cppcheck (+MISRA) on `tasks.c` directly — hit a
  cascade of preprocessor-level blockers, since the bare kernel repo ships no
  `FreeRTOSConfig.h` (app-specific) and cppcheck needs real `-I` include paths + a pinned
  compiler define to get past FreeRTOS's own `#error` sanity checks:
  1. Missing includes / no config → wrote a `FreeRTOSConfig.h` stub + added `-I` for
     `include/` and the stub dir.
  2. `portBYTE_ALIGNMENT` error + huge list of unrelated vendor-toolchain include noise →
     added `-I` for a concrete port (`portable/GCC/ARM_CM3`) and `-D__GNUC__` to pin the
     preprocessor branch instead of exploring every IAR/Softune/Paradigm/etc. path.
  3. New Colab session → `cppcheck: command not found` (Colab VMs are ephemeral; Section 1
     package installs must be re-run every session — forgot to re-run it).
  4. `configUSE_IDLE_HOOK` missing → rather than keep hand-patching macros one `#error` at
     a time, replaced the hand-written stub with FreeRTOS's own official demo config
     (`CORTEX_LM3S811_GCC`, GCC + ARM Cortex-M3 — same port already chosen), fetched
     directly from the FreeRTOS/FreeRTOS repo. This is guaranteed to define every macro
     FreeRTOS.h requires for this port, so it fixed the whole cascade in one shot.
- Also found: `unsloth` install conflicts with the newer `transformers`/`trl`/`datasets`
  versions we need now (unsloth pins older ranges). Since unsloth isn't needed until
  Phase 3 fine-tuning, removed it from the Phase 0 install cell — will install separately
  in the Phase 3 notebook instead of forcing a version fight now.

## 2026-09-28 (Day 5)
- Re-ran the fixed cppcheck pipeline on `tasks.c`: **42 findings without `--addon=misra`
  vs 513 with it** (471 of those are genuine `misra-c2012-*` rule violations) — strong,
  concrete RQ5 evidence that the MISRA addon surfaces far more than default checkers.
  Findings saved as structured JSON to Drive
  (`data/freertos_tasks_c_findings.json`), same schema `src/harvest/cppcheck_runner.py`
  uses, so this path is reusable for the full Phase 2 harvest later.
- Downloaded and extracted the NIST Juliet Test Suite for C/C++ (confirmed valid zip,
  re-run needed `unzip -o` to avoid interactive overwrite prompts on re-extract).
  Located `CWE121_Stack_Based_Buffer_Overflow` test cases and read one real file by hand
  to confirm the `_bad()` / `_goodG2B()` / `_goodB2G()` function-pairing convention used
  throughout Juliet — this is the structure the dev-set assembly step will rely on.
- **Phase 1 sub-steps 1–2 done** (real MISRA findings, Juliet downloaded + inspected).
  Next: eval harness build-out (`src/eval/`) and ~200-sample dev set assembly (sub-steps
  4–5), targeting baseline precision/recall/F1 by 4 Oct.
- Built the eval harness: `src/dataset/build_dev_set.py` (assembles dev set from Juliet
  bad/good pairs across a fixed, explicit CWE list + real cppcheck/MISRA findings on
  FreeRTOS — CWE selection is fixed, not random, per PLAN.md contamination-control
  requirement since Juliet is likely in pretraining data) and
  `src/eval/run_baseline_eval.py` (loads a model in 4-bit, prompts it per sample, parses
  the JSON verdict, computes precision/recall/F1 via existing `src/eval/metrics.py`).
  No git repo/GitHub yet, so used the simplest unblock to get this code into Colab:
  zipped `src/` locally and uploaded it to Drive, unzipped there each session.
- Two bugs hit and fixed getting this to actually run in Colab:
  1. `Compress-Archive` (PowerShell) writes zip entries with backslash paths
     (`src\dataset\...`); Python's `zipfile` on Linux does NOT treat `\` as a path
     separator, so extraction produced one bogus flat-named file instead of a real
     `src/` folder → `ModuleNotFoundError` in Colab. Fixed by rebuilding the zip with
     Python's own `zipfile` module using `.as_posix()` arcnames (forward slashes).
  2. Phi-4-mini's tokenizer `apply_chat_template(..., return_tensors="pt")` returns a
     `BatchEncoding` dict-like object, not a plain tensor, so `.shape` failed with
     `AttributeError`/`KeyError: 'shape'`. Fixed by passing `return_dict=True` and using
     `inputs["input_ids"].shape` / `model.generate(**inputs, ...)` instead.
- **First real RQ1 baseline numbers** (108-sample dev set, both models, 4-bit, greedy
  decoding, `max_new_tokens=300`):
  | Model | Precision | Recall | F1 | FPR | Parse failures |
  |---|---|---|---|---|---|
  | Phi-4-mini-instruct | 0.806 | 0.595 | 0.685 | 0.50 | 0/108 |
  | Qwen2.5-Coder-7B-Instruct | 0.811 | 0.714 | 0.759 | 0.58 | 8/108 |
  Qwen beats Phi-4-mini on recall and F1 out of the box, at the cost of more JSON
  parse failures (8 vs 0) and a slightly higher false-positive rate. Both models miss a
  meaningful fraction of real violations (Phi-4-mini recall 0.595 = 34 missed
  violations out of 84). Only 24/108 dev-set samples are true negatives (clean code),
  so the FPR numbers are based on a small denominator — dev set skews violation-heavy;
  worth rebalancing in a v2 dev set before drawing strong conclusions.
  Results saved to Drive: `results/baseline_phi4mini.json`, `results/baseline_qwen7b.json`.
- **Phase 1 baseline deliverable done**, ahead of the 4 Oct target. Next: start Phase 2
  (scale cppcheck harvesting to full FreeRTOS-Kernel + Zephyr/STM32 HAL), keep working
  through the literature review backlog, and consider setting up a real git repo/GitHub
  remote before Phase 2 adds more reusable `src/` code (avoids the zip-to-Drive
  workaround and its backslash-path pitfall going forward).

## 2026-09-30 (Day 6)
- Started Phase 2 (dataset construction). Confirmed with supervisor-in-spirit decisions
  for this first slice: harvest FreeRTOS + Zephyr + mbedTLS (RTOS + crypto/TLS mix,
  not all 8 repos yet); freeze the Phase 1 108-sample dev set as held-out test data
  (never reused in training); CERT C scraping done carefully (robots.txt-respecting,
  rate-limited, cached) rather than skipped or deferred; Juliet CWE class list kept at
  6 for now (2 of them — Divide_by_Zero, NULL_Pointer_Dereference — reserved as
  entirely-held-out CWEs for the contamination check in PLAN.md §3, never in training).
- Note: this laptop is not used to run/execute the project — no local Python env,
  no local tool installs, no local execution. All code below is written but
  **untested** until run on the other PC / in Colab.
- New `src/harvest/` modules: `clang_tidy_runner.py` (per-file clang-tidy runner,
  same finding-record shape as cppcheck), `flawfinder_runner.py` (CSV-based, maps
  Flawfinder's 0–5 risk levels to error/warning/style), `repo_configs.py` (per-repo
  clone URL + scan paths + include/define flags for FreeRTOS/Zephyr/mbedTLS),
  `repo_harvest.py` (clones a repo once, runs all three tools over its configured
  scan paths, tags every finding with repo/tool/scan_path), `cert_c_scraper.py`
  (fetches CERT C wiki rule pages, extracts only compliant/noncompliant code blocks +
  rule ID — not the copyrighted prose, same rule-ID-only treatment as MISRA — with
  robots.txt check + rate limiting + on-disk HTML cache). The CERT C HTML-parsing
  regexes are a best-effort guess at Confluence's page structure and were **not**
  verified against a live page (no local execution) — expect this to need a fix pass
  once it's actually run once against real HTML.
- New `src/dataset/` modules: `held_out.py` (hashes code text, not sample_id, so the
  frozen dev set can be excluded from training regardless of ID regeneration),
  `build_training_set.py` (Juliet extraction at training scale — much higher
  per-CWE cap than the dev-set builder — with the two held-out CWEs hard-blocked and
  the frozen dev set filtered out), `instruction_pairs.py` (converts any unified
  record — harvest finding, Juliet sample, CERT C example — into the strict
  `{code, question} -> {has_violation, rule_id, explanation, fixed_code}` schema,
  reusing the eval harness's exact prompt template; explanations for
  static-analysis-derived samples are currently a flagged **mechanical placeholder**
  from the rule ID + tool message, not human-quality prose — real refinement is
  follow-up work, not hidden), `dedup_balance_split.py` (MinHash+LSH near-dup removal
  via `datasketch` with an exact-hash-only fallback if it's not installed, class
  balancing by undersampling the majority class, and a train/val/test split that
  routes the two held-out CWEs entirely to `test` per PLAN.md's CWE-holdout
  requirement; writes a small dataset-card JSON with per-source counts and the
  placeholder-explanation count).
- **Next:** actually run this on Colab (re-zip+reupload `src/`, install `datasketch`
  + `clang-tidy`/`flawfinder` alongside existing cppcheck/clang-tidy in the install
  cell), harvest all three repos, run the CERT C scraper for a first small rule-ID
  list, build `instruction_pairs_v1.jsonl`, then `dedup_balance_split` into
  `data/splits/{train,val,test}.jsonl` + dataset card. Expect the CERT C scraper and
  the clang-tidy diagnostic regex to need at least one real-world fix pass.

## 2026-10-02 (Day 8)
- Ran the Phase 2 pipeline on Colab for the first time. Hit and fixed a chain of real
  bugs, confirming the "expect at least one fix pass" note from Day 6:
  1. **CERT C wiki fully migrated**, not just rate-limiting/WAF-blocking as first
     suspected. `wiki.sei.cmu.edu` (Confluence) is retired; live fetches
     100%-failed with `ConnectionResetError` across every rule URL and every retry,
     confirmed independently via a fetch from a different network context. The
     standard's new home is a static site (`cmu-sei.github.io/secure-coding-standards`)
     built from Markdown in the public GitHub repo `cmu-sei/secure-coding-standards`.
     Rewrote `cert_c_scraper.py` to pull Markdown directly via the GitHub REST
     Contents API (directory listing) + `raw.githubusercontent.com` (file content)
     instead of scraping the dead wiki's rendered HTML — avoids HTML-parsing
     brittleness entirely, and the new Markdown explicitly tags each code block as
     `quality="bad"`/`quality="good"`, so violation labeling is now exact instead of
     inferred from heading-text wording. Result: all 6 starter rules scraped
     successfully, 63 labeled CERT C examples extracted.
  2. Fixed a `RAW_DIR`/`NameError` in the CERT C notebook cell (Section 14) and the
     harvest cell (Section 13) by making each self-contained (own `import`/`os.makedirs`),
     so they don't require a specific prior-cell execution order within a session.
  3. **Found and fixed a serious dataset-balance bug** in `src/dataset/held_out.py`:
     the Phase-1-dev-set contamination filter excluded training samples by hashing
     raw *code text*, not `sample_id`. Juliet's "good" (safe/patched) functions are
     heavily templated — the same exact safe-code snippet is reused verbatim across
     many unrelated test-case files and even different CWE classes. Since the frozen
     108-sample dev set already contains ~24 "good" samples, hashing by code text
     meant excluding those also silently dropped thousands of *other*, legitimately
     different training instances that merely shared the same boilerplate-safe code.
     First full run (before the fix was caught) collapsed the whole "clean" class
     down to 37 samples dataset-wide, which crushed `balance()` to a 74-sample total.
     Fixed by matching on `sample_id` (the literal held-out instance), not a text
     hash — confirmed fix via `[held_out] Dropped 23/19780` (matches dev-set size)
     vs. the old behavior's thousands-dropped collapse.
  4. Lesson reinforced: a "connection reset" error that persists through retries at
     a 100% failure rate across multiple distinct URLs almost always means the
     target has fundamentally changed (migrated/retired), not transient network
     flakiness — verify independently before continuing to patch retry logic.
- **Phase 2 deliverable complete: dataset v1.0 frozen.**
  Final numbers (FreeRTOS + Zephyr + mbedTLS harvested via cppcheck/MISRA + clang-tidy
  + Flawfinder, Juliet training set across 4 non-held-out CWE classes, CERT C GitHub
  scrape):
  - 118,008 raw instruction pairs → 46,815 exact-duplicate dropped → 17,657
    near-duplicate (MinHash) dropped → 17,670 after 50/50 class balancing
    (8,835 violation + 8,835 clean).
  - Split: train=14,132 / val=1,763 / test=1,775 (CWE-holdout routing present and
    verified structurally, though this run's random CWE assignment put 0 samples in
    the forced-holdout bucket — the 2 reserved CWEs, `CWE369_Divide_by_Zero` and
    `CWE476_NULL_Pointer_Dereference`, were excluded from the training-set assembly
    entirely per design, so this is expected, not a bug).
  - Samples by source: juliet 9,829 / cppcheck-misra 7,432 / cppcheck 247 /
    clang-tidy 78 / cert-c 42 / flawfinder 42.
  - All 17,670 samples currently have a flagged **placeholder explanation**
    (mechanically generated from rule ID + tool message, not human-quality prose) —
    real refinement remains tracked follow-up work per `instruction_pairs.py`'s
    docstring, not hidden or silently treated as done.
  - `src.zip` rebuilt and re-uploaded to Drive 3 times this session as fixes landed;
    confirmed the held-out fix was active via the Section 15 `[held_out] Dropped`
    diagnostic before trusting the final full-pipeline run's numbers.
- **Next (Phase 3):** GGUF quantization sweep (FP16/Q8_0/Q4_K_M) + first QLoRA run on
  Phi-4-mini. Before that, update `PLAN.md`'s Phase 2 deliverable checkbox and
  milestone table (done same day, see below).

## 2026-10-06 (Day 9)
- Phase 3: QLoRA speed fix (bf16 emulated on T4 -> fp16, 74 -> ~15 s/step); first 250-step
  run on Phi-4-mini finished (61 min, val loss 0.199 -> 0.167).
- **Label leak found.** Dev-set eval of that adapter gave P = R = F1 = 1.000, FPR 0.000.
  Treated as a bug, not a result. Causes: (1) Juliet labels come from function names
  (`_bad`/`_good`) and those names, plus `dataBadBuffer`-style identifiers, `goodG2BSink()`
  calls and `/* FLAW */` comments, stayed in the code shown to the model; (2) Juliet "clean"
  samples were mostly the trivial `X_good() { goodG2B(); }` dispatcher, and `static` appears
  only on good helpers; (3) every real-code (FreeRTOS/Zephyr/mbedTLS) sample was a violation,
  so code style predicted the label; (4) FreeRTOS `tasks.c` dev windows were also in the
  training data (only Juliet had been filtered against the dev set).
- **Invalidated:** `dev_set_v1`, `data/splits/`, the Phase 1 baselines (Phi-4-mini F1 0.685,
  Qwen F1 0.759) and the `phi4mini_qlora_v1` adapter. Do not quote them.
- Fix (code written, not yet run on Colab): `src/dataset/sanitize.py` (strip comments, neutral
  randomly-numbered identifiers, drop `static`, skip dispatchers, leak checker),
  `src/dataset/clean_windows.py` (clean real-code windows from the same files),
  dev set v2 + separate CWE-holdout set (the old `test.jsonl` contains no held-out CWEs),
  file-level dev exclusion for training, per-source / per-CWE metric breakdowns.
- Lesson: an aggregate score of exactly 1.000 is a red flag; check for shortcuts (names,
  style, source/label confounds, train/eval overlap) before reading anything into it, and
  always report per-source breakdowns next to the aggregate.
- Open: the Day 8 note says the held-out filter matches on `sample_id`, but `held_out.py`
  hashes code text. The v2 build prints per-source label counts to catch a collapsed class.

## 2026-10-11 (Day 10)
- Added assertions to the R3 harvest cell (`harvest_records`/`clean_records` non-empty)
  so a silently-empty pipeline fails loudly instead of producing a 0-sample dev set.
- Hit exactly that failure: `dev_set_v2` built with 0 samples on a fresh Colab VM because
  neither Juliet nor FreeRTOS-Kernel exist on `/content` until Sections 7/13 re-run (every
  Colab runtime restart wipes `/content`). Fixed by adding an idempotent R1b setup cell
  (clone FreeRTOS-Kernel + download/unzip Juliet, with assertions on both) that runs before
  R2, instead of relying on the user to remember and re-run two scattered earlier sections.
- Configured Google Drive for Desktop (mounted at `G:\`) so results/adapters saved by Colab
  to `MyDrive/thesis_embedded_c_llm` are directly readable from this machine without manual
  download — removes the earlier "paste the output back" workflow friction.
- `dev_set_v2` rebuilt successfully: 183 samples (36 juliet-violation + 36 juliet-clean +
  60 freertos-violation + 51 freertos-clean). Leak check: 0 leak tokens in either class.

## 2026-10-12 (Day 11)
- Phase 3 GGUF quantization setup. Hit a real build-time problem: `llama-cpp-python`
  (CUDA build) and `llama-quantize` both default to compiling kernels for *every* GPU
  architecture (sm_70 through sm_90+), not just the one in use — a 50+ minute build on a
  single-GPU Colab session. Fixed by detecting the GPU's compute capability at runtime
  (`torch.cuda.get_device_capability()`) and passing `-DCMAKE_CUDA_ARCHITECTURES=<arch>` to
  both builds; added a `cuda_arch` parameter to `llama_cpp_setup.ensure_llama_cpp`.
- Lost significant time to a Google Drive for Desktop sync-timing trap: editing `src.zip`
  locally and copying it to `G:\My Drive\...` does not mean Colab's `drive.mount()` (which
  reads from Google's cloud, not the local `G:\` filesystem directly) sees the update
  immediately — background upload lag of unknown duration. Worked around it for the
  immediate blocker by inlining the llama.cpp clone+build logic directly into the notebook
  cell (no `src` import), removing the dependency on sync timing for that one step.
- Colab GPU for this session turned out to be an A100-40GB (compute capability 8.0), not
  the T4 originally planned for in `PLAN.md` — comfortably fits both 7B models at fp16.
- Exported + benchmarked FP16/Q8_0/Q4_K_M GGUF variants for **both base models** (no
  fine-tuning yet) on `dev_set_v2` (n=183). F1 differences across quant levels are within
  noise for both models; VRAM roughly halves at each step as expected:
  | model | fp16 F1 / VRAM | q8_0 F1 / VRAM | q4_k_m F1 / VRAM |
  |---|---|---|---|
  | Phi-4-mini base | 0.526 / 8766 MB | 0.505 / 5338 MB | 0.580 / 3822 MB |
  | Qwen7B base | 0.473 / 14558 MB | 0.482 / 8236 MB | 0.458 / 5240 MB |
- Sanity-checked these against the existing `baseline_phi4mini_dev_v2.json` (F1 0.589) and
  found an apparent mismatch — resolved: that HF baseline loads the model in 4-bit NF4
  (bitsandbytes), the same precision used throughout training/eval elsewhere in the
  project, so it is **not** a true-FP16 reference point; it is closer in bit-width to GGUF
  Q4_K_M (0.580) than to GGUF's own FP16 (0.526). Not a bug — a reminder that "base model"
  elsewhere in this project means the 4-bit NF4 model, not full precision; flagged for the
  methodology write-up so a reader doesn't conflate the two.

## 2026-10-14 (Day 12)
- Started QLoRA fine-tuning on Qwen2.5-Coder-7B-Instruct (previously only Phi-4-mini had
  adapters — `v2_cl`, `v3_verdict`, `v4_mix`). Used the same recipe as the best-performing
  Phi adapter (`v4_mix`: verdict-only target, `real_fraction=0.5`, `rule_cap=60`) on the
  same `splits_v2` data, for direct cross-model comparability. Trained in 20 min on the
  A100 (250 steps, 1 epoch); val loss 0.057 → 0.035, token accuracy ~98.6%, no overfitting.
- AUROC result (`qwen7b_qlora_v1_mix` vs its own base model): dev 0.541 → 0.797,
  holdout 0.710 → 0.789. This is the first fine-tuned adapter (Phi or Qwen) to beat the
  token-bag logistic-regression baseline (~0.75/0.76) on **both** splits — every Phi
  adapter falls short of it on at least one split. Working hypothesis: Qwen2.5-Coder-7B's
  larger size + code-specific pretraining gives QLoRA more to work with than Phi-4-mini's
  3.8B general-purpose base, i.e. model capacity matters for this task.
- One calibration caveat found at the single val-tuned threshold: CWE369 (divide-by-zero)
  gets FPR=0.767 despite AUROC=0.849 on that same CWE — the adapter ranks violations vs.
  clean code well for CWE369, the single global threshold just doesn't transfer to it.
  CWE476 (null pointer) is fine (FPR=0.172). Per-CWE calibration, not a ranking failure —
  worth a line in Discussion/Limitations.

## 2026-10-15 (Day 13)
- Quantized the fine-tuned Qwen adapter (previously the GGUF sweep only covered base
  models) — the explicit PLAN.md Phase 4 risk check ("does INT4 destroy fine-tuned gains?
  test early, not in January"). Needed a new step the base-model sweep didn't: merging
  LoRA weights into the base model at full precision before GGUF conversion (added
  `merge_adapter_for_export` to `src/quantize/gguf_export.py`, plus threaded an optional
  `hf_snapshot_dir` through `export_quant_sweep` so it can point at a local merged
  checkpoint instead of downloading from the Hub).
- **Result: fine-tuning gains survive INT4 fully intact.** F1 stays ~0.73–0.74 across
  FP16/Q8_0/Q4_K_M (vs. 0.46–0.48 for the un-fine-tuned base model at the same precisions),
  essentially flat within noise. Direct, clean answer to the "INT4 destroys fine-tuned
  gains" risk in PLAN.md §7: it does not, at least for this adapter/task.
- Caught and fixed a measurement bug before trusting the VRAM numbers: `gguf_bench.py`'s
  `_gpu_memory_used_mb()` reads `nvidia-smi --query-gpu=memory.used`, which is *total
  device* memory, not per-process. Because the merge step (loads the full bf16 model via
  `transformers`) ran in the same kernel session right before the benchmark cell, ~14.5GB
  of its memory was still resident (not released by `empty_cache()`) and got added onto
  every variant's reported VRAM (e.g. FP16 showed 29154MB instead of ~14.5GB). Fixed by
  making the benchmark cell self-contained (rebuilds GGUF paths from Drive rather than
  from the merge cell's in-memory dict) and rerunning it after a full runtime restart;
  corrected VRAM (14554/8234/5238 MB for fp16/q8_0/q4_k_m) matches the base model's own
  figures almost exactly, as expected since merging a LoRA adapter doesn't change
  parameter count. Lesson: any GPU-memory metric taken via `nvidia-smi` inside a
  long-lived notebook session is only trustworthy immediately after a runtime restart.

## 2026-10-16 (Day 14)
- Built one combined results cell (no GPU needed, pure sklearn + saved JSON) covering
  every model scored so far, including a token-bag LR baseline **recomputed fresh** in
  that same cell rather than quoted from an earlier cell's printed output:
  | model | dev AUROC | holdout AUROC |
  |---|---|---|
  | Phi-4-mini base | 0.489 | 0.684 |
  | Phi-4-mini v2_cl | 0.626 | 0.735 |
  | Phi-4-mini v3_verdict | 0.689 | 0.623 |
  | Phi-4-mini v4_mix | 0.678 | 0.725 |
  | Qwen7B base | 0.541 | 0.710 |
  | Qwen7B v1_mix (fine-tuned) | **0.797** | **0.789** |
  | token-bag LR (no LLM) | 0.750 | 0.760 |
  Qwen7B v1_mix is the only model beating the token-bag baseline on both splits.
  `v3_verdict`'s holdout AUROC (0.623) is below even Phi's own base model (0.684),
  reconfirming the earlier finding that it overfits Juliet-specific surface patterns.
- Realized notes/logbook.md and PLAN.md had not been updated since Day 9 (2026-10-06)
  despite all of the above — this entry plus the PLAN.md Phase 3/4 status update close
  that gap. Lesson for future sessions: update both files at the end of each day's work,
  not in a single catch-up pass a week later.
- **Phase 3 is functionally done** (GGUF export + GPU benchmark for both base models,
  QLoRA pipeline proven well beyond "first run, not perfect" — 4 adapters total across
  both models) with one explicit gap: the CPU-only/"laptop" leg of the quantization
  benchmark (`run_quant_bench(..., n_gpu_layers=0)`) has never been run. Also already
  ahead into Phase 4 scope: Qwen is fine-tuned and its adapter's INT4 robustness checked,
  which Phase 4 formally schedules for 16 Nov – 13 Dec.

## 2026-10-19 (Day 15)
- Closed the one remaining Phase 3 gap: ran the CPU-only ("laptop") leg of the
  quantization benchmark. No local Python env exists on this machine, so this uses
  `n_gpu_layers=0` inside Colab as the best available proxy for a GPU-less laptop —
  disclosed as such, not presented as a literal laptop benchmark. Added a `max_samples`
  parameter to `run_quant_bench` (fixed-seed subset) since the full 183-sample dev set
  at `max_new_tokens=300` would take hours per variant on CPU; capped at n=40. Full
  FP16/Q8_0/Q4_K_M sweep for the smaller Phi-4-mini; Q4_K_M only for the 7B Qwen models
  (base + fine-tuned), since nobody deploys an unquantized 7B model on a CPU laptop.
- Noticed `peak_gpu_memory_used_mb` reports ~1.4-2GB even with `n_gpu_layers=0` — the
  CUDA-enabled `llama-cpp-python` build initializes a CUDA context regardless of whether
  any layers are offloaded. Not a bug, but means the VRAM field from these CPU runs is
  not meaningful and should not be quoted as "0 VRAM needed"; tokens/s and RSS (RAM) are
  the real CPU-deployment numbers here.
- Results (n=40): CPU is ~13-20x slower than the A100 across every model/variant (e.g.
  Phi-4-mini Q4_K_M: 12.7 tok/s CPU vs 168.5 tok/s GPU). Fine-tuning gains hold up on CPU
  too — fine-tuned Qwen Q4_K_M (f1=0.683) clearly beats base Qwen (0.438) and base Phi
  (0.500-0.537) on the same subset, confirming the earlier GPU-measured gains aren't an
  artifact of GPU execution. Headline number for the deployability chapter: the
  fine-tuned, Q4_K_M-quantized 7B model needs ~5.8GB RAM and runs at ~5.8 tok/s fully
  offline on CPU — too slow for interactive use, workable for a batch/offline tool.
- **Phase 3 is now fully done, no open gaps**, ~4 weeks ahead of its 15 Nov deadline.

## 2026-10-22 (Day 16)
- Phi-4-mini still loses to the token-bag baseline on at least one split for every
  adapter (v2_cl/v3_verdict/v4_mix), while Qwen's adapter beats it on both. Rather than
  keep tuning training hyperparameters blind, decided to widen real-code harvesting
  first (more rule/repo diversity directly attacks the train/dev rule-coverage mismatch
  already diagnosed in 19e/19i) and then visualize the resulting data before any further
  training changes.
- Added 5 repos to `src/harvest/repo_configs.py`: `stm32_hal` (STM32CubeF4 HAL driver),
  `contiki_ng`, `riot`, `lwip`, `tinyusb` — alongside the original freertos/zephyr/mbedtls,
  matching PLAN.md's original 8-repo target list. Section 13's harvest cell now wraps
  each repo in try/except so one bad config can't block the rest.
- Three real bugs hit getting this to actually work, each a useful lesson:
  1. **`stm32_hal` returned 0 findings from all 4 tools.** Root cause: STM32CubeF4 ships
     `Drivers/STM32F4xx_HAL_Driver` and `Drivers/CMSIS/...` as git submodules; a plain
     `git clone --depth 1` leaves them as empty placeholder directories, so every
     analyzer silently found nothing to scan. Fixed by adding
     `--recurse-submodules --shallow-submodules` to `clone_repo()` in
     `repo_harvest.py` (a no-op for the other 7 repos, which have no submodules).
  2. **Flawfinder CSV parsing crashed** (`AttributeError: 'NoneType' object has no
     attribute 'isdigit'`) once stm32_hal's real HAL driver files were actually being
     scanned. `row.get("Line", "")` is not a safe default: `csv.DictReader` fills a row
     with fewer columns than the header (seen on a HAL driver warning message with an
     embedded newline) using `None`, not `""`, so the `.get` default never kicks in.
     Fixed to `(row.get("Line") or "").isdigit()` in `flawfinder_runner.py`.
  3. **R3's fallback reload was silently hardcoded to the original 3 repos**
     (`for repo_name in ("freertos", "zephyr", "mbedtls")`), so even after fixing 1-2,
     the 5 new repos' findings never reached `splits_v2/train.jsonl` unless Section 13
     had just run in the exact same kernel session. Fixed to glob every
     `*_findings.json` actually present in `RAW_DIR` instead of a fixed list.
  Each fix needed 2-3 retries past Google Drive's `src.zip` sync lag and VS Code
  reverting a cell's content back to Colab's last-saved version on file reopen (both
  previously-known issues, see Day 11-13) before it actually reached Colab. For the
  flawfinder fix specifically, ended up monkey-patching the corrected function directly
  into the already-imported `repo_harvest` module from inside the Colab cell, bypassing
  `src.zip`/Drive entirely, rather than waiting on sync again.
- Also learned the hard way what actually needs re-doing after a Colab runtime restart:
  not just the repo clones (`/content/repos`, confirmed already understood), but also
  the Juliet Test Suite download (`/content/juliet`) — both live on `/content`, which is
  wiped on every restart, while the harvested findings JSON and built datasets persist
  fine on Drive. A cheap repo-clone-only helper (loops `clone_repo` with no analysis)
  avoids re-running the full, slow cppcheck/clang-tidy/flawfinder sweep just to restore
  the local checkouts R3 needs for code-snippet extraction.
- **Final result:** all 8 repos genuinely flow into the dataset now. Train set grew to
  19,799 (from 19,477 before this expansion, from 16,282 before the repo-count
  expansion started) with `stm32_hal` now a real contributor (`stm32_hal/p0,p1,p2`
  balance groups, 78 `stm32_hal-clean-window` samples in the final train breakdown).
  Dev set (`dev_set_v2`) and the CWE holdout are unaffected by this — they were never
  wired to Section 13's harvest, only Juliet + the one original FreeRTOS findings file.
- Next: visualize the resulting dataset (class balance per source, rule-ID distribution
  train vs. dev, code-length distribution) before any further training changes — this
  was the whole point of doing the harvest expansion first.

## 2026-10-23 (Day 17)
- **Root cause of most "stale src.zip" episodes since Oct 12 found:** every `src.zip` I rebuilt
  from PowerShell lacked the `src/` prefix on its entries (`dataset/x.py`, not
  `src/dataset/x.py`). `extractall('/content')` therefore wrote `/content/dataset/...`, while
  `import src.*` kept using the old `/content/src/`. This looked like Drive sync lag (and
  partly was) but waiting never fixed it. Zip is now built with the `src/` prefix; the R2 cell
  re-extracts and fails loudly (`ImportError` on a new symbol) if Colab sees an old zip.
  Not proven that every earlier episode was this, but the symptom (new code never arriving
  despite waiting) matches.
- Label noise measured: 31.5% of dev and 16.7% of train real-code "violations" had non-MISRA
  ids, among them `missingInclude(System)`, `syntaxError`, `preprocessorErrorDirective`,
  `unknownMacro`, `clang-diagnostic-*` (parser/config failures, not defects) and `unusedFunction`
  (unreliable on a one-directory scan). Added `NON_DEFECT_RULE_IDS` filter in
  `instruction_pairs.attach_code_snippets`: 5,849 of 113,609 findings (5.1%) dropped, but riot
  lost 59% of its findings. `unusedFunction` was dropped too; it is one constant to put back.
- Bug in my own multi-repo dev code: "clean" windows only stayed clear of the 20 findings picked
  per repo, not the hundreds of others in those files. Now clear of every finding in the file and
  matched to the violations on preprocessor share. Test on synthetic data passes.
- `datasketch` missing in a fresh session silently skips MinHash near-dup removal (train grew to
  22.4k with Juliet duplicates leaking into val/test). R1 now installs it, R3 imports it.
- Clean rebuild: dev_set_v2 = 419 (236 violation / 183 clean, 0 non-defect ids, 0 leak tokens);
  splits_v2 train/val/test = 19,359 / 2,413 / 2,434, MinHash dropped 17,523, Juliet 5,025 per
  class, real-code 4,634 violation vs 4,635 clean. Code-length medians 337 vs 337.
- Rule mix (R5): train real-code is skewed (misra-2.5 = 24%, 17.8 = 8%, 10.4 = 6.5%); dev is
  flat across 70+ rules because it samples distinct rule ids first. 5 of dev's top-8 rules
  (5.5, 12.3, 11.5, 21.6, 21.1) are not in train's top 15. Partly by design (dev tests breadth),
  and it is what rule-capping in the v4 mix recipe targets.
- Open: dev clean windows are scarce for riot (4 vs 20 violations) and contiki_ng (7 vs 20), so
  read per-repo dev numbers only pooled. Every earlier score (AUROC table, baselines, GGUF F1)
  was computed on the old 183-sample dev set and has to be re-scored on this one before any
  comparison.
- Later the same day, after reading 15 random samples (3 each from train/val/test/dev/holdout,
  seed 7; scripts in the scratchpad, not in the repo):
  1. **Juliet C++**: 16.4% of train Juliet samples had C++ constructs (`new`, `delete`, references);
     the loader read `.cpp` files. Now `.c` only (`include_cpp=False`). 0.0% C++ afterwards.
  2. **Project-wide MISRA rules 2.5 / 8.4 / 8.6** dropped from train and dev (a window of
     `#define` lines cannot show whether a macro is used elsewhere). I first said this was
     "about 12%" of real-code violations; that was wrong: it was 33% of the old train
     violations (1,530 of 4,634) and 75% of all raw findings (85,579 of 113,609; Zephyr 95%,
     TinyUSB 83%). The final real-code train set shrank 16% (4,634 -> 3,881 violations) because
     balancing is limited by clean windows.
  3. **Message-string tell in Juliet**: `"data value is too large to perform arithmetic safely."`
     sat in 1,134 clean vs 55 violation train samples (27% vs 1.3%); dev 6/36 clean vs 0; holdout
     `"pointer is NULL"` 3 clean vs 0. The `bad|good` leak check cannot see this. Fix: message text
     of `printLine`/`printWLine` calls was first blanked to `"msg"`. **That was not enough** (found
     when "msg" showed up among the top clean tokens of the token-bag baseline, which I had
     wrongly called ready): the call itself still marked the safe branch, `printLine("msg")` sat
     in 31.8% of clean vs 9.1% of violation train Juliet samples, 58.3% vs 11.1% of dev Juliet
     and 73.7% vs 23.7% of the CWE holdout. My tell check ignored literals under 6 chars, so it
     was blind to it. Real fix: the whole message statement and the empty `else { }` it leaves
     are removed (`strip_print_messages`); the guard stays, since that is real evidence the model
     should judge. Format strings and AAAA buffers kept. `find_literal_tells` now counts
     literals of 3+ chars and runs in R2/R3.
  4. Measured and left in: inline asm (`__asm volatile (...)`) in FreeRTOS port files appears in
     5.1% of real-code clean vs 1.7% of violation train windows (7.8% vs 1.4% test). Likely
     because cppcheck does not flag asm. Dev is balanced (2.0% clean vs 2.5% violation), so it
     gives no free points in evaluation; train carries a weak "asm -> clean" prior. For Limitations.
  Remaining non-MISRA labels: 12.1% of real-code train violations (flawfinder `buffer` 114,
  clang-tidy `bugprone-*` lints), 19.0% of dev (cppcheck style checks). Judgment call, kept.
- Final data for the retrain (after the statement-removal rebuild): dev_set_v2 = 420 (236/184),
  cwe_holdout_v2 = 116 (59/57), splits_v2 train/val/test = 16,247 / 2,025 / 2,048 (Juliet 4,224
  per class, cert-c 20/20, real code ~3,880 per class), MinHash dropped 5,014. Verified on the
  files themselves (not just the run log): literal `printLine`/`printWLine` message calls left in
  Juliet = 0 in train, dev and holdout (was 31.8% clean vs 9.1% violation train; 73.7% vs 23.7%
  holdout); one-sided literals of 6+ chars = 0. Still flagged by the tell check and kept on purpose:
  `"%s\n"` (the CWE134 fix itself, 98 clean vs 9 violation train) and inline-asm strings in
  FreeRTOS ports (~4.7% of clean vs 0.2% of violation train samples; dev balanced).
  Token-bag baseline on this train: dev F1 0.633, holdout F1 0.641; shape-only 0.465 / 0.422.
- Moved the superseded cells (sections 3-5, 9-11, 15-18, 19c-19h, 36 cells) from
  `colab_phase0_setup.ipynb` into `colab_archive_superseded.ipynb`. Checked with an `ast`
  pass: no active cell uses a name defined only in the archive.
- **Retrain + score on the cleaned data (supersedes every earlier AUROC table).** Same recipe for
  both (verdict-only, 4,000 of 16,247 train samples, rule_cap 60, 1 epoch). Phi trained in fp16
  on a T4 (46 min, loss 0.072/0.069), Qwen in bf16 on an A100 (21 min, loss 0.051/0.047). No seed.
  AUROC, dev = 420 samples (8 repos), holdout = 116 (95% CIs are about +/-0.05 on dev, +/-0.09
  on holdout):
  | model | dev all | dev Juliet | dev real code | holdout |
  |---|---|---|---|---|
  | Phi-4-mini base | 0.540 | 0.599 | 0.560 | 0.708 |
  | Phi-4-mini clean_mix | 0.618 | 0.866 | 0.558 | 0.740 |
  | Qwen7B base | 0.530 | 0.576 | 0.555 | 0.705 |
  | Qwen7B clean_mix | 0.669 | 0.884 | 0.611 | 0.751 |
  | token-bag LR | 0.696 | 0.844 | 0.674 | 0.618 |
  Paired bootstrap (same samples, 2,000 resamples): the fine-tuning gain on Juliet is real (Phi
  +0.27, Qwen +0.31, CIs exclude 0); on real code Phi +0.00 [-0.06,+0.06], Qwen +0.056
  [-0.015,+0.127] (not significant); on the holdout +0.03 / +0.05 (CIs cross 0). Qwen vs Phi:
  +0.051 on dev [-0.001,+0.098], borderline. The token-bag matches the LLMs on Juliet (0.844),
  so a high Juliet AUROC is learnable from surface patterns and is not evidence of understanding.
  **The earlier claim "Qwen's adapter beats the token-bag baseline on both splits (0.797/0.789
  vs 0.750/0.760)" does not hold on the cleaned data**: dev 0.669 vs 0.696 (bag ahead, CIs
  overlap), holdout 0.751 vs 0.618 (Qwen ahead, CIs overlap). The token-bag's holdout score fell
  0.760 -> 0.618 once the Juliet message tell was removed, consistent with that tell having
  inflated it (dev and holdout were also rebuilt, so this is not a controlled comparison).
  Real embedded code is the weak spot: every model is at 0.56-0.61 and the bag reaches 0.674.
- **R7: Qwen on the full train split (16,247 samples, 1 epoch, seed 42, bf16, 85 min).** Loss
  0.078 -> 0.027 train, 0.058 -> 0.027 val, token acc 97.6% -> 98.9%; val loss still falling at
  the end. AUROC: dev all 0.764 [0.717,0.810], Juliet 0.926, **real code 0.721 [0.668,0.775]**,
  holdout 0.638 [0.532,0.741] (token-bag: 0.696 / 0.844 / 0.674 / 0.618). Paired bootstrap vs the
  4,000-sample run (R6): dev all +0.096 [+0.056,+0.137], real code **+0.110 [+0.059,+0.161]**,
  Juliet +0.042 [-0.010,+0.104], **holdout -0.113 [-0.195,-0.027]**. Vs the untuned base: real
  code +0.166 [+0.091,+0.236] (the first significant real-code gain), holdout -0.067 [-0.205,+0.080].
  Real-code gain is broad, not one repo (R6 -> R7 per repo, n=24-111 each, direction only):
  freertos 0.67 -> 0.77, mbedtls 0.71 -> 0.85, lwip 0.45 -> 0.60, riot 0.31 -> 0.81,
  tinyusb 0.48 -> 0.67; contiki_ng, stm32_hal, zephyr flat.
  **Trade-off on unseen CWEs:** CWE476 (null pointer) AUROC base 0.851 -> R6 0.810 -> R7 0.606
  while CWE369 (divide by zero) goes 0.624 -> 0.728 -> 0.798 (n~58 each, direction only).
  Hypothesis, not tested: training on buffer/format-string/integer-overflow Juliet families
  (52% of the data) overwrites what the base model already knew about null pointers, while
  divide-by-zero resembles the integer-overflow family. **Vs the token-bag on the same samples**
  (the bag also trained on the full train split, so this one is data-matched; paired bootstrap):
  Qwen R7 - bag: dev all +0.068 [+0.025,+0.112], Juliet +0.082 [+0.004,+0.168], real code +0.046
  [-0.001,+0.095] (borderline), holdout +0.020 [-0.081,+0.124] (tie). For comparison Qwen R6 - bag:
  real code -0.064 [-0.126,-0.002], holdout +0.133 [+0.002,+0.266]; Phi R6 - bag: dev all -0.079
  [-0.133,-0.024], real code -0.116 [-0.178,-0.052], holdout +0.122 [-0.001,+0.245]. So R7 is the
  first model to beat the bag on the dev set, but it gave up the holdout edge R6 and Phi R6 had.
  Per repo (n=24-111, direction only): R7 ahead of the bag on freertos, mbedtls, riot, stm32_hal;
  behind on lwip (0.60 vs 0.72). Phi R7 was interrupted at
  step ~300 on an A100 (checkpoints 200/300 in `phi4mini_qlora_full1ep`, bf16, left untouched).
  A100 units ran out, so the Phi full-data run is redone from scratch on a T4 in
  `phi4mini_qlora_full1ep_fp16` (about 3 h, fp16, same GPU type as Phi's 4,000-sample run, which
  isolates the data effect within Phi).

## 2026-10-27 (Day 18) -- analysis that needs no GPU (saved scores only)
- **Fusing LLM and token-bag scores** (average of percentile ranks, no fitting, paired bootstrap).
  Qwen R7 + bag: dev all 0.752 vs Qwen R7 0.764 alone (-0.012 [-0.034,+0.010], no gain), vs bag
  +0.056 [+0.033,+0.080]. Qwen R6 + bag: dev all 0.708 vs R6 0.669 (+0.040 [+0.012,+0.068]), real
  code +0.057 [+0.024,+0.092], holdout 0.734 vs R6 0.751 (n.s.) and vs bag +0.116 [+0.039,+0.191].
  Phi R6 + bag: dev all +0.068 [+0.039,+0.098] over Phi alone. Reading: fusion lifts a weak LLM up to
  the level of the better component but not past it, and gives nothing for the strongest model. The
  two score alike (Spearman 0.67-0.70 on dev); only about 10 of 200 real-code violations are ranked
  high by exactly one of them. So the LLM-vs-bag "complementarity" is small. Note this is LLM vs a
  bag-of-words, NOT LLM vs a static analyzer: RQ5 as written is still unmeasured, and cannot be
  measured on dev because the dev labels come from cppcheck itself (circular).
- **Error analysis, Qwen R7, dev real code**, threshold at 20% false alarms on clean windows:
  recall 88/200 = 44%. Best rules: 20.7 6/6, 20.10 5/5, 21.1 8/9, 21.6 5/6 (preprocessor and
  standard-library rules, mostly visible as tokens). Worst: 5.5 0/21, 2.7 0/5, 12.3 1/10, 7.2 1/8,
  10.4 3/8. The token-bag has the same profile (5.5 1/21, 12.3 1/10, 2.7 0/5).
- **Rule 5.5 ("identifiers distinct from macro names") is undecidable from a window**, like 2.5 /
  8.4 / 8.6: the three samples read are FreeRTOS function definitions (`xTaskResumeAll`,
  `pcTaskGetName`, ...) whose names collide with macros defined elsewhere; nothing in the window is
  wrong. It is 21 of 200 dev real-code violations (10.5%, all FreeRTOS). Sensitivity analysis with
  those 21 removed (all models, same samples): Qwen R7 real code 0.721 -> 0.736, token-bag 0.674 ->
  0.685, Qwen R7 - bag real code +0.046 [0.000,+0.098] -> +0.051 [+0.008,+0.099]. Small effect, no
  conclusion changes, so the data was NOT rebuilt; report it as a post-hoc sensitivity analysis and
  consider adding 5.5 to `CONTEXT_DEPENDENT_RULE_IDS` for the next data rebuild.
- Qualitative: the 3 clean windows Qwen R7 is surest are violations (a FreeRTOS `configASSERT(
  strlen(...))`, an mbedtls typedef, an lwip checksum with a pointer-cast `((u8_t *)&t)[1]`) are
  arguably real concerns: "clean" only means no tool finding within 6 lines, so some false alarms
  may be misses of the labeller. The 3 surest misses were rule 2.7 (unused parameter in a no-op
  stub), 8.2 (parameterless definition `critical_enter()`) and 7.2 (U suffix).

## 2026-11-01 (Day 19) -- Phi R7 scored (full train split, fp16 on a T4, from scratch)
- Training ran the full 1,016 steps; final adapter in `phi4mini_qlora_full1ep_fp16`. Scores saved as
  `scores_phi_full1_{dev,holdout}.json`.
- AUROC [95% CI]: dev 0.723 [0.673,0.771]; Juliet 0.893; real code 0.668 [0.611,0.727]; holdout 0.625
  [0.532,0.728]. (Phi R6: 0.618 / 0.866 / 0.558 / 0.740; Phi base: 0.540 / 0.599 / 0.560 / 0.708.)
- Paired vs Phi R6: dev +0.105 [+0.055,+0.148], real +0.109 [+0.057,+0.159], Juliet +0.027 (n.s.),
  holdout -0.114 [-0.222,-0.005]. Vs Phi base: real +0.108 [+0.040,+0.177], holdout -0.082 (n.s.).
- Vs token-bag (same samples): dev +0.027 [-0.018,+0.073], real -0.007 [-0.056,+0.044], holdout +0.007
  -> Phi R7 is level with the bag. Qwen R7 - Phi R7: dev +0.041 [+0.010,+0.073], real +0.053
  [+0.015,+0.090], holdout +0.013 (n.s.): the 7B model is better in-distribution, tied on unseen CWEs.
- Holdout by CWE: Phi CWE476 0.836 base -> 0.748 R6 -> 0.708 R7; CWE369 0.620 -> 0.710 -> 0.687.
  Qwen R7: CWE476 0.606, CWE369 0.798. Null-pointer detection declines with more Juliet training in both
  models; the Juliet-overwrites-prior-knowledge hypothesis is still untested.
- Real-code AUROC by repo (Phi R7 / Phi R6 / Qwen R7): mbedtls 0.83/0.76/0.85, stm32_hal 0.70/0.66/0.85,
  riot 0.74/0.36/0.81, tinyusb 0.71/0.55/0.67, zephyr 0.53/0.45/0.62, contiki_ng 0.59/0.54/0.58,
  lwip 0.45/0.41/0.60. lwip stays below chance for Phi in every run.
- Caveat: Phi R7 is fp16/T4 and Qwen R7 bf16/A100, so the model gap mixes model size and precision.

## 2026-11-01 (Day 19, cont.) -- R8: lower Juliet share (Phi, T4)
- Setup: all real-code train samples (~7,760) + ~1,940 Juliet = 9,700 samples (Juliet 20% vs 48% in R7),
  `real_fraction=0.8, rule_cap=100000`, 1 epoch, seed 42, fp16/T4, 607 steps. Adapter
  `phi4mini_qlora_lowjuliet_fp16`; scores `scores_phi_lowjuliet_{dev,holdout}.json`.
- AUROC: dev 0.704 [0.653,0.752]; Juliet 0.818; real code 0.688 [0.631,0.749]; holdout 0.544
  [0.446,0.659]. Paired vs R7: dev -0.019 (n.s.), Juliet -0.076 [-0.134,-0.032], real +0.020
  [-0.009,+0.049] (n.s.), holdout -0.081 [-0.148,-0.016]. Vs R6: real +0.129 [+0.077,+0.182], holdout
  -0.196 [-0.297,-0.084]. Vs bag: dev +0.008, real +0.013, holdout -0.074 (all n.s.).
- Holdout by CWE: CWE476 0.713 (R7 0.708, R6 0.748, base 0.836); CWE369 0.400 (R7 0.687, R6 0.710).
- Conclusion: hypothesis rejected. Cutting Juliet to 20% did not restore CWE476; the CWE476 decline from
  base is already there at R6 and is not a function of the Juliet share. Real-code AUROC did not rise
  with 2x more real-code share, so real-code gain from R6 -> R7 is mostly about total training steps /
  more real code at all, not about removing Juliet. The holdout is Juliet-only code, so less Juliet
  training hurts it (CWE369 falls below chance); the holdout measures "unseen CWE within Juliet style"
  and is partly confounded with Juliet exposure. Not tested: whether the base model's CWE476 knowledge
  is lost through any fine-tuning at all (e.g., lower LR / fewer steps), 2 epochs, marking the flagged line.

## 2026-11-02 (Day 20) -- data size and a preprocessing audit
- **Set sizes** (violation / clean): train 16,247 (Juliet 4,224/4,224; real 3,900/3,899); val 2,025;
  test 2,048; dev 420 (real 200/148, Juliet 36/36); CWE holdout 116 (Juliet only, 59/57). Real-code
  training windows by `source` tag: cppcheck 3,509, freertos 1,582, lwip 666, zephyr 504, tinyusb 501,
  mbedtls 447, flawfinder 152, riot 131, clang 219, cert 40, stm32_hal 31, contiki_ng 17 (very uneven).
  Only two points on the data-size curve (4k -> 16k gave +0.11 real-code AUROC for both models), so
  whether data is the limit is open; R8 (more real share, same steps) did not help.
- **Audit finding: dev leaks at file level for 7 of 8 repos.** `held_out._file_key` only covers
  Juliet and FreeRTOS, so for mbedtls/riot/tinyusb/contiki_ng/lwip/zephyr/stm32_hal the dev windows come
  from files that also supply training windows (39/40, 24/24, 40/40, 18/28, 35/39, 38/40, 26/26). Exact
  code overlap train-dev is 0, but of 348 real dev samples 111 start within 13 lines of a train window
  (overlapping/adjacent context), 109 more are in the same file, 128 are from files absent from train.
  AUROC by group (Qwen R7 / Phi R7 / bag): no file in train 0.765/0.685/0.687; same file far
  0.656/0.591/0.598; near a train window 0.795/0.774/0.765. Inflation is mixed and confounded with rule
  mix (largest for Phi and the bag), model ranking unchanged. The train/val/test split is also random
  per sample, not grouped by file.
- **Decision:** one combined rebuild before more GPU time: (1) exclude dev files from train for all
  repos, (2) split train/val/test grouped by file, (3) add rule 5.5 to the context-dependent list,
  (4) check real-code headroom (raw findings 113,609 vs 7.8k kept). All models then get retrained and
  re-scored; the numbers above stay as the first-generation results.
- **Where real code is lost (from the v2 build log):** usable real violations are plentiful (22,097
  findings after dropping non-defect and context-dependent rules; 18,948 unique file:line locations), but
  balancing per (repo, preprocessor bucket) keeps min(violations, clean). Clean windows are the limit:
  mbedtls p0 had 3,903 violation windows and 288 clean ones (kept 288+288); contiki_ng p0 184 vs 13;
  riot/stm32_hal are violation-limited instead (stm32_hal p0: 23 violations vs 855 clean). Exact dedup
  dropped 10,183 of 47,890 records and MinHash 5,014 more. So more total real data needs more clean windows
  (relaxing margin / sampling from findings-free files of the same repos, with a file-style shortcut check)
  or more repos, not a higher violation cap. Not done yet.
- **Implemented (v3 pipeline, GPU-free, new paths `dev_set_v3` / `splits_v3` / `cwe_holdout_v3`):**
  `held_out._file_key` now keys every repo as (repo, repo-relative path), so dev files are excluded from
  train for all 8 repos; `split_dataset(group_by_file=True)` assigns each source file (Juliet files too)
  to one split by hash, CERT C falls back to stratified-random; rule 5.5 added to
  `CONTEXT_DEPENDENT_RULE_IDS`; Juliet training records carry their file. Local test (scratchpad
  `test_v3.py`): keys match between dev and harvest records, no file crosses splits, split is
  order-independent, 80/10/10 ratio holds. Notebook section R9 (3 cells) rebuilds dev v3, splits v3,
  holdout v3 and prints set sizes, file overlap (must be 0), leak checks and the token-bag baseline on v3.
  `src.zip` rebuilt (prefix `src/`) and copied to Drive. v2 data and results are untouched.

## 2026-11-03 (Day 21) -- second-wave harvest and data v3 built
- **R9a (2 Nov):** 7 permissive-license repos harvested (ThreadX, MCUboot, FreeRTOS-Plus-TCP, MQTT-C,
  NuttX sched+mm, RT-Thread src, CMSIS RTX5): 30,815 raw findings, 15,747 usable (nuttx 5,882,
  rt_thread 3,013, freertos_plus_tcp 2,503, cmsis_rtx 2,080, threadx 930, mcuboot 843, mqtt_c 496).
  Distinct usable MISRA rule ids 83 -> 91. First run failed because `flawfinder` was not installed in the
  session (it runs last, so cppcheck/clang-tidy work for 4 repos was lost); the cell now installs it and
  checks all three analyzers up front. A re-clone of the 8 old repos 11 days after harvest was checked for
  line drift (60 findings per repo, identifier-on-flagged-line test at the harvest-time commit vs today's
  HEAD): no measurable difference (tinyusb 60/60 vs 60/60, mbedtls 56/56, zephyr 47/47, freertos 58/58,
  lwip 56 vs 55), although Zephyr/tinyusb/mbedtls/lwip had commits in the scanned paths. Commit hashes were
  not recorded at harvest time; record them for the thesis.
- **Data v3 built (R9, GPU-free):** dev_set_v3 700 samples (real 340 viol / 288 clean from 14 repos, Juliet
  36/36); cwe_holdout_v3 116 (unchanged); splits_v3 train 20,788 / val 2,709 / test 3,349. Train: real
  6,072 viol / 6,232 clean (v2: 3,900/3,899), Juliet 4,224/4,220, CERT 20/20. Real-code windows per repo:
  freertos 3,094, nuttx 2,531, freertos_plus_tcp 1,328, lwip 1,028, zephyr 883, rt_thread 769, tinyusb 693,
  mcuboot 484, threadx 458, mbedtls 450, cmsis_rtx 425, riot 140, contiki_ng 17, mqtt_c 4, stm32_hal 0.
- **File separation verified:** train/val/test/dev file overlap is 0 for all 6 pairs (v2 had 32% of real dev
  samples within 13 lines of a train window). 9,557 of 57,595 real records (17%) were dropped because they
  sit in dev files.
- **Token-bag baseline on v3 (honest numbers, trained on v3 train):** dev 0.672 [0.630,0.712], Juliet
  0.845, real code 0.658 [0.617,0.698], holdout 0.625 (v2: 0.696 / 0.844 / 0.674 / 0.618). Real-code CI
  halved (dev real n = 628 vs 348).
- **Known remaining issues in v3:** (1) clean-window supply still limits balancing (mbedtls p0 2,820
  violation vs 194 clean, rt_thread p0 1,413 vs 350, cmsis_rtx p2 545 vs 21, nuttx p0 2,062 vs 831);
  (2) stm32_hal has 0 training windows (110 of its 158 usable findings sit in the 6 dev files, the rest
  were removed by dedup/balancing), so its 30 dev samples are a held-out-repo slice; contiki_ng 17 and
  mqtt_c 4 are negligible; (3) inline-asm windows: 467 in train (156 viol / 311 clean, clean-lean 2:1,
  cppcheck cannot analyse asm), 10 in dev; train one-sided asm string literals (`mrs r0, control`,
  `tst r0, #1`, `svc %0`) occur 88-91x in clean and 0x in violation windows, but not in dev; (4) 'bad'/
  'good' tokens in train: violation 88/10,316, clean 35/10,472 (small); (5) val/test real classes are not
  balanced (grouped split), irrelevant for dev scoring.

## Day 22 (2026-11-03) - Data audit, clean-up, learning curve

- Re-audited v3 (no leaks): exact duplicates across sets 0 (except 1 train/holdout Juliet pair), shared source files 0 for all pairs, no comments/CWE ids/tool names in dev, violation vs clean windows same length. Found: 12 duplicate windows in dev, 1 train/holdout duplicate, 4 CERT C records with non-breaking spaces, 752/58/106/16 inline-asm real-code windows in train/val/test/dev (clean-lean 3:1 in train).
- Added `src/dataset/postprocess.py::clean_splits` (called at the end of R9 cell 58); applied to Drive. v3 is now the cleaned version: train 20,035 / val 2,651 / test 3,243 / dev 672 / holdout 116. Old files in `data/pre_clean_backup/`. Real-code train 5,899 viol / 5,693 clean; dev real 319 / 281.
- Near-duplicates (5-gram Jaccard >= 0.85) of a train record: real code 1% of val/test/dev; Juliet 43% of val/test, 38% of dev, 8% of holdout (flow variants), so Juliet scores are optimistic; trust real-code and holdout.
- Token-bag on cleaned v3: dev 0.671, Juliet 0.847, real 0.656, holdout 0.620.
- Bag learning curve (real-code train windows -> dev real AUROC): 500 0.598, 1k 0.622, 2k 0.638, 4k 0.651, 8k 0.663, all 11.6k 0.667. About +0.013 per doubling, flattening. Real+Juliet 0.656 (< real only), Juliet only 0.421 (below chance). Per-repo: nuttx 0.82, cppcheck 0.78, lwip/mqtt_c 0.75, mbedtls/zephyr 0.52, riot 0.47.
- Notebook: cells 68-70 (Qwen section 19g) retargeted from splits_v2 to splits_v3 (same recipe, 4,000 samples, mix 0.5), adapter `qwen7b_qlora_v3_mix`, tag `ft_qwen_v3_mix`, base re-scored as `scores_base_qwen_v3_*`. Only the data differs from the v2 Qwen run.
- Still open: record repo commit hashes at harvest; val/test real-code classes not balanced.

- Added two private industrial projects as an evaluation-only set (`ind_a`, `ind_b`; proprietary, permission to evaluate and report to the company, not to publish). Slim zips (C/H sources only, no unit tests) in `private/` on Drive; workflow in `notebooks/colab_private_eval.ipynb` (harvest with cppcheck/clang-tidy/flawfinder, balanced windows via `load_multi_repo_samples`, scoring of base and fine-tuned models plus the token-bag). Not in any split, dev set, src.zip or the published dataset; `private/` is git-ignored.

- Private-set check: 57% of the violation windows in the first private evaluation set had rule id `misra-config` (cppcheck MISRA addon meta-message "checking incomplete because of missing configuration"), which was missing from `NON_DEFECT_RULE_IDS`. Added it; `clean_splits` now also drops non-defect-rule violation records. Applied to the Drive v3 data: train 19,854 / val 2,635 / test 3,220 / dev 668 / holdout 116 (181 / 16 / 23 / 4 records dropped). Private set filtered to 311 samples (184 violation / 127 clean); raw copies kept in `private/raw_unfiltered/`.
- Private-set AUROC after filtering (v2-trained adapters, never saw this code): ft Qwen 0.792 [0.734, 0.844], base Qwen 0.675, ft Phi 0.687 [0.623, 0.748], base Phi 0.566, token-bag 0.649 [0.585, 0.713]. Fine-tuned Qwen is about +0.14 over the bag and +0.12 over its base; Phi fine-tuning adds about +0.12 over its base and is slightly above the bag (0.687 vs 0.649, CIs overlap). The private set has 23 duplicate records (288 distinct windows), not yet removed.

## Day 23 (2026-11-04) - First leak-free scores (T4 session)

- R10, existing v2-trained adapters scored on the clean dev_set_v3 (668; real code n=596, Juliet n=72) and cwe_holdout_v3 (116). AUROC [95% CI]: dev all / real code: bag 0.670 / 0.654 [0.607, 0.698]; ft Phi full1ep 0.733 / 0.705 [0.663, 0.750]; ft Qwen full1ep 0.771 / 0.747 [0.708, 0.786]. Holdout: bag 0.622, Phi 0.625, Qwen 0.638 (all CIs about +-0.10, no difference). So the fine-tuned models still beat the bag on real code with the leak removed (Qwen +0.09, Phi +0.05); the old v2 dev numbers (Qwen 0.795) were only slightly inflated.
- R11, Phi trained on v3 with 2,000 samples (125 steps; mix 0.5 = 1,040 real windows + 960 Juliet): dev 0.554, real code 0.557 [0.513, 0.602] (below the bag), holdout 0.696 [0.597, 0.782], private set 0.578 [0.518, 0.642] vs 0.687 for ft Phi full1ep. Interpretation: the budget is too small (about 1,000 real windows; the bag learning curve gives 0.62 at 1k), and a Juliet-heavy mix does not transfer to real code (bag trained on Juliet only: 0.42). This run says nothing about data quality; it only shows that 2k samples of this mix is too little.
- Next: a Qwen v3 run on a stronger GPU with a real-code-heavy mix (all or most of the 11.4k real windows), then re-score on dev v3, holdout v3 and the private set.

## Day 24 (2026-11-05) - RQ3 fix verifier scaffold

- Added `src/eval/fix_verifier.py` (+ `tests/test_fix_verifier.py`, passes with fake analyzers; run `python tests/test_fix_verifier.py`). A proposed window is spliced into the original file; the finding's own tool is re-run on the original and the patched copy. Checks: original finding gone, no new findings (key = rule id + text of the flagged line, so line shifts do not matter), no new syntaxError, gcc -fsyntax-only not worse (only when the original compiles), patch not empty/unchanged. Cases whose finding cannot be reproduced on a single file are `invalid_case` and excluded from rates. Control patches: identity (must never succeed) and delete-flagged-line (measures how easily a degenerate fix satisfies the analyzer).
- Notebook: R12 (controls on real tools, CPU, needs clone-only cell 33) and R13 (base Qwen proposes fixes, verified; GPU). Not run yet.
- Known limits (to state in the thesis): success means "analyzer satisfied", not "behaviour preserved"; comment-based suppressions are lost; Juliet sanitizer runs (PLAN section 3 d) not implemented; fine-tuned adapters are verdict-only and cannot produce fixes until training targets with `fixed_code` exist.

## Day 29 (2026-11-10) - Move to the FAU Alex cluster; first Qwen v3 run

- **Cluster setup (NHR@FAU, project b195ab, Alex, A100-40GB).** Account became usable on 10 Nov (home dir is created on the first day after the invitation; "not permitted to use Alex" until then). Login via `csnhr.nhr.fau.de` jump host, `ssh alex` entry in the laptop `~/.ssh/config`. Everything lives in `$HPCVAULT` (`envs/thesis` uv venv, `hf_cache`, `thesis/{src,scripts,data,private,models,results}`); python 3.12, torch 2.11+cu128, transformers 5.22, peft 0.21, trl 1.17, bitsandbytes 0.50. Compute nodes run offline (`HF_HUB_OFFLINE=1`). Job scripts in `scripts/slurm/` (`gpu_test`, `train`, `score`, `setup_env.sh`); the 24 h job limit is handled by `qlora_train.py` resuming from the latest checkpoint in `out_dir`.
- `qlora_train.py` CLI extended (`--no-4bit`, `--gradient-checkpointing`, `--real-fraction`, `--rule-cap`, batch/accum/seed/target-mode options); defaults unchanged, so the Colab recipe is unaffected. New `src/eval/score_cli.py` scores dev v3, the CWE holdout and the private set.
- Decision: first Alex runs keep 4-bit NF4 QLoRA and the existing recipe (verdict target, seed 42, 1 epoch, max_val 200) so that only data and hardware change. bf16 LoRA is a separate ablation if wanted.
- Smoke tests passed (GPU check; Phi-4-mini 20 steps, bf16 LoRA). Speed on A100-40GB: Qwen 7B 4-bit, batch 2 x accum 8, about 4.3 s/step.
- **Run `qwen7b_v3_real85`:** Qwen2.5-Coder-7B, 4-bit, 9,000 samples (`real_fraction` 0.85, `rule_cap` 100000), 563 steps, 41 min, final eval loss 0.059. AUROC [95% CI], single seed:

  | | dev all | dev real (n=596) | holdout | private (n=288) |
  |---|---|---|---|---|
  | Qwen base (rescored) | 0.544 | 0.553 [0.508, 0.601] | 0.705 [0.606, 0.795] | 0.659 [0.595, 0.722] |
  | Qwen ft v3 real85 | 0.733 [0.697, 0.768] | 0.723 [0.684, 0.763] | 0.602 [0.492, 0.702] | 0.767 [0.711, 0.820] |
  | (ref) Qwen ft v2 full split | 0.771 | 0.747 [0.708, 0.786] | 0.638 | 0.783 |
  | (ref) token-bag | 0.670 | 0.654 [0.607, 0.698] | 0.622 | 0.627 |

  Reading: +0.17 over base on real code, about +0.07 over the bag; no gain over the v2 full-split adapter (intervals overlap), and the holdout stays below the base (CIs about +-0.10). A real-code-heavy 9k mix does not beat the full split; the first Alex run is not evidence that more real code helps. Not paired-bootstrap compared yet.
- Next: Qwen on the full v3 train split (19,854 samples, same recipe) as the closest repeat of the v2 run, then Phi, then possibly a second seed. Scores are in `results/v3/` (private ones in `private/results/`) on Alex.

## Day 31 (2026-11-12) - Qwen on the full v3 split

- **Run `qwen7b_v3_full1ep`** (Alex, A100-40GB): Qwen2.5-Coder-7B, 4-bit QLoRA, all 19,854 v3 train samples, 1 epoch, verdict target, seed 42; 1,241 steps in 1 h 29 min (4.3 s/step), final eval loss 0.049. Queue wait was about 4 h; the first submission (4988157) was marked CANCELLED by the scheduler and replaced by an identical job (4989270), cause unknown, no effect on the run.
- AUROC [95% CI], single seed:

  | | dev all | dev real (n=596) | holdout (n=116) | private (n=288) |
  |---|---|---|---|---|
  | Qwen base | 0.544 | 0.553 [0.508, 0.601] | 0.705 [0.606, 0.795] | 0.659 [0.595, 0.722] |
  | Qwen ft v3 real85 (9k) | 0.733 | 0.723 [0.684, 0.763] | 0.602 [0.492, 0.702] | 0.767 [0.711, 0.820] |
  | **Qwen ft v3 full split** | **0.765** [0.729, 0.799] | **0.743** [0.706, 0.782] | **0.712** [0.606, 0.804] | **0.760** [0.704, 0.821] |
  | (ref) Qwen ft v2 full split | 0.771 | 0.747 [0.708, 0.786] | 0.638 | 0.783 |
  | (ref) token-bag | 0.670 | 0.654 [0.607, 0.698] | 0.622 | 0.627 |

- Reading: v3 full split ties the v2 full-split adapter on real code and the private set, so the leak fix and the seven extra repos did not change Qwen's quality. About +0.09 over the bag on real code (CIs barely separate; paired test pending). Full split vs the 9k real-heavy mix: +0.02 on real code, CIs overlap. Holdout: the full run is level with the base (0.712 vs 0.705), so the v2 drop below the base ("more in-distribution data costs unseen-CWE generalization") is not reproduced on v3.
- **Paired bootstrap (new `src/eval/compare_cli.py`, 2,000 resamples, same samples for both models), A - B [95% CI]:**
  full vs base: real code +0.190 [+0.134, +0.245], holdout +0.006 [-0.143, +0.158], private +0.101 [+0.032, +0.171].
  full vs real85: real code +0.019 [-0.006, +0.044], holdout +0.109 [+0.049, +0.173], private -0.007 [-0.045, +0.032].
  So fine-tuning gains on real code and private code are significant; the real-heavy 9k mix does not help real code; and its lower holdout is a real effect of the smaller Juliet share (~1,350 vs ~8,000 Juliet samples; the holdout is Juliet code), repeating R8, not noise. Separate CIs (0.712 [0.606, 0.804] vs 0.602 [0.492, 0.702]) overlap and hid this. Comparisons against the v2 adapter and the bag need their score files from Drive.
- Queued: Phi-4-mini full v3 split (seed 42; note: earlier Phi runs were fp16 on a T4, this one is bf16 compute on an A100) and Qwen full v3 split with seed 43 (seed variance). Paired bootstrap comparisons pending.
- **Paired against the Colab-era scores** (copied from Drive to Alex `results/v3/colab/`, `private/results/colab/`; all pairs matched on sample_id: 596 / 116 / 288). The bag here is `scores_bag_*` (cleaned v3, 668 samples); `scores_token_bag_*` is the older 700-sample pre-clean file. No bag score file exists for the private set.
  v3 full vs v2 full (Qwen): real -0.004 [-0.035, +0.026], holdout **+0.073 [+0.018, +0.140]**, private -0.023 [-0.064, +0.018].
  v3 full vs bag: real **+0.089 [+0.049, +0.133]**, holdout +0.089 [-0.003, +0.188].
  v3 real85 vs bag: real **+0.070 [+0.029, +0.111]**, holdout -0.020 [-0.109, +0.072].
  (ref) v2 full vs bag: real **+0.093 [+0.048, +0.139]**.
  Reading: every Qwen adapter beats the bag on real code with a paired CI above 0 (RQ1 on real code). v3 data does not change real-code or private quality vs v2, but lifts the holdout by +0.07 (to the base level), so on v3 the "fine-tuning costs unseen-CWE generalization" effect is gone; possible reason: v3 removed same-file leakage. Single seed; the seed-43 run checks this.

## Day 32 (2026-11-13) - Phi on v3, second Qwen seed

- Lowering pending jobs from 23.5 h to 2 h (`scontrol update ... TimeLimit=02:00:00`) got them started within minutes after ~6 h of waiting; use `--time` <= 2 h for training/scoring.
- **Runs:** `phi4mini_v3_full1ep` (Phi-4-mini, full v3 split, seed 42, 4-bit, bf16 compute on A100; earlier Phi runs were fp16 on a T4), 1,241 steps in 1 h 15 min; `qwen7b_v3_full1ep_s43` (Qwen, full v3, seed 43), 1 h 31 min. Phi base rescored on v3.
- AUROC [95% CI]:

  | | dev real (n=596) | holdout | private |
  |---|---|---|---|
  | Phi base | 0.547 [0.501, 0.593] | 0.708 [0.610, 0.799] | 0.529 [0.458, 0.598] |
  | Phi ft v3 | 0.718 [0.678, 0.761] | 0.640 [0.534, 0.735] | 0.652 [0.585, 0.715] |
  | Qwen ft v3 s42 | 0.743 [0.706, 0.782] | 0.712 [0.606, 0.804] | 0.760 [0.704, 0.821] |
  | Qwen ft v3 s43 | 0.742 [0.707, 0.782] | 0.723 [0.619, 0.810] | 0.700 [0.641, 0.759] |

- Paired (A - B):
  Phi v3 vs Phi base: real **+0.171 [+0.122, +0.223]**, holdout -0.068 [-0.221, +0.091], private **+0.122 [+0.039, +0.202]**.
  Phi v3 vs Phi v2: real +0.013 [-0.022, +0.047], holdout +0.014, private -0.037 [-0.091, +0.017] (tie).
  Phi v3 vs bag: real **+0.064 [+0.023, +0.105]**, holdout +0.017 [-0.076, +0.110].
  Qwen v3 s42 vs Phi v3: real +0.025 [-0.001, +0.052] (borderline), holdout **+0.072 [+0.011, +0.133]**, private **+0.109 [+0.057, +0.165]**.
  Qwen s43 vs s42: real -0.000 [-0.020, +0.019], holdout +0.012 [-0.032, +0.054], private **-0.060 [-0.092, -0.027]**.
  Qwen s43 vs bag: real **+0.089 [+0.049, +0.130]**, holdout **+0.101 [+0.008, +0.204]**.
- Reading: fine-tuning gains on real and private code are significant for both models, and both beat the bag on real code. Qwen > Phi on the holdout and the private set. Real-code and holdout results are stable across seeds, but the private-set AUROC moves by 0.06 between two seeds (significant on the same samples), so private numbers must be averaged over seeds (a third seed would help) and single-run private differences of < ~0.06 should not be interpreted.
- Handoff: `CLAUDE.md` (repo root, also on Alex at `$HPCVAULT/thesis/CLAUDE.md`) summarizes the thesis, cluster setup and current state for Claude Code sessions on the cluster; PLAN/README/logbook copied to `$HPCVAULT/thesis/docs/`.

## Day 32 (cont., 2026-11-13) - RQ3 step 1: analyzers and pinned repos on Alex

- **cppcheck 2.13.0** (same version as Colab) built from the release tarball into `$HPCVAULT/tools/cppcheck-2.13`
  (`scripts/rq3/build_cppcheck.sh`; system gcc 11.5, cmake 3.31.9, matchcompiler on, no GUI). MISRA addon
  works with the venv python. **clang-tidy**: `module load llvm/22.1.2` (LLVM 22.1.2, newer than Colab's;
  state in the thesis). **flawfinder** 2.0.20 is already in the venv.
- **15 repos** cloned into `$HPCVAULT/repos` (11 GB; `scripts/rq3/clone_repos.py`): blobless clones with full
  history, checked out at the last default-branch commit before 2026-11-03 00:00 UTC; commit hashes in
  `data/rq3/repo_manifest.json` (closes the "record commit hashes" item from Day 21). FreeRTOSConfig.h stub
  re-downloaded from FreeRTOS/FreeRTOS main (not pinned).
- **Window check** (`scripts/rq3/check_windows.py`, comment-stripped line comparison): with a 22 Oct cutoff
  for the first-wave repos, 6/40 tinyusb windows did not match (usbd.h, tusb_debug.h); tinyusb windows match
  only commits >= 30 Oct, so the v3 data of the first-wave repos was cut from the 2 Nov re-clone (Day 21).
  With one 3 Nov cutoff for all repos: **596/596 real-code dev windows match** the pinned files
  (per-record result in `data/rq3/dev_window_check.jsonl`).
- Smoke test: cppcheck 2.13 + MISRA on the pinned FreeRTOS `tasks.c` reproduces the dev finding
  `tasks.c:1895 misra-c2012-10.4` exactly (1.9 s).
- Next: RQ3 step 2 (rerun analyzers on dev-set files, sample ~15-20 fix cases per repo).
- **RQ3 step 2: fix cases from dev-set files** (`scripts/rq3/build_fix_cases.py`, login node, ~3 min, 8 workers).
  The 155 real-code files behind the dev set (85 .c, 70 .h; 0 of them in train/val/test) were analyzed with
  cppcheck 2.13, cppcheck + MISRA addon and clang-tidy 22.1.2 exactly as `verify_fix` does (temp copy, same
  include dirs), keeping real defects only (dataset filters: no non-defect or context-dependent rules) located in
  the file itself. Flawfinder left out (lexical API warnings, no Flawfinder samples in the dev set).
  7,064 findings (`data/rq3/dev_file_findings.jsonl`) -> 6,440 unique (file, line) -> **300 cases, 20 per repo**
  (seed 42, rule ids taken round-robin, <= 2 per repo and rule): 203 cppcheck-MISRA, 50 cppcheck, 47 clang-tidy,
  99 distinct rules (`data/rq3/fix_cases_dev.jsonl`; FixCase fields + raw window). Rerun is deterministic.
- **Toolchain check against Colab:** 280/315 (89%) dev real-code violation labels are found again (same rule,
  +-2 lines); 11 of 15 repos >= 94%. Misses: 15 x misra-20.2 in FreeRTOS `deprecated_definitions.h` (from the
  first single-file FreeRTOS harvest), a few 20.7/20.9 (zephyr, tinyusb). So cppcheck 2.13 on Alex reproduces the
  harvest; the 300 cases are reproducible by construction.
- Open for step 4: the cases store the RAW window (with comments), training windows were comment-stripped;
  decide which one the model sees (the patch replaces the raw window either way).
- **RQ3 step 3: control patches** (`scripts/rq3/run_controls.py`, login node, ~5 min; rows in
  `results/v3/rq3/controls_dev.jsonl`, summary `controls_dev_summary.json`). Rates over 300 cases [Wilson 95% CI]:

  | control | success | target removed | new findings | cppcheck syntaxError | gcc worse | invalid |
  |---|---|---|---|---|---|---|
  | identity (unchanged window) | **0/300 = 0.000 [0.000, 0.013]** | 0/300 | 0/300 | 0/300 | 0/300 | 0 |
  | delete flagged line | **132/300 = 0.440 [0.385, 0.497]** | 228/300 = 0.760 | 48/300 = 0.160 | 57/300 = 0.190 | 18/300 = 0.060 | 0 |

  Per tool (delete line, success): clang-tidy 26/47 = 0.553, cppcheck 25/50 = 0.500, MISRA 81/203 = 0.399.
- **Verifier bug found and fixed (`src/eval/fix_verifier.py`):** the first run gave identity 40/300 "new findings".
  Cause: findings that cppcheck/clang-tidy report INSIDE included headers were compared using this file's
  lines; `apply_patch` drops blank lines at the window edges, the file shifts, and the header findings looked
  new. The same flaw could count a header finding with the same rule near `case.line` as the target. Fix:
  `verify_fix` keeps only findings located in the analyzed file (`_in_file`); `cached_analyze` stores those
  findings path-free (the same content is analyzed from different temp dirs). Before the fix, the delete
  control showed 0.237 success (header noise rejected good-looking deletions); 0.440 is the correct value.
  Tests (`tests/test_fix_verifier.py`, laptop only) need a rerun there; findings without `file` are kept.
- **Reading:** the verifier is sound in the sense that it never accepts an unchanged window, but its success
  criterion is easy to game: deleting the flagged line satisfies the analyzer in 44% of cases, and of those
  132, 94 delete real code (e.g. an allocation `g_pidhash = kmm_zalloc(...)`, an `LWIP_ASSERT`) and 34 a
  preprocessor line (`#if ...`). The gcc check rarely helps: 239/300 (80%) originals do not compile here
  (missing board/config headers), so compile status is unknown for most cases. Model fix rates must be read
  against this 0.44 degenerate floor, and a behaviour-preservation proxy is needed (decision pending).
- **Strict check added to the verifier** (`strict_success` = success and every identifier of the original
  flagged line, without comments/strings/keywords, still occurs in the patched window). Controls: identity
  0/300 strict; delete-flagged-line 132/300 = 0.440 -> **24/300 = 0.080 [0.054, 0.116]** strict (the rest are
  lines whose identifiers occur elsewhere in the window, e.g. `return tail;`, and `#undef`, where deletion is
  the MISRA 20.5 fix). Strict has false rejects by design (rename fixes); the manual review measures them.
- **RQ3 step 4a: zero-shot fixes from the base models** (`scripts/rq3/generate_fixes.py`, `scripts/slurm/fix.sbatch`;
  jobs 4995135/4995136, 11 / 10 min on A100; 4-bit NF4, greedy, batch 8, max 1,024 new tokens). Prompt:
  `build_fix_prompt` on the RAW window (comments kept); the message names the flagged line (number in the
  snippet + text); MISRA findings shown as "MISRA C:2012 Rule X.Y" (cppcheck gives no text). All 600 answers
  had a code block. Verified with `scripts/rq3/verify_fixes.py` (`results/v3/rq3/verified_<tag>*.json*`):

  | model | success | **strict success** | target removed | no change | syntax broken | new findings | ids lost |
  |---|---|---|---|---|---|---|---|
  | base Qwen | 48/300 = 0.160 [0.123, 0.206] | **38/300 = 0.127 [0.094, 0.169]** | 0.420 | 0.290 | 0.193 | 0.217 | 0.090 |
  | base Phi | 35/300 = 0.117 [0.085, 0.158] | **27/300 = 0.090 [0.063, 0.128]** | 0.427 | 0.277 | 0.217 | 0.197 | 0.067 |
  | (control) delete line | 0.440 | 0.080 [0.054, 0.116] | 0.760 | 0 | 0.190 | 0.160 | 0.783 |

  Strict per tool (Qwen / Phi): clang-tidy 0.277 / 0.277, cppcheck 0.180 / 0.060, MISRA 0.079 / 0.054.
- Reading: zero-shot fixing is weak; strict success is only slightly above the delete-line floor (paired test
  vs the floor and Qwen vs Phi still to do). "No change" = the model returns the snippet unchanged (Phi 83/83
  identical, Qwen 56 identical + 31 whitespace-only): no fix attempted. "Syntax broken" is mostly brace errors:
  the window is an excerpt that often opens/closes mid-block and the models add or drop a `}`; ~16 of ~60 are
  windows cut inside a comment. Also seen: behaviour changes the strict check does not always catch
  (e.g. `event_flags0` -> `event_flags` in two calls), commenting out a `goto` (caught: identifier lost),
  C++ `reinterpret_cast` in C (Phi).
- **Manual review prepared** (`scripts/rq3/build_review_sheet.py`, `results/v3/rq3/manual_review/`): 50 blind
  items mixed over both models, stratified by verifier outcome (20 strict pass of 65, 15 normal-pass-only of 18,
  15 fail of 318; no-change excluded), diff with indentation-only changes hidden, one-line MISRA paraphrases
  (own words, reviewer aid only). Labels C / B / N / U in `labels.csv`; answer key in `key.jsonl`. Pending.
- **Manual review done, labelled by Claude (LLM), not by a human** (user asked for this; labels written blind,
  before `key.jsonl` was opened; reasons in `labels.csv`; analysis `scripts/rq3/analyze_review.py`). Must be
  reported as LLM annotation; a human spot-check of part of the labels (agreement) is still to do.

  | verifier outcome | C | B | N | share correct [Wilson 95%] |
  |---|---|---|---|---|
  | strict pass (20 of 65) | 9 | 11 | 0 | **0.45 [0.26, 0.66]** |
  | normal pass only (15 of 18) | 2 | 13 | 0 | 0.13 [0.04, 0.38] |
  | fail (15 of 318) | 0 | 8 | 7 | 0.00 [0.00, 0.20] |

  Weighted to all 600 fixes: ~32 truly correct = **~5% of the base-model fixes are correct**. Strict success
  finds ~92% of them (the 2 correct normal-only fixes are identifier-changing: atoi -> strtol, RT_NULL -> NULL),
  but **only ~45% of strict passes are correct** (precision too low to report strict success as "fix rate").
- Why 11 broken fixes passed: (1) window-edge damage the analyzer does not see: a `}` dropped/added, an `#endif`
  added, a `*/` deleted, `#define` continuation lines moved (R07, R18, R19, R21, R33, R44); (2) the gcc check is
  blind: most originals already fail with 1 fatal error (missing board header), so compile status counts as
  unknown even when the fix adds errors (R18 4 -> 5, R33 1 -> 3); (3) semantic damage: C++ `reinterpret_cast`
  in C (R15), non-existent functions called (R12), branch logic rewritten (R25), parameter order swapped (R45),
  code deleted away from the flagged line (R02).
- Candidate verifier v2 (not implemented; decide with user): compile errors must not increase; window structure
  unchanged (brace / #if-#endif / comment-delimiter balance); no C++-only tokens; identifiers of the whole window
  kept, not only the flagged line. To avoid tuning on the same 50 items, validate v2 on a fresh review sample.
- **Verifier v2 built** (`src/eval/fix_verifier.py`, field `v2_success` = strict + (f) gcc error count does not
  increase, (g) window structure unchanged: balance of { }, #if-family vs #endif, /* */, (h) no new C++-only
  tokens, (i) all identifiers of the whole window (code only) kept). Old fields unchanged, so v1/v2 comparable.
  Controls: identity 0/300 on every check; delete-flagged-line v2 19/300 = 0.063 [0.041, 0.097] (mostly deleted
  declarations whose variable occurs elsewhere in the window, and #undef lines; a full build would catch the
  first kind, our gcc check cannot). In-sample on review 1 (design data, not a test): v2 keeps all 9 correct
  strict passes and rejects 8 of 11 broken ones. v2 then frozen.
- v2 on the base-model fixes: **Qwen 21/300 = 0.070 [0.046, 0.105], Phi 7/300 = 0.023 [0.011, 0.047]**
  (strict was 0.127 / 0.090). Structure changed in 32% / 36% of Qwen / Phi fixes.
- **Review 2 (fresh sample, again labelled by Claude/LLM, blind; `results/v3/rq3/manual_review_v2/`)**: 46 items
  not in review 1, stratified by v2 outcome (all 16 remaining v2 passes, 15 strict-pass-but-v2-fail, 15 fail):

  | v2 outcome | C | B | N | share correct [Wilson 95%] |
  |---|---|---|---|---|
  | v2 pass | 9 | 7 | 0 | **0.56 [0.33, 0.77]** (v1 strict on review 1: 0.45 [0.26, 0.66]) |
  | strict pass, v2 fail | 0 | 15 | 0 | 0.00 [0.00, 0.20] |
  | fail | 1 | 11 | 3 | 0.07 [0.01, 0.30] |

  v2's extra rejections are all broken fixes (0/15 correct), but precision of a v2 pass is still only ~56%
  (CIs overlap with v1). Remaining false passes are semantic: const added to a pointer that is written later,
  parameter renamed only in the signature, a callback signature broken, a macro that no longer expands to a
  valid declaration, a } moved from window start to end (balance unchanged, nesting changed), #undef logic
  rewritten. Most of these would fail a real build; the gcc check cannot see them because board headers are
  missing. The one correct fix that failed v2 is a consistent local rename (identifiers change by design).
- **All 28 v2 passes are now reviewed (12 in review 1, 16 in review 2)**, so "verified AND judged correct" is an
  exact count, not an estimate: **Qwen 14/300 = 0.047 [0.028, 0.077], Phi 4/300 = 0.013 [0.005, 0.034]**.
  Paired on the same 300 cases (exact McNemar): Qwen only 11, Phi only 1, both 3, **p = 0.006** -> Qwen is the
  better zero-shot fixer. Correct fixes are simple, local ones (const, casts, parentheses in macros, != NULL,
  splitting declarations, moving a declaration into a loop).
- Proposed RQ3 metric for the thesis: v2 as automatic screen + review of every v2 pass ("verified and
  reviewed fix rate"); v2 failures are ~0-7% correct, so few correct fixes are missed. Caveat: all review
  labels are LLM annotations; human spot-check pending.

## Day 32 (cont., 2026-11-13) - third Qwen seed (seed 44)

- **Run:** `qwen7b_v3_full1ep_s44` (same recipe, seed 44), 1,241 steps in 1 h 32 min (job 4997726); scored as `ft_qwen_v3_full1ep_s44` (job 4997727).
- AUROC [95% CI] (bootstrap, 2,000 resamples):

  | Qwen ft v3 full | dev real (n=596) | holdout (n=116) | private (n=288) |
  |---|---|---|---|
  | seed 42 | 0.743 | 0.712 | 0.760 |
  | seed 43 | 0.742 | 0.723 | 0.700 |
  | seed 44 | 0.748 [0.709, 0.785] | 0.679 [0.583, 0.772] | 0.751 [0.692, 0.808] |
  | **mean of 3 seeds** | **0.744 [0.706, 0.780]** | **0.705 [0.614, 0.789]** | **0.737 [0.679, 0.790]** |
  | sd over seeds | 0.003 | 0.023 | 0.032 |

  (CI of the mean: per bootstrap resample the three seeds' AUROCs are averaged, so it covers sampling of the test items, not seed variance.)
- Paired, seed 44: vs s42 real +0.005 [-0.015, +0.024], holdout -0.033 [-0.092, +0.020], private -0.009 [-0.037, +0.020]; vs s43 real +0.005 [-0.014, +0.026], holdout -0.045 [-0.107, +0.012], private **+0.051 [+0.024, +0.082]**.
- Paired, mean of 3 seeds minus other model (same resamples):
  vs Qwen base: real **+0.192 [+0.139, +0.247]**, holdout -0.001 [-0.138, +0.149], private **+0.078 [+0.004, +0.150]**.
  vs Phi ft v3 (one seed): real **+0.026 [+0.003, +0.051]**, holdout **+0.065 [+0.015, +0.118]**, private **+0.086 [+0.035, +0.138]**.
  vs bag: real **+0.091 [+0.051, +0.130]**, holdout +0.082 [-0.004, +0.172]. (Bag private score file is not on Alex: `private/results/colab/` has no `scores_bag_*`; rerun that comparison on the laptop.)
- Reading: real code is very stable over seeds (sd 0.003). On the private set seeds 42 and 44 agree (0.760, 0.751) and seed 43 is the low one (0.700); the three-seed mean 0.737 is the number to report, and the gain over the base model stays significant but its lower CI end is close to 0 (+0.004). Holdout: fine-tuning gives no gain over the base model (-0.001), seed sd 0.023 on n=116. Phi has only one seed, so Qwen-vs-Phi compares a 3-seed mean with a single run.
- Script for these numbers was a throwaway (session scratchpad); it only reuses `_auc` from `src/eval/compare_cli.py`.

## Day 33-35 (2026-11-14 to 16) - RQ3 step 5: fix adapter from verifier-filtered data

- **Training cases:** `build_fix_cases.py --dev data/splits_v3/train.jsonl --forbid-files-of data/dev_set_v3.jsonl` -> 4,171 cases from 1,337 train files (123 rules; 2,823 MISRA / 500 cppcheck / 848 clang-tidy), `data/rq3/fix_cases_train.jsonl`. No file overlaps the dev files.
- **Candidates:** base Qwen, 6 samples per case (temperature 0.8, top-p 0.95), 4 shards (jobs 4997777-80, ~39 min each) -> 25,026 candidates (`fixes_cand_qwen_train.shard*`).
- **Filter (`scripts/rq3/build_fix_train.py`):** minimal-edit rebuild (only changed code lines within 3 lines of the flagged line are taken; rest from the original) -> 17,143 rejected (no change / edit too far), 2,848 duplicates, 1,523 rejected by cheap filters (structure, C++ tokens, lost identifiers, new: ( ) [ ] balance) -> 3,512 through the v2 verifier -> **762 pass, 488 cases with >= 1 verified fix (11.7% of cases)**. Smallest passing fix per case -> `data/rq3/fix_sft_train.jsonl` (438) / `fix_sft_val.jsonl` (50), split by file; 73 rules; 175 MISRA / 123 cppcheck / 140 clang-tidy; 300 of 438 are one-line changes. Top rules: constVariablePointer 42, bugprone-macro-parentheses 42, narrowing-conversions 39, constParameterPointer 27.
- Caveat: the training targets are only verifier-checked, not reviewed; spot check of 3 found 1 correct, 1 unbalanced parenthesis (now filtered), 1 wrong (`&buffer[i]` on a non-array). Expect roughly the v2 precision (~0.56) or somewhat better.
- **Training:** `qwen7b_fix_v1_1ep` (job 4998784): usual recipe (4-bit NF4, rank 16, LR 2e-4, 1 epoch, seed 42), `--target-mode fix` (new in `qlora_train.py`), 28 steps, 2 min; train loss 0.063, eval loss 0.055. Started from base Qwen (not from the detection adapter).
- **Dev fixes:** job 4998785, tag `ft_qwen_fix_v1`, same 300 dev cases, same greedy decoding as base.

  | 300 dev cases | base Qwen | Qwen fix adapter |
  |---|---|---|
  | success (v1) | 48 = 0.160 | 72 = 0.240 |
  | strict | 38 = 0.127 | 54 = 0.180 |
  | v2 pass | 21 = 0.070 | 48 = 0.160 [0.123, 0.206] |
  | **v2 pass and judged correct** | **14 = 0.047 [0.028, 0.077]** | **28 = 0.093 [0.065, 0.132]** |
  | precision of a v2 pass | 14/21 = 0.67 | 28/48 = 0.58 [0.44, 0.71] |

- **Review 3** (`results/v3/rq3/manual_review_ft1/`, all 48 v2 passes of the adapter, LLM-labelled by Claude): 28 C, 17 B, 3 N. Not blind to the model (all items are from the adapter). Consistency: 20 cases were also reviewed for base Qwen; all 11 with an identical patch got the same label.
- **Paired (exact McNemar, verified+correct): both 12, adapter only 16, base only 2, p = 0.0013.** Correct per tool: adapter 16 MISRA / 7 cppcheck / 5 clang-tidy; base 5 / 5 / 4.
- Reading: one epoch on 438 self-generated, verifier-filtered fixes doubles the verified-and-correct fix rate (0.047 -> 0.093) on unseen files. The adapter passes the automatic check more than twice as often, but the precision of a pass does not improve (0.58 vs 0.67, overlapping CIs): it also learned to produce changes that satisfy the analyzer without being right (#if -> #ifdef, extra #ifdef wrappers, const on written pointers). Absolute level stays low (9%). v2 failures of the adapter were not reviewed (earlier reviews: 0-7% of failures are correct), so both numbers are lower bounds of the same kind.
- Caveats: LLM labels (human spot-check pending for all three reviews); one training seed; training fixes come from base Qwen itself (self-distillation through the verifier).
- Files changed on Alex: `scripts/rq3/build_fix_train.py` (new), `scripts/rq3/build_fix_cases.py`, `scripts/rq3/generate_fixes.py` (sampling, shards), `src/train/qlora_train.py` (`--target-mode fix`).

## Day 35 (cont., 2026-11-16) - human spot-check of the review labels (first attempt)

- `scripts/rq3/build_spot_check.py`: 20 blind items from the 54 distinct reviewed v2-pass cases (12 LLM-C, 8 LLM-not-C), `results/v3/rq3/spot_check/`.
- User's labels: 15 C, 5 U, no B/N. Against the LLM labels (U left out): 11/15 agree, kappa 0.00. All 11 LLM-C items the user decided on were also C; of the 8 LLM-not-C items the user marked 4 as C and 4 as U (4 of the 5 U are LLM-not-C items).
- The 4 disagreements were checked with gcc and the repo sources (`spot_check/disagreements_evidence.md`): in all 4 the patch is demonstrably wrong (does not compile, incompatible callback type, inverted #define, wrong feature switch).
- Reading: the user states they are not experienced in C; this check cannot count as validation of the labels. It confirms only that the C labels look plausible to a non-expert. Still needed: a C-experienced second annotator (supervisor / colleague) on the same sheet, or objective evidence per item.
- vault file quota: 304,879 files (soft limit 200,000, 4 days grace). 266,158 are in `$HPCVAULT/repos` (zephyr 84k, stm32_hal 53k, rt_thread 47k, nuttx 36k, riot 20k, threadx 11k); only 88,485 are .c/.h. envs 33k.
- **vault file quota fixed (16 Nov):** all files in `$HPCVAULT/repos` except `.c .h .inc .pat .hpp .hxx .def` and `.git` were packed into `$HPCVAULT/repos_archive/<repo>.non_c.tar.gz` (124,955 files, 1.8 GB, `gzip -t` ok; file lists in `<repo>.list0`) and then deleted, plus empty directories. vault: 304,879 -> 187,122 entries (limit 200,000; margin is small: envs 33k). Restore: `cd $HPCVAULT/repos && tar -xzf ../repos_archive/<repo>.non_c.tar.gz`. Check: `build_fix_cases.py` on the 155 dev files before and after the cleanup gives identical findings (7,064) and identical 300 cases (md5 equal, also equal to `data/rq3/fix_cases_dev.jsonl`). Train files were not rechecked.
- **Compile evidence for the reviewed fixes (`scripts/rq3/compile_evidence.py`, `results/v3/rq3/compile_evidence.jsonl`):** missing headers are searched in the repos until the original compiles; then patched compile errors, new warnings and gcc -O2 assembly (original vs patched) are compared. 76 reviewed v2-pass items: original compiles for 23 (16 .c files, 7 headers with no code); 53 cannot be compiled on the host (generated config headers such as nuttx/config.h, #error for architecture/config).

  | LLM label | same code | code differs | patched does not compile | header only | no compile |
  |---|---|---|---|---|---|
  | C (46) | 5 | 4 | 0 | 4 | 33 |
  | B (27) | 1 | 1 | 5 | 3 | 17 |
  | N (3) | 0 | 0 | 0 | 0 | 3 |

  No C-labelled fix fails to compile; 5 B-labelled fixes are confirmed broken by gcc (never caught by the verifier because its gcc check stopped at a missing header). The B item with identical code is the threadx trace #ifdef (differs only when tracing is enabled, not in the default configuration). The 4 C items with different code are expected changes (added NULL check in clist.c, loop-bound cast in lwip mem.c). Coverage is only 16/76, so this supports but does not replace a C-experienced second annotator.

## Day 35 (cont., 2026-11-16) - fix adapter, 3 epochs (labelled variant, not the recipe)

- `qwen7b_fix_v1_3ep` (job 5014070): same 438 fixes and recipe, `--epochs 3` (84 steps, 6 min). Eval loss per epoch 0.0510 / 0.0531 / 0.0572 (rises after epoch 1); train loss 0.032. Dev fixes: job 5014071, tag `ft_qwen_fix_v1_3ep`.

  | 300 dev cases | base Qwen | fix adapter 1 ep | fix adapter 3 ep |
  |---|---|---|---|
  | success (v1) | 48 | 72 | 86 |
  | strict | 38 | 54 | 67 |
  | v2 pass | 21 | 48 | 57 = 0.190 [0.150, 0.238] |
  | **v2 pass and judged correct** | **14 = 0.047** | **28 = 0.093** | **28 = 0.093 [0.065, 0.132]** |
  | precision of a v2 pass | 0.67 | 0.58 | 28/57 = 0.49 [0.37, 0.62] |
  | no change | 87 | 61 | 44 |

- Review 4 (`results/v3/rq3/manual_review_ft1_3ep/`, LLM-labelled, not blind): 57 passes, 31 with a patch identical to an already reviewed one (label reused), 26 new -> 28 C, 22 B, 7 N.
- Paired (McNemar, verified+correct): 3 ep vs 1 ep: both 22, 6 vs 6, p = 1.0; 3 ep vs base: both 10, 18 vs 4, p = 0.004.
- Reading: more epochs on the same 438 fixes do not help. The adapter attempts more (fewer "no change") and passes the checker more often (+9), but every additional pass is a wrong fix; the correct count stays at 28 and the precision of a pass falls (0.58 -> 0.49). Consistent with the rising eval loss. Keep 1 epoch (the recipe) as the reported fix adapter; 3 epochs is an ablation. The bottleneck is the amount/quality of training fixes and the checker's blind spots (#if -> #ifdef, dropped static/extern/typedef, memset_s), not training length.

## Day 35 (cont., 2026-11-16) - fix adapter, round 2 (candidates from the round-1 adapter, extra filters)

- **Candidates:** `qwen7b_fix_v1_1ep` adapter, 6 samples per train case, 4 shards (jobs 5014319-22, 62-67 min each; `generate_fixes.py` got `--resume`) -> 25,026 (`fixes_cand_r2_train.shard*`). Pooled with the round-1 candidates: 50,052.
- **Extra training filters** (`build_fix_train.py --extra-filters`, NOT part of the v2 metric): directive kinds unchanged; static/extern/typedef counts unchanged; new called names / cast types must exist in the file. Designed after reading the dev reviews (to be stated in the thesis). On the reviewed dev passes they keep 64 C / 28 not-C and reject 4 C / 19 not-C (precision of kept 0.70 vs 0.56).
- **Filter result:** 27,246 no change / too far, 9,550 duplicates, 3,729 cheap filters, 1,314 extra filters (783 directives, 228 storage, 303 unknown names) -> 8,213 verified -> 1,622 pass -> **787 cases** (r1: 488; 430 in both, 357 new, 58 dropped). `data/rq3/fix_sft_r2_{train,val}.jsonl` (717 / 70), 79 rules, 342 MISRA / 174 cppcheck / 201 clang-tidy. Still contains doubtful targets (31 x MISRA 17.3, 24 x easily-swappable-parameters).
- **Training:** `qwen7b_fix_r2_1ep` (job 5015005), usual recipe, 1 epoch = 45 steps, from base Qwen; train loss 0.060, eval loss 0.044. Dev fixes job 5015006, tag `ft_qwen_fix_r2`.

  | 300 dev cases | base Qwen | r1 adapter (438 fixes) | r1, 3 epochs | r2 adapter (717 fixes) |
  |---|---|---|---|---|
  | v2 pass | 21 | 48 | 57 | 52 = 0.173 [0.135, 0.220] |
  | **v2 pass and judged correct** | **14 = 0.047** | **28 = 0.093** | **28 = 0.093** | **29 = 0.097 [0.068, 0.135]** |
  | precision of a v2 pass | 0.67 | 0.58 | 0.49 | 29/52 = 0.56 [0.42, 0.68] |
  | no change | 87 | 61 | 44 | 31 |

- Review 5 (`results/v3/rq3/manual_review_r2/`, LLM-labelled, not blind): 52 passes, 37 identical to reviewed patches (labels reused), 15 new -> 29 C, 17 B, 6 N. Correct per tool: 16 MISRA / 7 cppcheck / 6 clang-tidy.
- Paired (McNemar): r2 vs r1 both 22, 7 vs 6, p = 1.0; r2 vs base both 11, 18 vs 3, p = 0.0015. A correct fix from at least one of the four Qwen variants exists for 39/300 cases.
- Reading: a second self-training round with 64% more (and somewhat cleaner) training fixes gives no measurable gain (29 vs 28). The fix rate plateaus at ~9-10% for this approach; each adapter fixes a partly different set of cases (22 shared, 6-7 unique each), i.e. the variation between runs is as large as any effect. The new filters did not raise the pass precision on dev (0.56 vs 0.58). RQ3 conclusion so far: verifier-filtered self-training doubles the correct-fix rate over the base model (robust: three adapters, all p < 0.005), but more epochs or another round do not add to it; the limit is the verifier's precision (~0.5-0.6), not data volume.
- Files changed on Alex today: `scripts/rq3/build_fix_train.py`, `generate_fixes.py`, `build_spot_check.py` (new), `compile_evidence.py` (new).

## Day 35 (cont., 2026-11-16) - RQ5 part A: analyzers vs LLMs on Juliet (tool-independent ground truth)

- Why Juliet only: on real code the labels ARE analyzer findings, so analyzer-vs-LLM would be circular there. Juliet's bad/good labels come from its construction.
- Samples: CWE holdout (116: CWE369/CWE476, never trained on) + Juliet part of dev (72: 12 per CWE for 121/122/134/190/369/476). Function-level snippets (`void target_function()`), the same text the LLMs score.
- `scripts/rq5/analyze_juliet.py`: snippet + `#include "std_testcase.h"` (own declaration-only stub, `scripts/rq5/juliet_stub/`), analyzed with the project runners: cppcheck 2.13 (--enable=all --inconclusive), clang-tidy 22.1.2 (bugprone-*, cert-*, clang-analyzer-*), flawfinder. -> `results/v3/rq5/juliet_findings.jsonl`. 24/188 snippets do not parse with gcc (anonymised helper names `ident_N`, missing Juliet macros); mostly good samples; analyzers still ran on them.
- Detection rule (`scripts/rq5/complementarity.py`): analyzer = a finding matching the sample's CWE (null-pointer ids for CWE476, zerodiv/DivideZero/TaintedDiv for CWE369, array-bound/buffer ids for 121/122, format for 134, integer-overflow ids for 190; the id lists were fixed AFTER looking at which ids occur - generic ids like unusedFunction, constVariablePointer, DeprecatedOrUnsafeBufferHandling fire equally on good and bad and are not counted). LLM = verdict (score >= 0). Output `results/v3/rq5/complementarity.{txt,json}`.
- **Holdout (59 bad / 57 good):**

  | detector | recall | false alarms | CWE369 bad / good | CWE476 bad / good |
  |---|---|---|---|---|
  | cppcheck | 25/59 = 0.42 | 0/57 | 1/29, 0/28 | 24/30, 0/29 |
  | clang-tidy | 34/59 = 0.58 | 1/57 | 7/29, 0/28 | 27/30, 1/29 |
  | flawfinder | 0/59 | 0/57 | 0, 0 | 0, 0 |
  | any analyzer | 35/59 = 0.59 [0.47, 0.71] | 1/57 = 0.02 | 7/29, 0/28 | 28/30, 1/29 |
  | Qwen ft s42 / s43 / s44 | 0.56 / 0.64 / 0.76 | 0.33 / 0.40 / 0.42 | 29/29, 19-23/28 | 4-16/30, 0-1/29 |
  | Phi ft | 40/59 = 0.68 | 28/57 = 0.49 | 29/29, 24/28 | 11/30, 4/29 |
  | Qwen base / Phi base | 0.93 / 0.98 | 0.88 / 0.88 | flag nearly everything | |

  Overlap on the 59 bad samples (any analyzer vs Qwen ft s42): both 11, only analyzers 24, only LLM 22, neither 2; union recall 57/59 = 0.97 but union false alarms 20/57 = 0.35. At the analyzers' false-alarm level (<= 1 good sample flagged) the fine-tuned models reach recall 0.02-0.05.
- The 22 "LLM only" detections are all CWE369, where the fine-tuned models also flag 19-24 of the 28 good samples: at the verdict threshold this is not discrimination. The scores do rank within a CWE (Qwen ft AUROC CWE369 0.80 / 0.80 / 0.68, CWE476 0.83 / 0.92 / 0.85 over seeds), but the verdict threshold sits wrong for unseen CWEs (CWE369 almost all above 0, CWE476 almost all below 0) -> a calibration problem, not missing signal.
- **Dev Juliet, trained CWEs (121/122/134/190; 24 bad / 24 good):** Qwen ft s42 catches 23/24 with 0/24 false alarms (AUROC 0.99); cppcheck 1/24, clang-tidy 3/24 (0 false alarms); flawfinder 16/24 but 10/24 false alarms (flags the API, not the bug). Caveat: Juliet train/test near-duplicates make this optimistic.
- Reading: (1) analyzers are precise (about 2% false alarms) but narrow: on snippets they find null dereferences (28/30) and little else (div-by-zero 7/29, overflows ~0). (2) The fine-tuned LLM is strong exactly on defect classes it was trained on and analyzers miss (buffer / integer overflow), and weak at its default threshold on unseen classes. (3) So they are complementary by defect class, but a simple OR-combination pays with the LLM's false alarms (0.35 vs 0.02). Limits: snippets, not whole programs (analyzers lose inter-procedural context; same input as the LLM by design); n = 116 + 72; CWE id lists chosen post hoc.
- New files: `scripts/rq5/analyze_juliet.py`, `scripts/rq5/complementarity.py`, `scripts/rq5/juliet_stub/std_testcase.h`.

## Day 35 (cont., 2026-11-16) - RQ5 part B: cross-tool view on real code (dev, 596 windows)

- `scripts/rq5/real_code_view.py` -> `results/v3/rq5/real_code_view.{txt,json}`. No LLM-vs-analyzer recall here (labels are analyzer findings). AUROC = that group's violation windows against all 281 clean real windows; Qwen ft = mean of the 3 seeds (CI: bootstrap of the seed-mean score). "Flagged" = verdict (score >= 0); clean windows flagged: Qwen ft 0.21, Phi ft 0.27.
- **A. By labelling tool:** cppcheck (n=155, incl. the FreeRTOS set) 0.717 [0.68, 0.77], flagged 0.44; MISRA addon (n=155) 0.769 [0.73, 0.82], flagged 0.58; clang-tidy only n=5 in dev (0.83, not interpretable). Phi ft: 0.663 / 0.765. Base Qwen: 0.612 / 0.497.
- **B. By rule family (n >= 8), Qwen ft AUROC / flagged:** MISRA 21 standard library 0.955 / 0.97 (n=20); MISRA 15 control flow 0.850 / 0.77; MISRA 17 functions 0.838 / 0.60; knownConditionTrueFalse 0.836 / 0.75; variableScope 0.791; MISRA 20 preprocessor 0.789 / 0.62 (n=56); constVariablePointer 0.756; MISRA 11 0.743; constParameterPointer 0.738; MISRA 10 essential types 0.732 / 0.51; MISRA 12 expressions 0.652 / 0.23; MISRA 8 declarations 0.634 / 0.29; MISRA 7 literals 0.583 / 0.25 (n=8). Pattern: rules visible from tokens in the window (banned library functions, goto/return structure, #undef) are detected well; rules that need type or declaration context outside the 13 lines (essential types, declarations, literal suffixes, precedence) are detected poorly. Small n per family, wide CIs.
- **C. Tool agreement** (all three tools rerun on the dev files, findings inside the located window): violation windows with 1 / 2 / 3 tools reporting: AUROC 0.725 / 0.764 / 0.786 (n = 172 / 97 / 18), CIs overlap -> at most a weak trend. 28 violation windows have no rerun finding inside (not reproduced / window location).
- **D. Label noise in "clean":** 268 of 281 clean windows are clean for all three tools on the rerun; 13 contain a finding (11 MISRA addon, 2 clang-tidy). Qwen ft flags 0.38-0.46 of those 13 vs 0.19-0.21 of the pure clean ones; AUROC(clean-with-findings vs pure clean) 0.68 [0.54, 0.82] -> weak sign that some "false alarms" are real findings the labelling missed; n = 13. AUROC against pure clean only: 0.749 / 0.752 / 0.756 (vs 0.743 / 0.742 / 0.748 against all clean).
- RQ5 summary so far: complementary by defect class. Analyzers: precise, rule-complete on what they implement, blind to semantic bugs on snippets except null dereference. Fine-tuned LLM: finds trained semantic classes analyzers miss (Juliet buffer/integer overflow) and token-visible MISRA rules, but has ~20% false alarms on clean real code, is miscalibrated on unseen CWEs and weak on context-dependent MISRA rules. An OR-combination is not free; a sensible combination is analyzer first, LLM as a ranked second opinion.

## Day 35 (cont., 2026-11-16) - RQ5 extras: ranked combination, private-set view

- **Ranked combination (`scripts/rq5/ranked_combination.py`, `results/v3/rq5/ranked_combination.{txt,json}`):** a reviewer inspects analyzer-flagged samples first, then the unflagged rest by descending LLM score (ranking, no threshold). Bugs found after k inspections.
  Holdout (116 samples, 59 bugs; analyzers flag 36 = 35 bugs + 1 false alarm; 24 bugs left among 80 unflagged, base rate 0.30):

  | order | bugs@36 | @46 | @56 | @76 | avg precision |
  |---|---|---|---|---|---|
  | random (expected) | 18.3 | 23.4 | 28.5 | 38.7 | 0.51 |
  | analyzer only, rest random | 35 | 38.0 | 41.0 | 47.0 | |
  | Qwen ft only (s42 / s43 / s44) | 24 / 26 / 22 | 29 / 30 / 29 | 36 / 36 / 35 | 50 / 48 / 48 | 0.71 / 0.69 / 0.65 |
  | analyzer + Qwen ft | 35 | 43 / 42 / 40 | 49 / 48 / 46 | 57 / 57 / 57 | 0.95 / 0.95 / 0.92 |
  | analyzer + Phi ft | 35 | 41 | 44 | 56 | 0.92 |
  | analyzer + Qwen base | 35 | 39 | 41 | 46 | 0.86 |

  On the unflagged rest Qwen ft ranks with AUROC 0.88 / 0.87 / 0.77; 8 / 7 / 5 of its top 10 and 14 / 13 / 11 of its top 20 are bugs (base rate 0.30). Base models: AUROC 0.52-0.56 on the rest (no value as second opinion).
  Caveat: the rest is 22 CWE369 bugs + 2 CWE476 bugs vs 28 + 28 good; part of the ranking quality is "divide-by-zero code scores higher than null-pointer code" (within CWE369 alone the AUROC is 0.68-0.80).
  Dev Juliet (72 samples, 36 bugs; analyzers flag 33 = 23 bugs + 10 false alarms, mostly flawfinder): here Qwen ft alone is the best order (28 bugs in the first 33, AP 0.93) and analyzer-first is slightly worse (23, AP 0.90) because flawfinder's flags are imprecise; on the unflagged rest Qwen ft AUROC 0.90-0.93.
- Reading: used as a RANKING behind the analyzer, the fine-tuned model adds real value (holdout: +5 to +8 bugs in the next 10 inspections vs +3 expected at random; 57 of 59 bugs after 76 of 116 inspections vs 47 for analyzer-only). Used as a yes/no verdict it adds false alarms (part A). Fine-tuning is what makes the second opinion useful (base models rank the rest at chance).
- **Private set (`scripts/rq5/private_view.py`, output only in `private/results/rq5_private_view.txt`, aggregates):** verdict flags 0.04 of clean windows (Qwen ft) and only 0.03-0.18 of violation windows -> the verdict threshold is far too strict on this code although the ranking works (AUROC by labelling tool: MISRA addon 0.710 [0.66, 0.79] n=115; clang-tidy 0.787 [0.74, 0.87] n=34; cppcheck 0.858 n=12). By rule family: MISRA 17 0.902 (n=21), easily-swappable-parameters 0.921 (n=9), MISRA 2 0.739 (n=48), branch-clone 0.739 (n=25), MISRA 12 0.573 (n=9), MISRA 8 0.529 [0.36, 0.71] (n=15). Same weak families as on dev (MISRA 8, 12) and the same strong one (MISRA 17).
- Cross-cutting finding for the thesis: the verdict threshold (score >= 0) does not transfer: dev real code flags 0.21 of clean windows, private 0.04, unseen CWE369 nearly everything, unseen CWE476 nearly nothing. The score should be used as a ranking or with a threshold calibrated on the target code base.

## Day 35 (cont., 2026-11-16) - RQ2 started: template explanations (option 1)

- **Starting point:** all 19,854 v3 training records have placeholder explanations (`explanation_is_placeholder: true`). MISRA: only "misra violation (use --rule-texts=<file> ...)"; cppcheck / clang-tidy / flawfinder: the analyzer message; Juliet: "This code exhibits a pattern associated with CWEnnn."; CERT C: "Noncompliant Code Example". All adapters so far were trained with `--target-mode verdict`, so no fine-tuned model writes explanations.
- **Decision (user, 16 Nov): option 1** = template explanations from rule description + analyzer message + flagged line; no larger model involved. Alternatives not taken: explanations written by a larger LLM; templates rephrased by a larger LLM.
- **Rule descriptions (`scripts/rq2/rule_texts.py`):** our own one-line paraphrases for 79 MISRA C:2012 rules (all rules in train/val/test/dev), 6 CERT C rules, 6 CWEs and the Juliet variants (by file-name keyword: CWE129/131/135/193/805/806, type_overrun, sizeof, src/dest; add/inc/multiply/square). Official MISRA texts are NOT used (copyright). Written by Claude (LLM) from knowledge of the standard -> should be checked against the standard by someone with access before they go into the thesis appendix.
- **Builder (`scripts/rq2/build_explanations.py`) -> `data/rq2/{train,val}_expl.jsonl`, `data/rq2/dev_reference.jsonl`:**
  MISRA "MISRA C:2012 Rule 10.4: <paraphrase>. Flagged line: `<line>`"; other tools "<analyzer message> (<tool> check <id>). Flagged line: `<line>`"; CERT "CERT C <id>: <paraphrase>."; Juliet "CWE-190 (integer overflow): <variant sentence>."; clean "No violation found in this code.". Verdict fields unchanged.
  Flagged line = text at `metadata.line` in the pinned repo checkout, quoted only if it occurs in the window: train 5,617 of 5,698 real violations (80 blank after comment stripping, 1 not in window); val 704 / 708; dev 313 / 315. Mean explanation length 150 characters (max 395).
  Known limits: Juliet explanations are per variant, not per sample, and have no flagged line (the Juliet sources with their FLAW comments are not on Alex); some clang-tidy findings point at a line that is not the obvious culprit (as reported by the tool); the explanation carries no information beyond rule + location (+ the tool's message for non-MISRA findings).
- **Training:** new `--target-mode explain` in `src/train/qlora_train.py` (target JSON = has_violation, rule_id, explanation; no fixed_code). Otherwise the usual recipe. Job 5017013: `qwen7b_expl_v1_1ep` (Qwen, 1 epoch, seed 42, max_val 200, `--train-path data/rq2/train_expl.jsonl --val-path data/rq2/val_expl.jsonl`). This is a separate adapter; the verdict adapters stay the RQ1 models. To check: does the explanation target lower the verdict AUROC (the reason `verdict` mode was introduced)?
- **Generation:** `scripts/rq2/generate_explanations.py` + `scripts/slurm/explain.sbatch` (canonical review prompt, greedy, 400 new tokens, raw response stored). Submitted for base Qwen: dev real code (job 5017015 -> `results/v3/rq2/explanations_base_qwen.jsonl`) and the private set (job 5017016 -> `private/results/rq2/`).
- **Planned automatic metrics (before the human study):** verdict agreement, rule-id accuracy on detected violations, localisation (does the explanation name the flagged line?), plus the usual AUROC of the new adapter. Human study (blind A/B, 2-3 developers, 60-80 samples) must go out before 20 Dec.

## Day 35 (cont., 2026-11-16 evening) - RQ2: explanation adapter trained; repetition-penalty confound found

- **Training done:** `qwen7b_expl_v1_1ep` (job 5017013, 1 h 35 min, 4.3 s/step as for verdict mode). Eval loss 0.082 -> 0.029, still falling slowly at the end of the epoch (0.0290 / 0.0288 / 0.0288).
- **Detection is not diluted by the explanation target** (scores tag `ft_qwen_expl_v1`, paired bootstrap vs the verdict adapter `ft_qwen_v3_full1ep`, seed 42 both): dev real 0.754 vs 0.743, diff +0.011 [-0.009, +0.032]; holdout 0.699 vs 0.712, diff -0.013 [-0.069, +0.035]; private 0.762 vs 0.760, diff +0.002 [-0.029, +0.034]. Flag rate at score >= 0 on dev real: 0.50 of violations, 0.21 of clean (verdict adapter 0.51 / 0.22). One seed each.
- **Metrics script `scripts/rq2/explanation_metrics.py`:** detection as generated, rule id exact / rule family (MISRA ids normalised), "quote" (explanation contains the flagged line) and "mention" (explanation names an identifier that is on the flagged line and on no other window line; defined for 231 of 315 dev violations), Wilson CIs, exact McNemar. All rates over ALL labelled violations (a miss counts as wrong). Private set: rule metrics only (no source files -> no flagged line), aggregates in `private/results/rq2/`.
- **CONFOUND found:** the generated verdicts of the explain adapter disagreed with its own verdict-token score (generation "true" for 285 dev samples with score < 0, never the other way round). Cause: `Qwen2.5-Coder-7B-Instruct/generation_config.json` sets `repetition_penalty: 1.1` (also do_sample, top_k 20, top_p 0.8, temperature 0.7); `model.generate(do_sample=False)` still applies the penalty. It lowers every token that already occurs in the prompt: "false" (in the system prompt) and all code tokens. Phi-4-mini's config has no penalty. Not a padding effect (unpadded rows disagree as well).
  - First RQ2 run WITH the penalty (kept as `*.rp11.*`; do not report): dev real, base Qwen vs explain adapter: detected 0.689 vs 0.949, false alarms on clean 0.637 vs 0.715 (!), rule exact 1/315 vs 61/315, family 8 vs 103, quote 1/313 vs 123/313, mention 25/231 vs 103/231. Private: detected 0.671 vs 0.752, false alarms 0.402 vs 0.339, rule exact 9/161 vs 20/161.
  - Fix: `generate_explanations.py --repetition-penalty` (default 1.0 = off). Rerun submitted for both tags, dev real + private: jobs 5018194-5018197.
  - **Affects RQ3 too:** `scripts/rq3/generate_fixes.py` never set the penalty, so ALL Qwen fix generations (base, r1, 3-epoch, r2, and the sampled training candidates, which also used top_k 20 from the config) ran with penalty 1.1, Phi with none. A fix has to copy most of the window, which the penalty discourages. Comparisons between Qwen variants are under equal conditions and stay valid; the absolute Qwen rates may be too low and Qwen vs Phi was not on equal settings (Qwen won anyway). `run_baseline_eval.generate_verdict` has the same issue (not used for v3 numbers; AUROC scores come from logits and are unaffected). Decision pending: rerun the RQ3 dev generations with penalty 1.0 (cheap to generate and verify, but v2 passes would need a new review).

## Day 35 (cont., 2026-11-16 night) - RQ2 first clean result (repetition penalty off)

- Reruns 5018194-5018197 with `--repetition-penalty 1.0`. Check: generated verdict of the explain adapter now equals (score >= 0) for 593 / 596 dev real samples (before: 311 / 596). All answers parse as JSON.
- **Dev real code (315 violations, 281 clean), base Qwen vs `ft_qwen_expl_v1`** (`results/v3/rq2/explanation_metrics_base_qwen_vs_ft_qwen_expl_v1.txt`); rates over ALL violations, Wilson 95%:

  | | base Qwen | explain adapter | McNemar (only ft vs only base) |
  |---|---|---|---|
  | violation detected (generated verdict) | 93 = 0.295 [0.248, 0.348] | 159 = 0.505 [0.450, 0.560] | 107 vs 41, p < 0.0001 |
  | false alarms on clean | 68/281 = 0.242 | 57/281 = 0.203 | |
  | rule id exact | 0 = 0.000 | 52 = 0.165 [0.128, 0.210] | 52 vs 0 |
  | rule family (MISRA chapter / check) | 4 = 0.013 | 70 = 0.222 [0.180, 0.271] | 68 vs 2 |
  | quotes the flagged line (n=313) | 0 | 77 = 0.246 [0.202, 0.297] | 77 vs 0 |
  | mentions a flagged-line-only identifier (n=231) | 8 = 0.035 | 56 = 0.242 [0.192, 0.302] | 56 vs 8 |
  | given detected: rule exact / family / quote | 0.000 / 0.043 / 0.000 (n=93) | 0.327 / 0.440 / 0.484 (n=159) | |

- **Private set (161 violations, 127 clean; aggregates):** detected 40 = 0.248 vs 22 = 0.137 (15 vs 33, p = 0.013: the adapter's threshold is too strict on this code, as in RQ5); false alarms 17/127 vs 1/127; rule exact 0 vs 13 = 0.081 [0.048, 0.133]; family 0 vs 16; given detected: exact 0.59, family 0.73 (n=22).
- Reading: the base model's explanations are fluent but essentially never name the right rule or the flagged line. After fine-tuning on template explanations, a detected violation comes with the right rule in a third of the cases and the right line in about half (dev); on unseen industrial code the adapter rarely speaks, but when it does the rule is right in 13 / 22. The ceiling is detection: half of the dev violations are not flagged at all. "Quote" favours the template format by construction; "mention" is the format-neutral localisation measure (0.035 -> 0.242).
- Open: all metrics are automatic and reward agreement with the analyzer label; usefulness for a developer needs the human study (before 20 Dec). One seed. Phi not yet trained in explain mode.
- RQ3 reruns with penalty 1.0 (user agreed): jobs 5018251 (`base_qwen_rp1`), 5018252 (`ft_qwen_fix_v1_rp1`); `generate_fixes.py --repetition-penalty` added (default = inherit, as in all earlier runs).

## Day 35 (cont., 2026-11-16 night) - RQ3 rerun without repetition penalty; one label corrected

- Jobs 5018251 / 5018252: same 300 dev cases, greedy, `--repetition-penalty 1.0`, tags `base_qwen_rp1`, `ft_qwen_fix_v1_rp1` (adapter `qwen7b_fix_v1_1ep` unchanged). Verified with `verify_fixes.py`.
- Review 6 (`results/v3/rq3/manual_review_rp1/`, LLM-labelled by Claude, not blind): 64 v2 passes; 49 identical to already reviewed patches (labels reused), 13 distinct new patches labelled (15 items).
- **Label correction:** the patch for `ETH_LAN91C111.c:1115:bugprone-switch-missing-default-case` (adds `default: return ARM_DRIVER_ERROR_UNSUPPORTED;`) had been labelled C in review 1 (R41) but B in review 3 (R24) and review 4 (R15). Checked: `ARM_ETH_PHY_DUPLEX_Msk` is a single bit and HALF/FULL are exhaustive, so the new default is unreachable -> C. Effect: r1 adapter 28 -> 29 correct, 3-epoch 28 -> 29; base (14) and r2 (29) unchanged. (The old label files are left as they were; the corrected counts are computed in this entry.) This is direct evidence of LLM-label inconsistency (1 of 167 distinct reviewed patches had conflicting labels).

  | 300 dev cases | base Qwen, penalty 1.1 | base Qwen, penalty off | r1 adapter, penalty 1.1 | r1 adapter, penalty off |
  |---|---|---|---|---|
  | no change | 87 | 133 | 61 | 115 |
  | syntax broken | 58 | 41 | 8 | 10 |
  | v2 pass | 21 | 24 | 48 | 40 |
  | **v2 pass and judged correct** | 14 = 0.047 [0.028, 0.077] | **18 = 0.060 [0.038, 0.093]** | 29 = 0.097 [0.068, 0.135] | **25 = 0.083 [0.057, 0.120]** |
  | precision of a v2 pass | 0.67 | 0.75 | 0.60 | 0.63 |

- Paired (exact McNemar, correct fixes): adapter vs base, penalty off: both 16, 9 vs 2, **p = 0.065**; with penalty 1.1 (corrected label): 17 vs 2, p = 0.0007. Penalty off vs 1.1: base 6 vs 2 (p = 0.29), adapter 4 vs 8 (p = 0.39). 3 epochs vs 1 epoch 6 vs 6, r2 vs r1 6 vs 6 (unchanged conclusions).
- Reading: without the penalty both models copy the window unchanged much more often (base 87 -> 133, adapter 61 -> 115) and break syntax less often; the penalty acts as a push to change something. The decoding setting does not change either model's rate significantly on its own, but it narrows the gap: base goes up (14 -> 18), the adapter down (29 -> 25), and the adapter's advantage is no longer significant at 5% (8.3% vs 6.0%, p = 0.065). The adapter's training candidates were sampled WITH the penalty (and top_k 20), so its training data matches the old setting.
- Consequence for the thesis: "self-training doubles the correct-fix rate" holds under the model's default decoding only; under penalty-free greedy decoding the gain is 1.4x and not significant with n = 300. Report both as a sensitivity analysis. Open decision: which decoding is the primary setting (penalty off is the clean one and equal to Phi's); whether to regenerate training candidates without the penalty and retrain (a third fix-training run).

## Day 36 (2026-11-17) - supervisor meeting; model-size scaling curve (zero-shot + LoRA at 14B)

**Meeting (supervision, ~25 min, from an auto-transcript; details may be wrong).** Supervisor's plan:
(1) zero-shot scaling curve over model sizes (7B ... 70B) and families, frontier models as a reference/ceiling;
(2) LoRA at several sizes, starting at 7B (local deployment), plot AUROC vs size with and without training;
(3) if LoRA is not enough: synthetic data / full fine-tuning (decide after the two plots);
(4) ensemble idea: do the token-bag and the LLM make different mistakes (voting / routing on disagreement);
(5) cluster violation types; historical quality reports (problem found / fix applied) as labels, if the company has them;
(6) fixes: manual checking is unavoidable (self or a team expert); improve via few-shot examples, retrieval of similar
fixed pairs, fine-tuning + retrieval; larger models may help fixing more than detection. Compute: new setup up to 70B;
partner company may offer compute (unresolved). He asked for a ceiling / normalized score (no reference for "good").
Points where the meeting's picture differs from the project (to correct in the reply): Phi base is ~0.55 on dev real,
not 0.4; Qwen ft is 0.744 (3-seed mean), "0.79" is not a v3 number; the holdout is two Juliet CWEs (369, 476), not two
MISRA rules; the data has no violating/clean fix pairs (v3 `fixed_code` empty; the fix adapter uses verifier-filtered
self-generated fixes) and no explanations (ours are templates); the proposed fix evaluation (splice, compile, recheck,
delete-line control) already exists. Likely reason the bag is strong: the labels come from token-matching analyzers
(e.g. MISRA 21 std-library rules reach 0.955). Open questions for the supervisor: definition of the ceiling (frontier
models vs human-labelled subset; label noise ~5% of clean windows caps AUROC below 1); paid frontier APIs (only public
data may go out, never `private/`); is "up to 70B" Alex or another server; garbled "chart for three years" request;
LoRA vs full fine-tuning for fixes; historical reports and partner compute.

**Zero-shot scaling curve** (Qwen2.5-Coder-{0.5,1.5,3,14,32}B-Instruct, untrained, 4-bit NF4, same prompt and
logit scoring as all v3 numbers; tags `base_qwencoder_{0_5b,1_5b,3b,14b,32b}`; jobs 5022183-5022187, 3-7 min each;
7B point = `base_qwen_v3`). AUROC [95% CI]:

| size | dev real (596) | holdout (116) | private (288) |
|---|---|---|---|
| 0.5B | 0.469 [0.424, 0.515] | 0.519 [0.416, 0.620] | 0.455 [0.388, 0.519] |
| 1.5B | 0.503 [0.455, 0.550] | 0.673 [0.574, 0.765] | 0.417 [0.353, 0.479] |
| 3B | 0.555 [0.506, 0.600] | 0.746 [0.657, 0.831] | 0.651 [0.588, 0.712] |
| 7B | 0.553 [0.505, 0.599] | 0.705 [0.605, 0.794] | 0.659 [0.595, 0.724] |
| 14B | 0.533 [0.486, 0.578] | 0.858 [0.788, 0.922] | 0.516 [0.449, 0.587] |
| 32B | 0.571 [0.524, 0.616] | 0.835 [0.759, 0.903] | 0.624 [0.556, 0.694] |

Paired (dev real, vs 7B base): 1.5B -0.050 [-0.095, -0.007]; 3B +0.002; 14B -0.020 [-0.054, +0.014];
32B +0.018 [-0.024, +0.058]. Holdout vs 7B base: 14B +0.153 [+0.058, +0.253]; 32B +0.129 [+0.045, +0.218].
7B ft (s42) vs 32B base on dev real: +0.172 [+0.112, +0.232].
Reading: on real code (MISRA / analyzer labels) zero-shot quality is flat from 3B to 32B (~0.55); on the Juliet
holdout (null deref, div by zero) it rises strongly with size. Pre-training gives general bug knowledge, not MISRA.

**LoRA at 14B** (`qwencoder14b_v3_full1ep`, unchanged recipe: 4-bit NF4, r16, LR 2e-4, 1 epoch, verdict, seed 42,
max_val 200, save every 100 steps). Jobs 5022286 (stopped at step ~900 by the 2 h limit, as planned) + 5022287
(resumed from checkpoint-800, finished 1,241 steps); 7.2 s/step on A100-40GB; final eval loss 0.0453 (7B: 0.0486).
The `_thread.RLock ... _recursion_count` traceback at the end is a harmless shutdown message after the adapter save.
Scored as `ft_qwencoder14b_v3` (job 5024985):

| | dev real | holdout | private |
|---|---|---|---|
| 14B base | 0.533 | 0.858 | 0.516 |
| 14B ft | 0.749 [0.709, 0.788] | 0.762 [0.671, 0.843] | 0.686 [0.622, 0.747] |
| 7B ft s42 / 3-seed mean | 0.743 / 0.744 | 0.712 / 0.705 | 0.760 / 0.737 |

Paired: 14B ft vs 14B base: real +0.216 [+0.156, +0.275], holdout -0.096 [-0.192, -0.002], private +0.170
[+0.077, +0.257]. 14B ft vs 7B ft s42: real +0.006 [-0.018, +0.028], holdout +0.050 [-0.006, +0.105]; private vs
seeds 42 / 43 / 44: -0.074 [-0.120, -0.030] / -0.015 [-0.060, +0.029] / -0.065 [-0.105, -0.025].
Reading: the fine-tuning lift is the same at 14B as at 7B; after training 14B = 7B on real code and is not better on
private (one 14B seed; the 7B seeds spread 0.06 on private). Training costs the 14B part of its zero-shot holdout
advantage (0.858 -> 0.762), whereas at 7B the holdout was unchanged. For the supervisor's plot 2: the curve is flat,
training (not size) is what lifts MISRA detection, and 7B is sufficient for local deployment.
Decision (17 Nov): skip the 32B LoRA (~6 h; unlikely to change the conclusion); add a 70B-class zero-shot point
(Qwen2.5-72B-Instruct).

Housekeeping: models downloaded to `hf_cache` (Qwen2.5-Coder 0.5/1.5/3/14/32B; 72B started). The first download
attempt was aborted; its 26 GB of `.incomplete` blobs were deleted. `scripts/rq5/bag_llm_ensemble.py` (bag + LLM
rank-average ensemble, error overlap) was created but never run; it imports scikit-learn, which is not in the venv.

## Day 36 (cont., 2026-11-17 night) - 70B-class zero-shot point (Qwen2.5-72B-Instruct)

- Qwen2.5-72B-Instruct (general instruct model; there is no 72B Coder), untrained, 4-bit NF4, same prompt and logit
  scoring; tag `base_qwen72b`; job 5025040 on 2x A100-40GB (`--gres=gpu:a100:2`, device_map auto), 13.5 min.
- AUROC: dev real 0.564 [0.517, 0.611], holdout 0.885 [0.819, 0.937], private 0.566 [0.500, 0.636].
- Paired (72B base minus X), dev real / holdout / private:
  - vs 7B base: +0.011 [-0.029, +0.050] / +0.180 [+0.101, +0.271] / -0.093 [-0.157, -0.029]
  - vs 32B Coder base: -0.007 [-0.040, +0.027] / +0.050 [-0.022, +0.124] / -0.058 [-0.111, -0.006]
  - vs 7B ft s42: -0.179 [-0.236, -0.120] / +0.173 [+0.057, +0.294] / -0.194 [-0.287, -0.102]
  - vs 14B ft: -0.185 [-0.245, -0.122] / +0.123 [+0.018, +0.235] / -0.119 [-0.221, -0.017]
- Reading: the zero-shot curve stays flat on real code up to 72B (~0.56) and the private set does not improve with
  size either (72B 0.566, below 7B base 0.659); the Juliet holdout keeps rising (0.705 at 7B -> 0.885 at 72B) and the
  72B base beats every fine-tuned adapter there. The fine-tuned 7B beats the untrained 72B by ~0.18 on real code and
  ~0.19 on private. Conclusion for the supervisor: untrained models of any size we can run do not detect MISRA/analyzer
  violations; small fine-tuned models do. Caveat: 72B is a general (non-coder) model, so family and size are mixed at
  this point.

## Day 37 (2026-11-18) - second family at two sizes: Phi-4 14B (zero-shot + LoRA)

- User's choice (17 Nov): use Phi as the second family (Phi-4-mini 3.8B already done; Phi-4 14B = `microsoft/phi-4`).
  Caveat: Phi-4 14B is a different release with different training data, not just a larger Phi-4-mini, so size and
  training data are mixed within the family. Phi-3.5-MoE (42B total / 6.6B active) not used (not size-comparable).
- Zero-shot: tag `base_phi4_14b` (job 5027438, 4.5 min). LoRA: `phi4_14b_v3_full1ep`, unchanged recipe (4-bit NF4, r16,
  LR 2e-4, 1 epoch, verdict, seed 42, max_val 200), job 5027439, 4.7 s/step, finished in one 2 h chunk (1:42); the
  chained second chunk 5027440 was cancelled before it started. Final eval loss 0.0600 (Phi-4-mini v3: see Day 32;
  Qwen 14B 0.0453). Scored as `ft_phi4_14b_v3` (job 5028111).

| AUROC [95% CI] | dev real (596) | holdout (116) | private (288) |
|---|---|---|---|
| Phi-4-mini base | 0.547 [0.500, 0.592] | 0.708 [0.606, 0.797] | 0.529 [0.463, 0.596] |
| Phi-4 14B base | 0.541 [0.493, 0.588] | 0.797 [0.705, 0.871] | 0.534 [0.467, 0.600] |
| Phi-4-mini ft | 0.718 [0.675, 0.759] | 0.640 [0.538, 0.733] | 0.652 [0.585, 0.714] |
| **Phi-4 14B ft** | **0.768 [0.730, 0.807]** | 0.717 [0.618, 0.807] | 0.702 [0.642, 0.762] |

- Paired (A minus B), dev real / holdout / private:
  - Phi-4 14B base vs Phi-4-mini base: -0.005 [-0.044, +0.033] / +0.089 [+0.001, +0.179] / +0.004 [-0.056, +0.066]
  - Phi-4 14B base vs Qwen-Coder 14B base: +0.008 [-0.032, +0.044] / -0.061 [-0.154, +0.027] / +0.018 [-0.051, +0.085]
  - Phi-4 14B ft vs its base: +0.226 [+0.174, +0.281] / -0.080 [-0.197, +0.042] / +0.168 [+0.085, +0.247]
  - Phi-4 14B ft vs Phi-4-mini ft: +0.050 [+0.023, +0.077] / +0.077 [+0.007, +0.148] / +0.051 [+0.003, +0.097]
  - Phi-4 14B ft vs Qwen-Coder 14B ft: +0.019 [-0.005, +0.044] / -0.045 [-0.105, +0.010] / +0.017 [-0.026, +0.060]
  - Phi-4 14B ft vs Qwen-Coder 7B ft s42: +0.025 [+0.003, +0.047] / +0.005 [-0.061, +0.071] / -0.058 [-0.105, -0.014]
    (private: the 7B seeds are 0.760 / 0.700 / 0.751, mean 0.737; Phi-4 14B ft 0.702 is inside that seed range)
- Reading:
  - Zero-shot, the Phi family repeats the Qwen pattern: size does not help on real or private code, only on the Juliet
    holdout. "Untrained models do not detect MISRA/analyzer violations" now holds for two families, 0.5B-72B.
  - The fine-tuning lift is about the same in all four trained models (+0.17 to +0.23 on real code).
  - Within Phi, the 14B adapter is significantly better than the 3.8B adapter on all three sets (+0.05 to +0.08);
    within Qwen, 14B ft = 7B ft. Phi-4 14B ft has the best dev-real AUROC so far (0.768), +0.025 over Qwen 7B ft
    (CI just above 0), but it is not better on private code. Phi-4-mini (3.8B) appears to be below a capacity/quality
    threshold that 7B Qwen already passes; above ~7B, size adds little.
  - One seed for each 14B adapter.
- Plot 2 now: two families x two sizes, with and without training (Qwen 7B/14B, Phi 3.8B/14B), plus the Qwen
  zero-shot curve 0.5B-72B.

## Day 37 (cont., 2026-11-18) - bag + LLM ensemble (supervisor item 6); model-size figure

**Ensemble / error overlap** (`scripts/rq5/bag_llm_ensemble.py`; sklearn import replaced by a rank AUROC, sklearn is
not in the venv). Untuned: ensemble = mean of the two within-set rank percentiles (equal weights); error overlap at a
matched flag budget (top-k, k = number of violations). Bag private scores are not on Alex -> dev and holdout only.

| | bag | LLM | ensemble | ens - LLM | errors bag / LLM / both | LLM right when they disagree |
|---|---|---|---|---|---|---|
| dev real, Qwen 7B ft s42 | 0.654 | 0.743 | 0.725 | -0.018 [-0.040, +0.003] | 228 / 196 / 120 | 108 of 184 |
| dev real, Qwen 7B ft 3 seeds | 0.654 | 0.754 | 0.726 | -0.027 [-0.048, -0.007] | 228 / 182 / 119 | 109 of 172 |
| dev real, Phi-4 14B ft | 0.654 | 0.768 | 0.738 | -0.030 [-0.051, -0.009] | 228 / 182 / 117 | 111 of 176 |
| holdout, Qwen 7B ft 3 seeds | 0.622 | 0.720 | 0.702 | -0.018 [-0.071, +0.034] | 46 / 40 / 31 | 15 of 24 |
| dev Juliet, Qwen 7B ft 3 seeds | 0.847 | 0.927 | 0.923 | -0.004 [-0.050, +0.049] | 18 / 12 / 8 | 10 of 14 |

- Rank correlation bag vs LLM 0.55-0.70. About two thirds of the LLM's errors are also bag errors (dev real 119/182).
- Agreement as a confidence signal is weak: accuracy where both agree 0.72 vs LLM alone 0.70; on disagreements the
  LLM is still right 63% of the time, so "route disagreements to the LLM" = LLM alone.
- Oracle (either right) 0.80 vs LLM 0.70: there is some complementary signal in principle, but no untuned combination
  extracts it; an equal-weight ensemble is significantly WORSE than the LLM alone on real code.
- Reading for the supervisor: the bag mostly captures a subset of what the LLM already captures (lexical cues of
  token-matching analyzer rules); voting/routing with the bag does not help. A weighted/learned combination would need
  val-set scores for both (not available) and is not pursued.

**Figure** `scripts/plots/model_size_plot.py` -> `results/v3/figures/model_size_auroc.{png,pdf,csv}` (CSV = numbers
behind the figure). Three panels (dev real, holdout, private), x = parameters (log), y = AUROC with 95% bootstrap CIs;
Qwen blue circles, Phi orange diamonds; hollow/dashed = untrained, filled/solid = fine-tuned seed 42; extra Qwen 7B
seeds as small dots; 72B (general Qwen2.5) as a square; token-bag and chance as reference lines (bag private 0.627 is
the Colab v3 number from the results table). AUROCs are recomputed from the score files and match the logbook values.
Private panel = aggregate AUROCs only.

## Day 38 (2026-11-18/19) - notebooks; training-data composition; rare-rule oversampling experiment set up

**Workflow.** Jupyter in VS Code on the login node (ipykernel + matplotlib installed into the thesis venv with
`/apps/uv/0.11.4/uv pip install`). Notebooks: `notebooks/01_explore_scores.ipynb` (score files, AUROC, paired bootstrap,
training-data charts), `02_train_and_monitor.ipynb` (submit/monitor/score jobs), `03_oversampling_experiment.ipynb`.
Note: the training script default is 2 epochs; the recipe passes `--epochs 1` explicitly.

**Training-data composition (v3 train, 19,854 windows).**
- Juliet 8,443 (4,224 violation / 4,219 clean); real code 11,411 (5,718 violation / 5,693 clean). Violation vs clean is
  ~50/50 in every repository (share clean 0.41-0.57).
- Real violations: MISRA addon 4,718 (72 rules), other tools 980 (cppcheck, clang-tidy, flawfinder), CERT-C 20.
- Rules are NOT balanced: 15.5 = 455, 10.4 = 429, 17.8 = 427 ... many rules < 10 examples; 123 real rule ids in total.
  Clean windows carry no rule (no finding at all), so per-rule clean counts do not exist.
- Input = system prompt + code only; rule_id is part of the target (verdict mode: has_violation + rule_id). AUROC uses
  only the verdict token.
- The per-rule cap (`--rule-cap`) only exists in the real85 run, which also changed size (9k) and real share (85%):
  the effect of rule balancing alone has never been tested.
- Per-family dev AUROC vs training count is only partly in line (R7 102 -> 0.583, R8 107 -> 0.634, R12 213 -> 0.652;
  but R10 640 -> 0.732 and R21 354 -> 0.955); dev groups are small (8-26). Imbalance as a cause is NOT established.

**Oversampling experiment (decided with the user: aim = better AUROC; cap rejected because it removes frequent-rule
data that dominates the test sets).** `scripts/balance/oversample_rules.py --target 60 --max-repeat 4 --seed 42`:
real-code rules below 60 examples repeated to min(60, 4x n); same number of extra real clean windows added.
19,854 -> 23,302 rows (+1,724 / +1,724), 96 of 123 rules oversampled, Juliet unchanged ->
`data/splits_v3/train_os60x4.jsonl`. Recipe unchanged (Qwen 7B, QLoRA, r16, LR 2e-4, 1 ep, verdict, seed 42, max_val 200),
`--train-path` passed as an extra arg (overrides the sbatch default). Run `qwen7b_v3_os60x4`, tag `ft_qwen_v3_os60x4`,
job 5030512 (2:30 h), pending: cluster downtime until 20 Nov 00:00. Two early score jobs (5030514, 5030770) submitted
by mistake before training -> to be cancelled. Comparison planned vs `ft_qwen_v3_full1ep`: dev real, dev rare rules
(violations of oversampled rules vs all clean), holdout, private. Caution: seed 42 vs 43 already differ by -0.060 on
private (paired CI excludes 0) -> private differences between single runs are not reliable.
If oversampling helps rare rules: next step could be analyzer-verified violation injection into real train windows.

## Day 39 (2026-11-20) - oversampling result (`ft_qwen_v3_os60x4`)
Training job 5030512 (1:51 h, A100, 23,302 train / 200 val, 1,457 steps), scoring job 5035749. Duplicate train/score
jobs (5035758, 5035759, 5035773) cancelled before they ran. Single seed (42).

AUROC [95% CI]: dev real 0.781 [0.746, 0.817], holdout 0.788 [0.702, 0.869], private 0.750 [0.689, 0.808].
Paired difference oversampled - baseline (dev rare = 129 dev violations of rules with < 60 train examples + all clean):

| vs | dev real | dev rare | holdout | private |
|---|---|---|---|---|
| full1ep s42 (same seed) | +0.038 [+0.013, +0.061] | +0.058 [+0.027, +0.090] | +0.076 [+0.032, +0.122] | -0.010 [-0.052, +0.032] |
| full1ep s43 | +0.038 [+0.014, +0.061] | +0.065 [+0.036, +0.094] | +0.065 [+0.022, +0.109] | +0.049 [+0.007, +0.093] |
| full1ep s44 | +0.033 [+0.008, +0.058] | +0.048 [+0.017, +0.077] | +0.109 [+0.057, +0.173] | -0.001 [-0.043, +0.042] |

- Dev real gain (+0.03 to +0.04) is ~10x the seed sd (0.003) and significant against all three baseline seeds; the gain
  is larger on rare rules, as expected. Best dev-real AUROC so far (Phi-4 14B ft 0.768).
- Private: no gain (same as baseline seeds within their spread).
- Unexpected: holdout (Juliet only, Juliet training data unchanged) also +0.07 to +0.11. Possible reasons: the run is
  ~17% longer (more steps) and has more real clean windows; oversampling is not isolated from "more training".
- Open: (1) seeds 43/44 for the oversampled recipe; (2) control run with the same number of extra steps but no
  oversampling (e.g. random extra real windows) to separate "rare-rule balance" from "more data/steps".

## Day 40 (2026-11-21) - control run: balancing vs "more data" (`ft_qwen_v3_rand1724`)
`oversample_rules.py --mode random`: same +1,724 violations / +1,724 clean (identical clean extras), but the extra
violations drawn at random from all real violations (rule imbalance kept: 15.5 455 -> 600). 23,302 rows, 1,457 steps.
Run `qwen7b_v3_rand1724` (job 5035929, 1:50 h), scoring job 5039936. Note: all extra rows in both runs are repeats of
existing training windows (no new data) -> both runs = ~17% more training on real code.

| paired difference [95% CI] | dev real | dev rare | holdout | private |
|---|---|---|---|---|
| control - baseline s42 ("more real-code training") | +0.032 [+0.012, +0.053] | +0.037 [+0.008, +0.066] | +0.041 [-0.003, +0.084] | -0.029 [-0.064, +0.006] |
| oversampled - control (BALANCING) | +0.006 [-0.014, +0.024] | +0.021 [-0.004, +0.045] | +0.035 [-0.007, +0.082] | +0.019 [-0.007, +0.047] |
| oversampled - baseline (total) | +0.038 [+0.013, +0.061] | +0.058 [+0.027, +0.090] | +0.076 [+0.032, +0.122] | -0.010 [-0.052, +0.032] |

Control AUROC: dev real 0.775, dev rare 0.743, holdout 0.753, private 0.731.
- Most of the dev-real gain (+0.032 of +0.038) comes from the extra repeated real-code examples, NOT from balancing.
- Balancing alone: small positive point estimates everywhere (largest on rare rules +0.021 and holdout), none significant.
- Reading: the 1-epoch main recipe may be under-trained on real code. Single seed for both new runs.

## Day 40 (cont., 2026-11-21) - real code x2 (`ft_qwen_v3_real2x`)
`oversample_rules.py --mode real-repeat --real-factor 2`: every real window twice, Juliet once (31,265 rows, 1,955 steps;
real share 73% vs 57% in the base split). Run `qwen7b_v3_real2x` (job 5039965, 2:25 h), scoring job 5040347.
Final eval_loss 0.0465. AUROC: dev real 0.750, holdout 0.585, private 0.731 [0.673, 0.790].

Curve (dev real / holdout / private): x1 baseline 0.743 / 0.712 / 0.760; x1.17 control 0.775 / 0.753 / 0.731;
x1.17 rare-oversampled 0.781 / 0.788 / 0.750; x2 0.750 / 0.585 / 0.731.
Paired: x2 - baseline: dev real +0.007 [-0.017, +0.031], holdout -0.127 [-0.186, -0.076], private -0.030 [-0.076, +0.019].
x2 - control: dev real -0.025 [-0.045, -0.006], holdout -0.169 [-0.218, -0.121], private -0.001.
x2 - oversampled: dev real -0.030 [-0.058, -0.006], dev rare -0.034 [-0.065, -0.003], holdout -0.204 [-0.270, -0.142].
- More real-code repetition does NOT keep helping: x2 loses the dev-real gain and drops strongly on the Juliet holdout
  (same direction as real85 / R8: a higher real share lowers the Juliet-only holdout).
- Inverted U: a small amount of extra real-code training (x1.17) helps, x2 is too much. Single seeds; part of the
  x1.17 gain could be seed luck -> seeds for os60x4 and control are the next check.
- Best recipe so far: os60x4 (rare-rule oversampling), dev real 0.781, holdout 0.788, private 0.750.

## Day 40 (cont., 2026-11-21) - oversampled recipe, seeds 43/44 (`ft_qwen_v3_os60x4_s43/_s44`)
Same `train_os60x4.jsonl` (23,302), only `--seed` changed. Train jobs 5040375 / 5040376 (1:49 / 1:50 h), score jobs
5041344 / 5041345.

| | seed 42 | seed 43 | seed 44 | mean | sd |
|---|---|---|---|---|---|
| oversampled, dev real | 0.781 | 0.764 | 0.764 | 0.770 | 0.009 |
| oversampled, holdout | 0.788 | 0.646 | 0.723 | 0.719 | 0.071 |
| oversampled, private | 0.750 | 0.703 | 0.680 | 0.711 | 0.036 |
| baseline, dev real | 0.743 | 0.742 | 0.748 | 0.744 | 0.003 |
| baseline, holdout | 0.712 | 0.723 | 0.679 | 0.705 | 0.023 |
| baseline, private | 0.760 | 0.700 | 0.751 | 0.737 | 0.032 |

Mean of 3 oversampled - mean of 3 baseline (paired bootstrap, per resample the 3 AUROCs averaged per side):
dev real **+0.025 [+0.011, +0.041]**, holdout +0.014 [-0.011, +0.039], private -0.026 [-0.056, +0.002].
- The dev-real gain is robust over seeds (every oversampled seed > every baseline seed), but smaller than seed 42
  suggested (+0.025, not +0.038): seed 42 was the lucky one. Holdout gain was seed luck (sd 0.071).
- No transfer to the private industrial code: -0.026, CI just touches 0. The gain is in-distribution (dev shares
  repositories with train, file-grouped split); repeating training windows does not help on unseen code bases.
- Balancing vs more data still not separated: control (1 seed) 0.775 is within the oversampled seed range.
- Decision pending (user): keep the original recipe as the main one and report oversampling as an ablation
  (recommended, because private does not improve), or switch.

## Day 40 (cont., 2026-11-21) - 3-seed score ensembles; Phi-4 14B + oversampling submitted
**Seed ensemble** (mean of the 3 seeds' scores per window, no new training; CPU). Files `scores_ens3_ft_qwen_v3_os60x4_*`
and `scores_ens3_ft_qwen_v3_full1ep_*` in `results/v3/` (private in `private/results/`).
- Oversampled ensemble: dev real 0.783 [0.749, 0.820], holdout 0.739 [0.642, 0.826], private 0.728 [0.665, 0.790].
- Baseline ensemble: dev real 0.755, holdout 0.722, private 0.753.
- Paired, ens os - ens baseline: dev real +0.027 [+0.012, +0.044], holdout +0.017 [-0.011, +0.043], private -0.025
  [-0.056, +0.006]. Ens os - single os s42: dev real +0.002 (n.s.), holdout -0.049 [-0.080, -0.024] (s42 was the lucky
  holdout seed), private -0.022. Ens os - Phi-4 14B ft: dev real +0.015 [-0.009, +0.040] (n.s.).
- Ensembling adds ~+0.011-0.013 over the mean single seed for both recipes; the private picture is unchanged
  (oversampling still slightly below baseline there).
**Submitted:** Phi-4 14B + oversampling, run `phi4_14b_v3_os60x4` (train job 5041481, 2:30 h, same recipe + `--train-path
data/splits_v3/train_os60x4.jsonl`), scoring `ft_phi4_14b_v3_os60x4` (job 5041482, `--dependency=afterok`).
Job ids in `~/jobs/phi4_14b_v3_os60x4.{train,score}.jobid`. Compare with `ft_phi4_14b_v3` (0.768 / 0.717 / 0.702).

## Day 40 (cont., 2026-11-21 evening) - larger context window (+-15 lines) data built; Qwen ctx15 + oversampling submitted
`scripts/context/rebuild_windows.py --context 15`: real windows re-cut from the pinned repos (comment-masked lines, same
sanitizer); the old 13-line window is located and must reproduce the stored code (whitespace-normalised) before the
new window (violation: flagged line +-15; clean: old centre +-15) is cut. Clean windows that now contain a known finding
(analyzer rerun findings `data/rq3/{train,dev}_file_findings.jsonl` + all violation lines of the set) and asm windows are
dropped; for train/val (`--topup-clean`) dropped clean windows are replaced by new clean 31-line windows from the same
file (no finding inside, no overlap, no asm). Juliet unchanged (whole functions). Output `data/ctx15/`.
- train: 19,854 -> 19,288; real 5,630 violation / 5,215 clean (was 5,718 / 5,693); dropped: 936 clean now containing a
  finding, 239 asm, 40 file missing (removed in the vault clean-up), 12 old window not found; 661 clean topped up,
  452 could not be replaced (dense files). 25 duplicate clean codes. Train/dev share no file.
- val: 2,635 -> 2,604. dev: 668 -> 610 (real 538 = 312 violation + 226 clean; 52 clean dropped, 6 asm; no top-up, so
  sample ids stay comparable). Median real window 20 non-blank lines (was ~11). Prompt tokens median 224 -> 315, max 918.
- Oversampled as before (`train_os60x4.jsonl`, 22,630 rows, 91 of 118 rules).
- Private set: no source files on Alex -> stays 13-line windows (train/test mismatch for ctx15 on private).
- `score.sbatch` got an optional 4th arg (dev file; default unchanged).
Submitted: train `qwen7b_ctx15_os60x4` (job 5041524, 3 h; recipe unchanged: QLoRA r16, LR 2e-4, 1 ep, verdict, seed 42,
max_val 200, `--train-path data/ctx15/train_os60x4.jsonl --val-path data/ctx15/val.jsonl`), scoring
`ft_qwen_ctx15_os60x4` on `data/ctx15/dev_set.jsonl` (job 5041525, afterok). Compare paired (same sample ids) with
`ft_qwen_v3_os60x4` (+ seeds) on the 538 common dev windows.
Phi-4 14B os job 5041481 started 17:20.
New read-only notebook `notebooks/00_job_status.ipynb` (all jobs, queue, training progress, AUROC of every tag).

## Day 40 (cont., 2026-11-21 night) - results: Phi-4 14B + oversampling; Qwen with +-15-line windows
Both trainings completed (Phi 5041481 1:59 h, 23,302 examples; Qwen ctx15 5041524 1:50 h, 22,630 examples), scored
by the dependent jobs 5041482 / 5041525. Logs end with the known harmless resource_tracker traceback.

**Phi-4 14B + oversampling** (`ft_phi4_14b_v3_os60x4`): dev real 0.786 [0.751, 0.822], holdout 0.685 [0.572, 0.790],
private 0.766 [0.709, 0.822].
- vs Phi-4 14B original recipe: dev real +0.018 [-0.006, +0.042], holdout -0.032 [-0.088, +0.017],
  private **+0.064 [+0.016, +0.116]**. Unlike Qwen, oversampling helps Phi on the private industrial code.
- vs Qwen 7B os s42: dev real +0.005 (n.s.), holdout -0.103 [-0.173, -0.043], private +0.016 (n.s.).
- Best single-run dev-real and private AUROC so far. One seed.

**Qwen 7B, +-15-line windows + oversampling** (`ft_qwen_ctx15_os60x4`): dev real (538 ctx15 windows) 0.755
[0.713, 0.793], holdout 0.703, private 0.737 (private evaluated on 13-line windows, no sources).
Paired on the 538 common dev windows (13-line models scored on their own 13-line windows of the same samples):
- vs 13-line os s42: dev real **-0.052 [-0.087, -0.018]**, holdout -0.085 [-0.134, -0.041], private -0.013 (n.s.).
- vs 13-line os s43 / s44: dev real -0.031 [-0.064, +0.002] / -0.033 [-0.065, +0.001]; vs 13-line os ensemble -0.054
  [-0.085, -0.023]; vs 13-line original recipe s42: -0.009 (n.s.).
- Per family (violations vs all common clean, small n): the context-needing families got WORSE, not better:
  MISRA 7 0.523 vs 0.808 (n=8), MISRA 8 0.542 vs 0.731 (n=15), MISRA 12 0.612 vs 0.809 (n=20); MISRA 15 -0.148;
  only MISRA 20 (+0.016) and 11 (+0.036) slightly up.
- Note: the 538-window subset is easier for the 13-line models (0.807 vs 0.781 on all 596) because the 52 dropped
  clean windows were hard negatives near findings.
- Reading: more context does not help in this setup; with one flagged line per window the extra 18 lines add noise
  (the label refers to one line, the window now contains more unrelated code). One seed, so a modest seed effect is
  possible, but the drop on 7/8/12 is the opposite of the hypothesis. Gives an empirical justification for keeping
  the 13-line window in the thesis.
Submitted (21 Nov night): Phi-4 14B oversampled seeds 43 / 44: train 5041902 / 5041904 (`phi4_14b_v3_os60x4_s43/_s44`),
scoring 5041903 / 5041905 (afterok, tags `ft_phi4_14b_v3_os60x4_s43/_s44`).

## Day 40 (cont., 2026-11-21 night) - cheap data fixes: clean-label cleaning + contrastive fix pairs
`scripts/balance/clean_and_pairs.py` -> `data/splits_v3/train_cp.jsonl` (20,054 rows), then oversampled as before ->
`train_cp_os60x4.jsonl` (23,654 rows, 102 of 132 rules).
1. Clean-label cleaning: 297 of 4,693 checkable real clean training windows (6.3%) contain a finding of the Alex rerun
   (cppcheck / MISRA addon / clang-tidy) -> dropped.
2. Contrastive pairs from the verified RQ3 train-file fixes (r1 + r2, 845 cases, r2 preferred). Windows cut exactly
   like training windows (checked: 300/300 identical to existing training windows at the same file/line; fix-case
   start is 0-based). Only in-place fixes (same number of code lines, no new preprocessor lines): 361 dropped, e.g. a
   rule-11.9 "fix" that wrapped LOG_DBG in `#if defined(LOG_DEBUG)` (hides the finding). Fixed window used as clean
   only if no other rerun finding is inside (272 skipped). Added: 202 clean (fixed windows) + 295 new violation windows
   (179 originals already in train). Some kept fixes are semantically doubtful (e.g. 8.2 by removing a parameter), but
   all are analyzer-clean, the same definition as every other clean label.
- Real code now 6,013 violation / 5,598 clean.
Submitted: Phi-4 14B `phi4_14b_v3_cp_os60x4` (train 5041944, 2:30 h, recipe unchanged, seed 42), scoring
`ft_phi4_14b_v3_cp_os60x4` (5041945, afterok). Compare with `ft_phi4_14b_v3_os60x4` (same seed).

## Day 40 (cont., 2026-11-21 late) - Phi-4 14B oversampled seeds 43/44; cheap-steps run result
Jobs 5041902-5041905 (Phi os s43/s44, 2:00 h each, 23,302 examples) and 5041944/5041945 (cp, 2:01 h, 23,654) completed.

| AUROC | seed 42 | seed 43 | seed 44 | mean | sd | 3-seed ensemble |
|---|---|---|---|---|---|---|
| Phi-4 14B os, dev real | 0.786 | 0.793 | 0.783 | 0.787 | 0.005 | 0.797 |
| Phi-4 14B os, holdout | 0.685 | 0.669 | 0.699 | 0.684 | 0.015 | 0.696 |
| Phi-4 14B os, private | 0.766 | 0.737 | 0.686 | 0.729 | 0.041 | 0.747 |

Seed-mean paired differences: Phi os - Qwen os: dev real +0.018 [-0.002, +0.038], holdout -0.035, private +0.018 (n.s.).
Phi os - Qwen original recipe: dev real **+0.043 [+0.021, +0.067]**, holdout -0.021, private -0.008 (n.s.).
Phi os - Phi original (1 seed): dev real **+0.019 [+0.001, +0.038]**, holdout -0.033, private +0.027 [-0.006, +0.062].
- The Phi private gain of seed 42 (+0.064) was largely seed luck: private sd over seeds 0.041.
- Phi os is the best and most stable on dev real (mean 0.787, sd 0.005).

**Cheap steps** (`ft_phi4_14b_v3_cp_os60x4`, seed 42): dev real 0.796, holdout 0.636, private 0.788.
Paired vs Phi os s42 / s43 / s44: dev real +0.010 / +0.003 / +0.012 (all n.s.); holdout -0.049 / -0.033 / -0.063 (n.s.);
private +0.022 (n.s.) / +0.051 [+0.017, +0.087] / +0.102 [+0.063, +0.146].
- Highest single-run dev real and private so far, but one seed; given private seed sd ~0.04 the private gain must be
  confirmed with seeds 43/44 before it is claimed. Holdout trends lower (Juliet holdout weak for Phi in general).
Submitted (21 Nov late, user's request): epoch ablation, Phi-4 14B cheap-steps data, seed 42, **--epochs 2** (labelled
ablation; recipe otherwise unchanged): run `phi4_14b_v3_cp_os60x4_2ep` (train 5042402, 4:30 h), scoring `ft_phi4_14b_v3_cp_os60x4_2ep` (5042403, afterok).
Compare with `ft_phi4_14b_v3_cp_os60x4` (1 epoch, same seed). Note: with 2 epochs the LR schedule spans both epochs.

## Day 41 (2026-11-22) - epoch ablation result: Phi-4 14B, cheap-steps data, 2 epochs (`ft_phi4_14b_v3_cp_os60x4_2ep`)
Train 5042402 (3:59 h, 23,654 examples, 2,958 steps), scoring 5042403. Eval loss fell steadily (0.104 at 0.07 ep ->
0.0550 at 1.89 ep; the 1-epoch run ended at 0.0525, so val loss is NOT lower than 1 epoch).
AUROC: dev real **0.816 [0.783, 0.849]** (first run above 0.8), holdout 0.725 [0.625, 0.816], private 0.776 [0.719, 0.827].
Paired, 2 ep - 1 ep (same data, seed 42): dev real +0.020 [-0.001, +0.043], holdout **+0.089 [+0.030, +0.151]**, private
-0.011 [-0.049, +0.026]. vs Phi os (no cheap steps) s42 / s43 / s44: dev real +0.030* / +0.023 / +0.033*, holdout
+0.041 / +0.056* / +0.027, private +0.011 / +0.040 / +0.091* (* CI excludes 0).
- Unlike Qwen real x2 (which hurt), a second full epoch helps Phi-4 14B on dev real and the holdout; private unchanged
  vs 1 epoch. Single seed; 2-epoch runs cost ~4 h. Many recipe choices have now been made on dev real -> the final
  recipe must be confirmed with seeds and reported with the private set as the independent check.
Submitted (22 Nov, user's request): epoch ablation 3 epochs, run `phi4_14b_v3_cp_os60x4_3ep` (train 5044339, 06:45:00), scoring `ft_phi4_14b_v3_cp_os60x4_3ep` (5044340, afterok); same data/seed as 1 ep and 2 ep.
Submitted (22 Nov, user's request): epoch ablation 4 epochs, run `phi4_14b_v3_cp_os60x4_4ep` (train 5044341, 09:00:00), scoring `ft_phi4_14b_v3_cp_os60x4_4ep` (5044342, afterok); same data/seed as 1 ep and 2 ep.

### Day 41 (cont., 22 Nov) - Phi-4 14B cp_os60x4, 3 epochs (seed 42)
Run `phi4_14b_v3_cp_os60x4_3ep` (job 5044339, 6:08 h), tag `ft_phi4_14b_v3_cp_os60x4_3ep`. Final eval loss 0.0670
(1 ep 0.0525, 2 ep 0.0550) -> rising = overfitting on val.
AUROC dev real / holdout / private: 1 ep 0.796 / 0.636 / 0.788; 2 ep 0.816 / 0.725 / 0.776; 3 ep 0.799 / 0.768 / 0.738.
Paired 3ep - 2ep: dev -0.017 [-0.035, +0.002], holdout +0.043 [-0.011, +0.099], private -0.038 [-0.070, -0.007] (sig. worse).
Paired 3ep - 1ep: dev +0.004 [-0.022, +0.030], holdout +0.132 [+0.068, +0.206], private -0.049 [-0.095, -0.004].
Reading: more epochs keep helping only the Juliet holdout (memorising Juliet style); real code peaks at 2 ep, private
gets worse with every extra epoch. 4-epoch run (5044341) still training.

### Day 41 (cont., 22 Nov) - Qwen2.5-Coder size study submitted
Same recipe as the best Phi-4 14B run: `train_cp_os60x4.jsonl`, 2 epochs, seed 42, QLoRA 4-bit r16 LR 2e-4, verdict mode,
max_val 200. Epoch count chosen on dev real before the 4-epoch result was in.
Runs `qwen{3,14,32}b_v3_cp_os60x4_2ep`, tags `ft_qwen{3,14,32}b_v3_cp_os60x4_2ep`.
Jobs: 3B train 5045974 / score 5045975; 14B 5045976 / 5045977; 32B (a100_80) 5045978 / 5045979.
Still needed for a clean size curve: Qwen 7B with this same recipe (so far only 1 epoch on os60x4, not cp) and base-model scores for 3B/14B/32B.
Added: Qwen 7B same recipe `qwen7b_v3_cp_os60x4_2ep` / tag `ft_qwen_v3_cp_os60x4_2ep` (train 5045985, score 5045986);
base scores `base_qwen{3,14,32}b_v3` (jobs 5045987 / 5045988 / 5045989). Qwen 7B base = existing tag (0.553 / 0.705 / 0.659).

### Day 41 (cont., 22 Nov) - Phi-4 14B cp_os60x4, 4 epochs (seed 42)
Run `phi4_14b_v3_cp_os60x4_4ep` (job 5044341, 7:56 h), tag `ft_phi4_14b_v3_cp_os60x4_4ep`; final eval loss 0.0659.
AUROC dev real / holdout / private: 0.819 / 0.703 / 0.757.
Paired 4ep - 2ep: dev +0.003 [-0.018, +0.025], holdout -0.022 [-0.066, +0.020], private -0.019 [-0.051, +0.012] (all n.s.).
4ep - 3ep: dev +0.020 [-0.001, +0.042], holdout -0.065 [-0.125, -0.011], private +0.019 (n.s.).
Epoch curve 1/2/3/4: dev 0.796/0.816/0.799/0.819; holdout 0.636/0.725/0.768/0.703; private 0.788/0.776/0.738/0.757.
Conclusion: no consistent gain beyond 2 epochs (zig-zag = single-seed noise of ~0.02-0.04); eval loss lowest at 1 ep.
Keep 2 epochs (the Qwen size study already uses it); 1 vs 2 epochs only differs clearly on the Juliet holdout.

### Day 41 (cont., 22 Nov evening) - size study, first results
Base Qwen2.5-Coder (dev real / holdout / private): 3B 0.555 / 0.746 / 0.651; 7B 0.553 / 0.705 / 0.659; 14B 0.533 / 0.858 / 0.516;
32B 0.571 / 0.835 / 0.624. Base models are near chance on real code at every size; bigger base models are good on Juliet.
Qwen 7B cp_os60x4 2ep (`ft_qwen_v3_cp_os60x4_2ep`): 0.802 / 0.646 / 0.709.
  vs Qwen 7B os60x4 1ep (0.781 / 0.788 / 0.750): dev +0.022 [-0.006, +0.049], holdout -0.142 [-0.197, -0.084], private -0.040 [-0.077, -0.007].
  vs Phi-4 14B same recipe: dev -0.014 (n.s.), holdout -0.079 [-0.139, -0.021], private -0.067 [-0.111, -0.023].
  -> for Qwen 7B the 2-epoch cp recipe trades holdout/private for a small dev gain; recipe may not transfer between models.
3B train 5045974 hit the 4 h limit at 88% (5.25 s/it, slower than expected); resumed as 5047504 (score 5047505). 14B at 75%, 32B at 57%
(~9.9 s/it, ~3.5 h left), both within their limits.
Phi-4-mini same recipe submitted: `phi4mini_v3_cp_os60x4_2ep` / tag `ft_phi_v3_cp_os60x4_2ep` (train 5047599, score 5047601). Phi base = tag `base_phi_v3`.
granite8b (ibm-granite/granite-8b-code-instruct-4k) same recipe: base tag `base_granite8b_v3` job 5047685; run `granite8b_v3_cp_os60x4_2ep` train 5047686, score 5047687 (tag `ft_granite8b_v3_cp_os60x4_2ep`).
dscoder7b (deepseek-ai/deepseek-coder-6.7b-instruct) same recipe: base tag `base_dscoder7b_v3` job 5047688; run `dscoder7b_v3_cp_os60x4_2ep` train 5047689, score 5047690 (tag `ft_dscoder7b_v3_cp_os60x4_2ep`).
Results (22 Nov late): Qwen 3B cp_os60x4 2ep (`ft_qwen3b_v3_cp_os60x4_2ep`) 0.789 / 0.571 / 0.690 (dev real / holdout / private);
vs 3B base: dev +0.234 [+0.180, +0.288], holdout -0.175 [-0.328, -0.023], private +0.039 (n.s.); vs Qwen 7B same recipe: dev -0.014,
holdout -0.075, private -0.019 (all n.s.). Base Granite Code 8B 0.527 / 0.702 / 0.510; base DeepSeek-Coder 6.7B 0.511 / 0.656 / 0.555
(scoring works for both). Note: notebook 00 edits were overwritten once by VS Code (re-applied).
llama8b (meta-llama/Llama-3.1-8B-Instruct) same recipe: base tag `base_llama8b_v3` job 5047830; run `llama8b_v3_cp_os60x4_2ep` train 5047831, score 5047832 (tag `ft_llama8b_v3_cp_os60x4_2ep`).

### Day 42 (23 Nov) - size / family study: trainings done, exit hang
Qwen 14B cp_os60x4 2ep finished normally (6:10 h). Qwen 32B (8:30 h of training), Phi-4-mini, Granite 8B, DeepSeek 6.7B and Llama 8B
all finished 2958/2958 steps and saved `final_adapter`, but the processes then hung on exit until Slurm killed them at 07:29
(state TIMEOUT) -> the afterok scoring jobs never started. Scoring resubmitted without dependency: 32B 5048163, Phi-mini 5048164,
Granite 5048165, DeepSeek 5048166, Llama 5048167. Lesson: check `final_adapter` + "Saved adapter" in the log, not the Slurm state.
Qwen 14B ft (`ft_qwen14b_v3_cp_os60x4_2ep`): 0.812 / 0.748 / 0.741. vs 14B base: dev +0.279 [+0.223, +0.333], holdout -0.110
[-0.206, -0.022], private +0.225 [+0.144, +0.304]. vs Qwen 7B same recipe: dev +0.009, holdout +0.102 [+0.024, +0.176], private +0.031 (n.s.).
vs Phi-4 14B same recipe: all n.s. (-0.004 / +0.023 / -0.036).
Size / family study complete (same recipe: cp_os60x4, 2 ep, seed 42; dev real / holdout / private; base -> ft):
  Qwen-Coder 3B 0.555/0.746/0.651 -> 0.789/0.571/0.690; 7B 0.553/0.705/0.659 -> 0.802/0.646/0.709;
  14B 0.533/0.858/0.516 -> 0.812/0.748/0.741; 32B 0.571/0.835/0.624 -> 0.818/0.813/0.730;
  Phi-4-mini 0.547/0.708/0.529 -> 0.791/0.701/0.719; Phi-4 14B ft 0.816/0.725/0.776;
  Granite Code 8B 0.527/0.702/0.510 -> 0.797/0.708/0.721; DeepSeek-Coder 6.7B 0.511/0.656/0.555 -> 0.793/0.628/0.685;
  Llama 3.1 8B 0.564/0.665/0.510 -> 0.786/0.741/0.761.
Fine-tuning gain on dev real +0.22 to +0.28 for every model (all CI > 0). Dev real after fine-tuning is 0.786-0.818 for all
9 models; no model differs significantly from Qwen 7B on dev real. Size helps mainly the Juliet holdout (32B vs 7B +0.166
[+0.078, +0.256]); private vs Qwen 7B: Phi-4 14B +0.067 [+0.023, +0.111] (only significant one), Llama 8B +0.051 [-0.001, +0.104].
Reading: on real code the data/fine-tuning matters, model family and size (3B-32B) hardly do. Single seed each.
Qwen2.5-72B-Instruct (general, not Coder) same recipe submitted: `qwen72b_v3_cp_os60x4_2ep` train 5048485 (a100_80, 23:30 h; est. ~20 h, ~63 GB). Score by hand after (tag `ft_qwen72b_v3_cp_os60x4_2ep`, base tag `base_qwen72b`).

### Day 42 (cont., 23 Nov) - RQ4 (GGUF quantization) pipeline set up
- New env `$HOME/envs/gguf` (llama-cpp-python 0.3.16 built with CUDA for sm_80, transformers 4.57.1 for the tokenizer);
  llama.cpp b6100 checkout in `$HOME/tools/llama.cpp` (convert_hf_to_gguf.py + gguf-py; run with the thesis env's torch).
  Kept in $HOME because of the vault file quota.
- Scripts `scripts/rq4/{merge_adapter,score_hf,quantize,score_gguf}.py`, job `scripts/slurm/rq4_gguf.sbatch`.
  Merge adapter into the bf16 base -> score bf16 (reference) -> F16 GGUF -> Q8_0, Q6_K, Q5_K_M, Q4_K_M, Q3_K_M, Q2_K (no imatrix)
  -> score each with the same HF-tokenized prompt fed as token ids (only the weights differ); also ms/sample on the GPU.
- Model: Qwen 7B `qwen7b_v3_os60x4` (s42; NF4+LoRA reference tag `ft_qwen_v3_os60x4` 0.781 / 0.788 / 0.750). Job 5048602.
- Job 5048602: merge + bf16 scoring ok, GGUF conversion failed (sentencepiece missing in thesis env; Qwen tries it first).
  Installed sentencepiece 0.2.3 into the thesis env; resubmitted as 5048943 (skips finished steps).
- Merged bf16 (tag `rq4_qwen7b_os60x4_bf16`) vs NF4+LoRA as trained: dev real 0.775 vs 0.781 (-0.006 [-0.013, +0.002]),
  holdout 0.831 vs 0.788 (+0.043 [+0.021, +0.072]), private 0.738 vs 0.750 (-0.012 [-0.021, -0.002]). Merging into the full-precision
  base shifts the scores slightly (the adapter was trained against the 4-bit base). bf16 scoring: 668 dev samples in 28 s on an A100.
- Job 5048943: F16 GGUF + 6 quants ok (F16 14.2 GiB ... Q2_K 2.81 GiB); scoring failed (tokenizer saved by transformers 5.22 unreadable by 4.57). gguf env now transformers 5.22.2 + protobuf; prompt ids identical to thesis env. Resubmitted scoring as 5055685.
- Job 5055685 ran but every GGUF AUROC was 0.500: all scores 0, because llama-cpp-python 0.3.16 no longer fills llm.scores when logits_all=False. Fixed score_gguf.py (read llama_get_logits_ith(ctx, -1); abort if all scores identical); invalid files deleted; rescoring as 5056264. Speed (valid): F16 33 ms/sample on the A100, Q8_0..Q2_K 58-87 ms (quantized kernels slower on a big GPU).
- Job 5056264 (fixed logit reading): F16 GGUF 0.732 / 0.726 / 0.751 vs merged bf16 0.775 / 0.831 / 0.738; per-sample score
  correlation bf16 vs F16 only 0.91 (should be ~1). Cause: transformers 5 writes `rope_parameters.rope_theta`; the b6100 converter
  reads only top-level `rope_theta` and silently wrote no value -> llama.cpp default 10,000 instead of Qwen's 1,000,000 (wrong
  position encoding). Those GGUF results are INVALID (deleted). merge_adapter.py now copies rope_theta to the top level
  (`fix_config`); merged config patched; all GGUFs rebuilt and rescored as job 5056742. Check: the convert log must show
  "gguf: rope theta = 1000000.0" and F16 must match bf16 (corr > 0.99).
- Job 5056742 gave identical (still wrong) numbers: the converter reads the config through transformers 5 AutoConfig, which moves rope_theta back into rope_parameters, so the config.json patch had no effect. Patched $HOME/tools/llama.cpp/convert_hf_to_gguf.py load_hparams (copy rope_parameters.rope_theta to the top level; verified 1e6 is loaded); rq4_gguf.sbatch now aborts if the GGUF rope.freq_base differs from the config. Rebuild + rescore as 5058971.
- Qwen 72B scoring queued as 5058980 (afterany:5048485, because of the exit hang; a100_80).
- RQ4 Phi-4 14B (`phi4_14b_v3_cp_os60x4_2ep`, name `phi4_14b_cp2ep`) queued as 5058987 (afterok:5058971, i.e. only if the Qwen run passes the rope check).
granite3b (ibm-granite/granite-3b-code-instruct-128k) same recipe: base `base_granite3b_v3` 5059083; run `granite3b_v3_cp_os60x4_2ep` train 5059084, score 5059085 (afterany) tag `ft_granite3b_v3_cp_os60x4_2ep`.
dscoder1b (deepseek-ai/deepseek-coder-1.3b-instruct) same recipe: base `base_dscoder1b_v3` 5059086; run `dscoder1b_v3_cp_os60x4_2ep` train 5059087, score 5059088 (afterany) tag `ft_dscoder1b_v3_cp_os60x4_2ep`.
dscoder33b (deepseek-ai/deepseek-coder-33b-instruct) same recipe (a100_80): base `base_dscoder33b_v3` 5059099; run `dscoder33b_v3_cp_os60x4_2ep` train 5059100, score 5059101 (afterany). Freed ~26 GB by deleting checkpoint-* of 21 finished non-main runs (final_adapter kept).
- RQ4 pipeline VALIDATED (job 5058971, rope fix): GGUF rope freq_base = 1e6; F16 GGUF 0.775 / 0.831 / 0.739 = merged bf16
  0.775 / 0.831 / 0.738. Partial: Q8_0 0.776 / 0.831 / 0.738; Q6_K 0.777 / 0.834 / 0.735; Q5_K_M dev 0.777, holdout 0.822 (rest running).
- DeepSeek-Coder 33B jobs: base 5059099, train 5059100 (a100_80, 14 h), score 5059101 (afterany).

### Day 43 (24 Nov) - 72B, DeepSeek 33B, RQ4 Qwen 7B complete
- Qwen2.5-72B-Instruct ft (16:06 h): 0.792 / 0.749 / 0.763 (base 0.564 / 0.885 / 0.566). vs base: dev +0.228, holdout -0.136,
  private +0.197 (all sig.). vs Qwen-Coder 7B same recipe: dev -0.010 (n.s.), holdout +0.103, private +0.053 [+0.012, +0.096].
  vs Qwen-Coder 32B: dev -0.026 [-0.049, -0.002], holdout -0.063 (n.s.), private +0.033 (n.s.). -> 72B is no better on dev real.
- DeepSeek-Coder 33B ft (10:05 h): 0.787 / 0.743 / 0.747 (base 0.565 / 0.798 / 0.633). vs DeepSeek 6.7B: dev -0.007 (n.s.),
  private +0.062 [+0.008, +0.115].
- Base Granite Code 3B 0.485 / 0.591 / 0.648; base DeepSeek-Coder 1.3B 0.504 / 0.468 / 0.469. Their trainings hit the time limit
  (75% / 64%) -> resumed as 5063448 / 5063450 (scores 5063449 / 5063451).
- RQ4 Qwen 7B (`qwen7b_v3_os60x4`), dev real / holdout / private, GiB, ms/sample on A100:
  F16 0.775/0.831/0.739 14.19 35; Q8_0 0.776/0.831/0.738 7.54 60; Q6_K 0.777/0.834/0.735 5.82 66; Q5_K_M 0.777/0.822/0.738 5.07 61;
  Q4_K_M 0.772/0.828/0.738 4.36 59; Q3_K_M 0.776/0.832/0.722 3.55 74; Q2_K 0.743/0.741/0.765 2.81 90.
  Paired vs F16: Q8_0..Q4_K_M all within +-0.004 (n.s.); Q3_K_M private -0.016 [-0.030, -0.003]; Q2_K dev -0.032 [-0.050, -0.015],
  holdout -0.090 [-0.142, -0.045], private +0.026 [+0.003, +0.049]. -> Q4_K_M (3.3x smaller) is lossless; Q2_K breaks.
- Phi-4 GGUF (5058987) failed in conversion: transformers 5 saves the tokenizer class as 'TokenizersBackend'; patched converter
  (accept it as GPT2) and resubmitted as 5063447.

### Day 44 (24 Nov 2026) - size/family study complete, RQ4 Phi-4 14B
- Resumed runs done: Granite 3B (5063448/5063449), DeepSeek 1.3B (5063450/5063451). Same recipe (cp_os60x4, 2 ep).
  Granite 3B ft 0.785 / 0.614 / 0.697 (dev real / holdout / private); vs Qwen 7B ft dev -0.017 [-0.045, +0.010] n.s.
  DeepSeek 1.3B ft 0.749 / 0.627 / 0.649; vs Qwen 7B ft dev -0.053 [-0.085, -0.018], private -0.061 [-0.109, -0.012] (sig. worse).
  -> 13 models, 5 families, 1.3B-72B: all 3B+ models 0.785-0.818 on dev real; only the 1.3B model is clearly lower.
- Charts: notebook 03, G3 (per family, base vs ft) and G4 (all models vs size).
- RQ4 Phi-4 14B (`phi4_14b_v3_cp_os60x4_2ep`, 5063447), rope check ok (250000). dev real / holdout / private, GiB, ms/sample (A100):
  bf16 0.816/0.741/0.777; F16 0.816/0.740/0.777 27.31 56; Q8_0 0.816/0.745/0.777 14.51 105; Q6_K 0.814/0.750/0.779 11.20 118;
  Q5_K_M 0.812/0.735/0.783 9.88 110; Q4_K_M 0.817/0.732/0.774 8.43 106; Q3_K_M 0.807/0.703/0.786 6.86 130; Q2_K 0.765/0.796/0.818 5.17 166.
  Paired vs F16: Q8_0-Q4_K_M within +-0.01 (tiny sig. changes Q6_K holdout +0.010, Q5_K_M dev -0.003 / private +0.006);
  Q3_K_M dev -0.009 [-0.018, -0.001], holdout -0.037 [-0.068, -0.008]; Q2_K dev -0.051 [-0.075, -0.026], private +0.041 [+0.009, +0.072].
  -> Same as Qwen 7B: Q4_K_M lossless (3.2x smaller), Q3 starts to lose, Q2 breaks on dev real; Q2 private goes UP in both models
  (score distortion that happens to help the private ranking - do not interpret as better).

### Day 44 (cont.) - first TEST-split evaluation (final exam, splits_v3/test.jsonl, 3,220 windows)
- New: `score_cli.py --test`, `scripts/slurm/score_test.sbatch`. Jobs 5064336-9. Test real code n=2,166 (14 repos), Juliet n=1,054.
- AUROC real code [95% CI] (dev real for comparison): base Qwen 7B 0.499 [0.474, 0.525] (dev 0.553); ft Qwen 7B os60x4 s42
  0.781 [0.763, 0.799] (dev 0.781); base Phi-4 14B 0.588 [0.563, 0.612] (dev 0.541); ft Phi-4 14B cp_os60x4 2ep 0.783 [0.764, 0.803] (dev 0.816).
  Juliet part: both ft 1.000 (near-duplicates of train, as expected; do not use), bases 0.63 / 0.61.
- Paired (real code): Qwen ft vs base +0.282 [+0.250, +0.311]; Phi ft vs base +0.195 [+0.166, +0.225]; Phi ft vs Qwen ft
  +0.002 [-0.012, +0.016] (tie).
- Reading: Qwen's dev number is reproduced exactly on 3.6x more unseen files. Phi-4 14B loses its dev lead (0.816 -> 0.783):
  its recipe/epoch count was chosen on dev (best of 1/2/3/4 epochs), so its dev score was slightly optimistic. Final answer:
  the two best models tie on unseen files (~0.78).
- Per repo (ft Qwen / ft Phi): freertos 0.86/0.82, freertos_plus_tcp 0.85/0.85, nuttx 0.85/0.83, lwip 0.80/0.90, mbedtls 0.76/0.78,
  tinyusb 0.94/0.92, zephyr 0.91/0.92, rt_thread 0.66/0.81, threadx 0.97/0.95; per-repo AUROC is higher than pooled (score
  offsets differ between repos, same finding as RQ5: calibrate per code base). cmsis_rtx (87 viol / 7 clean, 0.14-0.16) and
  mcuboot (n=20) are too small/unbalanced to read.

### Day 44 (cont.) - more families for the size study: Granite 20B/34B, Mistral 7B / Nemo 12B / Small 24B
- Vault was over its soft quota (1,184 of 1,000 GB). Deleted (user agreed): GGUF files except Q4_K_M for both RQ4 models
  (scores saved), merged bf16 weights (config + tokenizer kept), HF downloads of Qwen2.5-72B, Qwen-Coder 32B / 0.5B / 1.5B,
  DeepSeek-Coder 33B (`hf cache rm`, 282 GB). All re-creatable. Downloaded Granite 20B/34B code-instruct-8k, Mistral-7B-Instruct-v0.3,
  Mistral-Nemo-Instruct-2407, Mistral-Small-24B-Instruct-2501 (safetensors only, no consolidated duplicates).
- Mistral tokenizer "incorrect regex" warning (Nemo, Small): fix_mistral_regex=True changes 0 of 2,168 windows -> ignored.
- Bug: Mistral 7B v0.3 / Nemo chat templates put the system prompt only into the LAST user turn, so it vanished once an
  assistant turn followed and the training split failed (job 5065445). Fix in `src/train/qlora_train._split_prompt_completion`:
  merge system + user ourselves when the template drops it; verified train prompt == scoring prompt 200/200 and the verdict-token
  prefix matches for all 5 new models (and Qwen / Llama unchanged).
- Jobs (same recipe cp_os60x4, 2 ep; base / train / ft score, ft score afterany):
  Mistral 7B 5065444 (done) / 5065558 / 5065559; Nemo 12B 5065560-2; Granite 20B 5065563-5 (a100_80); Mistral Small 24B
  5065566-8 (a100_80); Granite 34B 5065569-71 (a100_80).

### Day 45 (25 Nov 2026) - results: Granite 20B/34B, Mistral 7B / Nemo 12B / Small 24B (cp_os60x4, 2 ep)
- All jobs completed (train 4.1-8.7 h). dev real / holdout / private, base -> ft:
  Granite 20B 0.515/0.656/0.530 -> 0.776/0.684/0.676; Granite 34B 0.501/0.657/0.548 -> 0.767/0.579/0.663;
  Mistral 7B 0.540/0.674/0.483 -> 0.790/0.665/0.715; Mistral Nemo 12B 0.493/0.712/0.474 -> 0.806/0.603/0.696;
  Mistral Small 24B 0.535/0.707/0.502 -> 0.790/0.709/0.740.
- Paired vs Qwen 7B ft (same recipe): Mistral 7B / Nemo / Small all n.s. on dev real (-0.012 / +0.004 / -0.012); Small 24B holdout
  +0.063 [+0.000, +0.129]. Granite 20B n.s.; Granite 34B dev -0.035 [-0.066, -0.005].
- Granite 34B vs Granite 8B: dev -0.030 [-0.059, -0.002], holdout -0.129 [-0.198, -0.054], private -0.058 [-0.113, -0.006] -> the
  bigger Granite is significantly WORSE everywhere (inverse scaling within the family). Training was normal (final eval loss 0.054
  vs 0.051 for 20B), so it is not a failed run. Granite 20B/34B are the older GPTBigCode architecture (8k ctx), 3B/8B are Llama-style.
- Fine-tuning gain significant on dev real (+0.25 to +0.31) and private (+0.11 to +0.24) for all 5; holdout never significant.
- Study now 18 models / 6 families: all >= 3B models 0.767-0.818 on dev real. Charts G3/G4 in notebook 03 updated (Mistral = 6th colour).
- (25 Nov) Llama 3.3 70B access granted. Deleted the finished HF bases (Granite 20B/34B, Mistral 7B/Nemo/Small, 194 GB), downloaded
  Llama-3.3-70B-Instruct (141 GB). Template check: train prompt == scoring prompt 200/200, verdict prefix ok; the template's
  "Today Date" line is fixed (26 Jul 2024), not the clock. Submitted base / train (a100_80, 23:30 h) / ft score as `llama70b`.

### Day 46 (26 Nov 2026) - Llama 3.3 70B result; notebook 03 charts split
- Llama 3.3 70B (cp_os60x4, 2 ep; train 16.4 h on a100_80): base 0.563 / 0.807 / 0.626 -> ft 0.808 / 0.714 / 0.767 (dev real / holdout / private).
  Paired: vs base dev +0.245 [+0.185, +0.298], private +0.141 [+0.058, +0.215], holdout -0.093 n.s.; vs Llama 3.1 8B ft dev +0.022 n.s.,
  private +0.007 n.s.; vs Qwen 7B ft (same recipe) dev +0.005 n.s., holdout +0.067 [+0.011, +0.131], private +0.058 [+0.011, +0.100];
  vs Qwen 72B ft and vs Phi-4 14B ft all n.s. -> second 70B model, same picture as Qwen 72B: no gain on real code over ~8B, a small
  private gain over Qwen 7B (as 72B and Phi-4 14B).
- Study: 19 models / 6 families. All >= 3B: 0.767-0.818 dev real.
- Notebook 03: Llama 70B added to G3/G4 ("Llama" family, 3.1 8B + 3.3 70B). All charts G1-G5 now draw two figures: real code
  (dev real + private) and the holdout separately (user request). G2/G5 read GGUF sizes from the summary JSONs (most GGUF files deleted).

### Day 48 (28 Nov 2026) - full fine-tuning ablation (user agreed; last training runs)
- New `--full-ft` in `src/train/qlora_train.py`: all weights trained, no LoRA; fp32 master weights + bf16 compute, FSDP2 full shard
  (torchrun, `scripts/slurm/train_full.sbatch`), activation checkpointing; final model saved as bf16 HF model in
  `models/full/<run>/final_model`. Scoring of such a model in bf16: `score_cli --no-4bit` / `score.sbatch <dir> <tag> bf16`.
  LoRA path unchanged. Recipe = same as the study (cp_os60x4, 2 ep, seed 42, verdict, batch 16) except LR 1e-5 (standard for
  full FT; 2e-4 would destroy the weights). LR not tuned on dev, on purpose.
- Smoke tests (`scripts/slurm/smoke_full.sbatch`: 10 steps, resume to 15, save, score 100 dev windows): Qwen 7B (2 x A100-80, 5095001)
  passed; Phi-4 14B (4 x A100-80, 5095002) passed all steps but failed my score check (9 distinct scores, threshold 10; barely trained
  model -> narrow range; threshold loosened). Saved Phi weights verified on CPU: 243/243 tensors, relative change 1e-4 to 2e-3 per tensor.
  Smoke Qwen scores correlate 0.77 with base Qwen (NF4); smoke Phi 0.01 with base Phi (NF4, near chance) -> bf16 base references added.
  Speed ~1.5 s/step (Qwen) / 1.5-2.9 s/step (Phi). Checkpoints are huge (Qwen 114 GB, Phi 219 GB: fp32 weights + Adam) -> real runs
  save once (step 1500), eval every 100 steps. GPU memory peak 81 GB on every GPU in both tests (2 and 4 GPUs) = save-time caching, no OOM.
  Harmless: "Exception ignored ... RLock _recursion_count" at exit (multiprocess + py3.12); FSDP2 warning that lm_head did not run
  forward before backward (lm_head still trained, rel. change 3e-4).
- Submitted: Qwen 7B full FT 5095312 (2 GPUs) -> score 5095313; Phi-4 14B full FT 5095314 (4 GPUs) -> score 5095315;
  bf16 base references base_qwen_v3_bf16 5095316, base_phi4_14b_bf16 5095317. Tags ft_*_v3_cp_os60x4_2ep_fullft.
  Comparison partners: the LoRA runs ft_qwen_v3_cp_os60x4_2ep, ft_phi4_14b_v3_cp_os60x4_2ep.
- (29 Nov) Both full-FT runs (5095312 / 5095314) crashed right AFTER saving checkpoint-1500, on the next step: "aten.mul.Tensor got
  mixed torch.Tensor and DTensor" in the final RMSNorm (FSDP2: after a FULL_STATE_DICT checkpoint the root module stays sharded).
  The smoke test missed it (it only saved at the last step; resume in a new process worked). Eval loss up to step 1500 healthy:
  Qwen 0.095 -> 0.040-0.051, Phi 0.111 -> 0.049-0.053. Fix without code change: resume from checkpoint-1500 with --save-steps 99999
  (no further mid-run save; final save path tested). Resubmitted: Qwen 5101100 -> score 5101101, Phi 5101102 -> score 5101103. Speed 2.4-2.7 s/step
  (Qwen), 3.0 s/step (Phi). Bf16 base references done (base_qwen_v3_bf16, base_phi4_14b_bf16).
- (29 Nov) Full-FT resume runs COMPLETED (Qwen 5101100 1h16, Phi 5101102 1h35; scoring 5101101 / 5101103 ok). Final eval loss
  Qwen 0.0429, Phi 0.0482. bf16 final models in models/full/<run>/final_model (Qwen 29 GB, Phi 55 GB); checkpoint-2958 dirs
  (227 + 437 GB, optimizer state) deleted. Bf16 base refs (dev real / holdout / private): Qwen 0.531 / 0.673 / 0.655,
  Phi 0.539 / 0.823 / 0.571 (NF4 base: 0.553 / 0.705 / 0.659 and 0.541 / 0.797 / 0.534).
  RESULTS full FT (ablation, LR 1e-5, bf16 scoring), AUROC [95% CI], paired diff vs LoRA partner / vs bf16 base:
  | model | dev real | holdout | private |
  | Qwen 7B full | 0.811 [0.776,0.842] | 0.631 [0.529,0.735] | 0.772 [0.714,0.820] |
  |  vs LoRA | +0.009 [-0.018,+0.033] | -0.015 [-0.102,+0.073] | +0.062 [+0.025,+0.100] * |
  |  vs base | +0.280 * | -0.041 [-0.204,+0.121] | +0.117 * |
  | Phi-4 14B full | 0.818 [0.784,0.851] | 0.492 [0.389,0.596] | 0.766 [0.711,0.823] |
  |  vs LoRA | +0.002 [-0.026,+0.030] | -0.234 [-0.314,-0.154] * | -0.011 [-0.049,+0.030] |
  |  vs base | +0.278 * | -0.331 [-0.463,-0.200] * | +0.195 * |
  Phi full - Qwen full: dev +0.007 (ns), holdout -0.140 [-0.208,-0.074] *, private -0.006 (ns).
  Reading: full FT = LoRA on dev real (same ~0.81 ceiling). Phi full FT forgets the untrained CWEs (holdout to chance, base 0.823)
  = catastrophic forgetting, which LoRA largely avoids (0.725). Qwen full FT +0.062 on private (one seed; LoRA private seed sd ~0.03,
  so treat with care). Conclusion: full FT costs ~10x disk/GPU and brings no gain on real code; LoRA is the better choice.
- (30 Nov) TEST split (real code, n=2,166), full-FT ablation, Qwen 7B: base bf16 0.491 [0.467,0.517]; LoRA cp_os60x4 2ep 0.807
  [0.789,0.826]; full FT 0.791 [0.772,0.809]. Paired: full - LoRA -0.016 [-0.029,-0.004] (significant, LoRA better); full - base
  +0.299; LoRA cp_os60x4_2ep - old test model os60x4 1ep (0.781) +0.026 [+0.014,+0.038]; Qwen full - Phi LoRA (0.783) +0.008 ns.
  Phi test jobs 5102460/5102463 NODE_FAIL (cluster) -> resubmitted 5105037 (full FT) / 5105038 (base bf16).
  score_test.sbatch now accepts bf16 (edited on Alex). Notebook 03 G6 added (LoRA vs full FT, test panel auto-fills).
- (30 Nov) TEST split, Phi-4 14B (resubmits ok): base bf16 0.574 [0.550,0.599]; LoRA 0.783; full FT 0.821 [0.803,0.838].
  Paired: Phi full - LoRA +0.038 [+0.025,+0.051] (significant); full - base +0.247; Phi full - Qwen full +0.031 [+0.020,+0.041];
  Phi LoRA - Qwen LoRA (cp_os60x4 2ep) -0.024 [-0.037,-0.011].
  Full-FT summary over 4 test sets (full - LoRA): Qwen dev +0.009 ns, holdout -0.015 ns, private +0.062*, test -0.016*;
  Phi dev +0.002 ns, holdout -0.234*, private -0.011 ns, test +0.038*. -> no consistent direction on real code (small effects,
  opposite signs, one seed); the only large, consistent effect is Phi forgetting the untrained CWEs (holdout to chance).
  On the large test set the Qwen/Phi ranking flips with the method (LoRA: Qwen better; full FT: Phi better) -> model differences
  of +-0.03 are within the method/seed noise; report "about equal".
- (30 Nov) RQ2 human study BUILT: `scripts/rq2/build_human_study.py` -> `results/v3/rq2/human_study/` (sheet.html, ratings_template.csv,
  INSTRUCTIONS.md; key.jsonl stays here). 60 dev-real violation windows (open source only), blind A/B base Qwen vs ft_qwen_expl_v1
  (penalty-free generations), A/B balanced 30/30; strata: both flagged 40 (of 52), ft-only 10 (of 107), base-only 10 (of 41), seed 20.
  Ratings 1-5 correct / clear / useful + preference; analysis `--analyze` (Wilcoxon, sign test, weighted kappa between raters; tested
  on fake ratings). Raters see the analyzer finding as truth; MISRA: rule number only (our paraphrase not shown, ft explanations are
  built from it). Limitation: the template style of ft explanations is recognisable, so blinding is partial. Zip to send:
  results/v3/rq2/rq2_human_study.zip.
- (30 Nov) RQ3 second annotator (supervisor): `build_spot_check.py --out spot_check_supervisor --n 24 16 --seed 11` -> 40 blind items
  from the 54 reviewed v2 passes (24 LLM-C, 16 not C; 16 overlap with the first spot check); INSTRUCTIONS.md added.
  Zip: results/v3/rq3/rq3_second_annotator.zip. Analyse with `--analyze --out spot_check_supervisor`.
- (30 Nov) Speed: `_auc` in score_eval.auroc_ci and compare_cli now uses mid-ranks (Mann-Whitney) instead of the pairwise matrix:
  identical values (checked: 0.8071 both ways; paired Phi full-LoRA test +0.038 [+0.025,+0.051] unchanged), 1000 bootstraps on the
  test split 1.3 s instead of ~7 s; G6 runs in 13 s.
- (30 Nov) Git: .gitignore added (private/, models/, rebuildable data variants, RQ3 candidate shards, LaTeX build files, zips);
  cluster repo committed on new branch `alex` (407 files, ~73 MB), remote origin = GitHub Master_Thesis; push needs the user's login.
- (30 Nov) RQ3 second annotator, round 2 (supervisor feedback: the md/csv sheet is not user friendly): browser review tool
  `scripts/rq3/build_review_tool.py` + `review_tool_template.html` -> `results/v3/rq3/spot_check_supervisor/review_tool.html`
  (one offline HTML file, same 40 items, data embedded, model names not embedded). Dashboard + filterable list; detail view
  with finding, automatic-check results, side-by-side / unified diff with C highlighting (indentation-insensitive, flagged
  line marked), label dropdown + comment, AI (LLM) review; autosave in browser, Save, Undo/Redo, Export/Import JSON,
  full screen, light/dark, keyboard keys. AI review hidden until the reviewer picks a label ("show anyway" possible);
  the label chosen before seeing it is stored as label_before_ai and used for kappa (anchoring). Import:
  `build_review_tool.py --import <export.json>` -> labels.csv -> `build_spot_check.py --analyze --out spot_check_supervisor`.
  Tested end to end in headless Chromium (label, keys, undo, export, import in a fresh profile, mobile, dark): no JS errors.
- (30 Nov) RQ2 human study as a browser tool too (same design as the RQ3 tool): `build_human_study.py --tool` +
  `scripts/rq2/rating_tool_template.html` -> `results/v3/rq2/human_study/rating_tool.html` (same 60 items / A-B order from key.jsonl,
  model names not embedded). Dashboard + list (to do / in progress / rated), detail view: finding, highlighted code (flagged line),
  explanations A and B side by side with 1-5 buttons for correct / clear / useful, preference A / = / B, comment; autosave, Save,
  Undo/Redo, Export/Import JSON, full screen, dark mode. `--import <json>` -> ratings_<name>.csv for `--analyze`.
  Fixed in --analyze: an empty preference was counted as "no difference". Tested end to end in headless Chromium (no JS errors).
- (30 Nov) RQ3 review tool: expandable context (supervisor feedback). Up to 40 lines above / below each window from the pinned
  repo files (all 40 windows checked to match the files exactly), revealed git-style with bars above and below the code
  ("Show 10 more", "Show all", "Hide"), in side-by-side and unified view; fixed-side line numbers shift by the lines the fix
  adds; highlighting uses the full context (comments across the window edge). Tool now 215 kB; dataset id changed to
  rq3-spot-0925e23343 (browser progress is per dataset id; import of an older export still works after a confirmation).

### Day 51 (1 Dec 2026) - graphs moved to notebook 04
- New `notebooks/04_graphs.ipynb` (graphs only, real code only, NO holdout anywhere): 1 training-data change (composition,
  per-rule oversampling, AUROC effect for Qwen 7B), 2 epochs 1-4 (Phi-4 14B: val loss from job logs + AUROC), 3 +-15 vs 13-line
  windows (538 common dev windows, per MISRA family), 4 main 19-model study (per family + vs size), 5 all LoRA models vs base
  (dumbbell), 6 full FT vs LoRA (dev / private / test), 7 GGUF quantization (AUROC, size, speed). All cells tested headless.
- G1-G6 cells removed from notebook 03 (backup of the old 03 in the session scratchpad only).
