"""Run cppcheck (optionally with the MISRA addon) over a directory and parse
results into structured JSON records.

Usage (CLI):
    python -m src.harvest.cppcheck_runner --path /content/FreeRTOS/Source \
        --misra --out data/raw/freertos_findings.json

Usage (import, e.g. from a Colab cell):
    from src.harvest.cppcheck_runner import run_cppcheck
    findings = run_cppcheck("/content/FreeRTOS/Source", misra=True)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


def run_cppcheck(
    path: str,
    misra: bool = False,
    enable: str = "all",
    include_dirs: list[str] | None = None,
    defines: list[str] | None = None,
) -> list[dict]:
    """Run cppcheck over `path`, return a list of finding dicts.

    Each finding: {file, line, severity, id, message}.
    Requires cppcheck to be installed (`apt-get install cppcheck` on Colab/Debian).
    MISRA addon requires cppcheck's `misra.py` addon to be available and, per PLAN.md,
    the actual MISRA rule *texts* are NOT bundled here for licensing reasons — only
    rule IDs are captured; explanations must be paraphrased separately.

    `include_dirs`/`defines` are needed for real embedded codebases (e.g. FreeRTOS) that
    require -I paths (kernel headers, app config, port-specific portmacro.h) and a pinned
    compiler define (e.g. "__GNUC__") to get past their own #error sanity checks -- see
    notebooks/colab_phase0_setup.ipynb Section 6 for the worked example.
    """
    cmd = ["cppcheck", "--enable=" + enable, "--inconclusive", "--xml", "--xml-version=2"]
    if misra:
        cmd.append("--addon=misra")
    for inc in (include_dirs or []):
        cmd.append(f"-I{inc}")
    for d in (defines or []):
        cmd.append(f"-D{d}")
    cmd.append(path)

    result = subprocess.run(cmd, capture_output=True, text=True)
    # cppcheck writes XML to stderr, not stdout
    return _parse_cppcheck_xml(result.stderr)


def _parse_cppcheck_xml(xml_text: str) -> list[dict]:
    findings = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return findings

    for error in root.iter("error"):
        location = error.find("location")
        findings.append({
            "id": error.get("id"),
            "severity": error.get("severity"),
            "message": error.get("msg"),
            "file": location.get("file") if location is not None else None,
            "line": int(location.get("line")) if location is not None else None,
        })
    return findings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="Directory or file to analyze")
    parser.add_argument("--misra", action="store_true", help="Enable the MISRA addon")
    parser.add_argument("--enable", default="all", help="cppcheck --enable value")
    parser.add_argument("--include-dir", action="append", dest="include_dirs", default=[],
                         help="Add an -I include path (repeatable)")
    parser.add_argument("--define", action="append", dest="defines", default=[],
                         help="Add a -D preprocessor define (repeatable)")
    parser.add_argument("--out", required=True, help="Output JSON file path")
    args = parser.parse_args()

    findings = run_cppcheck(
        args.path,
        misra=args.misra,
        enable=args.enable,
        include_dirs=args.include_dirs,
        defines=args.defines,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(findings, indent=2))
    print(f"Wrote {len(findings)} findings to {out_path}")


if __name__ == "__main__":
    main()
