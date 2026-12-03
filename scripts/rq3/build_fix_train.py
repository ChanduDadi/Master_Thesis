"""RQ3 step 5: verifier-filtered fix training data from sampled candidates (CPU).

For every sampled candidate fix of a TRAIN-file case (results/v3/rq3/fixes_<tag>.shard*.jsonl):
  1. rebuild it as a minimal edit of the original window: lines the model did not really change
     are taken from the original (indentation, blank lines and comment lines kept); only the changed
     code lines are replaced (re-indented like the original line). Candidates that change any code
     line further than --radius lines from the flagged line are dropped (no edits away from the finding).
  2. cheap filters on the rebuilt window: something changed; structure (braces, #if/#endif, comments)
     unchanged; no new C++ tokens; no identifier of the window lost; ( ) and [ ] balance unchanged.
  3. full verifier (src.eval.fix_check.fix_verifier.verify_fix, v2_success) on the rebuilt window.
  4. per case keep the passing candidate with the fewest changed lines.
  5. write SFT records {prompt_messages, completion} split 90/10 by file (train / val).

    bash -lc 'module load llvm/22.1.2; export PATH=$HPCVAULT/tools/cppcheck-2.13/bin:$PATH;
              source $HPCVAULT/envs/thesis/bin/activate; cd $HPCVAULT/thesis;
              python scripts/rq3/build_fix_train.py --tag cand_qwen_train'
Out: data/rq3/fix_sft_{train,val}.jsonl, results/v3/rq3/fix_train_candidates_<tag>.jsonl (all verified rows)
"""
from __future__ import annotations

import argparse
import collections
import difflib
import glob
import hashlib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts/rq3"))
from generate_fixes import issue_text  # noqa: E402
from src.eval.fix_check.fix_verifier import (  # noqa: E402
    C_KEYWORDS,
    FixCase, build_fix_prompt, cached_analyze, code_only, identifiers, lost_identifiers, read_lines, lost_window_identifiers, new_cxx_tokens,
    structure_changes, verify_fix,
)

CASE_FIELDS = {f.name for f in fields(FixCase)}


def _norm(line: str) -> str:
    return " ".join(line.split())


def _is_comment(line: str) -> bool:
    t = line.strip()
    return t.startswith(("//", "/*", "*", "*/"))


def rebuild(window: str, patch: str, flagged: int, radius: int) -> tuple[str, int] | None:
    """Minimal-edit version of `patch` (see module doc), and its number of changed code lines.
    `flagged` is the 0-based index of the flagged line in the window. None if rejected."""
    orig = window.split("\n")
    new = patch.strip("\n").split("\n")
    oi = [i for i, l in enumerate(orig) if l.strip()]          # non-blank original lines
    nl = [l for l in new if l.strip()]
    sm = difflib.SequenceMatcher(a=[_norm(orig[i]) for i in oi], b=[_norm(l) for l in nl], autojunk=False)
    replace_at: dict[int, list[str]] = {}   # original index -> replacement lines ([] = delete)
    insert_before: dict[int, list[str]] = collections.defaultdict(list)
    changed = 0
    for tag, a1, a2, b1, b2 in sm.get_opcodes():
        if tag == "equal":
            continue
        olines = [oi[x] for x in range(a1, a2)]
        nlines = nl[b1:b2]
        if tag == "delete" and all(_is_comment(orig[i]) for i in olines):
            continue                        # model dropped comment lines: keep the originals
        if tag == "insert" and all(_is_comment(l) for l in nlines):
            continue                        # model added comments only: ignore
        anchor = olines if olines else [oi[a1] if a1 < len(oi) else (oi[-1] + 1 if oi else 0)]
        if any(abs(i - flagged) > radius for i in anchor):
            return None
        indent_src = orig[anchor[0]] if anchor[0] < len(orig) else (orig[oi[-1]] if oi else "")
        indent = indent_src[: len(indent_src) - len(indent_src.lstrip())]
        repl = [indent + l.strip() for l in nlines]
        changed += max(len(olines), len(nlines))
        if olines:
            replace_at[olines[0]] = repl
            for i in olines[1:]:
                replace_at[i] = []
        else:
            insert_before[anchor[0]].extend(repl)
    if changed == 0:
        return None
    out = []
    for i, l in enumerate(orig):
        out.extend(insert_before.get(i, []))
        out.extend(replace_at[i] if i in replace_at else [l])
    out.extend(insert_before.get(len(orig), []))
    return "\n".join(out), changed


def paren_balance(text: str) -> tuple[int, int]:
    """Net ( ) and [ ] balance of the code (comments/strings removed). The window may be cut off
    mid-expression, so only a CHANGE of the balance is an error (e.g. an extra ')' in a macro body,
    which no analyzer reports while the macro is unused)."""
    c = code_only(text)
    return c.count("(") - c.count(")"), c.count("[") - c.count("]")


_DIRECTIVE = re.compile(r"^[ \t]*#[ \t]*(if|ifdef|ifndef|elif|else|endif|undef|define|include|error|pragma)\b", re.M)
_STORAGE = re.compile(r"\b(static|extern|typedef)\b")
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_CAST = re.compile(r"\(\s*(?:(?:const|volatile|unsigned|signed|struct|enum|union)\s+)*([A-Za-z_]\w*)\s*\**\s*\)\s*[\w(*&]")
_BUILTIN = set("""void char short int long float double signed unsigned _Bool bool size_t ssize_t ptrdiff_t
    uintptr_t intptr_t int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t sizeof if while for
    switch return defined""".split())


def extra_filter(window: str, patch: str, file_text: str) -> str | None:
    """Round-2 training filter (NOT part of the v2 metric): blind spots of the verifier seen in the
    reviews of the fix adapter. Returns the reason for rejection, or None.
      - preprocessor directives: the multiset of directive kinds must be unchanged
        (#if -> #ifdef, #undef -> #define, added #ifdef wrappers);
      - the number of static / extern / typedef keywords must be unchanged (dropping them only hides
        the finding and changes linkage or the meaning of the declaration);
      - a NEW name that is called or used as a cast type must already occur in the original file
        (memset_s, assert without assert.h, casts to invented types)."""
    cw, cp = code_only(window), code_only(patch)
    if sorted(_DIRECTIVE.findall(cw)) != sorted(_DIRECTIVE.findall(cp)):
        return "directives changed"
    if sorted(_STORAGE.findall(cw)) != sorted(_STORAGE.findall(cp)):
        return "static/extern/typedef changed"
    known = set(identifiers(file_text)) | set(re.findall(r"[A-Za-z_]\w*", window)) | _BUILTIN | C_KEYWORDS
    used = set(_CALL.findall(cp)) | set(_CAST.findall(cp))
    unknown = sorted(n for n in used if n not in known)
    if unknown:
        return "unknown function or type: " + unknown[0]
    return None


def verify(item: tuple[dict, str]) -> dict:
    rec, patch = item
    case = FixCase(**{k: v for k, v in rec.items() if k in CASE_FIELDS})
    return verify_fix(case, patch, analyze=cached_analyze).to_dict()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True, nargs="+", help="one or more candidate tags (fixes_<tag>*.jsonl)")
    ap.add_argument("--name", default=None, help="name of the candidate result file (default: first tag)")
    ap.add_argument("--extra-filters", action="store_true", help="round-2 filters, see extra_filter()")
    ap.add_argument("--cases", default=str(ROOT / "data/rq3/fix_cases_train.jsonl"))
    ap.add_argument("--radius", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--val-fraction", type=float, default=0.1)
    ap.add_argument("--out-prefix", default=str(ROOT / "data/rq3/fix_sft"))
    args = ap.parse_args()
    d = ROOT / "results/v3/rq3"
    cases = {json.loads(l)["case_id"]: json.loads(l) for l in open(args.cases)}
    name = args.name or args.tag[0]
    cands = [json.loads(l) for t in args.tag for f in sorted(glob.glob(str(d / f"fixes_{t}.shard*.jsonl"))) for l in open(f)]
    file_text: dict[str, str] = {}
    print(f"{len(cands)} candidates for {len({c['case_id'] for c in cands})} cases")

    stats = collections.Counter()
    todo, seen = [], set()
    for c in cands:
        rec = cases[c["case_id"]]
        k = rec["line"] - 1 - rec["start"]
        rb = rebuild(rec["window"], c["patch"], k, args.radius)
        if rb is None:
            stats["rejected: no change or edit too far from the flagged line"] += 1
            continue
        patch, nchg = rb
        if (c["case_id"], patch) in seen:
            stats["duplicate of another sample"] += 1
            continue
        seen.add((c["case_id"], patch))
        flagged = rec["window"].split("\n")[k]
        if (structure_changes(rec["window"], patch) or new_cxx_tokens(rec["window"], patch)
                or lost_window_identifiers(rec["window"], patch) or lost_identifiers(flagged, patch)
                or paren_balance(rec["window"]) != paren_balance(patch)):
            stats["rejected: cheap filters"] += 1
            continue
        if args.extra_filters:
            if rec["file"] not in file_text:
                file_text[rec["file"]] = "\n".join(read_lines(rec["file"]))
            why = extra_filter(rec["window"], patch, file_text[rec["file"]])
            if why:
                stats["rejected (extra): " + why.split(":")[0]] += 1
                continue
        todo.append((c, patch, nchg))
    print(f"{len(todo)} candidates go to the verifier", dict(stats), flush=True)

    cand_file = d / f"fix_train_candidates_{name}.jsonl"
    done = {}                               # earlier verifier results for the same (case, patch): reuse
    for f in sorted(glob.glob(str(d / "fix_train_candidates_*.jsonl"))):
        if not f.endswith(".v0.jsonl"):
            done.update({(r["case_id"], r["patch"]): r for r in map(json.loads, open(f))})
    new = [(c, p) for c, p, _ in todo if (c["case_id"], p) not in done]
    print(f"{len(todo) - len(new)} results reused, {len(new)} to verify", flush=True)
    with ProcessPoolExecutor(args.workers) as pool:
        fresh = list(pool.map(verify, [(cases[c["case_id"]], p) for c, p in new], chunksize=8))
    for (c, p), r in zip(new, fresh):
        done[(c["case_id"], p)] = r
    drop = {"case_id", "sample", "patch", "changed_lines"}
    results = [{k: v for k, v in done[(c["case_id"], p)].items() if k not in drop} for c, p, _ in todo]
    rows = [{"case_id": c["case_id"], "sample": c["sample"], "patch": p, "changed_lines": n, **r}
            for (c, p, n), r in zip(todo, results)]
    cand_file.write_text("".join(json.dumps(r) + "\n" for r in rows))
    passed = [r for r in rows if r["v2_success"]]
    best: dict[str, dict] = {}
    for r in sorted(passed, key=lambda r: (r["changed_lines"], r["sample"])):
        best.setdefault(r["case_id"], r)
    print(f"verified (v2): {len(passed)} candidates, {len(best)} cases with >= 1 passing fix "
          f"(of {len({c['case_id'] for c in cands})} cases)")

    out = {"train": [], "val": []}
    for cid, r in sorted(best.items()):
        rec = cases[cid]
        split = "val" if int(hashlib.md5(rec["file"].encode()).hexdigest(), 16) % 1000 < args.val_fraction * 1000 else "train"
        out[split].append({"case_id": cid, "repo": rec["repo"], "rule_id": rec["rule_id"], "tool": rec["tool"],
                           "prompt_messages": build_fix_prompt(rec["window"], *issue_text(rec)),
                           "completion": f"```c\n{r['patch']}\n```", "changed_lines": r["changed_lines"]})
    for split, recs in out.items():
        Path(f"{args.out_prefix}_{split}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in recs))
        print(f"{split}: {len(recs)} records -> {args.out_prefix}_{split}.jsonl")
    print("rules in train:", len({x["rule_id"] for x in out["train"]}),
          "| per tool:", dict(collections.Counter(x["tool"] for x in out["train"])),
          "| per repo:", dict(collections.Counter(x["repo"] for x in out["train"])))


if __name__ == "__main__":
    main()
