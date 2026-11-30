"""Clone the 15 harvest repos for RQ3 fix verification, pinned to the harvest date.

The Colab harvest used `git clone --depth 1` and recorded no commit hashes. Here we make a
blobless clone with full history and check out the last commit on the default branch before
the harvest date, so files match the dev-set windows as closely as possible. Commit hashes are
written to a manifest (thesis record).

    python scripts/rq3/clone_repos.py --root $HPCVAULT/repos --manifest data/rq3/repo_manifest.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.harvest.repo_configs import NEW_REPO_NAMES, REPO_CONFIGS  # noqa: E402

# Both waves are cut at 3 Nov 2026: the v3 windows of the first-wave repos come from the 2 Nov
# re-clone (Day 21), not from the 22 Oct harvest (tinyusb windows only match commits >= 30 Oct).
# scripts/rq3/check_windows.py confirms all dev windows match at this cutoff.
WAVE1_CUTOFF = "2026-11-03 00:00 +0000"
WAVE2_CUTOFF = "2026-11-03 00:00 +0000"


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def clone_one(name: str, root: Path) -> dict:
    cfg = REPO_CONFIGS[name]
    dest = root / name
    cutoff = WAVE2_CUTOFF if name in NEW_REPO_NAMES else WAVE1_CUTOFF
    if not dest.exists():
        git("clone", "--filter=blob:none", "--no-checkout", cfg["clone_url"], str(dest))
    branch = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=dest)
    commit = git("rev-list", "-1", f"--before={cutoff}", branch, cwd=dest)
    git("-c", "advice.detachedHead=false", "checkout", "--force", commit, cwd=dest)
    # STM32CubeF4 keeps the HAL driver and CMSIS as submodules (empty dirs without this).
    if (dest / ".gitmodules").exists() and name == "stm32_hal":
        git("submodule", "update", "--init", "--recursive", "--filter=blob:none", cwd=dest)
    extra = None
    if cfg.get("extra_config_url"):
        stub = dest / "_config_stub"
        stub.mkdir(exist_ok=True)
        out = stub / cfg["extra_config_url"].rsplit("/", 1)[-1]
        subprocess.run(["wget", "-q", cfg["extra_config_url"], "-O", str(out)], check=True)
        extra = str(out.relative_to(dest))
    return {
        "repo": name,
        "url": cfg["clone_url"],
        "branch": branch,
        "cutoff": cutoff,
        "commit": commit,
        "commit_date": git("show", "-s", "--format=%cI", commit, cwd=dest),
        "head_today": git("rev-parse", branch, cwd=dest),
        "extra_config": extra,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--repos", nargs="*", default=list(REPO_CONFIGS))
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)

    def run(name: str) -> dict:
        try:
            info = clone_one(name, root)
            print(f"[ok] {name} {info['commit'][:10]} {info['commit_date']}", flush=True)
            return info
        except subprocess.CalledProcessError as e:
            print(f"[FAIL] {name}: {e.stderr[-500:]}", flush=True)
            return {"repo": name, "error": e.stderr[-500:]}

    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(run, args.repos))
    Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
    Path(args.manifest).write_text(json.dumps(results, indent=2) + "\n")
    print(f"manifest -> {args.manifest}")


if __name__ == "__main__":
    main()
