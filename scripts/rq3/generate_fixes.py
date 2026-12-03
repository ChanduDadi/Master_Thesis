"""RQ3 step 4: let a (base or fine-tuned) model propose fixes for the fix cases (GPU).

Prompt: src.eval.fix_check.fix_verifier.build_fix_prompt (one canonical prompt for all models) on the RAW
window (comments kept, so the patch does not silently drop comments/suppressions). For MISRA the
cppcheck message is only "misra violation (use --rule-texts...)", so it is replaced by the rule
name ("MISRA C:2012 Rule 10.4"); rule texts are not shipped (licence). The message also names
the flagged line (number inside the snippet + its text), otherwise the model has to guess it. Greedy decoding, 4-bit NF4
(same loading as all evaluations), batched with left padding.

    python scripts/rq3/generate_fixes.py --model-id Qwen/Qwen2.5-Coder-7B-Instruct --tag base_qwen
Output: results/v3/rq3/fixes_<tag>.jsonl  {case_id, prompt_rule, response, patch}
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import build_fix_prompt, extract_code_block  # noqa: E402


def issue_text(case: dict) -> tuple[str, str]:
    """(rule, message) for build_fix_prompt; the message names the flagged line of the snippet."""
    rule, msg = case["rule_id"], case.get("message") or ""
    if rule.startswith("misra-c2012-"):
        rule, msg = f"MISRA C:2012 Rule {rule[len('misra-c2012-'):]}", ""
    k = case["line"] - case["start"]  # 1-based line inside the window
    flagged = case["window"].split("\n")[k - 1].strip()
    where = f"(line {k} of the snippet: `{flagged}`)"
    return rule, f"{msg} {where}".strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-id", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cases", default=str(ROOT / "data/rq3/fix_cases_dev.jsonl"))
    ap.add_argument("--out-dir", default=str(ROOT / "results/v3/rq3"))
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--max-new-tokens", type=int, default=1024)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--num-samples", type=int, default=1, help="1 = greedy; >1 = sampled candidates per case")
    ap.add_argument("--temperature", type=float, default=0.8)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--num-shards", type=int, default=1)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--repetition-penalty", type=float, default=None,
                    help="default: inherit the model's generation_config (Qwen: 1.1, Phi: none) as in all runs up "
                         "to 16 Nov; 1.0 = off (tags *_rp1)")
    ap.add_argument("--resume", action="store_true", help="continue an unfinished output file")
    args = ap.parse_args()

    import torch
    from src.eval.scoring.run_baseline_eval import _load_model

    cases = [json.loads(l) for l in open(args.cases)][: args.limit]
    cases = cases[args.shard::args.num_shards]
    torch.manual_seed(args.seed + args.shard)
    model, tok = _load_model(args.model_id, adapter_path=args.adapter)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    suffix = f".shard{args.shard}of{args.num_shards}" if args.num_shards > 1 else ""
    out = Path(args.out_dir) / f"fixes_{args.tag}{suffix}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    # resume: keep the cases that already have all their samples (a job that hit the time limit can be
    # resubmitted with the same arguments); incomplete cases are generated again
    kept: list[str] = []
    if args.resume and out.exists():
        per_case: dict[str, list[str]] = {}
        for line in open(out):
            try:
                per_case.setdefault(json.loads(line)["case_id"], []).append(line)
            except json.JSONDecodeError:
                pass
        need = max(1, args.num_samples)
        kept = [l for ls in per_case.values() if len(ls) == need for l in ls]
        have = {cid for cid, ls in per_case.items() if len(ls) == need}
        cases = [c for c in cases if c["case_id"] not in have]
        print(f"resume: {len(have)} cases already done, {len(cases)} to go", flush=True)
    with open(out, "w") as fh:
        fh.writelines(kept)
        fh.flush()
        for i in range(0, len(cases), args.batch_size):
            batch = cases[i:i + args.batch_size]
            texts = []
            for c in batch:
                rule, msg = issue_text(c)
                texts.append(tok.apply_chat_template(build_fix_prompt(c["window"], rule, msg),
                                                     add_generation_prompt=True, tokenize=False))
            enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
            with torch.no_grad():
                sampling = dict(do_sample=True, temperature=args.temperature, top_p=args.top_p,
                                num_return_sequences=args.num_samples) if args.num_samples > 1 else dict(do_sample=False)
                if args.repetition_penalty is not None:
                    sampling["repetition_penalty"] = args.repetition_penalty
                gen = model.generate(**enc, max_new_tokens=args.max_new_tokens, pad_token_id=tok.pad_token_id,
                                     **sampling)
            k = max(1, args.num_samples)
            for j, g in enumerate(gen[:, enc["input_ids"].shape[1]:]):
                c = batch[j // k]
                resp = tok.decode(g, skip_special_tokens=True)
                fh.write(json.dumps({"case_id": c["case_id"], "sample": j % k, "prompt_rule": issue_text(c)[0],
                                     "response": resp, "patch": extract_code_block(resp)}) + "\n")
            fh.flush()
            print(f"  {min(i + args.batch_size, len(cases))}/{len(cases)} cases, {time.time() - t0:.0f} s", flush=True)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
