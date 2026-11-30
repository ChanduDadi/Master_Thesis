"""RQ2 step 3: automatic explanation metrics (CPU, login node is fine).

For every generated answer (scripts/rq2/generate_explanations.py) on the real-code samples:
  detection     has_violation as generated (violations: recall; clean: false-alarm rate)
  rule exact    generated rule_id == labelled rule (MISRA ids normalised to "misra-<n>.<m>")
  rule family   same MISRA chapter (e.g. 10.x) / same check id for other tools
  quote         the explanation contains the flagged line (whitespace-normalised)       [strict]
  mention       the explanation names an identifier that occurs on the flagged line and on no
                other line of the window (only samples where such an identifier exists) [lenient]
All explanation metrics are reported over ALL labelled violations (a miss counts as wrong), with
Wilson 95% intervals; two tags are compared with exact McNemar tests on the same samples.
The flagged line needs the source files, so quote/mention exist for the dev set only.

    python scripts/rq2/explanation_metrics.py --tags base_qwen ft_qwen_expl_v1
    python scripts/rq2/explanation_metrics.py --tags base_qwen ft_qwen_expl_v1 --private   (aggregates only)
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_KEYWORDS = set("if else for while do switch case default break continue return goto sizeof typedef struct union enum "
                "static extern const volatile inline void char short int long float double signed unsigned define "
                "include ifdef ifndef endif undef elif defined NULL true false".split())


def lenient_parse(resp: str) -> dict:
    m = re.search(r"\{.*\}", resp, re.S)
    if m:
        try:
            o = json.loads(m.group(0))
            if isinstance(o, dict):
                return {"has_violation": bool(o.get("has_violation", False)), "rule_id": o.get("rule_id"),
                        "explanation": str(o.get("explanation") or ""), "parse": "ok"}
        except json.JSONDecodeError:
            pass
    # truncated / malformed JSON: salvage the three fields
    hv = re.search(r'"has_violation"\s*:\s*(true|false)', resp)
    rid = re.search(r'"rule_id"\s*:\s*"([^"]*)"', resp)
    ex = re.search(r'"explanation"\s*:\s*"((?:[^"\\]|\\.)*)', resp, re.S)
    return {"has_violation": bool(hv and hv.group(1) == "true"), "rule_id": rid.group(1) if rid else None,
            "explanation": ex.group(1) if ex else "", "parse": "salvaged" if hv else "failed"}


def norm_rule(rule) -> tuple[str, str]:
    """(exact id, family) in a comparable form."""
    if not rule:
        return "", ""
    r = str(rule).strip().lower()
    if "misra" in r:
        m = re.search(r"(?:2012|rule)\D*?(\d+)\s*[.\-_]\s*(\d+)", r) or re.search(r"(\d+)\s*[.\-_]\s*(\d+)\s*$", r.replace("2012", ""))
        if m:
            return f"misra-{m.group(1)}.{m.group(2)}", f"misra-{m.group(1)}"
        return "misra-?", "misra-?"
    r = r.split(",")[0]
    return r, r


def nws(s: str) -> str:
    return " ".join(s.split())


def unique_ids(code: str, flagged: str) -> set[str]:
    lines = [nws(l) for l in code.splitlines()]
    try:
        k = lines.index(flagged)
    except ValueError:
        return set()
    other = set()
    for i, l in enumerate(lines):
        if i != k and l != flagged:
            other |= set(_ID.findall(l))
    return {t for t in _ID.findall(flagged) if t not in other and t not in _KEYWORDS and len(t) >= 3}


def wilson(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{k}/{n} = {p:.3f} [{max(0, c - h):.3f}, {min(1, c + h):.3f}]"


def mcnemar(a: list[bool], b: list[bool]) -> str:
    x = sum(1 for i, j in zip(a, b) if i and not j)
    y = sum(1 for i, j in zip(a, b) if j and not i)
    n = x + y
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(0, min(x, y) + 1)) / 2 ** n)
    return f"{x} vs {y}, p = {p:.4f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--private", action="store_true")
    args = ap.parse_args()
    if args.private:
        data, gen_dir, out = ROOT / "private/industrial_eval_v1.jsonl", ROOT / "private/results/rq2", ROOT / "private/results/rq2"
        ref = {}
    else:
        data, gen_dir, out = ROOT / "data/dev_set_v3.jsonl", ROOT / "results/v3/rq2", ROOT / "results/v3/rq2"
        ref = {r["sample_id"]: r for r in map(json.loads, open(ROOT / "data/rq2/dev_reference.jsonl"))}
    samples = [r for r in map(json.loads, open(data)) if r["source"] != "juliet"]
    viol = [r for r in samples if r["ground_truth_violation"]]
    clean = [r for r in samples if not r["ground_truth_violation"]]
    lines, per_tag, summary = [], {}, {}
    lines.append(f"{'private set' if args.private else 'dev real code'}: {len(viol)} violations, {len(clean)} clean windows")
    for tag in args.tags:
        gen = {r["sample_id"]: lenient_parse(r["response"]) for r in map(json.loads, open(gen_dir / f"explanations_{tag}.jsonl"))}
        m = {k: [] for k in ("detected", "exact", "family", "quote", "mention")}
        length = []
        for r in viol:
            g = gen[r["sample_id"]]
            det = g["has_violation"]
            ge, gf = norm_rule(g["rule_id"])
            te, tf = norm_rule(r["ground_truth_rule_id"])
            m["detected"].append(det)
            m["exact"].append(det and ge == te)
            m["family"].append(det and gf == tf)
            if det:
                length.append(len(g["explanation"]))
            fl = (ref.get(r["sample_id"]) or {}).get("flagged_line")
            if fl:
                expl = nws(g["explanation"])
                m["quote"].append(det and fl in expl)
                ids = unique_ids(r["code"], fl)
                m["mention"].append(None if not ids else bool(det and set(_ID.findall(expl)) & ids))
            elif not args.private:
                m["quote"].append(None)
                m["mention"].append(None)
        fa = [gen[r["sample_id"]]["has_violation"] for r in clean]
        parse = [gen[r["sample_id"]]["parse"] for r in samples]
        per_tag[tag] = m
        lines.append(f"\n== {tag} ==")
        lines.append(f"  parse: ok {parse.count('ok')}, salvaged {parse.count('salvaged')}, failed {parse.count('failed')}")
        lines.append(f"  false alarms on clean      {wilson(sum(fa), len(fa))}")
        summary[tag] = {"false_alarm": [sum(fa), len(fa)]}
        for k, name in (("detected", "violation detected"), ("exact", "rule id exact"), ("family", "rule family"),
                        ("quote", "quotes flagged line"), ("mention", "mentions flagged-line identifier")):
            v = [x for x in m[k] if x is not None]
            if v:
                lines.append(f"  {name:32s} {wilson(sum(v), len(v))}")
                summary[tag][k] = [sum(v), len(v)]
        nd = sum(m["detected"])
        if nd:
            lines.append(f"  given detected (n={nd}): rule exact {sum(m['exact']) / nd:.3f}, family {sum(m['family']) / nd:.3f}"
                         + (f", quote {sum(bool(x) for x in m['quote']) / nd:.3f}" if m["quote"] else "")
                         + f"; mean explanation length {sum(length) / len(length):.0f} chars")
    if len(args.tags) >= 2:
        a, b = args.tags[0], args.tags[-1]
        lines.append(f"\n== paired, {b} vs {a} (exact McNemar: only-{b} vs only-{a}) ==")
        for k in ("detected", "exact", "family", "quote", "mention"):
            pa, pb = per_tag[a][k], per_tag[b][k]
            idx = [i for i in range(len(pa)) if pa[i] is not None and pb[i] is not None]
            if idx:
                lines.append(f"  {k:10s} {mcnemar([pb[i] for i in idx], [pa[i] for i in idx])}")
    text = "\n".join(lines)
    print(text)
    name = "explanation_metrics_" + "_vs_".join(args.tags)
    (out / f"{name}.txt").write_text(text + "\n")
    (out / f"{name}.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
