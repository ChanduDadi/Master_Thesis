"""RQ3: human spot-check of the LLM review labels.

Samples items from the reviewed v2 passes (the items that count for the "verified and correct" rate)
of all reviews, stratified by the LLM label (C vs not C), and writes a blind sheet:
    results/v3/rq3/spot_check/sheet.md    items S01.. (same layout as the review sheets, no LLM label)
    results/v3/rq3/spot_check/labels.csv  to be filled in by the human (C / B / N / U)
    results/v3/rq3/spot_check/key.jsonl   LLM label and origin of every item (do NOT open before labelling)
After labelling:  python scripts/rq3/build_spot_check.py --analyze
Second annotator (supervisor, 40 items):  --out spot_check_supervisor --n 24 16 --seed 11  (then --analyze --out ..)
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "results/v3/rq3"
REVIEWS = ("manual_review", "manual_review_v2", "manual_review_ft1")
OUT = D / "spot_check"


def items() -> list[dict]:
    out, seen = [], set()
    for rv in REVIEWS:
        lab = {r["review_id"]: r for r in csv.DictReader(open(D / rv / "labels.csv"))}
        sheet = (D / rv / "sheet.md").read_text()
        parts = re.split(r"\n---\n+(?=## R\d+)", sheet)
        body = {re.match(r"## (R\d+)", p).group(1): p for p in parts[1:]}
        ver: dict[str, dict] = {}
        for k in map(json.loads, open(D / rv / "key.jsonl")):
            tag = k["tag"]
            if tag not in ver:
                ver[tag] = {r["case_id"]: r for r in map(json.loads, open(D / f"verified_{tag}.jsonl"))}
            if not ver[tag][k["case_id"]].get("v2_success") or k["case_id"] in seen:  # one item per case
                continue
            seen.add(k["case_id"])
            rid = k["review_id"]
            out.append({"review": rv, "review_id": rid, "tag": tag, "case_id": k["case_id"],
                        "llm_label": lab[rid]["label"], "llm_note": lab[rid]["note"],
                        "body": re.sub(r"^## R\d+", "", body[rid]).strip("\n-")})
    return out


def build(n_c: int, n_other: int, seed: int) -> None:
    its = items()
    rng = random.Random(seed)
    c = [i for i in its if i["llm_label"] == "C"]
    o = [i for i in its if i["llm_label"] != "C"]
    print(f"{len(its)} reviewed v2 passes: {len(c)} labelled C, {len(o)} not C")
    pick = rng.sample(c, n_c) + rng.sample(o, n_other)
    rng.shuffle(pick)
    OUT.mkdir(exist_ok=True)
    head = (D / "manual_review_v2/sheet.md").read_text().split("\n---\n")[0]
    head = re.sub(r"\d+ items\..*", f"{len(pick)} items. Write your label in `labels.csv` (column `label`).", head)
    md, key = [head.rstrip()], []
    for n, it in enumerate(pick, 1):
        sid = f"S{n:02d}"
        md.append(f"\n\n---\n\n## {sid}{it['body']}")
        key.append({"spot_id": sid, **{k: it[k] for k in ("review", "review_id", "tag", "case_id", "llm_label", "llm_note")}})
    (OUT / "sheet.md").write_text("".join(md) + "\n")
    (OUT / "key.jsonl").write_text("".join(json.dumps(k) + "\n" for k in key))
    if not (OUT / "labels.csv").exists():
        (OUT / "labels.csv").write_text("spot_id,label,note\n" + "".join(f"{k['spot_id']},,\n" for k in key))
    print(f"wrote {OUT}/sheet.md, labels.csv, key.jsonl ({len(pick)} items)")


def analyze() -> None:
    key = {k["spot_id"]: k for k in map(json.loads, open(OUT / "key.jsonl"))}
    rows = [r for r in csv.DictReader(open(OUT / "labels.csv")) if r["label"].strip()]
    if not rows:
        raise SystemExit("labels.csv is still empty")
    pairs = [(r["label"].strip().upper(), key[r["spot_id"]]["llm_label"], r["spot_id"]) for r in rows]
    used = [(h, l, s) for h, l, s in pairs if h != "U"]
    agree = sum((h == "C") == (l == "C") for h, l, _ in used)
    n = len(used)
    ph, pl = sum(h == "C" for h, _, _ in used) / n, sum(l == "C" for _, l, _ in used) / n
    pe = ph * pl + (1 - ph) * (1 - pl)
    kappa = (agree / n - pe) / (1 - pe) if pe < 1 else float("nan")
    print(f"{len(rows)} labelled, {len(rows) - n} unsure (left out)")
    print(f"agreement on correct / not correct: {agree}/{n} = {agree / n:.2f}, Cohen's kappa {kappa:.2f}")
    print(f"LLM said C: human agrees in {sum(h == 'C' for h, l, _ in used if l == 'C')}/{sum(l == 'C' for _, l, _ in used)}")
    print(f"LLM said not C: human agrees in {sum(h != 'C' for h, l, _ in used if l != 'C')}/{sum(l != 'C' for _, l, _ in used)}")
    for h, l, s in pairs:
        if (h == "C") != (l == "C"):
            print(f"  disagree {s}: human {h}, LLM {l} ({key[s]['review']} {key[s]['review_id']}: {key[s]['llm_note']})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--n", nargs=2, type=int, default=[12, 8], help="items labelled C / not C by the LLM")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="spot_check", help="folder under results/v3/rq3")
    a = ap.parse_args()
    OUT = D / a.out
    analyze() if a.analyze else build(a.n[0], a.n[1], a.seed)
