"""Final clean-up pass over the built splits (run after `build_dataset_v1` and the dev / holdout builds).

Fixes the issues found by the data audit of the first v3 build:
  * non-breaking spaces (CERT C snippets) -> plain spaces
  * real-code windows containing inline assembly are dropped: cppcheck cannot read asm, so
    they were labelled clean 3:1 and teach the model "asm means clean" (dev has almost none)
  * violation records whose rule id is an analyzer meta-message (e.g. `misra-config`) are
    dropped (label noise: not a code defect)
  * exact duplicates inside a set are dropped (dev had the same window flagged by two tools
    or on adjacent lines)
  * records of train / val / test whose code equals a dev or holdout record are dropped
    (held-out sets win)
Files are rewritten in place.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from src.dataset.extract_windows.instruction_pairs import NON_DEFECT_RULE_IDS

ASM_RE = re.compile(
    r"\b(__asm__|__asm|asm|__ASM|__volatile__)\b"
    r"|\b(mrs|msr|cpsid|cpsie|wfi|wfe|svc|isb|dsb|dmb)\s+[%\w]"
)


def _is_violation(record: dict) -> bool:
    if "ground_truth_violation" in record:
        return bool(record["ground_truth_violation"])
    return bool(record["target"]["has_violation"])


def _rule_id(record: dict) -> str:
    if "ground_truth_rule_id" in record:
        return str(record["ground_truth_rule_id"] or "")
    return str((record.get("target") or {}).get("rule_id") or "")


def _code_hash(code: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", code).strip().encode()).hexdigest()


def _read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _fix_whitespace(record: dict) -> dict:
    if "\xa0" not in record["code"] and "\xa0" not in record.get("question", ""):
        return record
    record = dict(record)
    record["code"] = record["code"].replace("\xa0", " ")
    if "question" in record:
        record["question"] = record["question"].replace("\xa0", " ")
    return record


def clean_splits(splits_dir: str, dev_path: str, holdout_path: str) -> dict:
    """Clean train/val/test (in `splits_dir`), the dev set and the CWE holdout in place."""
    paths = {
        "train": Path(splits_dir) / "train.jsonl",
        "val": Path(splits_dir) / "val.jsonl",
        "test": Path(splits_dir) / "test.jsonl",
        "dev": Path(dev_path),
        "holdout": Path(holdout_path),
    }
    cleaned, report = {}, {}
    for name, path in paths.items():
        rows = [_fix_whitespace(r) for r in _read(path)]
        n_in = len(rows)
        asm = [r for r in rows if r["source"] != "juliet" and ASM_RE.search(r["code"])]
        rows = [r for r in rows if not (r["source"] != "juliet" and ASM_RE.search(r["code"]))]
        meta = [r for r in rows if _is_violation(r) and _rule_id(r) in NON_DEFECT_RULE_IDS]
        rows = [r for r in rows if not (_is_violation(r) and _rule_id(r) in NON_DEFECT_RULE_IDS)]
        seen, kept = set(), []
        for r in rows:
            key = _code_hash(r["code"])
            if key not in seen:
                seen.add(key)
                kept.append(r)
        cleaned[name] = kept
        report[name] = {
            "in": n_in,
            "asm_dropped": len(asm),
            "asm_dropped_violation": sum(_is_violation(r) for r in asm),
            "non_defect_dropped": len(meta),
            "duplicates_dropped": len(rows) - len(kept),
        }

    held_hashes = {_code_hash(r["code"]) for k in ("dev", "holdout") for r in cleaned[k]}
    for name in ("train", "val", "test"):
        before = len(cleaned[name])
        cleaned[name] = [r for r in cleaned[name] if _code_hash(r["code"]) not in held_hashes]
        report[name]["cross_set_dropped"] = before - len(cleaned[name])

    for name, path in paths.items():
        _write(path, cleaned[name])
        report[name]["out"] = len(cleaned[name])

    print(f"{'set':8}{'in':>8}{'asm':>6}{'meta':>6}{'dup':>5}{'cross':>7}{'out':>8}")
    for name, rep in report.items():
        print(
            f"{name:8}{rep['in']:>8}{rep['asm_dropped']:>6}{rep['non_defect_dropped']:>6}{rep['duplicates_dropped']:>5}"
            f"{rep.get('cross_set_dropped', 0):>7}{rep['out']:>8}"
        )
    return report
