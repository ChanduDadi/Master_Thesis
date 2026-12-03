"""RQ5 part A: run the static analyzers on the Juliet function snippets (same input as the LLMs).

Samples: data/cwe_holdout_v3.jsonl (116, CWE369/CWE476, CWEs never trained on) and the Juliet part of
data/dev_set_v3.jsonl (72, CWEs seen in training). Ground truth comes from Juliet's bad/good construction,
not from any analyzer. Each snippet becomes a file `#include "std_testcase.h"` + snippet
(scripts/rq5/juliet_stub: declarations only) and is analyzed with cppcheck (--enable=all --inconclusive),
clang-tidy (bugprone-*, cert-*, clang-analyzer-*) and flawfinder, with the project's own runners.

    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis; python scripts/rq5/analyze_juliet.py'
Out: results/v3/rq5/juliet_findings.jsonl  (one row per sample: findings per tool inside the snippet, gcc status)
"""
from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import default_analyze  # noqa: E402

STUB = ROOT / "scripts/rq5/juliet_stub"
TOOLS = ("cppcheck", "clang-tidy", "flawfinder")
HEAD = '#include "std_testcase.h"\n'


def analyze(rec: dict) -> dict:
    row = {"sample_id": rec["sample_id"], "set": rec["set"], "cwe_id": rec["cwe_id"],
           "violation": str(rec["ground_truth_violation"]) == "True", "lines": rec["code"].count("\n") + 1}
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "snippet.c"
        p.write_text(HEAD + rec["code"] + "\n", encoding="utf-8")
        g = subprocess.run(["gcc", "-fsyntax-only", "-std=gnu11", "-w", f"-I{STUB}", str(p)], capture_output=True, text=True)
        row["gcc_errors"] = [l.split("error:")[-1].strip()[:120] for l in g.stderr.splitlines() if "error:" in l][:3]
        for tool in TOOLS:
            fs = default_analyze(str(p), tool, [str(STUB)], [])
            keep = []
            for f in fs:
                if not f.get("id") or not f.get("line") or not f.get("file"):
                    continue
                if Path(f["file"]).resolve() != p.resolve():
                    continue                              # finding in the stub header
                keep.append({"id": f["id"], "line": int(f["line"]) - 1, "severity": f.get("severity"),
                             "message": (f.get("message") or "")[:200]})
            row[tool] = keep
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "results/v3/rq5/juliet_findings.jsonl"))
    args = ap.parse_args()
    recs = [{**json.loads(l), "set": "holdout"} for l in open(ROOT / "data/cwe_holdout_v3.jsonl")]
    recs += [{**r, "set": "dev_juliet"} for r in map(json.loads, open(ROOT / "data/dev_set_v3.jsonl")) if r["source"] == "juliet"]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(analyze, recs))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"{len(rows)} samples; snippets that gcc cannot parse: {sum(bool(r['gcc_errors']) for r in rows)}")
    print("gcc errors:", collections.Counter(e for r in rows for e in r["gcc_errors"][:1]).most_common(8))
    for tool in TOOLS:
        ids = collections.Counter((f["id"], r["violation"]) for r in rows for f in {x["id"]: x for x in r[tool]}.values())
        names = sorted({i for i, _ in ids}, key=lambda i: -(ids[(i, True)] + ids[(i, False)]))
        print(f"\n{tool}: samples with >= 1 finding: bad {sum(bool(r[tool]) for r in rows if r['violation'])}, "
              f"good {sum(bool(r[tool]) for r in rows if not r['violation'])}")
        for i in names[:25]:
            print(f"  {i:60s} bad {ids[(i, True)]:3d}  good {ids[(i, False)]:3d}")


if __name__ == "__main__":
    main()
