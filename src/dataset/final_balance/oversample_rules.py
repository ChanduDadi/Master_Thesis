"""Mild oversampling of rare real-code rules in the v3 training split.

For every real-code rule id (source != juliet, has_violation, rule_id set) with fewer than
--target examples, repeat its examples until it has min(target, max_repeat * n) examples
(each example repeated as evenly as possible). The same number of extra real-code CLEAN windows
(sampled without replacement) is added so violation vs clean stays balanced. Juliet is unchanged.
Output is shuffled (seed 42). Writes a summary JSON next to the output file.

--mode random (control run): the same NUMBER of extra violations and the SAME extra clean windows as --mode rare,
but the extra violations are drawn uniformly at random (without replacement) from all real-code violations, so the
rule distribution stays as in the original data. Separates "rare-rule balance" from "more data / more steps".

--mode real-repeat --real-factor F: every real-code (non-Juliet) window appears F times in total (F = 2: each real
window twice; a fractional part is filled with a random sample of real windows). Juliet stays once. Tests whether
more training on real code helps without repeating Juliet (near-duplicates).

    python src/dataset/final_balance/oversample_rules.py --target 60 --max-repeat 4 \
        --out data/splits_v3/os60x4/train_os60x4.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--train", default="data/splits_v3/train.jsonl")
    p.add_argument("--out", required=True)
    p.add_argument("--target", type=int, default=60)
    p.add_argument("--max-repeat", type=int, default=4)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--mode", choices=["rare", "random", "real-repeat"], default="rare")
    p.add_argument("--real-factor", type=float, default=2.0, help="only for --mode real-repeat")
    a = p.parse_args()
    rng = random.Random(a.seed)

    rows = [json.loads(l) for l in open(a.train)]
    if a.mode == "real-repeat":
        real_repeat(rows, a, rng)
        return
    by_rule: dict[str, list[dict]] = defaultdict(list)
    clean_real = []
    for r in rows:
        if r["source"] == "juliet":
            continue
        if r["target"]["has_violation"] and r["target"]["rule_id"]:
            by_rule[r["target"]["rule_id"]].append(r)
        elif not r["target"]["has_violation"]:
            clean_real.append(r)

    extra_viol, summary = [], {}
    for rule, ex in sorted(by_rule.items()):
        n = len(ex)
        new_n = max(n, min(a.target, a.max_repeat * n))
        k = new_n - n
        order = ex[:]
        rng.shuffle(order)
        extra_viol += [order[i % n] for i in range(k)]      # cycle -> repeats are spread evenly
        summary[rule] = {"before": n, "after": new_n}

    if len(extra_viol) > len(clean_real):
        raise SystemExit("not enough clean windows to keep the balance")
    extra_clean = rng.sample(clean_real, len(extra_viol))

    if a.mode == "random":
        all_viol = [r for ex in by_rule.values() for r in ex]
        extra_viol = random.Random(a.seed + 1).sample(all_viol, len(extra_viol))
        counts = defaultdict(int)
        for r in extra_viol:
            counts[r["target"]["rule_id"]] += 1
        summary = {rule: {"before": len(ex), "after": len(ex) + counts[rule]} for rule, ex in sorted(by_rule.items())}

    out_rows = rows + extra_viol + extra_clean
    rng.shuffle(out_rows)
    with open(a.out, "w") as f:
        for r in out_rows:
            f.write(json.dumps(r) + "\n")

    info = {"train": a.train, "mode": a.mode, "target": a.target, "max_repeat": a.max_repeat, "seed": a.seed,
            "rows_before": len(rows), "rows_after": len(out_rows),
            "extra_violations": len(extra_viol), "extra_clean": len(extra_clean),
            "rules_oversampled": sum(v["after"] > v["before"] for v in summary.values()),
            "per_rule": summary}
    json.dump(info, open(a.out.replace(".jsonl", "_summary.json"), "w"), indent=1)
    print(f"rows {len(rows)} -> {len(out_rows)} | +{len(extra_viol)} violations, +{len(extra_clean)} clean | "
          f"{info['rules_oversampled']} of {len(summary)} rules oversampled | written {a.out}")


def real_repeat(rows: list[dict], a, rng: random.Random) -> None:
    real = [r for r in rows if r["source"] != "juliet"]
    whole, frac = int(a.real_factor), a.real_factor - int(a.real_factor)
    extra = real * (whole - 1) + rng.sample(real, round(frac * len(real)))
    out_rows = rows + extra
    rng.shuffle(out_rows)
    with open(a.out, "w") as f:
        for r in out_rows:
            f.write(json.dumps(r) + "\n")
    n_viol = sum(r["target"]["has_violation"] for r in extra)
    info = {"train": a.train, "mode": a.mode, "real_factor": a.real_factor, "seed": a.seed,
            "rows_before": len(rows), "rows_after": len(out_rows), "real_windows": len(real),
            "extra_rows": len(extra), "extra_violations": n_viol, "extra_clean": len(extra) - n_viol}
    json.dump(info, open(a.out.replace(".jsonl", "_summary.json"), "w"), indent=1)
    print(f"rows {len(rows)} -> {len(out_rows)} | real windows x{a.real_factor} (+{len(extra)}: {n_viol} violations, "
          f"{len(extra) - n_viol} clean) | Juliet unchanged | written {a.out}")


if __name__ == "__main__":
    main()
