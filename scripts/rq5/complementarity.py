"""RQ5 part A: static analyzers vs LLMs on Juliet snippets (ground truth independent of the tools).

In:  results/v3/rq5/juliet_findings.jsonl (scripts/rq5/analyze_juliet.py), scores_<tag>_{holdout,dev}.json (results/v3)
A tool "detects" a sample when it reports a finding that matches the sample's CWE (TARGETED below; the
id lists were fixed after looking at which ids the tools emit on these snippets, see logbook). Generic
findings (unusedFunction, const pointer, unsafe-API notes) fire on good and bad code alike and are not counted.
The LLM "detects" when score >= 0 (the model's own verdict: logit(true) - logit(false)).

    python scripts/rq5/complementarity.py            -> tables on stdout, results/v3/rq5/complementarity.json
"""
from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import wilson  # noqa: E402
from src.eval.scoring.score_eval import find_score_file  # noqa: E402

D = ROOT / "results/v3"
NULLP = {"nullPointer", "nullPointerRedundantCheck", "nullPointerDefaultArg", "ctunullpointer",
         "clang-analyzer-core.NullDereference", "clang-analyzer-core.NonNullParamChecker"}
DIV = {"zerodiv", "zerodivcond", "clang-analyzer-core.DivideZero", "clang-analyzer-optin.taint.TaintedDiv"}
BUF = {"arrayIndexOutOfBounds", "arrayIndexOutOfBoundsCond", "bufferAccessOutOfBounds", "outOfBounds",
       "clang-analyzer-security.ArrayBound", "clang-analyzer-alpha.security.ArrayBoundV2", "buffer"}
TARGETED = {"CWE476": NULLP, "CWE369": DIV, "CWE121": BUF, "CWE122": BUF,
            "CWE134": {"format", "clang-analyzer-security.insecureAPI.vfork", "wrongPrintfScanfArgNum",
                       "clang-analyzer-optin.taint.GenericTaint", "bugprone-format-string"},
            "CWE190": {"integerOverflow", "integerOverflowCond", "integer", "bugprone-implicit-widening-of-multiplication-result"}}
TOOLS = ("cppcheck", "clang-tidy", "flawfinder")
MODELS = {"Qwen ft (s42)": "ft_qwen_v3_full1ep", "Qwen ft (s43)": "ft_qwen_v3_full1ep_s43",
          "Qwen ft (s44)": "ft_qwen_v3_full1ep_s44", "Qwen base": "base_qwen_v3",
          "Phi ft": "ft_phi_v3_full1ep", "Phi base": "base_phi_v3"}


def rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n) if n else (0, 0)
    return f"{k:3d}/{n:<3d} {k / max(n, 1):.2f} [{lo:.2f}, {hi:.2f}]"


def mcnemar(b: int, c: int) -> float:
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def main() -> None:
    rows = [json.loads(l) for l in open(D / "rq5/juliet_findings.jsonl")]
    for r in rows:
        tgt = TARGETED[r["cwe_id"]]
        for t in TOOLS:
            r["det_" + t] = any(f["id"] in tgt or any(p in tgt for p in f["id"].split(",")) for f in r[t])
        r["det_any_tool"] = any(r["det_" + t] for t in TOOLS)
    scores = {}
    for name, tag in MODELS.items():
        s = {}
        for part in ("holdout", "dev"):
            s.update({x["sample_id"]: x["score"] for x in json.load(open(find_score_file(tag, part)))})
        scores[name] = s
    out = {}
    for part, title in (("holdout", "CWE holdout (CWE369 / CWE476, never trained on)"),
                        ("dev_juliet", "dev Juliet (6 CWEs: 121/122/134/190 seen in training, 369/476 not)")):
        R = [r for r in rows if r["set"] == part]
        bad, good = [r for r in R if r["violation"]], [r for r in R if not r["violation"]]
        print(f"\n=== {title}: {len(bad)} bad, {len(good)} good")
        print(f"{'detector':22s} {'recall (bad flagged)':28s} {'false alarms (good flagged)':28s}")
        res = {}
        for key, label in [("det_" + t, t) for t in TOOLS] + [("det_any_tool", "any analyzer")]:
            kb, kg = sum(r[key] for r in bad), sum(r[key] for r in good)
            print(f"{label:22s} {rate(kb, len(bad)):28s} {rate(kg, len(good)):28s}")
            res[label] = {"tp": kb, "fp": kg}
        fa = sum(r["det_any_tool"] for r in good)
        for name, s in scores.items():
            kb, kg = sum(s[r["sample_id"]] >= 0 for r in bad), sum(s[r["sample_id"]] >= 0 for r in good)
            # recall at the analyzers' false-alarm level: strictest threshold with <= fa good samples flagged
            gs = sorted((s[r["sample_id"]] for r in good), reverse=True)
            thr = gs[fa - 1] if fa > 0 else float("inf")
            thr = thr if sum(x >= thr for x in gs) <= fa else min([x for x in gs if x > thr], default=float("inf"))
            km = sum(s[r["sample_id"]] >= thr for r in bad)
            print(f"{name:22s} {rate(kb, len(bad)):28s} {rate(kg, len(good)):28s} | at analyzers' false-alarm level: recall {rate(km, len(bad))}")
            res[name] = {"tp": kb, "fp": kg, "tp_at_matched_fa": km}
        print("\noverlap on the bad samples (analyzers = any of the three; LLM = verdict):")
        print(f"{'model':16s} {'both':>5s} {'only analyzers':>15s} {'only LLM':>9s} {'neither':>8s}  McNemar p   union recall        union false alarms")
        for name, s in scores.items():
            a = [r["det_any_tool"] for r in bad]
            m = [s[r["sample_id"]] >= 0 for r in bad]
            both = sum(x and y for x, y in zip(a, m)); oa = sum(x and not y for x, y in zip(a, m))
            om = sum(y and not x for x, y in zip(a, m)); nn = len(bad) - both - oa - om
            ufa = sum(r["det_any_tool"] or s[r["sample_id"]] >= 0 for r in good)
            print(f"{name:16s} {both:5d} {oa:15d} {om:9d} {nn:8d}  {mcnemar(oa, om):9.4f}   {rate(both + oa + om, len(bad))}  {rate(ufa, len(good))}")
            res[name].update({"both": both, "only_analyzers": oa, "only_llm": om, "neither": nn})
        print("\nper CWE, bad samples caught / good samples flagged:")
        cw = sorted({r["cwe_id"] for r in R})
        print(f"{'detector':16s}" + "".join(f"{c:>18s}" for c in cw))
        for label, f in [("cppcheck", lambda r: r["det_cppcheck"]), ("clang-tidy", lambda r: r["det_clang-tidy"]),
                         ("flawfinder", lambda r: r["det_flawfinder"]), ("any analyzer", lambda r: r["det_any_tool"])] + \
                        [(n, (lambda r, s=s: s[r["sample_id"]] >= 0)) for n, s in scores.items()]:
            cells = []
            for c in cw:
                b = [r for r in bad if r["cwe_id"] == c]; g = [r for r in good if r["cwe_id"] == c]
                cells.append(f"{sum(map(f, b)):2d}/{len(b):<2d} | {sum(map(f, g)):2d}/{len(g):<2d}")
            print(f"{label:16s}" + "".join(f"{x:>18s}" for x in cells))
        out[part] = res
    (D / "rq5/complementarity.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
