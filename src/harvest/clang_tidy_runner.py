"""Run clang-tidy over a directory (or file) and parse results into the same
finding-record shape used by `cppcheck_runner.py`: {file, line, severity, id, message}.

Usage (CLI):
    python -m src.harvest.clang_tidy_runner --path /content/FreeRTOS-Kernel \
        --checks "-*,bugprone-*,cert-*,clang-analyzer-*" --out data/raw/freertos_clangtidy.json

Usage (import, e.g. from a Colab cell):
    from src.harvest.clang_tidy_runner import run_clang_tidy
    findings = run_clang_tidy("/content/FreeRTOS-Kernel/Source/tasks.c", checks="bugprone-*")

Requires clang-tidy to be installed (`apt-get install clang-tidy` on Colab/Debian).
Unlike cppcheck, clang-tidy analyzes one translation unit (one .c/.cpp file) at a time,
so this module walks the directory itself and invokes clang-tidy per file.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

# Matches lines like: /path/to/file.c:42:5: warning: message text [check-name]
_DIAG_RE = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?P<col>\d+):\s+(?P<severity>\w+):\s+(?P<message>.*?)\s+\[(?P<id>[\w,.\-]+)\]\s*$"
)


def _iter_source_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    exts = {".c", ".h"}
    return sorted(p for p in path.rglob("*") if p.suffix in exts and p.is_file())


def run_clang_tidy(
    path: str,
    checks: str = "-*,bugprone-*,cert-*,clang-analyzer-*",
    include_dirs: list[str] | None = None,
    defines: list[str] | None = None,
    max_files: int | None = None,
) -> list[dict]:
    """Run clang-tidy over every .c/.h file under `path`, return finding dicts.

    `include_dirs`/`defines` are forwarded to clang via `--` (compiler args), same
    reasoning as `cppcheck_runner.run_cppcheck` -- real embedded codebases need
    -I paths and pinned defines to get past their own header sanity checks.
    `max_files` caps how many files are analyzed (clang-tidy is much slower per-file
    than cppcheck; use this to keep a first pass fast on large repos like Zephyr).
    """
    root = Path(path)
    files = _iter_source_files(root)
    if max_files is not None:
        files = files[:max_files]

    compiler_args = ["--"]
    for inc in (include_dirs or []):
        compiler_args.append(f"-I{inc}")
    for d in (defines or []):
        compiler_args.append(f"-D{d}")

    findings: list[dict] = []
    for f in files:
        cmd = ["clang-tidy", f"-checks={checks}", str(f)] + compiler_args
        result = subprocess.run(cmd, capture_output=True, text=True)
        findings.extend(_parse_clang_tidy_output(result.stdout))
    return findings


def _parse_clang_tidy_output(text: str) -> list[dict]:
    findings = []
    for line in text.splitlines():
        m = _DIAG_RE.match(line.strip())
        if not m:
            continue
        findings.append({
            "id": m.group("id"),
            "severity": m.group("severity"),
            "message": m.group("message"),
            "file": m.group("file"),
            "line": int(m.group("line")),
        })
    return findings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", required=True, help="Directory or file to analyze")
    parser.add_argument("--checks", default="-*,bugprone-*,cert-*,clang-analyzer-*",
                         help="clang-tidy -checks= value")
    parser.add_argument("--include-dir", action="append", dest="include_dirs", default=[],
                         help="Add an -I include path (repeatable)")
    parser.add_argument("--define", action="append", dest="defines", default=[],
                         help="Add a -D preprocessor define (repeatable)")
    parser.add_argument("--max-files", type=int, default=None,
                         help="Cap number of files analyzed (clang-tidy is slow per-file)")
    parser.add_argument("--out", required=True, help="Output JSON file path")
    args = parser.parse_args()

    findings = run_clang_tidy(
        args.path,
        checks=args.checks,
        include_dirs=args.include_dirs,
        defines=args.defines,
        max_files=args.max_files,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(findings, indent=2))
    print(f"Wrote {len(findings)} findings to {out_path}")


if __name__ == "__main__":
    main()
