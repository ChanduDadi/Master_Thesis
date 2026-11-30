"""Sample "clean" code windows from real repositories (FreeRTOS, Zephyr, mbedTLS, ...).

Why: before this, every real-repo sample in the dev set and the training set was a
*violation* (a window around a static-analysis finding); the only clean samples came
from Juliet. So "looks like Juliet" vs "looks like real embedded code" predicted the
label -- a style shortcut. Clean windows from the same files fix the confound: the
model must now tell violating from clean *within* the same code style.

Label definition (weak, tool-derived -- document this in the thesis): a window is
"clean" if none of the harvested analyzers (cppcheck default + MISRA addon, clang-tidy,
flawfinder) reported a finding on or within `margin` lines of it. That means "no finding
by this tool set", not "proven compliant".
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from pathlib import Path

from src.dataset.sanitize import read_code_lines, sanitize_snippet

_CODE_CHARS = (";", "{", "}")


def preproc_bucket(code: str) -> str:
    """Share of preprocessor lines in a snippet: 'p0' (<10%), 'p1' (<50%), 'p2' (>=50%).
    MISRA/cppcheck findings concentrate on macro blocks (Zephyr violation windows were 85%
    preprocessor lines vs 16% for clean ones), so clean windows must be matched on this."""
    lines = [ln for ln in code.splitlines() if ln.strip()]
    frac = sum(ln.lstrip().startswith("#") for ln in lines) / max(len(lines), 1)
    return "p0" if frac < 0.1 else "p1" if frac < 0.5 else "p2"


def pick_clean_windows(
    lines: list[str],
    flagged_lines: set[int],
    n: int,
    context_lines: int = 6,
    margin: int = 6,
    min_code_lines: int = 6,
    rng: random.Random | None = None,
    max_attempts_per_window: int = 200,
) -> list[tuple[int, str]]:
    """Return up to `n` non-overlapping (start_line_1based, sanitized_snippet) windows of
    the same size as the violation windows (2*context_lines+1 lines) that stay at least
    `margin` lines away from every flagged line (1-based) and contain real code."""
    rng = rng or random.Random(0)
    size = 2 * context_lines + 1
    if len(lines) < size or n <= 0:
        return []

    chosen: list[tuple[int, str]] = []
    used: list[tuple[int, int]] = []
    attempts = 0
    while len(chosen) < n and attempts < n * max_attempts_per_window:
        attempts += 1
        start = rng.randint(0, len(lines) - size)  # 0-based
        end = start + size                          # exclusive, 0-based
        lo, hi = start + 1 - margin, end + margin   # 1-based inclusive range to keep clear
        if any(lo <= fl <= hi for fl in flagged_lines):
            continue
        if any(not (end <= u0 or start >= u1) for u0, u1 in used):
            continue
        snippet = sanitize_snippet("\n".join(lines[start:end]))
        snippet_lines = snippet.splitlines()
        if len(snippet_lines) < min_code_lines:
            continue
        if not any(ch in snippet for ch in _CODE_CHARS):
            continue
        chosen.append((start + 1, snippet))
        used.append((start, end))
    return chosen


def sample_clean_windows(
    findings: list[dict],
    ratio: float = 1.0,
    max_per_file: int = 20,
    context_lines: int = 6,
    margin: int = 6,
    seed: int = 42,
) -> list[dict]:
    """For every file that appears in `findings` (raw harvest records with absolute
    `file`, `line`, `repo`), sample ~`ratio` x (#findings in that file) clean windows,
    capped at `max_per_file`. Needs the repos still on disk (same Colab session as the
    harvest). Returns records with `ground_truth_violation=False`."""
    rng = random.Random(seed)
    by_file: dict[str, dict] = defaultdict(lambda: {"lines": set(), "repo": None, "count": 0})
    for f in findings:
        path, line = f.get("file"), f.get("line")
        if not path or not line:
            continue
        entry = by_file[path]
        entry["lines"].add(int(line))
        entry["repo"] = f.get("repo")
        entry["count"] += 1

    records: list[dict] = []
    unreadable = 0
    for path, entry in sorted(by_file.items()):
        try:
            lines = read_code_lines(path)  # comments masked file-wide, line numbers kept
        except OSError:
            unreadable += 1
            continue
        n = min(max_per_file, max(1, math.ceil(entry["count"] * ratio)))
        for start_line, snippet in pick_clean_windows(
            lines, entry["lines"], n, context_lines=context_lines, margin=margin, rng=rng
        ):
            records.append({
                "code": snippet,
                "source": f"{entry['repo'] or 'repo'}-clean-window",
                "tool": "static-analysis-clean",
                "repo": entry["repo"],
                "file": path,
                "line": start_line,
                "ground_truth_violation": False,
                "ground_truth_rule_id": None,
                "cwe_id": None,
            })

    print(f"[clean_windows] {len(records)} clean windows from {len(by_file) - unreadable} files "
          f"({unreadable} unreadable files skipped)")
    return records
