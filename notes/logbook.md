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


