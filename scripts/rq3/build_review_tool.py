"""RQ3 second annotator: build the browser review tool, and import its exported JSON.

Build (one self-contained HTML file, no server, works offline; data embedded):
    python scripts/rq3/build_review_tool.py
    -> results/v3/rq3/spot_check_supervisor/review_tool.html      (send this file)
Import the reviewer's export (JSON from the tool's "Export" button):
    python scripts/rq3/build_review_tool.py --import path/to/rq3_review_<name>_<date>.json
    -> results/v3/rq3/spot_check_supervisor/review_<name>.json    (copy of the export)
       results/v3/rq3/spot_check_supervisor/labels.csv            (blind label = label chosen BEFORE the AI review
                                                                   was shown; used for kappa)
    then: python scripts/rq3/build_spot_check.py --analyze --out spot_check_supervisor

The tool shows the AI (LLM) review only after the reviewer has chosen a label (or clicks "show anyway"), and records
the label chosen before seeing it, so the agreement is not inflated by anchoring. The model behind each fix is NOT
embedded (blind); the AI label and note are.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/rq3"))
from build_review_sheet import MISRA_HINTS  # noqa: E402

D = ROOT / "results/v3/rq3"
TEMPLATE = ROOT / "scripts/rq3/review_tool_template.html"
CONTEXT = 40  # lines of extra context above / below the window that the tool can reveal
LABELS = {"C": "Correct", "B": "Behaviour changed / broken", "N": "Not addressed", "U": "Unsure"}


def build(out_dir: Path) -> None:
    key = [json.loads(l) for l in open(out_dir / "key.jsonl")]
    cases = {c["case_id"]: c for c in map(json.loads, open(ROOT / "data/rq3/fix_cases_dev.jsonl"))}
    fixes, ver = {}, {}
    items = []
    for k in key:
        tag, cid = k["tag"], k["case_id"]
        if tag not in fixes:
            fixes[tag] = {r["case_id"]: r for r in map(json.loads, open(D / f"fixes_{tag}.jsonl"))}
            ver[tag] = {r["case_id"]: r for r in map(json.loads, open(D / f"verified_{tag}.jsonl"))}
        c, f, v = cases[cid], fixes[tag][cid], ver[tag][cid]
        rule = c["rule_id"]
        misra = rule.startswith("misra-c2012-")
        rel = c["file"].split(f"/repos/{c['repo']}/", 1)[-1]
        src = open(c["file"], errors="replace").read().split("\n")     # pinned repo copy; window = src[start:start+n]
        n_win = len(c["window"].rstrip("\n").split("\n"))
        above = src[max(0, c["start"] - CONTEXT):c["start"]]
        below = src[c["start"] + n_win:c["start"] + n_win + CONTEXT]
        items.append({
            "id": k["spot_id"], "case_id": cid, "repo": c["repo"], "file": rel, "line": c["line"],
            "start": c["start"] + 1,                       # file line number of the first window line
            "tool": c["tool"], "rule_id": rule,
            "rule": f"MISRA C:2012 Rule {rule[len('misra-c2012-'):]}" if misra else rule,
            "message": "" if misra else (c.get("message") or ""),
            "hint": MISRA_HINTS.get(rule[len("misra-c2012-"):], "") if misra else "",
            "original": c["window"].rstrip("\n"),
            "fixed": f["patch"].strip("\n"),
            "above": above, "below": below,                # extra context (unchanged lines), shown on request
            "at_file_start": c["start"] - len(above) == 0, "at_file_end": c["start"] + n_win + len(below) >= len(src),
            "checks": {"target_removed": v["target_removed"], "new_findings": v["new_findings"],
                       "compile_errors_before": v["compile_errors_before"], "compile_errors_after": v["compile_errors_after"],
                       "lines_changed": v["lines_changed"]},
            "ai": {"label": k["llm_label"], "note": k["llm_note"]},
        })
    blob = json.dumps(items, sort_keys=True)
    data = {"dataset_id": "rq3-spot-" + hashlib.sha1(blob.encode()).hexdigest()[:10], "title": "RQ3 fix review",
            "created": datetime.now().strftime("%Y-%m-%d"), "labels": LABELS, "items": items}
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", json.dumps(data).replace("</", "<\\/"))
    out = out_dir / "review_tool.html"
    out.write_text(html)
    print(f"wrote {out} ({len(items)} items, {out.stat().st_size / 1e3:.0f} kB, dataset {data['dataset_id']})")


def import_json(path: Path, out_dir: Path) -> None:
    ex = json.load(open(path))
    if ex.get("format") != "rq3-review-export":
        raise SystemExit("not an export of the RQ3 review tool")
    key = {k["spot_id"]: k for k in map(json.loads, open(out_dir / "key.jsonl"))}
    name = "".join(ch for ch in (ex.get("reviewer") or "reviewer") if ch.isalnum() or ch in "-_") or "reviewer"
    (out_dir / f"review_{name}.json").write_text(json.dumps(ex, indent=1))
    revs = {r["id"]: r for r in ex["reviews"]}
    n_after = sum(1 for r in revs.values() if r.get("label") and r.get("label_before_ai") != r.get("label"))
    n_peek = sum(1 for r in revs.values() if r.get("ai_seen_before_label"))
    with open(out_dir / "labels.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["spot_id", "label", "note", "label_final"])
        for sid in key:
            r = revs.get(sid, {})
            w.writerow([sid, r.get("label_before_ai") or "", (r.get("comment") or "").replace("\n", " "), r.get("label") or ""])
    done = sum(1 for r in revs.values() if r.get("label"))
    print(f"imported {done}/{len(key)} labelled items from {ex.get('reviewer')!r} (exported {ex.get('exported_at')})")
    print(f"  label changed after seeing the AI review: {n_after}; AI review opened before labelling: {n_peek}")
    print(f"wrote {out_dir}/labels.csv (blind labels) -> run build_spot_check.py --analyze --out {out_dir.name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="spot_check_supervisor", help="folder under results/v3/rq3 with key.jsonl")
    ap.add_argument("--import", dest="imp", type=Path, help="exported JSON from the tool")
    a = ap.parse_args()
    import_json(a.imp, D / a.out) if a.imp else build(D / a.out)
