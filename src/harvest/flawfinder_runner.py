"""Run Flawfinder over a directory and parse results into the same finding-record
shape used by `cppcheck_runner.py`: {file, line, severity, id, message}.

Usage (CLI):
    python -m src.harvest.flawfinder_runner --path /content/mbedtls/library \
        --out data/raw/mbedtls_flawfinder.json

Usage (import, e.g. from a Colab cell):
    from src.harvest.flawfinder_runner import run_flawfinder
    findings = run_flawfinder("/content/mbedtls/library")

Requires flawfinder to be installed (`pip install flawfinder` -- it's a pure-Python
tool, so this works the same on Colab and locally).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
from pathlib import Path

# Flawfinder risk levels 0-5; keep findings at or above this level (5 = most severe).
_DEFAULT_MIN_LEVEL = 1


def run_flawfinder(path: str, min_level: int = _DEFAULT_MIN_LEVEL) -> list[dict]:
    """Run flawfinder over `path`, return a list of finding dicts.

    Flawfinder's own severity levels (0-5) are mapped to cppcheck-style severity
    strings so downstream code (instruction-pair converter) can treat all three
    harvest sources uniformly: 4-5 -> "error", 2-3 -> "warning", 0-1 -> "style".
    """
    cmd = ["flawfinder", "--csv", f"--minlevel={min_level}", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return _parse_flawfinder_csv(result.stdout)


def _severity_from_level(level: int) -> str:
    if level >= 4:
        return "error"
    if level >= 2:
        return "warning"
    return "style"


def _parse_flawfinder_csv(csv_text: str) -> list[dict]:
    findings = []
    reader = csv.DictReader(io.StringIO(csv_text))
    for row in reader:
        try:
            level = int(row.get("Level", 0))
        except (TypeError, ValueError):
            level = 0
        findings.append({
            "id": row.get("Category") or row.get("CWEs") or "flawfinder",
            "severity": _severity_from_level(level),
            "message": row.get("Warning", ""),
            "file": row.get("File"),
            # row.get("Line", "") is not enough: csv.DictReader fills missing
            # trailing columns (a row with fewer fields than the header -- seen on
            # stm32_hal's HAL driver files, likely a warning message with an
            # embedded newline shifting columns) with None, not the "" default, so
            # .get's default never kicks in and .isdigit() crashes on None.
            "line": int(row["Line"]) if (row.get("Line") or "").isdigit() else None,
        })
    return findings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="Directory or file to analyze")
    parser.add_argument("--min-level", type=int, default=_DEFAULT_MIN_LEVEL,
                         help="Minimum flawfinder risk level to keep (0-5)")
    parser.add_argument("--out", required=True, help="Output JSON file path")
    args = parser.parse_args()

    findings = run_flawfinder(args.path, min_level=args.min_level)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(findings, indent=2))
    print(f"Wrote {len(findings)} findings to {out_path}")


if __name__ == "__main__":
    main()
