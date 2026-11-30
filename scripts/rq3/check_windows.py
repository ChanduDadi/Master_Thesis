"""Check that dev-set real-code windows still match the pinned repo checkouts.

For each real-code dev record, map /content/repos/<repo>/... (or FreeRTOS repo-relative paths)
to $HPCVAULT/repos/<repo>/..., then count how many of the window's stripped non-blank lines occur
within +-25 lines of the recorded line. A window "matches" if >= 90% of its lines are found and
the line text at the recorded position appears in the window.

    python scripts/rq3/check_windows.py --repos-root $HPCVAULT/repos --dev data/dev_set_v3.jsonl
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path


def local_path(rec: dict, root: Path) -> tuple[str, Path] | None:
    m = rec.get("metadata") or {}
    f = m.get("file") or ""
    if f.startswith("/content/repos/"):
        rel = f[len("/content/repos/"):]
        return rel.split("/", 1)[0], root / rel
    if rec["source"].startswith("cppcheck-freertos"):
        return "freertos", root / "freertos" / f
    return None


_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def strip_comments(text: str) -> list[str]:
    """Remove C comments but keep the line count (block comments keep their newlines)."""
    return _COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text).splitlines()


def norm(line: str) -> str:
    return " ".join(line.split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos-root", required=True)
    ap.add_argument("--dev", required=True)
    ap.add_argument("--out", default=None, help="optional JSONL with per-record results")
    args = ap.parse_args()
    root = Path(args.repos_root)
    stats = collections.defaultdict(collections.Counter)
    rows = []
    for line in open(args.dev):
        rec = json.loads(line)
        lp = local_path(rec, root)
        if lp is None:
            continue
        repo, path = lp
        st = stats[repo]
        st["n"] += 1
        res = {"sample_id": rec["sample_id"], "repo": repo, "file": str(path), "status": None}
        if not path.exists():
            st["missing_file"] += 1
            res["status"] = "missing_file"
            rows.append(res)
            continue
        flines = [norm(l) for l in strip_comments(path.read_text(encoding="utf-8", errors="replace"))]
        ln = int(rec["metadata"]["line"])
        near = {l for l in flines[max(0, ln - 26): ln + 25] if l}
        wl = [norm(l) for l in strip_comments(rec["code"]) if norm(l)]
        frac = sum(l in near for l in wl) / max(1, len(wl))
        flagged = flines[ln - 1] if ln <= len(flines) else None
        at_line = flagged is not None and (flagged == "" or flagged in wl)
        ok = frac >= 0.9 and at_line
        res.update(frac=round(frac, 3), at_line=at_line, status="match" if ok else "drift")
        st["match" if ok else "drift"] += 1
        rows.append(res)
    tot = collections.Counter()
    print(f"{'repo':20s} {'n':>4s} {'match':>6s} {'drift':>6s} {'nofile':>6s}")
    for repo, st in sorted(stats.items()):
        tot.update(st)
        print(f"{repo:20s} {st['n']:4d} {st['match']:6d} {st['drift']:6d} {st['missing_file']:6d}")
    print(f"{'TOTAL':20s} {tot['n']:4d} {tot['match']:6d} {tot['drift']:6d} {tot['missing_file']:6d}")
    if args.out:
        Path(args.out).write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
