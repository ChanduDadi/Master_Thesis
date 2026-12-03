"""RQ5 part B: cross-tool view on real code (dev set, 596 windows).

On real code the labels are analyzer findings, so "LLM vs analyzer" recall would be circular. Instead:
  A. per labelling tool: does the LLM detect findings of cppcheck, the MISRA addon and clang-tidy equally well?
  B. per rule family: which rules does it detect / miss?  (AUROC of that family's windows against all clean windows)
  C. tool agreement: all three analyzers were rerun on the 155 dev files (data/rq3/dev_file_findings.jsonl);
     for every window we count which tools report something inside it. Does the LLM score rise with the
     number of tools that flag a window?
  D. label noise: "clean" windows in which the rerun finds something vs windows clean for all three tools.

    python scripts/rq5/real_code_view.py     -> stdout, results/v3/rq5/real_code_view.json
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/rq3"))
from check_windows import norm, strip_comments  # noqa: E402
from src.eval.scoring.score_eval import find_score_file  # noqa: E402

D = ROOT / "results/v3"
MODELS = {"Qwen ft s42": "ft_qwen_v3_full1ep", "Qwen ft s43": "ft_qwen_v3_full1ep_s43", "Qwen ft s44": "ft_qwen_v3_full1ep_s44",
          "Phi ft": "ft_phi_v3_full1ep", "Qwen base": "base_qwen_v3", "Phi base": "base_phi_v3"}
MISRA_GROUP = {"2": "2 unused code", "5": "5 identifiers", "7": "7 literals", "8": "8 declarations", "9": "9 initialisation",
               "10": "10 essential types", "11": "11 pointer conversions", "12": "12 expressions", "13": "13 side effects",
               "14": "14 control expressions", "15": "15 control flow", "16": "16 switch", "17": "17 functions",
               "18": "18 pointers/arrays", "19": "19 overlapping storage", "20": "20 preprocessor", "21": "21 standard library"}


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    d = pos[:, None] - neg[None, :]
    return float(((d > 0) + 0.5 * (d == 0)).mean())


def boot_auc(pos, neg, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    v = [auc(rng.choice(pos, len(pos)), rng.choice(neg, len(neg))) for _ in range(n)]
    return np.percentile(v, [2.5, 97.5])


def tool_of(source: str) -> str:
    if "clean" in source:
        return "clean"
    if source.endswith("cppcheck-misra"):
        return "cppcheck-misra"
    if "clang" in source:
        return "clang-tidy"
    return "cppcheck"


def family(rule: str) -> str:
    m = re.match(r"misra-c2012-(\d+)\.", rule)
    if m:
        return "MISRA " + MISRA_GROUP.get(m.group(1), m.group(1))
    return rule


def main() -> None:
    dev = [r for r in map(json.loads, open(ROOT / "data/dev_set_v3.jsonl")) if r["source"] != "juliet"]
    loc = {r["sample_id"]: r["file"] for r in map(json.loads, open(ROOT / "data/rq3/dev_window_check.jsonl"))}
    by_file = collections.defaultdict(list)
    for f in map(json.loads, open(ROOT / "data/rq3/dev_file_findings.jsonl")):
        by_file[f["file"]].append(f)
    cache: dict[str, list[str]] = {}
    for r in dev:
        meta = r["metadata"] if isinstance(r["metadata"], dict) else eval(r["metadata"])  # noqa: S307 (own data)
        ln, path = int(meta["line"]), loc[r["sample_id"]]
        if path not in cache:
            cache[path] = [norm(l) for l in strip_comments(Path(path).read_text(encoding="utf-8", errors="replace"))]
        fl = cache[path]
        wl = {norm(l) for l in strip_comments(r["code"]) if norm(l)}
        lo = hi = ln - 1                       # grow the span from the recorded line while lines belong to the window
        while lo - 1 >= 0 and ln - 1 - (lo - 1) <= 25 and (fl[lo - 1] == "" or fl[lo - 1] in wl):
            lo -= 1
        while hi + 1 < len(fl) and (hi + 1) - (ln - 1) <= 25 and (fl[hi + 1] == "" or fl[hi + 1] in wl):
            hi += 1
        while lo < hi and fl[lo] == "":
            lo += 1
        while hi > lo and fl[hi] == "":
            hi -= 1
        inside = [f for f in by_file.get(path, []) if lo + 1 <= f["line"] <= hi + 1]
        r["_tools"] = sorted({f["tool"] for f in inside})
        r["_span"] = hi - lo + 1
        r["_viol"] = str(r["ground_truth_violation"]) == "True"
        r["_tool"] = tool_of(r["source"])
        r["_family"] = family(str(r["ground_truth_rule_id"])) if r["_viol"] else "clean"
    S = {n: {x["sample_id"]: x["score"] for x in json.load(open(find_score_file(t, "dev")))} for n, t in MODELS.items()}
    qw = [n for n in MODELS if n.startswith("Qwen ft")]

    def sc(name, rows):
        return np.array([S[name][r["sample_id"]] for r in rows], float)

    def qmean(rows):                            # mean over the three Qwen seeds of the per-sample score
        return np.mean([sc(n, rows) for n in qw], axis=0)

    clean = [r for r in dev if not r["_viol"]]
    viol = [r for r in dev if r["_viol"]]
    out = {}
    print(f"{len(dev)} real windows: {len(viol)} violation, {len(clean)} clean; median located span {int(np.median([r['_span'] for r in dev]))} lines")

    def table(title, groups, min_n=8):
        print(f"\n{title}\n{'group':40s} {'n':>4s}  {'Qwen ft AUROC (3-seed mean) [95% CI]':38s} {'flagged':>8s}  {'Phi ft':>7s}  {'Qwen base':>9s}")
        res = {}
        for g, rows in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            if len(rows) < min_n:
                continue
            a = float(np.mean([auc(sc(n, rows), sc(n, clean)) for n in qw]))
            lo, hi = boot_auc(qmean(rows), qmean(clean))
            flag = float(np.mean([(sc(n, rows) >= 0).mean() for n in qw]))
            print(f"{g:40s} {len(rows):4d}  {a:.3f} [{lo:.2f}, {hi:.2f}]{'':20s} {flag:8.2f}  {auc(sc('Phi ft', rows), sc('Phi ft', clean)):7.3f}  {auc(sc('Qwen base', rows), sc('Qwen base', clean)):9.3f}")
            res[g] = {"n": len(rows), "qwen_ft_auroc": a, "ci": [float(lo), float(hi)], "qwen_ft_flag_rate": flag}
        return res

    print(f"clean windows flagged by the verdict (false alarms): Qwen ft {np.mean([(sc(n, clean) >= 0).mean() for n in qw]):.2f}, Phi ft {(sc('Phi ft', clean) >= 0).mean():.2f}")
    g = collections.defaultdict(list)
    for r in viol:
        g[r["_tool"]].append(r)
    out["by_tool"] = table("A. by labelling tool (violation windows of that tool vs all clean windows)", g, 1)
    g = collections.defaultdict(list)
    for r in viol:
        g[r["_family"]].append(r)
    out["by_family"] = table("B. by rule family (n >= 8)", g)
    g = collections.defaultdict(list)
    for r in viol:
        g[f"violation, {len(r['_tools'])} tool(s) report inside the window"].append(r)
    out["by_agreement"] = table("C. violation windows by number of tools that report something inside (rerun on Alex)", g, 1)

    dirty = [r for r in clean if r["_tools"]]
    pure = [r for r in clean if not r["_tools"]]
    print(f"\nD. 'clean' windows: {len(pure)} clean for all three tools on the rerun, {len(dirty)} with >= 1 finding inside "
          f"(tools: {dict(collections.Counter(t for r in dirty for t in r['_tools']))})")
    for name in ("Qwen ft s42", "Qwen ft s43", "Qwen ft s44", "Phi ft", "Qwen base"):
        print(f"  {name:12s} flagged: pure clean {(sc(name, pure) >= 0).mean():.2f}, clean-with-findings {(sc(name, dirty) >= 0).mean():.2f}; "
              f"AUROC(clean-with-findings vs pure clean) {auc(sc(name, dirty), sc(name, pure)):.3f}; "
              f"AUROC(violations vs pure clean) {auc(sc(name, viol), sc(name, pure)):.3f} (vs all clean {auc(sc(name, viol), sc(name, clean)):.3f})")
    lo, hi = boot_auc(qmean(dirty), qmean(pure))
    print(f"  Qwen ft 3-seed mean score: AUROC(clean-with-findings vs pure clean) {auc(qmean(dirty), qmean(pure)):.3f} [{lo:.2f}, {hi:.2f}]")
    out["clean_split"] = {"pure": len(pure), "with_findings": len(dirty)}
    (D / "rq5/real_code_view.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
