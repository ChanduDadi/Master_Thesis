"""RQ3 step 2: build fix-verification cases from the dev-set files (never seen in training).

1. Collect every real-code file referenced by data/dev_set_v3.jsonl (155 files, none in the v3 splits).
2. Run cppcheck, cppcheck + MISRA addon and clang-tidy on each file EXACTLY as
   src.eval.fix_check.fix_verifier.verify_fix does (temp copy, include dirs = file's own dir + repo config),
   so every kept finding is reproducible by the verifier.
3. Keep real defects only (same filters as the dataset: no non-defect / context-dependent rules),
   located in the file itself, one finding per (file, line).
4. Sample up to --per-repo cases per repo (seed 42), spread over rule ids (at most --per-rule per
   repo and rule), and write FixCase records.

Needs cppcheck and clang-tidy on PATH, e.g.
    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis;
              python scripts/rq3/build_fix_cases.py'

Outputs: data/rq3/dev_file_findings.jsonl (all reproducible findings, before the one-per-line dedup),
         data/rq3/fix_cases_dev.jsonl (sampled cases, FixCase fields + window text).
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.eval.fix_check.fix_verifier import FixCase, _defects, default_analyze, read_lines, window_bounds  # noqa: E402
from src.harvest.repo_configs import REPO_CONFIGS  # noqa: E402

TOOLS = ("cppcheck", "cppcheck-misra", "clang-tidy")


def local_file(rec: dict, repos_root: Path) -> tuple[str, Path] | None:
    f = (rec.get("metadata") or {}).get("file") or ""
    if f.startswith("/content/repos/"):
        rel = f[len("/content/repos/"):]
        return rel.split("/", 1)[0], repos_root / rel
    if rec["source"].startswith("cppcheck-freertos"):
        return "freertos", repos_root / "freertos" / f
    return None


def repo_includes(repo: str, repos_root: Path) -> tuple[list[str], list[str]]:
    cfg = REPO_CONFIGS[repo]
    root = repos_root / repo
    incs = [str(root / d) for d in cfg["include_dirs"]]
    if (root / "_config_stub").is_dir():
        incs.append(str(root / "_config_stub"))
    return incs, list(cfg["defines"])


def analyze_file(job: tuple[str, str, list[str], list[str]]) -> list[dict]:
    """Same setup as verify_fix: copy to a temp dir under the same name, include the original dir."""
    repo, path, incs, defines = job
    src = Path(path)
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "orig" / src.name
        p.parent.mkdir()
        p.write_text("\n".join(read_lines(path)) + "\n", encoding="utf-8")
        all_incs = [str(src.parent)] + incs
        for tool in TOOLS:
            for f in _defects(default_analyze(str(p), tool, all_incs, defines)):
                if not f.get("file") or Path(f["file"]).resolve() != p.resolve():
                    continue  # finding in an included header, not in this file
                if tool == "cppcheck-misra" and not str(f["id"]).startswith("misra-"):
                    continue  # plain cppcheck ids are already covered by the "cppcheck" run
                out.append({"repo": repo, "file": path, "line": int(f["line"]), "id": f["id"],
                            "tool": tool, "severity": f.get("severity"), "message": f.get("message") or ""})
    return out


def sample(findings: list[dict], per_repo: int, per_rule: int, seed: int) -> list[dict]:
    """Per repo: shuffle, then take rule ids round-robin (diverse rules), at most per_rule each."""
    rng = random.Random(seed)
    by_repo = collections.defaultdict(list)
    for f in findings:
        by_repo[f["repo"]].append(f)
    picked = []
    for repo in sorted(by_repo):
        fs = sorted(by_repo[repo], key=lambda f: (f["file"], f["line"], f["id"]))
        rng.shuffle(fs)
        by_rule = collections.defaultdict(list)
        for f in fs:
            by_rule[f["id"]].append(f)
        rules = list(by_rule)
        rng.shuffle(rules)
        taken, rnd = [], 0
        while len(taken) < per_repo and rnd < per_rule:
            for r in rules:
                if len(by_rule[r]) > rnd and len(taken) < per_repo:
                    taken.append(by_rule[r][rnd])
            rnd += 1
        picked.extend(taken)
    return picked


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", default=str(ROOT / "data/dev_set_v3.jsonl"),
                    help="records whose files are analyzed (dev set, or data/splits_v3/train.jsonl for fix training)")
    ap.add_argument("--forbid-files-of", default=None,
                    help="jsonl whose files must NOT be used (e.g. the dev set when building training cases)")
    ap.add_argument("--repos-root", default=os.path.expandvars("$HPCVAULT/repos"))
    ap.add_argument("--out-findings", default=str(ROOT / "data/rq3/dev_file_findings.jsonl"))
    ap.add_argument("--out-cases", default=str(ROOT / "data/rq3/fix_cases_dev.jsonl"))
    ap.add_argument("--per-repo", type=int, default=20)
    ap.add_argument("--per-rule", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    for exe in ("cppcheck", "clang-tidy"):
        if shutil.which(exe) is None:
            sys.exit(f"{exe} not on PATH (see module docstring)")
    repos_root = Path(args.repos_root)

    files: dict[str, str] = {}
    for line in open(args.dev):
        rec = json.loads(line)
        lf = local_file(rec, repos_root)
        if lf:
            files[str(lf[1])] = lf[0]
    files = {p: r for p, r in files.items() if Path(p).is_file()}
    if args.forbid_files_of:
        forbidden = {str(lf[1]) for lf in (local_file(json.loads(l), repos_root) for l in open(args.forbid_files_of)) if lf}
        overlap = set(files) & forbidden
        if overlap:
            sys.exit(f"{len(overlap)} files are also in {args.forbid_files_of}, e.g. {sorted(overlap)[:3]}")
    jobs = [(repo, path, *repo_includes(repo, repos_root)) for path, repo in sorted(files.items())]
    print(f"{len(jobs)} dev files, tools {TOOLS}", flush=True)

    findings: list[dict] = []
    with ProcessPoolExecutor(args.workers) as pool:
        for i, res in enumerate(pool.map(analyze_file, jobs), 1):
            findings.extend(res)
            if i % 20 == 0:
                print(f"  {i}/{len(jobs)} files, {len(findings)} findings", flush=True)

    # one finding per (file, line): the verifier matches the rule within +-2 lines, so two rules on
    # one line would be two cases about the same code
    seen, uniq = set(), []
    for f in sorted(findings, key=lambda f: (f["file"], f["line"], f["tool"], f["id"])):
        if (f["file"], f["line"]) not in seen:
            seen.add((f["file"], f["line"]))
            uniq.append(f)
    Path(args.out_findings).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_findings).write_text("".join(json.dumps(f) + "\n" for f in findings))

    cases = []
    for f in sample(uniq, args.per_repo, args.per_rule, args.seed):
        lines = read_lines(f["file"])
        start, end = window_bounds(len(lines), f["line"])
        incs, defines = repo_includes(f["repo"], repos_root)
        case = FixCase(case_id=f"{f['repo']}:{Path(f['file']).relative_to(repos_root / f['repo'])}:{f['line']}:{f['id']}",
                       file=f["file"], start=start, end=end, line=f["line"], rule_id=f["id"], tool=f["tool"],
                       include_dirs=incs, defines=defines, message=f["message"])
        cases.append({**asdict(case), "repo": f["repo"], "window": "\n".join(lines[start:end])})
    Path(args.out_cases).write_text("".join(json.dumps(c) + "\n" for c in cases))

    print(f"\n{len(findings)} findings -> {len(uniq)} unique (file, line) -> {len(cases)} cases")
    per_repo = collections.Counter(f["repo"] for f in uniq)
    per_case = collections.Counter(c["repo"] for c in cases)
    tools = collections.Counter(c["tool"] for c in cases)
    print(f"{'repo':20s} {'findings':>8s} {'cases':>6s}")
    for r in sorted(per_repo):
        print(f"{r:20s} {per_repo[r]:8d} {per_case[r]:6d}")
    print("cases by tool:", dict(tools))
    print("distinct rules in cases:", len({c['rule_id'] for c in cases}))


if __name__ == "__main__":
    main()
