"""RQ3: objective compile evidence for the manually reviewed fixes (CPU, login node).

The verifier's gcc check is "unknown" for most cases because gcc stops at the first missing header.
Here missing headers are searched in the repo (header index, nearest directory first) and their
include roots added until the ORIGINAL file compiles (or nothing more can be resolved). Then:

  patched file does not compile            -> evidence "broken"       (first gcc error kept)
  new gcc warnings (-Wall -Wextra)         -> evidence "new_warning"  (e.g. incompatible pointer type)
  gcc -O2 assembly identical               -> evidence "same_code"    (behaviour provably unchanged
                                              for this configuration: host x86-64, repo default defines)
  assembly differs                         -> evidence "code_differs" (functions that differ are listed)
  file is a header (no code generated)     -> "header_only"   (no evidence)
  original cannot be made to compile       -> "no_compile"

    bash -lc 'source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis; python scripts/rq3/compile_evidence.py'
Out: results/v3/rq3/compile_evidence.jsonl (one row per reviewed (model, case)), summary on stdout.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import FixCase, apply_patch, read_lines  # noqa: E402

D = ROOT / "results/v3/rq3"
REPOS = Path(os.path.expandvars("$HPCVAULT/repos"))
REVIEWS = ("manual_review", "manual_review_v2", "manual_review_ft1")
CASE_FIELDS = {f.name for f in fields(FixCase)}
MISSING = re.compile(r"fatal error: (\S+): No such file or directory")
_INDEX: dict[str, dict[str, list[str]]] = {}


def header_index(repo: str) -> dict[str, list[str]]:
    if repo not in _INDEX:
        idx = collections.defaultdict(list)
        out = subprocess.run(["find", str(REPOS / repo), "-name", ".git", "-prune", "-o", "-type", "f",
                              "(", "-name", "*.h", "-o", "-name", "*.inc", "-o", "-name", "*.def", ")", "-print"],
                             capture_output=True, text=True).stdout
        for p in out.splitlines():
            idx[os.path.basename(p)].append(p)
        _INDEX[repo] = idx
    return _INDEX[repo]


def gcc(path: str, incs: list[str], defines: list[str], *extra: str) -> subprocess.CompletedProcess:
    cmd = ["gcc", "-std=gnu11", *extra, *[f"-I{d}" for d in incs], *[f"-D{d}" for d in defines], path]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def resolve(path: str, src: str, repo: str, incs: list[str], defines: list[str], rounds: int = 60) -> tuple[list[str], str]:
    """Add include roots for missing headers until the file compiles. Returns (include dirs, status)."""
    incs = list(incs)
    idx = header_index(repo)
    tried = set()
    for _ in range(rounds):
        r = gcc(path, incs, defines, "-fsyntax-only", "-w")
        if r.returncode == 0:
            return incs, "ok"
        m = MISSING.search(r.stderr)
        if not m:
            first = next((l for l in r.stderr.splitlines() if "error:" in l), "")
            return incs, "errors: " + first.split("error:")[-1].strip()[:120]
        name = m.group(1)
        cands = [p for p in idx.get(os.path.basename(name), []) if p.endswith("/" + name)]
        if not cands:                            # e.g. FreeRTOS.h for FreeRTOS-Plus-TCP: look in the other repos
            cands = [p for rp in sorted(_INDEX) for p in _INDEX[rp].get(os.path.basename(name), [])
                     if p.endswith("/" + name)]
        cands = [p[: -len(name) - 1] for p in cands]
        cands = [c for c in cands if c not in tried]
        if not cands:
            return incs, f"missing header: {name}"
        # nearest to the source file first (longest common path prefix), then shortest path
        best = max(cands, key=lambda c: (len(os.path.commonpath([c, os.path.dirname(src)])), -len(c)))
        tried.add(best)
        incs.append(best)
    return incs, "too many missing headers"


def asm_functions(text: str) -> dict[str, str]:
    """gcc -S output split by function label, without debug/ident noise and local label numbers."""
    funcs, name, cur = {}, None, []
    for l in text.splitlines():
        s = l.strip()
        if s.startswith((".file", ".ident", ".loc", ".cfi", ".section\t.note")) or not s:
            continue
        m = re.match(r"^([A-Za-z_][\w.]*):$", l)
        if m and not m.group(1).startswith(".L"):
            if name:
                funcs[name] = "\n".join(cur)
            name, cur = m.group(1), []
            continue
        cur.append(re.sub(r"\.L[A-Z]*\d+", ".L", s))
    if name:
        funcs[name] = "\n".join(cur)
    return funcs


def check(item: dict) -> dict:
    rec = item["case"]
    case = FixCase(**{k: v for k, v in rec.items() if k in CASE_FIELDS})
    row = {k: item[k] for k in ("tag", "case_id", "review", "review_id", "label", "note")}
    src = Path(case.file)
    orig_lines = read_lines(case.file)
    with tempfile.TemporaryDirectory() as tmp:
        po, pp = Path(tmp) / "orig" / src.name, Path(tmp) / "patched" / src.name
        po.parent.mkdir(); pp.parent.mkdir()
        po.write_text("\n".join(orig_lines) + "\n", encoding="utf-8")
        pp.write_text("\n".join(apply_patch(case, item["patch"])) + "\n", encoding="utf-8")
        base = [str(src.parent)] + list(case.include_dirs)
        incs, status = resolve(str(po), str(src), rec["repo"], base, list(case.defines))
        row["original"] = status
        row["extra_include_dirs"] = len(incs) - len(base)
        if status != "ok":
            return {**row, "evidence": "no_compile"}
        r = gcc(str(pp), incs, list(case.defines), "-fsyntax-only", "-w")
        if r.returncode != 0:
            err = next((l for l in r.stderr.splitlines() if "error:" in l), "")
            return {**row, "evidence": "broken", "detail": err.split("error:")[-1].strip()[:200]}

        def warns(p: Path) -> collections.Counter:
            w = gcc(str(p), incs, list(case.defines), "-fsyntax-only", "-Wall", "-Wextra").stderr
            return collections.Counter(re.sub(r"^.*?warning: ", "", l) for l in w.splitlines()
                                       if "warning:" in l and f"{p.name}:" in l)
        new_w = warns(pp) - warns(po)
        ao = gcc(str(po), incs, list(case.defines), "-O2", "-S", "-w", "-o", "-")
        ap = gcc(str(pp), incs, list(case.defines), "-O2", "-S", "-w", "-o", "-")
        fo, fp = asm_functions(ao.stdout), asm_functions(ap.stdout)
        diff = sorted(n for n in set(fo) | set(fp) if fo.get(n) != fp.get(n))
        row["new_warnings"] = sorted(new_w)[:5]
        row["functions"] = len(fo)
        if new_w and any("incompatible" in w or "discards" in w or "implicit declaration" in w for w in new_w):
            return {**row, "evidence": "new_warning", "detail": sorted(new_w)[0][:200], "functions_changed": diff[:8]}
        if not fo:                               # header: nothing is compiled, no evidence either way
            return {**row, "evidence": "header_only"}
        if not diff:
            return {**row, "evidence": "same_code"}
        return {**row, "evidence": "code_differs", "functions_changed": diff[:8]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--all", action="store_true", help="all reviewed items, not only v2 passes")
    args = ap.parse_args()
    cases = {json.loads(l)["case_id"]: json.loads(l) for l in open(ROOT / "data/rq3/fix_cases_dev.jsonl")}
    ver, fx, items = {}, {}, []
    for rv in REVIEWS:
        lab = {r["review_id"]: r for r in csv.DictReader(open(D / rv / "labels.csv"))}
        for k in map(json.loads, open(D / rv / "key.jsonl")):
            t = k["tag"]
            if t not in ver:
                ver[t] = {r["case_id"]: r for r in map(json.loads, open(D / f"verified_{t}.jsonl"))}
                fx[t] = {r["case_id"]: r["patch"] for r in map(json.loads, open(D / f"fixes_{t}.jsonl"))}
            if not args.all and not ver[t][k["case_id"]].get("v2_success"):
                continue
            items.append({"tag": t, "case_id": k["case_id"], "review": rv, "review_id": k["review_id"],
                          "label": lab[k["review_id"]]["label"], "note": lab[k["review_id"]]["note"],
                          "case": cases[k["case_id"]], "patch": fx[t][k["case_id"]]})
    for repo in sorted(p.name for p in REPOS.iterdir() if p.is_dir()):
        header_index(repo)                       # build before forking
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(check, items))
    (D / "compile_evidence.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"{len(rows)} reviewed items")
    tab = collections.Counter((r["label"], r["evidence"]) for r in rows)
    evs = ("same_code", "code_differs", "new_warning", "broken", "header_only", "no_compile")
    print(f"{'label':6s}" + "".join(f"{e:>14s}" for e in evs))
    for lab_ in ("C", "B", "N", "U"):
        if any(tab[(lab_, e)] for e in evs):
            print(f"{lab_:6s}" + "".join(f"{tab[(lab_, e)]:14d}" for e in evs))
    print("\nwhy the original does not compile:",
          collections.Counter(re.sub(r"[:].*", "", r["original"]) for r in rows if r["evidence"] == "no_compile").most_common())


if __name__ == "__main__":
    main()
