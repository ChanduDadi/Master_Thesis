"""Keep dev-set samples out of the training data.

Two filters, both needed:
  filter_out_held_out         drops samples whose code is identical to a dev-set sample
  filter_out_held_out_files   drops every sample from a source file that the dev set uses (overlapping
                              windows and the bad/good sibling of a Juliet function are near-duplicates)
If dev samples leaked into training, the dev results would be too good.

Usage (import):
    from src.dataset.build_sets.held_out import load_held_out_files, filter_out_held_out_files
    samples = filter_out_held_out_files(samples, load_held_out_files(dev_set_path))
"""
from __future__ import annotations

import hashlib
import json


def _code_hash(code: str) -> str:
    """Hash on normalized code text rather than sample_id, since sample_ids are
    regenerated (and could differ) each time the dev-set assembly script reruns,
    but the underlying code snippet is what actually causes contamination."""
    normalized = "\n".join(line.rstrip() for line in code.strip().splitlines())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def load_held_out_ids(dev_set_path: str) -> set[str]:
    """Load the frozen dev set and return a set of code hashes to exclude from any
    new training-data assembly."""
    held_out = set()
    with open(dev_set_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            sample = json.loads(line)
            held_out.add(_code_hash(sample["code"]))
    return held_out


def _file_key(sample) -> tuple[str, str] | None:
    """Return (repo name or "juliet", repo-relative posix path) for a dev-set sample or a
    training record, or None if it cannot be tied to a held-out-able source file.

    Handles: DevSetSample / dev-set dicts (source + metadata.file) and raw harvest /
    clean-window records (repo + absolute file path)."""
    get = (lambda k: getattr(sample, k, None)) if hasattr(sample, "code") else sample.get
    source = get("source") or ""
    metadata = get("metadata") or {}
    rel = metadata.get("file") if isinstance(metadata, dict) else None

    if source == "juliet" and rel:
        return "juliet", str(rel).replace("\\", "/")
    if source.startswith("cppcheck-freertos") and rel:
        return "freertos", str(rel).replace("\\", "/")

    repo, file_ = get("repo"), get("file")
    if repo == "freertos" and file_:
        p = str(file_).replace("\\", "/")
        marker = "/repos/freertos/"
        return "freertos", p.split(marker, 1)[-1] if marker in p else p.rsplit("/", 1)[-1]

    # Every other harvested repo: dev samples carry metadata.repo + an absolute checkout path
    # (/content/repos/<repo>/<relpath>), training records the same under "repo"/"file" or
    # under metadata. Key on (repo, path relative to the repo root).
    repo = repo or (metadata.get("repo") if isinstance(metadata, dict) else None)
    file_ = file_ or rel
    if repo and file_:
        p = str(file_).replace("\\", "/")
        marker = f"/repos/{repo}/"
        return str(repo), p.split(marker, 1)[-1] if marker in p else p
    return None


def load_held_out_files(dev_set_path: str) -> set[tuple[str, str]]:
    """Source files (Juliet test-case files, FreeRTOS files) that contribute samples
    to the dev set. Training must not draw ANY sample from these files: exact-hash
    filtering misses overlapping windows and the bad/good sibling of a dev function,
    which are near-duplicates of dev samples."""
    files = set()
    with open(dev_set_path) as f:
        for line in f:
            if line.strip():
                key = _file_key(json.loads(line))
                if key:
                    files.add(key)
    return files


def filter_out_held_out_files(samples: list, held_out_files: set[tuple[str, str]]) -> list:
    """Drop samples/records that come from a file used by the dev set (see
    `load_held_out_files`). Works on DevSetSample objects and plain dict records."""
    kept, dropped = [], 0
    for sample in samples:
        key = _file_key(sample)
        if key is not None and key in held_out_files:
            dropped += 1
            continue
        kept.append(sample)
    print(f"[held_out] Dropped {dropped}/{len(samples)} samples from files used by the dev set")
    return kept


def filter_out_held_out(samples: list, held_out_ids: set[str]) -> list:
    """Drop any sample (dict or DevSetSample-like object with a `.code`/`["code"]`
    attribute) whose code hash matches the frozen held-out set. Returns a new list;
    logs how many were dropped."""
    kept = []
    dropped = 0
    for sample in samples:
        code = sample.code if hasattr(sample, "code") else sample["code"]
        if _code_hash(code) in held_out_ids:
            dropped += 1
            continue
        kept.append(sample)
    print(f"[held_out] Dropped {dropped}/{len(samples)} samples present in the frozen dev set")
    return kept
