"""RQ2 human study: blind A/B rating of explanations, base Qwen vs fine-tuned explain adapter.

Items: violation windows of dev REAL code (open source only, never the private set), penalty-free generations
(results/v3/rq2/explanations_{base_qwen,ft_qwen_expl_v1}.jsonl). Stratified by what the two models answered:
    both     both said "violation"           -> pure explanation comparison (main result)
    ft_only  only the fine-tuned model did   -> base says "no violation"
    base_only only the base model did         -> fine-tuned says "no violation"
A/B order is random per item; raters see the analyzer finding (rule id, message, flagged line) as the truth.
For MISRA rules only the rule number is shown (the addon prints no text; our paraphrase is NOT shown because the
fine-tuned explanations are built from it, which would bias raters).

    python scripts/rq2/build_human_study.py                 # writes results/v3/rq2/human_study/
    python scripts/rq2/build_human_study.py --tool          # browser rating tool from the same items (key.jsonl)
    python scripts/rq2/build_human_study.py --import <export.json>   # tool export -> ratings_<rater>.csv
    python scripts/rq2/build_human_study.py --analyze       # after ratings_<rater>.csv files are back
Files: sheet.html + ratings_template.csv + INSTRUCTIONS.md (send), key.jsonl (keep, model behind A/B).
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/rq2"))
from explanation_metrics import lenient_parse  # noqa: E402

OUT = ROOT / "results/v3/rq2/human_study"
MODELS = ("base_qwen", "ft_qwen_expl_v1")
DIMS = ("correct", "clear", "useful")


def load(tag: str) -> dict:
    return {r["sample_id"]: lenient_parse(r["response"])
            for r in map(json.loads, open(ROOT / f"results/v3/rq2/explanations_{tag}.jsonl"))}


def finding(rec: dict, ref: dict) -> str:
    rid = rec["ground_truth_rule_id"]
    if rid.startswith("misra-c2012-"):
        txt = f"MISRA C:2012 Rule {rid.split('-')[-1]}"
    else:
        msg = (rec.get("metadata") or {}).get("message", "").strip()
        tool = rec["source"].split("-", 1)[1] if "-" in rec["source"] else rec["source"]
        txt = f"{tool}: {rid} - {msg}"
    return txt


def flagged_index(code: str, flagged: str | None) -> int | None:
    if not flagged:
        return None
    norm = " ".join(flagged.split())
    for i, line in enumerate(code.split("\n")):
        if " ".join(line.split()) == norm:
            return i
    return None


def show_answer(a: dict) -> str:
    if not a["has_violation"]:
        head = "Verdict: no violation"
    else:
        head = f"Verdict: violation" + (f" &middot; rule given: <code>{html.escape(str(a['rule_id']))}</code>" if a["rule_id"] else "")
    return f"<div class='verdict'>{head}</div><div class='expl'>{html.escape(a['explanation'] or '(empty)')}</div>"


CSS = """
body{font-family:system-ui,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#1d1d1f;background:#fff;line-height:1.45}
h1{font-size:1.5rem} h2{font-size:1.15rem;margin:0 0 6px}
.item{border:1px solid #d0d0d7;border-radius:8px;padding:14px 16px;margin:22px 0;page-break-inside:avoid}
.meta{color:#555;font-size:.9rem;margin-bottom:8px}
.truth{background:#f3f6fb;border-left:4px solid #2a78d6;padding:6px 10px;margin:8px 0;font-size:.95rem}
pre{background:#f7f7f9;padding:8px 0;border-radius:6px;overflow-x:auto;font-size:.85rem;margin:8px 0}
pre span{display:block;padding:0 10px;white-space:pre} pre span.hl{background:#fff1c2}
pre span i{color:#999;font-style:normal;display:inline-block;width:2.2em;user-select:none}
.ab{display:grid;grid-template-columns:1fr 1fr;gap:12px} @media(max-width:700px){.ab{grid-template-columns:1fr}}
.ans{border:1px solid #e0e0e6;border-radius:6px;padding:8px 10px} .ans b{font-size:1.05rem}
.verdict{font-size:.85rem;color:#555;margin:4px 0} .expl{white-space:pre-wrap}
code{font-size:.9em}
"""


def build(seed: int, n_both: int, n_ft: int, n_base: int) -> None:
    dev = {r["sample_id"]: r for r in map(json.loads, open(ROOT / "data/dev_set_v3.jsonl"))}
    ref = {r["sample_id"]: r for r in map(json.loads, open(ROOT / "data/rq2/dev_reference.jsonl"))}
    gen = {t: load(t) for t in MODELS}
    real = sorted(s for s in ref if dev[s]["source"] != "juliet")
    b, f = gen["base_qwen"], gen["ft_qwen_expl_v1"]
    strata = {"both": [s for s in real if b[s]["has_violation"] and f[s]["has_violation"]],
              "ft_only": [s for s in real if f[s]["has_violation"] and not b[s]["has_violation"]],
              "base_only": [s for s in real if b[s]["has_violation"] and not f[s]["has_violation"]]}
    rng = random.Random(seed)
    pick = []
    for name, n in (("both", n_both), ("ft_only", n_ft), ("base_only", n_base)):
        print(f"stratum {name}: {len(strata[name])} available, {n} sampled")
        pick += [(name, s) for s in rng.sample(strata[name], n)]
    rng.shuffle(pick)
    flips = [k % 2 == 0 for k in range(len(pick))]          # exactly half the items show the fine-tuned model as A
    rng.shuffle(flips)

    OUT.mkdir(parents=True, exist_ok=True)
    parts, key = [], []
    for k, (stratum, sid) in enumerate(pick, 1):
        iid = f"E{k:02d}"
        rec, rf = dev[sid], ref[sid]
        order = list(MODELS)[::-1] if flips[k - 1] else list(MODELS)
        code = rec["code"].rstrip("\n")
        hi = flagged_index(code, rf.get("flagged_line"))
        lines = "".join(f"<span{' class=hl' if i == hi else ''}><i>{i + 1}</i>{html.escape(l)}</span>"
                        for i, l in enumerate(code.split("\n")))
        where = f" (line {hi + 1}, highlighted)" if hi is not None else ""
        repo = (rec.get("metadata") or {}).get("repo", "")
        parts.append(
            f"<div class='item' id='{iid}'><h2>{iid}</h2><div class='meta'>project: {html.escape(repo)}</div>"
            f"<div class='truth'><b>Analyzer finding (the truth for this item):</b> {html.escape(finding(rec, rf))}{where}</div>"
            f"<pre>{lines}</pre><div class='ab'>"
            f"<div class='ans'><b>Explanation A</b>{show_answer(gen[order[0]][sid])}</div>"
            f"<div class='ans'><b>Explanation B</b>{show_answer(gen[order[1]][sid])}</div></div></div>")
        key.append({"item": iid, "sample_id": sid, "stratum": stratum, "A": order[0], "B": order[1],
                    "rule_id": rec["ground_truth_rule_id"]})
    page = (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>RQ2 explanation rating</title><style>{CSS}</style></head><body>"
            f"<h1>Rating sheet: explanations of code-review findings ({len(pick)} items)</h1>"
            f"<p>Please read <b>INSTRUCTIONS.md</b> first. Enter your ratings in <b>ratings_template.csv</b> "
            f"(save it as <code>ratings_&lt;your initials&gt;.csv</code>).</p>{''.join(parts)}</body></html>")
    (OUT / "sheet.html").write_text(page)
    (OUT / "key.jsonl").write_text("".join(json.dumps(x) + "\n" for x in key))
    cols = ["item"] + [f"{s}_{d}" for s in "AB" for d in DIMS] + ["prefer", "note"]
    with open(OUT / "ratings_template.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for x in key:
            w.writerow([x["item"]] + [""] * (len(cols) - 1))
    print(f"wrote {OUT}/sheet.html, ratings_template.csv, key.jsonl ({len(pick)} items)")


def analyze() -> None:
    import numpy as np
    from scipy.stats import wilcoxon, binomtest

    key = {x["item"]: x for x in map(json.loads, open(OUT / "key.jsonl"))}
    files = sorted(OUT.glob("ratings_*.csv"))
    files = [p for p in files if p.name != "ratings_template.csv"]
    if not files:
        raise SystemExit("no ratings_<rater>.csv files in " + str(OUT))
    per = {}  # rater -> item -> {model: {dim: score}, prefer: model|None|'='}
    for p in files:
        rater = p.stem.split("_", 1)[1]
        per[rater] = {}
        for r in csv.DictReader(open(p)):
            k = key.get(r["item"])
            if not k or not r.get("A_correct", "").strip():
                continue
            sc = {k[s]: {d: float(r[f"{s}_{d}"]) for d in DIMS if r[f"{s}_{d}"].strip()} for s in "AB"}
            pr = r.get("prefer", "").strip().upper()
            per[rater][r["item"]] = {"scores": sc, "prefer": k[pr] if pr in ("A", "B") else "=" if pr == "=" else None}
    print(f"raters: {', '.join(f'{r} ({len(v)} items)' for r, v in per.items())}")
    for stratum in ("both", "ft_only", "base_only", "all"):
        items = [i for i in key if stratum == "all" or key[i]["stratum"] == stratum]
        print(f"\n== {stratum} ({len(items)} items; mean over raters, then items)")
        for d in DIMS:
            vals = {m: [] for m in MODELS}
            for i in items:
                got = [per[r][i]["scores"] for r in per if i in per[r]]
                if got and all(d in g[m] for g in got for m in MODELS):
                    for m in MODELS:
                        vals[m].append(np.mean([g[m][d] for g in got]))
            a, b = np.array(vals[MODELS[0]]), np.array(vals[MODELS[1]])
            if len(a) == 0:
                continue
            p = wilcoxon(b, a).pvalue if np.any(a != b) else 1.0
            print(f"  {d:8} base {a.mean():.2f}  ft {b.mean():.2f}  diff {b.mean() - a.mean():+.2f}  (n={len(a)}, Wilcoxon p={p:.4f})")
        prefs = [per[r][i]["prefer"] for r in per for i in items if i in per[r]]
        nb, nf, ne = prefs.count(MODELS[0]), prefs.count(MODELS[1]), prefs.count("=")
        if nb + nf:
            print(f"  prefer: ft {nf}, base {nb}, equal {ne}  (sign test p={binomtest(nf, nb + nf).pvalue:.4f})")
    if len(per) >= 2:   # inter-rater agreement on correctness, quadratic-weighted kappa per pair
        from itertools import combinations
        print("\n== inter-rater agreement (correctness, both explanations, quadratic-weighted kappa)")
        for r1, r2 in combinations(per, 2):
            x, y = [], []
            for i in per[r1]:
                if i in per[r2]:
                    for m in MODELS:
                        if "correct" in per[r1][i]["scores"][m] and "correct" in per[r2][i]["scores"][m]:
                            x.append(per[r1][i]["scores"][m]["correct"]); y.append(per[r2][i]["scores"][m]["correct"])
            print(f"  {r1} vs {r2}: kappa_w {_wkappa(np.array(x), np.array(y)):.2f} (n={len(x)})")


def build_tool() -> None:
    """One offline HTML rating tool (scripts/rq2/rating_tool_template.html) from the items in key.jsonl."""
    import hashlib
    dev = {r["sample_id"]: r for r in map(json.loads, open(ROOT / "data/dev_set_v3.jsonl"))}
    ref = {r["sample_id"]: r for r in map(json.loads, open(ROOT / "data/rq2/dev_reference.jsonl"))}
    gen = {t: load(t) for t in MODELS}
    items = []
    for k in map(json.loads, open(OUT / "key.jsonl")):
        sid, rec, rf = k["sample_id"], dev[k["sample_id"]], ref[k["sample_id"]]
        code = rec["code"].rstrip("\n")
        meta = rec.get("metadata") or {}
        f = meta.get("file", "")
        f = f.split(f"/repos/{meta.get('repo', '')}/", 1)[-1]
        ans = lambda m: {"violation": bool(gen[m][sid]["has_violation"]), "rule": gen[m][sid]["rule_id"] or "",
                         "text": gen[m][sid]["explanation"] or ""}
        items.append({"id": k["item"], "repo": meta.get("repo", ""), "file": f, "line": meta.get("line"),
                      "finding": finding(rec, rf), "rule_id": rec["ground_truth_rule_id"], "code": code,
                      "flag": flagged_index(code, rf.get("flagged_line")), "A": ans(k["A"]), "B": ans(k["B"])})
    blob = json.dumps(items, sort_keys=True)
    data = {"dataset_id": "rq2-study-" + hashlib.sha1(blob.encode()).hexdigest()[:10], "title": "Explanation rating",
            "items": items}
    tpl = (ROOT / "scripts/rq2/rating_tool_template.html").read_text()
    out = OUT / "rating_tool.html"
    out.write_text(tpl.replace("/*__DATA__*/null", json.dumps(data).replace("</", "<\\/")))
    print(f"wrote {out} ({len(items)} items, {out.stat().st_size / 1e3:.0f} kB, dataset {data['dataset_id']})")


def import_json(path: Path) -> None:
    ex = json.load(open(path))
    if ex.get("format") != "rq2-rating-export":
        raise SystemExit("not an export of the RQ2 rating tool")
    name = "".join(ch for ch in (ex.get("rater") or "rater") if ch.isalnum() or ch in "-_") or "rater"
    (OUT / f"export_{name}.json").write_text(json.dumps(ex, indent=1))
    cols = ["item"] + [f"{s}_{d}" for s in "AB" for d in DIMS] + ["prefer", "note"]
    done = 0
    with open(OUT / f"ratings_{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in ex["ratings"]:
            vals = [r.get(s, {}).get(d) for s in "AB" for d in DIMS]
            done += all(v is not None for v in vals) and bool(r.get("prefer"))
            w.writerow([r["id"]] + ["" if v is None else v for v in vals] + [r.get("prefer") or "", (r.get("comment") or "").replace("\n", " ")])
    print(f"imported {ex.get('rater')!r}: {done}/{len(ex['ratings'])} items complete -> {OUT}/ratings_{name}.csv")


def _wkappa(x, y, k=5):
    import numpy as np
    o = np.zeros((k, k))
    for a, b in zip(x.astype(int) - 1, y.astype(int) - 1):
        o[a, b] += 1
    w = np.array([[(i - j) ** 2 for j in range(k)] for i in range(k)]) / (k - 1) ** 2
    e = np.outer(o.sum(1), o.sum(0)) / o.sum()
    return 1 - (w * o).sum() / (w * e).sum()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--tool", action="store_true")
    ap.add_argument("--import", dest="imp", type=Path)
    ap.add_argument("--seed", type=int, default=20)
    ap.add_argument("--n", nargs=3, type=int, default=[40, 10, 10], help="items per stratum: both / ft_only / base_only")
    a = ap.parse_args()
    if a.imp:
        import_json(a.imp)
    elif a.tool:
        build_tool()
    elif a.analyze:
        analyze()
    else:
        build(a.seed, *a.n)
