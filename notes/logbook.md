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
