"""RQ2 step 1: replace the placeholder explanations by template explanations.

Template (option 1, agreed 16 Nov 2026): what the rule asks for (our own paraphrase, rule_texts.py)
+ the analyzer's concrete message where it is informative + the flagged line quoted from the window.

    MISRA      "MISRA C:2012 Rule 10.4: <paraphrase>. Flagged line: `<line>`"
    other tool "<analyzer message> (<tool> check <id>). Flagged line: `<line>`"
    CERT C     "CERT C <id>: <paraphrase>."
    Juliet     "CWE-190 (integer overflow): <variant sentence>."
    clean      "No violation found in this code."

The flagged line is found by mapping the record to the pinned repo checkout ($HPCVAULT/repos) and
taking the text at metadata.line; it is quoted only if it occurs in the window. The verdict fields
(has_violation, rule_id) are never changed.

    python scripts/rq2/build_explanations.py --repos-root $HPCVAULT/repos
writes data/rq2/{train,val}_expl.jsonl (training format) and data/rq2/dev_reference.jsonl
(dev-set violations with reference explanation + flagged line, for the RQ2 metrics).
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "rq3"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_windows import local_path, norm, strip_comments  # noqa: E402
import rule_texts as RT  # noqa: E402

_cache: dict[Path, list[str]] = {}


def flagged_line(rec: dict, code: str, root: Path) -> tuple[str | None, str]:
    """Return (flagged line as written in the window, status)."""
    m = rec.get("metadata") or {}
    if "line" not in m:
        return None, "no_line"
    lp = local_path(rec, root)
    if lp is None or not lp[1].exists():
        return None, "no_file"
    path = lp[1]
    if path not in _cache:
        _cache[path] = [norm(l) for l in strip_comments(path.read_text(encoding="utf-8", errors="replace"))]
    fl, ln = _cache[path], int(m["line"])
    target = fl[ln - 1] if 0 < ln <= len(fl) else ""
    if not target:
        return None, "blank"
    for wl in code.splitlines():
        if norm(wl) == target:
            return norm(wl), "ok"
    return None, "not_in_window"


def tool_of(rec: dict) -> str:
    t = (rec.get("metadata") or {}).get("tool")
    if t:
        return t
    for t in ("cppcheck-misra", "clang-tidy", "cppcheck", "flawfinder"):
        if rec["source"].endswith(t):
            return t
    if rec["source"].startswith("cppcheck-freertos"):
        return "cppcheck"
    return rec["source"]


def explain(rec: dict, rule_id: str, message: str, code: str, root: Path, stats: collections.Counter) -> tuple[str, str | None]:
    src = rec["source"]
    if src == "juliet":
        stem = Path(rec["metadata"]["file"]).stem
        for key, text in RT.JULIET_VARIANTS[rule_id]:
            if key in stem:
                stats["juliet"] += 1
                return f"CWE-{rule_id[3:]} ({RT.CWE[rule_id]}): {text}.", None
    if src == "cert-c":
        stats["cert"] += 1
        return f"CERT C {rule_id}: {RT.CERT[rule_id]}.", None
    line, st = flagged_line(rec, code, root)
    stats[f"line_{st}"] += 1
    tail = f" Flagged line: `{line}`" if line else ""
    if rule_id.startswith("misra-c2012-"):
        num = rule_id[len("misra-c2012-"):]
        stats["misra"] += 1
        return f"MISRA C:2012 Rule {num}: {RT.MISRA[num]}.{tail}", line
    tool = tool_of(rec)
    check = rule_id.split(",")[0]
    msg = message.strip().rstrip(".")
    stats["tool_message"] += 1
    return f"{msg} ({tool} check {check}).{tail}", line


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos-root", required=True)
    ap.add_argument("--splits", default=str(ROOT / "data/splits_v3"))
    ap.add_argument("--dev", default=str(ROOT / "data/dev_set_v3.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data/rq2"))
    args = ap.parse_args()
    root, out = Path(args.repos_root), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    for split in ("train", "val"):
        stats, rows = collections.Counter(), []
        for l in open(Path(args.splits) / f"{split}.jsonl"):
            r = json.loads(l)
            t = r["target"]
            if t["has_violation"]:
                old = t["explanation"]
                message = old.split(": ", 1)[1] if old.startswith("Violates ") and ": " in old else old
                t["explanation"], line = explain(r, t["rule_id"], message, r["code"], root, stats)
                if line:
                    r["metadata"]["flagged_line"] = line
            else:
                t["explanation"] = RT.CLEAN
                stats["clean"] += 1
            r["explanation_is_placeholder"] = False
            rows.append(r)
        (out / f"{split}_expl.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(split, len(rows), dict(stats))

    stats, rows = collections.Counter(), []
    for l in open(args.dev):
        r = json.loads(l)
        if not r["ground_truth_violation"]:
            continue
        rid = r["ground_truth_rule_id"]
        if r["source"] == "juliet" and rid not in RT.JULIET_VARIANTS:
            stats["skipped"] += 1
            continue
        if rid.startswith("misra-c2012-") and rid[len("misra-c2012-"):] not in RT.MISRA:
            stats["skipped"] += 1
            continue
        ref, line = explain(r, rid, (r.get("metadata") or {}).get("message", ""), r["code"], root, stats)
        rows.append({"sample_id": r["sample_id"], "source": r["source"], "rule_id": rid,
                     "reference_explanation": ref, "flagged_line": line})
    (out / "dev_reference.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print("dev", len(rows), dict(stats))


if __name__ == "__main__":
    main()
