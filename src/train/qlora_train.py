"""Fine-tuning script for all models of the thesis (PEFT + TRL SFTTrainer).

Two ways to train:
  QLoRA (default)   4-bit NF4 base model + LoRA adapter (rank 16, alpha 32, all linear layers, LR 2e-4).
                    Output: <out-dir>/final_adapter. --no-4bit trains the same LoRA on unquantized weights.
  --full-ft         ablation: all weights, FSDP over several GPUs (start with torchrun).
                    Output: <out-dir>/final_model (bf16).

What the model learns to answer (--target-mode):
  verdict   has_violation + rule_id (RQ1; used for all detection models)
  explain   verdict + explanation (RQ2, data from scripts/rq2/build_explanations.py)
  fix       a corrected code window (RQ3, data from scripts/rq3/build_fix_train.py)
  full      verdict + explanation + fixed_code (old default, early runs only)

Recipe of the model study: data/splits_v3/cp_os60x4/train_cp_os60x4.jsonl, --epochs 2 --target-mode verdict
--seed 42 --max-val-samples 200. The script defaults differ (target mode "full", no seed), so pass them.

LOSS MASKING: examples are stored as prompt (system + user, with the generation prompt) / completion
(the answer), and the loss is computed on the completion only. The first runs trained on the whole
sequence: >95% of the loss was modelling the C code and the short verdict barely moved the weights.

Usage on the cluster (from ~/jobs; a rerun with the same run name resumes from the last checkpoint):
    sbatch --time=05:00:00 $HPCVAULT/thesis/scripts/slurm/train.sbatch <model_id> <run_name> \\
        --train-path data/splits_v3/cp_os60x4/train_cp_os60x4.jsonl --epochs 2 --target-mode verdict \\
        --seed 42 --max-val-samples 200
Full fine-tuning: scripts/slurm/train_full.sbatch.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.eval.prompt_and_answer.prompts import SYSTEM_PROMPT

DEFAULT_LORA_RANK = 16
DEFAULT_LORA_ALPHA = 32
DEFAULT_LEARNING_RATE = 2e-4
DEFAULT_EPOCHS = 2
DEFAULT_MAX_SEQ_LENGTH = 2048


def _load_jsonl(path: str) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def _format_chat_example(sample: dict, tokenizer, target_mode: str = "full") -> tuple[str, str]:
    """Build (prompt, completion) for one instruction pair: prompt = system prompt +
    the pre-built review question (from `instruction_pairs.py`) + the generation
    prompt; completion = the target verdict JSON as the assistant turn, including the
    template's end-of-turn token.

    target_mode: "full" = has_violation, rule_id, explanation, fixed_code (as in v2_cl).
    "verdict" = has_violation, rule_id only. The explanation is a mechanical placeholder
    (rule id + tool message, or a fixed sentence), so it carries no information but takes
    most of the completion tokens, diluting the loss on the has_violation decision.
    The eval parser accepts both (missing fields default to empty)."""
    if target_mode not in ("full", "verdict", "fix", "explain"):
        raise ValueError(f"unknown target_mode {target_mode!r}")
    if target_mode == "fix":
        # RQ3 fix training: the record carries its own chat prompt (src.eval.fix_check.fix_verifier.build_fix_prompt)
        # and the verified fixed window as the completion (scripts/rq3/build_fix_train.py).
        return _split_prompt_completion(sample["prompt_messages"], sample["completion"], tokenizer)
    target = {
        "has_violation": sample["target"]["has_violation"],
        "rule_id": sample["target"]["rule_id"],
    }
    if target_mode == "explain":
        # RQ2: verdict + template explanation (scripts/rq2/build_explanations.py), no fixed_code.
        target["explanation"] = sample["target"]["explanation"]
    if target_mode == "full":
        target["explanation"] = sample["target"]["explanation"]
        target["fixed_code"] = sample["target"]["fixed_code"]
    assistant_json = json.dumps(target)
    prompt_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": sample["question"]},
    ]
    return _split_prompt_completion(prompt_messages, assistant_json, tokenizer)


def _split_prompt_completion(prompt_messages: list[dict], assistant: str, tokenizer) -> tuple[str, str]:
    assistant_json = assistant
    prompt = tokenizer.apply_chat_template(
        prompt_messages, tokenize=False, add_generation_prompt=True
    )
    full = tokenizer.apply_chat_template(
        prompt_messages + [{"role": "assistant", "content": assistant_json}],
        tokenize=False,
    )
    if not full.startswith(prompt) and prompt_messages and prompt_messages[0]["role"] == "system":
        # Mistral 7B v0.3 / Nemo templates put the system text only into the LAST user turn, so it vanishes once an
        # assistant turn follows. Merge it into the user message ourselves ("SYS\n\nUSER", as the template does);
        # the prompt string stays identical to the one used at scoring time (checked below).
        merged = [{"role": "user", "content": prompt_messages[0]["content"] + "\n\n" + prompt_messages[1]["content"]}]
        merged += prompt_messages[2:]
        prompt2 = tokenizer.apply_chat_template(merged, tokenize=False, add_generation_prompt=True)
        full2 = tokenizer.apply_chat_template(merged + [{"role": "assistant", "content": assistant_json}], tokenize=False)
        if prompt2 == prompt and full2.startswith(prompt):
            full = full2
    if not full.startswith(prompt):
        raise ValueError(
            "Chat template: full text does not start with the generation prompt; "
            "cannot split prompt/completion.\n"
            f"prompt tail: {prompt[-80:]!r}\nfull tail: {full[-160:]!r}"
        )
    return prompt, full[len(prompt):]


def build_sft_dataset(records: list[dict], tokenizer, target_mode: str = "full"):
    """Turn a list of instruction-pair dicts into a HF `datasets.Dataset` with
    "prompt" / "completion" string columns, ready for TRL's `SFTTrainer`
    (completion-only loss)."""
    from datasets import Dataset

    pairs = [_format_chat_example(r, tokenizer, target_mode) for r in records]
    if pairs:
        print(f"[qlora_train] example completion: {pairs[0][1]!r}")
    return Dataset.from_dict({
        "prompt": [p for p, _ in pairs],
        "completion": [c for _, c in pairs],
    })


def select_training_subset(
    records: list[dict],
    max_samples: int,
    real_fraction: float = 0.5,
    rule_cap: int = 60,
    seed: int = 42,
) -> list[dict]:
    """Pick a training subset with a controlled data mix instead of a plain random one.

    The random v2/v3 subset was ~64% Juliet, and the real-code violations were dominated
    by a few rules (misra 2.5 alone is 23.5%), while dev real code is mostly other rules
    (5.5, 7.2, ...). Here: real-code violations are capped at `rule_cap` per rule_id,
    truncated to `real_fraction * max_samples / 2`, and matched by an equal number of
    clean real-code windows from the same repos; all CERT C examples are kept; Juliet
    fills the rest. Everything is chosen from a fixed-seed shuffle."""
    import random
    from collections import Counter, defaultdict

    rng = random.Random(seed)
    recs = list(records)
    rng.shuffle(recs)
    is_cert = lambda r: str(r["source"]).startswith("cert")
    juliet = [r for r in recs if r["source"] == "juliet"]
    cert = [r for r in recs if is_cert(r)]
    real = [r for r in recs if r["source"] != "juliet" and not is_cert(r)]
    viol = [r for r in real if r["target"]["has_violation"]]
    clean = [r for r in real if not r["target"]["has_violation"]]

    per_rule: Counter = Counter()
    capped = []
    for r in viol:
        rid = r["target"]["rule_id"]
        if per_rule[rid] < rule_cap:
            per_rule[rid] += 1
            capped.append(r)
    n_real = int(max_samples * real_fraction)
    viol_sel = capped[: n_real // 2]

    repo = lambda r: (r.get("metadata") or {}).get("repo")
    need = Counter(repo(r) for r in viol_sel)
    clean_by_repo: dict = defaultdict(list)
    for r in clean:
        clean_by_repo[repo(r)].append(r)
    clean_sel = []
    for k, n in need.items():
        clean_sel += clean_by_repo[k][:n]

    real_sel = viol_sel + clean_sel
    n_juliet = max(max_samples - len(real_sel) - len(cert), 0)
    subset = real_sel + cert + juliet[:n_juliet]
    rng.shuffle(subset)

    rules_kept = Counter(r["target"]["rule_id"] for r in viol_sel)
    print(f"[qlora_train] subset mix: {len(viol_sel)} real violations (cap {rule_cap}/rule, "
          f"{len(rules_kept)} rules) + {len(clean_sel)} real clean + {len(cert)} cert-c "
          f"+ {min(n_juliet, len(juliet))} juliet = {len(subset)}")
    print(f"[qlora_train] top rules kept: {rules_kept.most_common(8)}")
    return subset


def _use_bf16() -> bool:
    """True only on GPUs with native bf16 (compute capability >= 8.0, e.g. A100/L4/
    RTX 30xx+). A T4 is 7.5: PyTorch will *emulate* bf16 there without erroring
    (`torch.cuda.is_bf16_supported()` returns True), but it is very slow -- the first
    smoke test ran ~74 s/step because of this. Use fp16 on such GPUs instead."""
    import torch

    return torch.cuda.is_available() and torch.cuda.get_device_capability()[0] >= 8


def _compute_dtype():
    import torch

    return torch.bfloat16 if _use_bf16() else torch.float16


def _load_base_model_and_tokenizer(model_id: str, load_in_4bit: bool = True, full_ft: bool = False):
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    bnb_config = (
        BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=_compute_dtype(),
            bnb_4bit_use_double_quant=True,
        )
        if load_in_4bit
        else None  # plain bf16/fp16 LoRA: base weights stay unquantized
    )
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    if full_ft:
        # Full fine-tuning (ablation): fp32 master weights, bf16 compute via FSDP mixed precision. bf16-only weights
        # would round away most updates at LR 1e-5. No device_map: FSDP shards the model over the GPUs.
        import torch

        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.float32)
        model.config.use_cache = False
        return model, tokenizer
    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        quantization_config=bnb_config,
        device_map="auto",
        # Without this the model loads in the config's dtype (bf16 for Phi-4-mini), and
        # fp16 AMP then fails with "_amp_foreach_non_finite_check_and_unscale_cuda not
        # implemented for 'BFloat16'".
        torch_dtype=_compute_dtype(),
    )
    return model, tokenizer


def run_qlora_training(
    model_id: str,
    train_path: str,
    val_path: str,
    out_dir: str,
    lora_rank: int = DEFAULT_LORA_RANK,
    lora_alpha: int = DEFAULT_LORA_ALPHA,
    learning_rate: float = DEFAULT_LEARNING_RATE,
    num_train_epochs: float = DEFAULT_EPOCHS,
    max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH,
    per_device_train_batch_size: int = 2,
    gradient_accumulation_steps: int = 8,
    max_train_samples: int | None = None,
    max_val_samples: int | None = None,
    max_steps: int = -1,
    save_steps: int = 100,
    target_mode: str = "full",
    real_fraction: float | None = None,
    rule_cap: int = 60,
    seed: int | None = None,
    load_in_4bit: bool = True,
    gradient_checkpointing: bool = False,
    full_ft: bool = False,
    eval_steps: int | None = None,
) -> str:
    """Run one QLoRA SFT pass over `train_path`, eval on `val_path` regularly, and
    save the resulting LoRA adapter (not a merged model -- merging is a later,
    explicit step, see PLAN.md Phase 4) to `out_dir`/final_adapter. Returns that
    adapter path.

    Smoke-test options: `max_train_samples` / `max_val_samples` truncate the datasets
    (after a fixed-seed shuffle so the subset isn't just one source), and
    `max_steps` > 0 overrides `num_train_epochs` and stops after that many optimizer
    steps. With max_steps set, eval/save happen every `max_steps` steps instead of
    per epoch. Otherwise eval/save happen every `save_steps` steps, and a rerun with
    the same `out_dir` automatically resumes from the latest checkpoint there (so a
    Colab disconnect doesn't lose the whole run).
    """
    import inspect
    import random

    from peft import LoraConfig, prepare_model_for_kbit_training
    from trl import SFTConfig, SFTTrainer

    if seed is not None:
        # The HF Trainer seeds batching/dropout itself (default 42), but SFTTrainer builds the
        # LoRA adapter BEFORE the Trainer sets that seed, so the adapter's random init was
        # unseeded. Setting it here, before the model and adapter exist, fixes that too.
        from transformers import set_seed

        set_seed(seed)
    seed_kwargs = {"seed": seed, "data_seed": seed} if seed is not None else {}

    if full_ft:
        load_in_4bit = False
    model, tokenizer = _load_base_model_and_tokenizer(model_id, load_in_4bit=load_in_4bit, full_ft=full_ft)
    if load_in_4bit:
        model = prepare_model_for_kbit_training(model)
    print(f"[qlora_train] base weights: "
          f"{'FULL fine-tuning, fp32 master + bf16 FSDP' if full_ft else '4-bit NF4 (QLoRA)' if load_in_4bit else 'unquantized (LoRA)'}")

    train_records = _load_jsonl(train_path)
    val_records = _load_jsonl(val_path)
    rng = random.Random(42)
    if max_train_samples is not None and real_fraction is not None:
        train_records = select_training_subset(
            train_records, max_train_samples, real_fraction=real_fraction, rule_cap=rule_cap
        )
    elif max_train_samples is not None:
        rng.shuffle(train_records)
        train_records = train_records[:max_train_samples]
    if max_val_samples is not None:
        rng.shuffle(val_records)
        val_records = val_records[:max_val_samples]
    print(f"[qlora_train] {len(train_records)} train / {len(val_records)} val examples")

    train_dataset = build_sft_dataset(train_records, tokenizer, target_mode)
    val_dataset = build_sft_dataset(val_records, tokenizer, target_mode)

    lora_config = LoraConfig(
        r=lora_rank,
        lora_alpha=lora_alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules="all-linear",
    )

    # TRL renamed SFTConfig.max_seq_length -> max_length in newer releases; pick
    # whichever this installed version accepts.
    sft_params = inspect.signature(SFTConfig.__init__).parameters
    length_kwarg = "max_length" if "max_length" in sft_params else "max_seq_length"
    if "completion_only_loss" not in sft_params:
        raise RuntimeError(
            "Installed trl is too old for prompt/completion training "
            "(SFTConfig.completion_only_loss missing). Upgrade: pip install -U trl"
        )

    strategy = "steps"
    interval = max_steps if max_steps > 0 else save_steps
    eval_interval = eval_steps or interval
    extra_kwargs = {}
    if full_ft:
        # FSDP2 full shard; transformer blocks wrapped automatically (model._no_split_modules); activation
        # checkpointing inside FSDP (not the Trainer's gradient_checkpointing); full state dict on save.
        extra_kwargs = dict(fsdp="full_shard auto_wrap",
                            fsdp_config={"activation_checkpointing": True, "cpu_ram_efficient_loading": False,
                                         "state_dict_type": "FULL_STATE_DICT"})
        gradient_checkpointing = False
    use_bf16 = _use_bf16()
    print(f"[qlora_train] precision: {'bf16' if use_bf16 else 'fp16'}")

    sft_config = SFTConfig(
        output_dir=out_dir,
        num_train_epochs=num_train_epochs,
        max_steps=max_steps,
        per_device_train_batch_size=per_device_train_batch_size,
        gradient_accumulation_steps=gradient_accumulation_steps,
        learning_rate=learning_rate,
        logging_steps=5 if max_steps > 0 else 10,
        eval_strategy=strategy,
        save_strategy=strategy,
        eval_steps=eval_interval,
        save_steps=interval,
        save_total_limit=1 if full_ft else 2,          # a full checkpoint (weights + optimizer) is 50-250 GB
        bf16=use_bf16,
        fp16=not use_bf16,
        report_to="none",
        gradient_checkpointing=gradient_checkpointing,
        gradient_checkpointing_kwargs={"use_reentrant": False} if gradient_checkpointing else None,
        completion_only_loss=True,
        packing=False,
        **seed_kwargs,
        **extra_kwargs,
        **{length_kwarg: max_seq_length},
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_config,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        peft_config=None if full_ft else lora_config,
    )

    if not use_bf16:
        # fp16 AMP's GradScaler can only unscale fp32 gradients, so every trainable
        # parameter (the LoRA adapters) must be fp32, never bf16/fp16.
        import torch

        n_cast = 0
        for param in trainer.model.parameters():
            if param.requires_grad and param.dtype != torch.float32:
                param.data = param.data.to(torch.float32)
                n_cast += 1
        print(f"[qlora_train] cast {n_cast} trainable params to fp32 for fp16 AMP")

    from transformers.trainer_utils import get_last_checkpoint

    last_ckpt = get_last_checkpoint(out_dir) if Path(out_dir).is_dir() else None
    if last_ckpt:
        print(f"[qlora_train] Resuming from checkpoint {last_ckpt}")
    trainer.train(resume_from_checkpoint=last_ckpt)

    if full_ft:
        return _save_full_model(trainer, tokenizer, out_dir)

    adapter_dir = Path(out_dir) / "final_adapter"
    trainer.model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    print(f"[qlora_train] Saved adapter to {adapter_dir}")
    return str(adapter_dir)


def _save_full_model(trainer, tokenizer, out_dir: str) -> str:
    """Full fine-tuning: gather the FSDP shards into one HF model (fp32), then rank 0 rewrites it as bf16
    (half the disk; scoring runs in bf16 anyway) into <out_dir>/final_model and deletes the fp32 copy."""
    import shutil

    import torch

    fp32_dir = Path(out_dir) / "final_fp32"
    final_dir = Path(out_dir) / "final_model"
    trainer.save_model(str(fp32_dir))
    trainer.accelerator.wait_for_everyone()
    if trainer.accelerator.is_main_process:
        from transformers import AutoModelForCausalLM

        m = AutoModelForCausalLM.from_pretrained(str(fp32_dir), torch_dtype=torch.bfloat16)
        m.config.use_cache = True
        m.save_pretrained(str(final_dir), safe_serialization=True, max_shard_size="5GB")
        tokenizer.save_pretrained(str(final_dir))
        shutil.rmtree(fp32_dir)
        print(f"[qlora_train] Saved full model (bf16) to {final_dir}")
    trainer.accelerator.wait_for_everyone()
    return str(final_dir)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-id", default="microsoft/Phi-4-mini-instruct")
    parser.add_argument("--train-path", required=True)
    parser.add_argument("--val-path", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--lora-rank", type=int, default=DEFAULT_LORA_RANK)
    parser.add_argument("--learning-rate", type=float, default=DEFAULT_LEARNING_RATE)
    parser.add_argument("--epochs", type=float, default=DEFAULT_EPOCHS)
    parser.add_argument("--max-train-samples", type=int, default=None)
    parser.add_argument("--max-val-samples", type=int, default=None)
    parser.add_argument("--max-steps", type=int, default=-1)
    parser.add_argument("--no-4bit", action="store_true", help="plain bf16 LoRA instead of QLoRA")
    parser.add_argument("--gradient-checkpointing", action="store_true")
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--save-steps", type=int, default=100)
    parser.add_argument("--max-seq-length", type=int, default=DEFAULT_MAX_SEQ_LENGTH)
    parser.add_argument("--target-mode", default="full", choices=["full", "verdict", "fix", "explain"])
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--real-fraction", type=float, default=None,
                        help="share of real-code windows in the --max-train-samples subset")
    parser.add_argument("--rule-cap", type=int, default=60)
    parser.add_argument("--full-ft", action="store_true",
                        help="ablation: full fine-tuning (all weights, FSDP, launch with torchrun), no LoRA")
    parser.add_argument("--eval-steps", type=int, default=None, help="eval interval (default: = save interval)")
    args = parser.parse_args()

    run_qlora_training(
        model_id=args.model_id,
        train_path=args.train_path,
        val_path=args.val_path,
        out_dir=args.out_dir,
        lora_rank=args.lora_rank,
        learning_rate=args.learning_rate,
        num_train_epochs=args.epochs,
        max_train_samples=args.max_train_samples,
        max_val_samples=args.max_val_samples,
        max_steps=args.max_steps,
        load_in_4bit=not args.no_4bit,
        gradient_checkpointing=args.gradient_checkpointing,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        save_steps=args.save_steps,
        max_seq_length=args.max_seq_length,
        target_mode=args.target_mode,
        seed=args.seed,
        real_fraction=args.real_fraction,
        rule_cap=args.rule_cap,
        full_ft=args.full_ft,
        eval_steps=args.eval_steps,
    )
    import torch.distributed as dist

    if dist.is_available() and dist.is_initialized():   # clean exit for multi-GPU runs
        dist.destroy_process_group()


if __name__ == "__main__":
    main()
