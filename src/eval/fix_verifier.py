"""Automatic fix verification (RQ3, actionability).

A model is shown a ~13-line window around a static-analyzer finding and proposes a corrected
window. This module checks the proposal objectively, without human raters:

    original file --(splice the proposed window in place of the original window)--> patched file

and then, with the same tool that produced the finding:

  (a) target_removed  the original finding (same rule id) is gone from the patched region
  (b) new_findings    the patch introduces no new finding anywhere in the file
                      (compared by rule id + text of the flagged line, so line shifts do not matter)
  (c) compiles        gcc -fsyntax-only does not get worse (only judged when the original compiles
                      in our environment; embedded headers often are missing, so this can be
                      unknown) and cppcheck reports no new syntaxError
  (d) not degenerate  the patch changes something and does not just empty the window

`success` = a and b and c and d.
`v2_success` = strict_success and (f)-(i), added after a blind manual review of 50 base-model fixes
showed that only 45% of strict passes were correct fixes (logbook Day 32):
  (f) compile errors do not increase (gcc often stops at a missing board header, so "original
      compiles" rarely holds; an increase in the error count is still visible)
  (g) window structure unchanged: same balance of { }, of #if/#ifdef/#ifndef vs #endif and of /* */
      as the original window (catches a dropped or added `}`, `#endif` or `*/` at the window edges)
  (h) no C++-only tokens that the original window did not have (reinterpret_cast, nullptr, ...)
  (i) every identifier of the whole original window (code only) still occurs in the patch
      (catches code deleted away from the flagged line)
`strict_success` = success and (e):
  (e) identifiers kept  every identifier on the original flagged line (comments and string literals
                      removed, C keywords and preprocessor words ignored) still occurs in the patched
                      window. Rejects "fixes" that delete the flagged code (the delete-flagged-line
                      control passes `success` in 44% of the dev cases); rename-type fixes (reserved
                      identifiers) and legitimate deletions (e.g. dropping an #undef) fail it too, which
                      the manual review quantifies. A case is `invalid_case` (and excluded from rates) when the
original finding cannot be reproduced on the unmodified copy: the verifier never scores a fix
against a finding it cannot see.

Limits to state in the thesis: the checks only prove "the analyzer is satisfied", not that the
program behaviour is preserved; comment-based suppressions (`// NOLINT`, `cppcheck-suppress`)
are lost because the model sees comment-stripped code; Juliet sanitizer runs (PLAN section 3,
item d) are a separate step that is not implemented here.

The analyzer and compiler are injectable so the logic can be unit-tested without cppcheck/gcc
(see tests/test_fix_verifier.py); the defaults call the real tools (Colab/Debian).
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from src.dataset.instruction_pairs import is_context_dependent_finding, is_non_defect_finding

LINE_TOLERANCE = 2          # a finding counts as "the same one" within +-2 lines
MIN_WINDOW_FRACTION = 0.5   # a patch keeping < 50% of the non-blank lines counts as emptying the window


@dataclass
class FixCase:
    case_id: str
    file: str                 # absolute path of the ORIGINAL file; never modified
    start: int                # 0-based first line of the window
    end: int                  # 0-based exclusive end of the window
    line: int                 # 1-based line of the finding
    rule_id: str
    tool: str = "cppcheck"    # cppcheck | cppcheck-misra | clang-tidy | flawfinder
    include_dirs: list[str] = field(default_factory=list)
    defines: list[str] = field(default_factory=list)
    message: str = ""        # the analyzer's text, shown to the model


@dataclass
class FixResult:
    case_id: str
    status: str               # ok | invalid_case | no_change | empty_patch
    target_reproduced: bool = False
    target_removed: bool = False
    new_findings: list[str] = field(default_factory=list)
    syntax_broken: bool = False
    compile_errors_before: int | None = None
    compile_errors_after: int | None = None
    compile_ok: bool | None = None      # None = unknown (original does not compile here / no gcc)
    lines_changed: int = 0
    identifiers_lost: list[str] = field(default_factory=list)
    window_emptied: bool = False
    success: bool = False
    strict_success: bool = False
    compile_worse: bool = False
    structure_changed: list[str] = field(default_factory=list)
    cxx_tokens: list[str] = field(default_factory=list)
    window_identifiers_lost: list[str] = field(default_factory=list)
    v2_success: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- window handling

def read_lines(path: str) -> list[str]:
    return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()


def window_bounds(n_lines: int, line: int, context_lines: int = 6) -> tuple[int, int]:
    """Same window the dataset builder cuts: lines [line-1-ctx, line+ctx) with 0-based indexes."""
    return max(0, line - 1 - context_lines), min(n_lines, line + context_lines)


def case_from_finding(finding: dict, context_lines: int = 6, include_dirs=None, defines=None) -> FixCase | None:
    """Build a FixCase from a raw harvest finding ({file, line, id, tool, ...}). None if unreadable."""
    path, line = finding.get("file"), finding.get("line")
    if not path or not line:
        return None
    try:
        lines = read_lines(path)
    except OSError:
        return None
    if int(line) > len(lines):
        return None
    start, end = window_bounds(len(lines), int(line), context_lines)
    return FixCase(
        case_id=f"{finding.get('repo', 'x')}:{path}:{line}:{finding.get('id')}",
        file=path, start=start, end=end, line=int(line), rule_id=str(finding.get("id")),
        tool=finding.get("tool", "cppcheck"),
        include_dirs=list(include_dirs or []), defines=list(defines or []),
        message=str(finding.get("message") or ""),
    )


def cases_from_harvest(
    findings: list[dict], repos_root: str, repo_configs: dict, tools=("cppcheck",),
    per_repo: int = 10, seed: int = 42, context_lines: int = 6,
) -> list[FixCase]:
    """Sample up to `per_repo` real defect findings per repo as FixCases. Needs the repos on disk
    at `repos_root` (same layout the harvest used). Include dirs / defines come from the repo config."""
    import random
    from collections import defaultdict

    rng = random.Random(seed)
    by_repo: dict[str, list[dict]] = defaultdict(list)
    for f in _defects(findings):
        if f.get("tool") in tools and f.get("repo") in repo_configs and str(f.get("file", "")).startswith(repos_root):
            by_repo[f["repo"]].append(f)
    cases: list[FixCase] = []
    for repo, fs in sorted(by_repo.items()):
        root = Path(repos_root) / repo
        if not root.is_dir():
            continue
        cfg = repo_configs[repo]
        incs = [str(root / d) for d in cfg["include_dirs"]]
        if (root / "_config_stub").is_dir():
            incs.append(str(root / "_config_stub"))
        rng.shuffle(fs)
        taken = 0
        for f in fs:
            case = case_from_finding(f, context_lines, incs, cfg["defines"])
            if case:
                cases.append(case)
                taken += 1
                if taken >= per_repo:
                    break
    return cases


def original_window(case: FixCase) -> str:
    return "\n".join(read_lines(case.file)[case.start:case.end])


def apply_patch(case: FixCase, patched_window: str) -> list[str]:
    """The whole file's lines with the window replaced by `patched_window`."""
    lines = read_lines(case.file)
    return lines[:case.start] + patched_window.strip("\n").split("\n") + lines[case.end:]


# control patches (used to validate the verifier itself)
def identity_patch(case: FixCase) -> str:
    return original_window(case)


def delete_flagged_line_patch(case: FixCase) -> str:
    lines = read_lines(case.file)[case.start:case.end]
    del lines[case.line - 1 - case.start]
    return "\n".join(lines)


# ---------------------------------------------------------------- default tools

def default_analyze(path: str, tool: str, include_dirs: list[str], defines: list[str]) -> list[dict]:
    """Run the finding's own tool on a single file. Needs cppcheck / clang-tidy / flawfinder."""
    if tool.startswith("cppcheck"):
        from src.harvest.cppcheck_runner import run_cppcheck
        return run_cppcheck(path, misra=(tool == "cppcheck-misra"), include_dirs=include_dirs, defines=defines)
    if tool == "clang-tidy":
        from src.harvest.clang_tidy_runner import run_clang_tidy
        return run_clang_tidy(str(Path(path).parent), include_dirs=include_dirs, defines=defines)
    if tool == "flawfinder":
        from src.harvest.flawfinder_runner import run_flawfinder
        return run_flawfinder(path)
    raise ValueError(f"unknown tool: {tool}")


def default_compile_errors(path: str, include_dirs: list[str], defines: list[str]) -> int | None:
    """Number of gcc errors for a syntax-only compile; None when gcc is not installed."""
    if shutil.which("gcc") is None:
        return None
    cmd = ["gcc", "-fsyntax-only", "-std=gnu11", "-w"]
    cmd += [f"-I{d}" for d in include_dirs] + [f"-D{d}" for d in defines] + [path]
    out = subprocess.run(cmd, capture_output=True, text=True)
    return sum(1 for l in out.stderr.splitlines() if "error:" in l)


_ANALYZE_CACHE: dict = {}


def cached_analyze(path: str, tool: str, include_dirs: list[str], defines: list[str]) -> list[dict]:
    """default_analyze with a cache keyed on the file CONTENT, so the original file (and an
    unchanged patch) is analyzed once however many patches are checked against it."""
    import hashlib

    key = (hashlib.md5(Path(path).read_bytes()).hexdigest(), tool, tuple(include_dirs), tuple(defines))
    target = Path(path).resolve()
    if key not in _ANALYZE_CACHE:
        # store the analyzed file's own findings path-free: the same content is later analyzed
        # from other temp dirs, and verify_fix keeps only findings located in the analyzed file
        _ANALYZE_CACHE[key] = [
            {**f, "file": None} if f.get("file") and Path(f["file"]).resolve() == target else f
            for f in default_analyze(path, tool, include_dirs, defines)]
    return [{**f, "file": path} if f.get("file") is None else dict(f) for f in _ANALYZE_CACHE[key]]


# ---------------------------------------------------------------- the check

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _defects(findings: list[dict]) -> list[dict]:
    return [f for f in findings if f.get("id") and f.get("line")
            and not is_non_defect_finding(f) and not is_context_dependent_finding(f)]


C_KEYWORDS = frozenset("""
auto break case char const continue default do double else enum extern float for goto if inline int
long register restrict return short signed sizeof static struct switch typedef union unsigned void
volatile while _Bool _Complex _Imaginary _Alignas _Alignof _Atomic _Generic _Noreturn _Static_assert
_Thread_local bool true false NULL
define undef include ifdef ifndef elif endif error pragma line defined
""".split())
_LITERALS_AND_COMMENTS = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
_IDENT = re.compile(r"[A-Za-z_]\w*")


def identifiers(code: str) -> list[str]:
    """Identifiers of a C fragment, without comments, string/char literals and keywords."""
    code = _LITERALS_AND_COMMENTS.sub(" ", code)
    return [t for t in _IDENT.findall(code) if t not in C_KEYWORDS]


_STRINGS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
_BLOCK_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
_LINE_COMMENT = re.compile(r"//[^\n]*")
_PP_OPEN = re.compile(r"^[ \t]*#[ \t]*(?:if|ifdef|ifndef)\b", re.M)
_PP_CLOSE = re.compile(r"^[ \t]*#[ \t]*endif\b", re.M)
_CXX = re.compile(r"\b(?:reinterpret_cast|static_cast|const_cast|dynamic_cast|nullptr|namespace|template|"
                  r"class|public|private|new|delete|throw|try|catch)\b|::")


def code_only(window: str) -> str:
    """Window text without string/char literals and comments. A window cut inside a block comment
    (a `*/` before any `/*`) has its leading comment part removed as well."""
    w = _STRINGS.sub('""', window)
    close, open_ = w.find("*/"), w.find("/*")
    if close != -1 and (open_ == -1 or close < open_):
        w = "\n" * w[:close].count("\n") + w[close + 2:]
    w = _BLOCK_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), w)
    return _LINE_COMMENT.sub("", w)


def structure(window: str) -> dict[str, int]:
    """Net balance of braces, #if-family vs #endif and comment delimiters in a window."""
    nolit = _STRINGS.sub('""', window)
    code = code_only(window)
    return {"braces": code.count("{") - code.count("}"),
            "preprocessor_if": len(_PP_OPEN.findall(code)) - len(_PP_CLOSE.findall(code)),
            "comments": nolit.count("/*") - nolit.count("*/")}


def structure_changes(original_window: str, patched_window: str) -> list[str]:
    a, b = structure(original_window), structure(patched_window)
    return [k for k in a if a[k] != b[k]]


def new_cxx_tokens(original_window: str, patched_window: str) -> list[str]:
    before = set(_CXX.findall(code_only(original_window)))
    return sorted(set(_CXX.findall(code_only(patched_window))) - before)


def lost_window_identifiers(original_window: str, patched_window: str) -> list[str]:
    kept = set(identifiers(code_only(patched_window)))
    return sorted({t for t in identifiers(code_only(original_window)) if t not in kept})


def lost_identifiers(flagged_line: str, patched_window: str) -> list[str]:
    """Identifiers of the original flagged line that no longer occur in the patched window."""
    kept = set(identifiers(patched_window))
    return sorted({t for t in identifiers(flagged_line) if t not in kept})


def _in_file(findings: list[dict], path: Path) -> list[dict]:
    target = Path(path).resolve()
    return [f for f in findings if not f.get("file") or Path(f["file"]).resolve() == target]


def _keys(findings: list[dict], lines: list[str]) -> Counter:
    keys: Counter = Counter()
    for f in _defects(findings):
        ln = int(f["line"])
        text = _norm(lines[ln - 1]) if 1 <= ln <= len(lines) else ""
        keys[(str(f["id"]), text)] += 1
    return keys


def verify_fix(
    case: FixCase,
    patched_window: str,
    analyze: Callable[[str, str, list[str], list[str]], list[dict]] = default_analyze,
    compile_errors: Callable[[str, list[str], list[str]], int | None] = default_compile_errors,
) -> FixResult:
    res = FixResult(case_id=case.case_id, status="ok")
    orig_lines = read_lines(case.file)
    patched_lines = apply_patch(case, patched_window)
    orig_window = orig_lines[case.start:case.end]
    new_window = patched_window.strip("\n").split("\n")

    res.lines_changed = sum(1 for a, b in zip(orig_window, new_window) if a != b) + abs(len(orig_window) - len(new_window))
    if _norm(patched_window) == _norm("\n".join(orig_window)):
        res.status = "no_change"
    kept = sum(1 for l in new_window if l.strip())
    base = sum(1 for l in orig_window if l.strip())
    res.window_emptied = base > 0 and kept < MIN_WINDOW_FRACTION * base
    if res.window_emptied and res.status == "ok":
        res.status = "empty_patch"

    name = Path(case.file).name
    incs = [str(Path(case.file).parent)] + list(case.include_dirs)
    with tempfile.TemporaryDirectory() as tmp:
        d0, d1 = Path(tmp) / "orig", Path(tmp) / "patched"
        d0.mkdir()
        d1.mkdir()
        p0, p1 = d0 / name, d1 / name
        p0.write_text("\n".join(orig_lines) + "\n", encoding="utf-8")
        p1.write_text("\n".join(patched_lines) + "\n", encoding="utf-8")

        # Only findings located in the analyzed file itself: findings the tools report inside
        # included headers carry header line numbers, which would be looked up in this file's
        # lines (false "new findings" after a line shift, or a header finding with the same rule
        # near case.line counted as the target). Findings without a file (fake analyzers in the
        # unit tests) are kept.
        before = _in_file(analyze(str(p0), case.tool, incs, case.defines), p0)
        after = _in_file(analyze(str(p1), case.tool, incs, case.defines), p1)
        res.compile_errors_before = compile_errors(str(p0), incs, case.defines)
        res.compile_errors_after = compile_errors(str(p1), incs, case.defines)

    # (a) the original finding must be visible on the unmodified copy, and gone afterwards
    res.target_reproduced = any(
        f.get("id") == case.rule_id and f.get("line") and abs(int(f["line"]) - case.line) <= LINE_TOLERANCE
        for f in before)
    if not res.target_reproduced:
        res.status = "invalid_case"
        return res
    lo = case.start + 1 - LINE_TOLERANCE
    hi = case.start + len(new_window) + LINE_TOLERANCE
    res.target_removed = not any(
        f.get("id") == case.rule_id and f.get("line") and lo <= int(f["line"]) <= hi for f in after)

    # (b) no new findings anywhere (line shifts ignored: key = rule id + text of the flagged line)
    added = _keys(after, patched_lines) - _keys(before, orig_lines)
    res.new_findings = sorted(k[0] for k in added.elements())

    # (c) still parses / compiles
    res.syntax_broken = any(f.get("id") == "syntaxError" for f in after) and not any(
        f.get("id") == "syntaxError" for f in before)
    b, a = res.compile_errors_before, res.compile_errors_after
    res.compile_ok = None if (b is None or a is None or b > 0) else (a == 0)

    res.success = (
        res.status == "ok" and res.target_removed and not res.new_findings
        and not res.syntax_broken and res.compile_ok is not False
    )

    # (e) strict: the flagged line's identifiers survive the patch
    res.identifiers_lost = lost_identifiers(orig_lines[case.line - 1], patched_window)
    res.strict_success = res.success and not res.identifiers_lost

    # (f)-(i) v2 checks
    orig_text = "\n".join(orig_window)
    res.compile_worse = b is not None and a is not None and a > b
    res.structure_changed = structure_changes(orig_text, patched_window)
    res.cxx_tokens = new_cxx_tokens(orig_text, patched_window)
    res.window_identifiers_lost = lost_window_identifiers(orig_text, patched_window)
    res.v2_success = (res.strict_success and not res.compile_worse and not res.structure_changed
                      and not res.cxx_tokens and not res.window_identifiers_lost)
    return res


# ---------------------------------------------------------------- reporting

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def summarize(results: list[FixResult]) -> dict:
    """Rates over the valid cases (finding reproduced), with Wilson 95% intervals."""
    valid = [r for r in results if r.status != "invalid_case"]
    n = len(valid)

    def rate(k: int) -> dict:
        lo, hi = wilson(k, n)
        return {"k": k, "n": n, "rate": (k / n) if n else float("nan"), "ci": [lo, hi]}

    return {
        "cases": len(results),
        "invalid_cases": len(results) - n,
        "success": rate(sum(r.success for r in valid)),
        "strict_success": rate(sum(r.strict_success for r in valid)),
        "identifiers_lost": rate(sum(bool(r.identifiers_lost) for r in valid)),
        "v2_success": rate(sum(r.v2_success for r in valid)),
        "compile_worse": rate(sum(r.compile_worse for r in valid)),
        "structure_changed": rate(sum(bool(r.structure_changed) for r in valid)),
        "cxx_tokens": rate(sum(bool(r.cxx_tokens) for r in valid)),
        "window_identifiers_lost": rate(sum(bool(r.window_identifiers_lost) for r in valid)),
        "target_removed": rate(sum(r.target_removed for r in valid)),
        "no_change": rate(sum(r.status == "no_change" for r in valid)),
        "window_emptied": rate(sum(r.window_emptied for r in valid)),
        "introduced_new_findings": rate(sum(bool(r.new_findings) for r in valid)),
        "syntax_broken": rate(sum(r.syntax_broken for r in valid)),
        "compile_failed": rate(sum(r.compile_ok is False for r in valid)),
        "compile_unknown": rate(sum(r.compile_ok is None for r in valid)),
    }


# ---------------------------------------------------------------- generating fixes

FIX_SYSTEM_PROMPT = (
    "You are an expert embedded C engineer. You fix static-analysis findings with the smallest "
    "possible change that keeps the program's behaviour. Respond ONLY with the corrected version "
    "of the whole code snippet inside one ```c fenced block. Do not shorten, summarize or remove "
    "unrelated code, and do not add explanations."
)


def build_fix_prompt(code: str, rule_id: str, message: str = "") -> list[dict]:
    """Chat messages asking for a corrected window. One canonical prompt for all models."""
    issue = f"{rule_id}: {message}".strip(": ").strip()
    return [
        {"role": "system", "content": FIX_SYSTEM_PROMPT},
        {"role": "user", "content": (
            f"A static analyzer reported this on the code below:\n{issue}\n\n"
            f"```c\n{code.strip()}\n```\n\nReturn the corrected snippet now."
        )},
    ]


_FENCE = re.compile(r"```(?:[cC]|cpp|h)?[ \t]*\n(.*?)```", re.DOTALL)


def extract_code_block(text: str) -> str:
    """The first fenced code block of a model answer, else the stripped text itself."""
    m = _FENCE.search(text)
    return (m.group(1) if m else text).strip("\n")
