"""Clone a configured repo and run all three static analyzers (cppcheck+MISRA,
clang-tidy, flawfinder) over its scan paths, tagging every finding with repo name,
tool name, and scan path so downstream dataset code can trace provenance.

Usage (CLI, from a Colab cell -- clones into /content, saves to Drive):
    python -m src.harvest.repo_harvest --repo zephyr \
        --repos-root /content/repos \
        --out-dir /content/drive/MyDrive/thesis_embedded_c_llm/data/raw

    python -m src.harvest.repo_harvest --repo all --repos-root /content/repos --out-dir ...

Usage (import):
    from src.harvest.repo_harvest import harvest_repo
    findings = harvest_repo("mbedtls", repos_root="/content/repos")
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .clang_tidy_runner import run_clang_tidy
from .cppcheck_runner import run_cppcheck
from .flawfinder_runner import run_flawfinder
from .repo_configs import REPO_CONFIGS


def clone_repo(repo_name: str, repos_root: str) -> Path:
    """Shallow-clone the configured repo into `repos_root/repo_name` if not already
    present. Returns the local repo path."""
    config = REPO_CONFIGS[repo_name]
    dest = Path(repos_root) / repo_name
    if not dest.exists():
        # --recurse-submodules is a no-op for repos without submodules (all the
        # others here), but STM32CubeF4 ships Drivers/STM32F4xx_HAL_Driver and
        # Drivers/CMSIS as git submodules -- without this flag those directories
        # clone as empty placeholders and every static analyzer silently finds 0
        # files to scan there.
        subprocess.run(
            ["git", "clone", "--depth", "1", "--recurse-submodules", "--shallow-submodules",
             config["clone_url"], str(dest)],
            check=True,
        )
    return dest


def _fetch_extra_config(repo_name: str, repo_path: Path) -> str | None:
    """Download a repo-specific config header (currently only FreeRTOSConfig.h) into
    the repo checkout and return its containing directory, or None if not needed."""
    config = REPO_CONFIGS[repo_name]
    url = config.get("extra_config_url")
    if not url:
        return None
    stub_dir = repo_path / "_config_stub"
    stub_dir.mkdir(exist_ok=True)
    dest = stub_dir / url.rsplit("/", 1)[-1]
    subprocess.run(["wget", "-q", url, "-O", str(dest)], check=True)
    return str(stub_dir)


def harvest_repo(repo_name: str, repos_root: str, max_clang_tidy_files: int | None = 50) -> list[dict]:
    """Clone `repo_name` (if needed) and run cppcheck (no-MISRA + MISRA), clang-tidy,
    and flawfinder over each of its configured scan paths. Returns a combined list of
    finding dicts, each tagged with repo/tool/scan_path."""
    config = REPO_CONFIGS[repo_name]
    repo_path = clone_repo(repo_name, repos_root)

    include_dirs = [str(repo_path / d) for d in config["include_dirs"]]
    extra_config_dir = _fetch_extra_config(repo_name, repo_path)
    if extra_config_dir:
        include_dirs.append(extra_config_dir)
    defines = list(config["defines"])

    all_findings: list[dict] = []
    for scan_path in config["scan_paths"]:
        target = str(repo_path / scan_path)

        for tool_name, findings in (
            ("cppcheck", run_cppcheck(target, misra=False, include_dirs=include_dirs, defines=defines)),
            ("cppcheck-misra", run_cppcheck(target, misra=True, include_dirs=include_dirs, defines=defines)),
            ("clang-tidy", run_clang_tidy(target, include_dirs=include_dirs, defines=defines,
                                           max_files=max_clang_tidy_files)),
            ("flawfinder", run_flawfinder(target)),
        ):
            for f in findings:
                f["repo"] = repo_name
                f["tool"] = tool_name
                f["scan_path"] = scan_path
            all_findings.extend(findings)
            print(f"[repo_harvest] {repo_name}/{scan_path} + {tool_name}: {len(findings)} findings")

    return all_findings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, choices=list(REPO_CONFIGS) + ["all"])
    parser.add_argument("--repos-root", required=True, help="Local dir to clone repos into")
    parser.add_argument("--out-dir", required=True, help="Directory to write {repo}_findings.json")
    parser.add_argument("--max-clang-tidy-files", type=int, default=50,
                         help="Cap clang-tidy files per scan path (it is slow per-file)")
    args = parser.parse_args()

    repo_names = list(REPO_CONFIGS) if args.repo == "all" else [args.repo]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for repo_name in repo_names:
        findings = harvest_repo(repo_name, args.repos_root, max_clang_tidy_files=args.max_clang_tidy_files)
        out_path = out_dir / f"{repo_name}_findings.json"
        out_path.write_text(json.dumps(findings, indent=2))
        print(f"[repo_harvest] Wrote {len(findings)} total findings to {out_path}")


if __name__ == "__main__":
    main()
