"""Code sanitization to prevent label leakage into dataset samples.

Why this exists (found 2026-10-06): the first QLoRA adapter scored precision/recall/F1
= 1.000 on the Phase 1 dev set. Cause: Juliet's labels are derived from the function
name (`..._bad` = violation, `..._good` = clean), and that very name -- plus identifiers
like `dataBadBuffer`, helper calls like `goodG2BSink()`, and comments like `/* FLAW: */`
-- stayed inside the code snippet shown to the model. The model could read the label
instead of analysing the code. Juliet "clean" samples were also mostly the trivial
`..._good() { goodG2B(); }` dispatcher, and every real-code (FreeRTOS/Zephyr) sample was
a violation, so code style predicted the label as well.

Everything shown to the model (train AND eval) must pass through these helpers so that
the only remaining signal is the code itself.
"""
from __future__ import annotations

import random
import re
import zlib
from collections import Counter

# Identifiers/strings carrying label information in Juliet-derived code.
_NEUTRALIZE_RE = re.compile(r"(?i)cwe\d|bad|good|flaw|benign")

# Tokens reported by `find_label_leaks` (superset of the above; report-only).
_LEAK_RE = re.compile(
    r"(?i)(cwe[-_]?\d+|bad|good|flaw|benign|vulnerab|noncompliant|non_compliant|"
    r"\bcompliant|insecure|fixme|potential flaw|incidental)"
)

_IDENT_RE = re.compile(r"(?<!\w)[A-Za-z_]\w*")
_STRING_RE = re.compile(r'"(?:\\.|[^"\\\n])*"')
_DISPATCH_STMT_RE = re.compile(r"^[A-Za-z_]\w*\s*\(\s*\)\s*;$")


def strip_comments(code: str) -> str:
    """Remove /* */ and // comments (respecting string/char literals), then drop
    blank lines and trailing whitespace. Applied uniformly to every source so that
    comment presence/absence cannot act as a style shortcut. Idempotent."""
    out: list[str] = []
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "*":
            end = code.find("*/", i + 2)
            if end == -1:
                break  # unterminated block comment (e.g. window cut mid-comment): drop the rest
            out.append(" ")
            i = end + 2
        elif c == "/" and nxt == "/":
            end = code.find("\n", i)
            if end == -1:
                break
            i = end  # keep the newline
        elif c in ('"', "'"):
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = code[i]
                out.append(ch)
                i += 1
                if ch == "\\" and i < n:
                    out.append(code[i])
                    i += 1
                elif ch == quote or ch == "\n":
                    break
        else:
            out.append(c)
            i += 1

    lines = [ln.rstrip() for ln in "".join(out).splitlines()]
    return "\n".join(ln for ln in lines if ln.strip()).strip()


def mask_comments(text: str) -> str:
    """Blank out /* */ and // comments in a WHOLE FILE, keeping every newline so line
    numbers stay valid for cppcheck/MISRA finding lines. Must be applied to the full file
    before cutting windows: cutting first leaves ` * text` lines of a block comment whose
    `/*` opener fell outside the window, and `strip_comments` cannot recognize those
    (that made some clean windows pure doc-comment text, i.e. a trivial 'clean' signal)."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            out.append(re.sub(r"[^\n]", " ", text[i:end]))
            i = end
        elif c == "/" and nxt == "/":
            end = text.find("\n", i)
            end = n if end == -1 else end
            out.append(" " * (end - i))
            i = end
        elif c in ('"', "'"):
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = text[i]
                out.append(ch)
                i += 1
                if ch == "\\" and i < n:
                    out.append(text[i])
                    i += 1
                elif ch == quote or ch == "\n":
                    break
        else:
            out.append(c)
            i += 1
    return "".join(out)


def read_code_lines(path) -> list[str]:
    """Read a source file as comment-masked lines (same line numbering as the file)."""
    from pathlib import Path

    return mask_comments(Path(path).read_text(errors="ignore")).splitlines()


def sanitize_snippet(code: str) -> str:
    """Generic sanitizer for any real-code snippet (cppcheck windows, CERT C, ...)."""
    return strip_comments(code)


def neutralize_identifiers(code: str, func_name: str | None = None) -> str:
    """Rename every identifier that carries label info (cwe###, bad, good, flaw, benign)
    to a neutral name `ident_<k>`; the extracted function itself becomes
    `target_function`. Label-bearing string literals are replaced by same-length filler
    so buffer-size semantics (e.g. strcpy of a long literal) are preserved.

    The numbers k are a per-sample pseudo-random permutation (seeded by the code itself,
    so deterministic). Numbering by first appearance would re-leak the label: in Juliet
    the bad buffer is always declared first, so `data = ident_1` would mean "bad"."""
    code_wo_literals = _STRING_RE.sub('""', code)
    needed: list[str] = []
    for m in _IDENT_RE.finditer(code_wo_literals):
        ident = m.group(0)
        if ident != func_name and ident not in needed and _NEUTRALIZE_RE.search(ident):
            needed.append(ident)

    numbers = list(range(1, len(needed) + 1))
    random.Random(zlib.crc32(code.encode("utf-8"))).shuffle(numbers)
    mapping = {ident: f"ident_{k}" for ident, k in zip(needed, numbers)}
    if func_name:
        mapping[func_name] = "target_function"

    def _rename(match: re.Match) -> str:
        return mapping.get(match.group(0), match.group(0))

    def _scrub_literal(match: re.Match) -> str:
        lit = match.group(0)
        if _NEUTRALIZE_RE.search(lit):
            return '"' + "A" * (len(lit) - 2) + '"'
        return lit

    # Handle literals first, then identifiers outside literals.
    parts: list[str] = []
    last = 0
    for m in _STRING_RE.finditer(code):
        parts.append(_IDENT_RE.sub(_rename, code[last:m.start()]))
        parts.append(_scrub_literal(m))
        last = m.end()
    parts.append(_IDENT_RE.sub(_rename, code[last:]))
    return "".join(parts)


def sanitize_juliet_function(code: str, func_name: str) -> str:
    """Comments out, `static` dropped, names neutralized. Order matters: strip comments
    first so label words in comments never influence the renaming. `static` is removed
    because Juliet's good helpers (`static void goodG2B()`) are static while the `_bad`
    entry points are not -- the qualifier alone would reveal the label."""
    code = re.sub(r"^\s*static\s+", "", strip_comments(code))
    return strip_print_messages(neutralize_identifiers(code, func_name))


# Juliet's safe branches print a message ("data value is too large to perform arithmetic
# safely.", "data is NULL", ...) that its flawed twin never has. Measured on the training
# set: that literal sat in 27% of clean vs 1.3% of violation samples; blanking only the text
# to "msg" did not help (printLine("msg") still in 31.8% of clean vs 9.1% of violation train,
# 73.7% vs 23.7% of the CWE holdout), because the call itself marks the branch. So the whole
# message statement is removed, and the empty `else { }` it leaves behind. The guard that
# makes the branch safe stays: that is real code, and the model should judge it.
# Format strings and the "AAAA..." buffers that set the overflow length are untouched.
_MSG_ARG = r'L?"(?:\\.|[^"\\\n])*"'
_PRINT_MSG_STMT_RE = re.compile(rf'\bprintW?Line\s*\(\s*{_MSG_ARG}\s*\)\s*;')
_ELSE_UNBRACED_MSG_RE = re.compile(rf'\belse\s+printW?Line\s*\(\s*{_MSG_ARG}\s*\)\s*;')
_ELSE_EMPTY_RE = re.compile(r'\belse\s*\{\s*\}')
_BLANK_LINE_RE = re.compile(r'(?m)^[ \t]*\n')


def strip_print_messages(code: str) -> str:
    code = _ELSE_UNBRACED_MSG_RE.sub('', code)
    code = _PRINT_MSG_STMT_RE.sub('', code)
    code = _ELSE_EMPTY_RE.sub('', code)
    return _BLANK_LINE_RE.sub('', code)


def has_label_literal(code: str) -> bool:
    """True if a string literal carries a label word (e.g. Juliet's dead-branch
    `printLine("Benign, fixed string")`). Such literals occur only in `good` variants, so
    even the same-length 'AAAA' replacement stays a label shortcut (the first shortcut
    check had it among the top 'clean' tokens). Callers skip these samples."""
    return any(_NEUTRALIZE_RE.search(m.group(0)) for m in _STRING_RE.finditer(strip_comments(code)))


def is_trivial_dispatch(code: str) -> bool:
    """True if the function body is only argument-less calls, e.g. Juliet's
    `void X_good() { goodG2B(); goodB2G(); }` dispatcher. Such bodies carry no code to
    analyse and (in Juliet) are always labelled clean, so they must be skipped."""
    start, end = code.find("{"), code.rfind("}")
    if start == -1 or end <= start:
        return False
    stmts = [s.strip() for s in code[start + 1:end].splitlines() if s.strip()]
    return all(_DISPATCH_STMT_RE.match(s) for s in stmts)


def find_label_leaks(samples: list[dict], top_n: int = 10) -> dict:
    """Report label-bearing tokens that survive in `code`, split by label.

    Accepts dev-set records (`ground_truth_violation`) or instruction pairs
    (`target.has_violation`). A clean run shows ~0 samples with leaks in both classes;
    a large asymmetry between classes means a shortcut still exists."""
    stats = {True: {"n": 0, "leaky": 0, "tokens": Counter()},
             False: {"n": 0, "leaky": 0, "tokens": Counter()}}
    for s in samples:
        if "ground_truth_violation" in s:
            label = bool(s["ground_truth_violation"])
        else:
            label = bool(s["target"]["has_violation"])
        hits = [m.group(0).lower() for m in _LEAK_RE.finditer(s["code"])]
        stats[label]["n"] += 1
        if hits:
            stats[label]["leaky"] += 1
            stats[label]["tokens"].update(hits)

    report = {}
    for label, name in ((True, "violation"), (False, "clean")):
        st = stats[label]
        report[name] = {"n": st["n"], "samples_with_leak_tokens": st["leaky"],
                        "top_tokens": st["tokens"].most_common(top_n)}
        print(f"[leak_check] {name:<9} n={st['n']:<6} with leak tokens: {st['leaky']:<6} "
              f"top: {st['tokens'].most_common(5)}")
    return report


_TELL_LITERAL_RE = re.compile(r'"((?:[^"\\\n]|\\.){3,})"')  # >=3 chars: "msg"-style stubs count


def find_literal_tells(samples: list[dict], min_count: int = 20, purity: float = 0.9,
                       top_n: int = 5) -> list[tuple]:
    """String literals that almost only occur in one class (>= `purity` of >= `min_count`
    uses) -- a shortcut `find_label_leaks` cannot see because the words are not 'bad' or
    'good'. Returns [(literal, n_violation, n_clean)] and prints the share of each class
    that carries one. A clean run lists nothing."""
    viol: Counter = Counter()
    clean: Counter = Counter()
    n = {True: 0, False: 0}
    per_sample = []
    for s in samples:
        label = bool(s["ground_truth_violation"]) if "ground_truth_violation" in s else bool(s["target"]["has_violation"])
        lits = set(_TELL_LITERAL_RE.findall(s["code"]))
        n[label] += 1
        per_sample.append((label, lits))
        (viol if label else clean).update(lits)
    tells = [(lit, viol[lit], clean[lit]) for lit in set(viol) | set(clean)
             if viol[lit] + clean[lit] >= min_count
             and max(viol[lit], clean[lit]) / (viol[lit] + clean[lit]) >= purity]
    tell_set = {t[0] for t in tells}
    carry = {True: 0, False: 0}
    for label, lits in per_sample:
        if lits & tell_set:
            carry[label] += 1
    print(f"[literal_tells] {len(tells)} one-sided literals; carried by "
          f"{carry[True]}/{n[True]} violation and {carry[False]}/{n[False]} clean samples")
    for lit, v, c in sorted(tells, key=lambda t: -(t[1] + t[2]))[:top_n]:
        print(f"[literal_tells]   viol={v} clean={c} {lit[:60]!r}")
    return sorted(tells, key=lambda t: -(t[1] + t[2]))
