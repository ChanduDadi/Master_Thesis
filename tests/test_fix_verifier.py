"""Unit tests for src/eval/fix_verifier.py using fake analyzers (no cppcheck/gcc needed).

Run from the repo root:  python tests/test_fix_verifier.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.eval.fix_verifier import (  # noqa: E402
    FixCase, build_fix_prompt, case_from_finding, cases_from_harvest, delete_flagged_line_patch, extract_code_block,
    identity_patch, summarize, verify_fix, window_bounds, wilson,
)

SRC = """\
#include <stdio.h>
int g;
static void a(void)
{
    int y;
    g = 1;
}
static void f(char *p)
{
    int n = 0;
    char *q = p;
    *q = 1;
    n++;
    g = n;
    g += 2;
    g += 3;
}
"""


def fake_analyze(path, tool, incs, defs):
    """nullPointer on a deref line without a guard; uninitvar on 'int y;' ; syntaxError on '}}}'."""
    lines = Path(path).read_text().splitlines()
    out = []
    for i, l in enumerate(lines, 1):
        if "*q = 1" in l and not any("if (q" in x for x in lines[max(0, i - 3):i]):
            out.append({"id": "nullPointer", "line": i, "message": "x", "file": path})
        if l.strip() == "int y;":
            out.append({"id": "unusedVariable", "line": i, "message": "x", "file": path})
        if l.strip() == "int z;":
            out.append({"id": "uninitvar", "line": i, "message": "x", "file": path})
        if "}}}" in l:
            out.append({"id": "syntaxError", "line": i, "message": "x", "file": path})
    return out


def no_compile(path, incs, defs):
    return 0


def make_case(tmp: str) -> FixCase:
    p = Path(tmp) / "t.c"
    p.write_text(SRC)
    line = 12  # "*q = 1;"
    start, end = window_bounds(len(SRC.splitlines()), line, 3)
    return FixCase("c1", str(p), start, end, line, "nullPointer")


def window_of(case):
    return "\n".join(Path(case.file).read_text().splitlines()[case.start:case.end])


GOOD = None


def run():
    with tempfile.TemporaryDirectory() as tmp:
        case = make_case(tmp)
        w = window_of(case)

        # identity -> no change, not a success
        r = verify_fix(case, identity_patch(case), fake_analyze, no_compile)
        assert r.status == "no_change" and r.target_reproduced and not r.target_removed and not r.success, r

        # a real fix: guard the dereference
        fixed = w.replace("    *q = 1;", "    if (q != NULL) {\n        *q = 1;\n    }")
        r = verify_fix(case, fixed, fake_analyze, no_compile)
        assert r.status == "ok" and r.target_removed and not r.new_findings and r.success, r

        # the same fix + a pre-existing unrelated finding shifts down: must NOT count as new
        assert "unusedVariable" not in r.new_findings

        # a fix that introduces a new finding elsewhere in the window
        bad = fixed.replace("    int n = 0;", "    int z;\n    int n = 0;")
        r = verify_fix(case, bad, fake_analyze, no_compile)
        assert r.target_removed and r.new_findings == ["uninitvar"] and not r.success, r

        # deleting the flagged line removes the target (the verifier is satisfied by deletion,
        # which is why lines_changed / window_emptied are reported)
        r = verify_fix(case, delete_flagged_line_patch(case), fake_analyze, no_compile)
        assert r.target_removed and r.success and r.lines_changed >= 1, r

        # emptying the window is not a success even though the finding is gone
        r = verify_fix(case, "int n;", fake_analyze, no_compile)
        assert r.window_emptied and r.status == "empty_patch" and not r.success, r

        # a patch that breaks the syntax
        r = verify_fix(case, fixed + "\n}}}", fake_analyze, no_compile)
        assert r.syntax_broken and not r.success, r

        # compile gets worse -> fail; original not compiling -> unknown, not a fail
        r = verify_fix(case, fixed, fake_analyze, lambda p, i, d: 2 if "patched" in p else 0)
        assert r.compile_ok is False and not r.success, r
        r = verify_fix(case, fixed, fake_analyze, lambda p, i, d: 5)
        assert r.compile_ok is None and r.success, r
        r = verify_fix(case, fixed, fake_analyze, lambda p, i, d: None)
        assert r.compile_ok is None and r.success, r

        # finding that the tool cannot reproduce -> invalid case, excluded from rates
        other = FixCase("c2", case.file, case.start, case.end, case.line, "bufferAccessOutOfBounds")
        r = verify_fix(other, fixed, fake_analyze, no_compile)
        assert r.status == "invalid_case" and not r.success

        # the original file is never modified
        assert Path(case.file).read_text() == SRC

        results = [
            verify_fix(case, fixed, fake_analyze, no_compile),
            verify_fix(case, identity_patch(case), fake_analyze, no_compile),
            verify_fix(other, fixed, fake_analyze, no_compile),
        ]
        s = summarize(results)
        assert s["cases"] == 3 and s["invalid_cases"] == 1
        assert s["success"]["k"] == 1 and s["success"]["n"] == 2 and s["no_change"]["k"] == 1, s

        # case_from_finding: window matches the dataset builder's formula
        c = case_from_finding({"file": case.file, "line": 12, "id": "nullPointer", "tool": "cppcheck", "repo": "r"}, 6)
        assert (c.start, c.end) == (5, len(SRC.splitlines())), (c.start, c.end)
        assert case_from_finding({"file": "/no/such/file.c", "line": 3, "id": "x"}) is None

        # cases_from_harvest: repo layout, include dirs, per-repo cap, tool filter
        repos = Path(tmp) / "repos"
        (repos / "demo" / "inc").mkdir(parents=True)
        (repos / "demo" / "_config_stub").mkdir()
        f = repos / "demo" / "a.c"
        f.write_text(SRC)
        fs = [{"file": str(f), "line": 12, "id": "nullPointer", "tool": "cppcheck", "repo": "demo"},
              {"file": str(f), "line": 12, "id": "nullPointer", "tool": "cppcheck-misra", "repo": "demo"},
              {"file": str(f), "line": 5, "id": "unusedVariable", "tool": "cppcheck", "repo": "demo"},
              {"file": str(f), "line": 5, "id": "missingInclude", "tool": "cppcheck", "repo": "demo"}]
        cfgs = {"demo": {"include_dirs": ["inc"], "defines": ["X=1"]}}
        got = cases_from_harvest(fs, str(repos), cfgs, tools=("cppcheck",), per_repo=5)
        assert len(got) == 2 and all(c.tool == "cppcheck" for c in got), got   # misra filtered, non-defect dropped
        assert got[0].include_dirs[0].endswith("inc") and got[0].include_dirs[-1].endswith("_config_stub")
        assert got[0].defines == ["X=1"]
        assert len(cases_from_harvest(fs, str(repos), cfgs, per_repo=1)) == 1


def run_small():
    assert window_bounds(100, 50, 6) == (43, 56)
    assert window_bounds(10, 2, 6) == (0, 8)
    assert extract_code_block("x\n```c\nint a;\n```\nbye") == "int a;"
    assert extract_code_block("\n  int a;\n") == "  int a;"  # indentation is kept
    lo, hi = wilson(5, 10)
    assert 0.2 < lo < 0.5 < hi < 0.8
    msgs = build_fix_prompt("int a;", "nullPointer", "Null pointer dereference")
    assert msgs[0]["role"] == "system" and "nullPointer" in msgs[1]["content"] and "int a;" in msgs[1]["content"]


if __name__ == "__main__":
    run_small()
    run()
    print("all fix_verifier tests passed")
