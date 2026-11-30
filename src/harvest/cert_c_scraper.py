"""Fetch compliant/non-compliant example code pairs from the SEI CERT C Coding
Standard, per PLAN.md Phase 2 ("cleanest source of *explanation* text").

NOTE (2 Oct 2026): the CERT C standard's old home, the Confluence wiki at
wiki.sei.cmu.edu, has been retired/migrated -- live requests from Colab
consistently hit `ConnectionResetError`s against it (likely dropped at the
network layer for cloud-datacenter IPs, or the domain is simply decommissioned).
The standard's new home is a static site (https://cmu-sei.github.io/secure-coding-standards/),
built from Markdown source in the public GitHub repo `cmu-sei/secure-coding-standards`.
This module fetches that Markdown directly via the GitHub REST API (directory
listings) + raw.githubusercontent.com (file content) instead of scraping the old
wiki's rendered HTML -- far more reliable (plain git-hosted static content, not
behind a WAF) and avoids HTML-parsing brittleness entirely.

Deliberately conservative:
    - Rate-limited (default 1 request / 1s) and every directory listing / rule
      page is cached to disk, so reruns (and GitHub's ~60 req/hour unauthenticated
      API rate limit) are not a concern for this small, finite set of rules.
    - Extracts ONLY the compliant/non-compliant CODE BLOCKS + the rule ID, not the
      full prose explanation -- CERT's page text itself is copyrighted content.
      Storing only rule IDs + code (same treatment as MISRA rule texts in
      `cppcheck_runner.py`) and writing our OWN paraphrased explanation later
      (in the instruction-pair conversion step) keeps this defensible for the
      thesis, same as the MISRA-rule-ID-only handling. Document this in the
      Limitations section, same as MISRA.

Usage (CLI):
    python -m src.harvest.cert_c_scraper \\
        --rule-ids ARR30-C ARR38-C INT30-C STR31-C \\
        --cache-dir data/raw/cert_c_cache \\
        --out data/raw/cert_c_examples.json

Usage (import):
    from src.harvest.cert_c_scraper import scrape_cert_c_rules
    samples = scrape_cert_c_rules(["ARR30-C", "INT30-C"], cache_dir="data/raw/cert_c_cache")
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

GITHUB_API_BASE = "https://api.github.com/repos/cmu-sei/secure-coding-standards/contents"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/cmu-sei/secure-coding-standards/main"
RULES_DIR = "content/4.sei-cert-c-coding-standard/03.rules"
USER_AGENT = "thesis-research-bot/0.1 (academic use; contact via GitHub issue)"
DEFAULT_DELAY_SECONDS = 1.0

# Nuxt Content renders each example as a custom `::code-block{quality="bad|good"}`
# block wrapping a fenced ``` c ... ``` code snippet. "bad" = noncompliant (a
# violation), "good" = compliant (not a violation) -- this labels each example
# directly, no need to infer from nearby heading text (unlike the old Confluence
# HTML, where only the heading wording distinguished the two).
_CODE_BLOCK_RE = re.compile(
    r'::code-block\{quality="(?P<quality>bad|good)"\}\s*```\s*c?\s*\n(?P<code>.*?)```\s*::',
    re.DOTALL,
)
_HEADING_RE = re.compile(r'^##\s+(?:<a[^>]*></a>\s*)?(?P<heading>.+)$', re.MULTILINE)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    text = _TAG_RE.sub("", text)
    return (
        text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        .replace("&quot;", '"').replace("&#39;", "'")
    )


class _RateLimiter:
    def __init__(self, delay_seconds: float):
        self.delay_seconds = delay_seconds
        self._last_request = 0.0

    def wait(self) -> None:
        elapsed = time.monotonic() - self._last_request
        remaining = self.delay_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)
        self._last_request = time.monotonic()


def _fetch_url_with_retry(
    url: str, timeout: float = 15, max_retries: int = 5, extra_headers: dict | None = None,
) -> bytes:
    """Fetch `url` with browser-like headers, retrying transient network errors
    (connection resets, timeouts, SSL errors) with exponential backoff. Raises on
    final failure."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (OSError, urllib.error.URLError) as e:
            # OSError covers ConnectionResetError, ssl.SSLError, socket timeouts, etc.
            last_error = e
            if attempt < max_retries - 1:
                backoff = 2.0 * (attempt + 1)
                print(f"[cert_c_scraper] Fetch failed ({e!r}), retrying in {backoff:.0f}s "
                      f"(attempt {attempt + 1}/{max_retries})...")
                time.sleep(backoff)
    raise last_error  # type: ignore[misc]


def _fetch_github_dir_listing(path: str, cache_dir: Path) -> list[dict]:
    """GET a GitHub Contents API directory listing, cached to disk (the rule
    layout virtually never changes, so caching avoids re-hitting the API -- and
    its low unauthenticated rate limit -- on every rerun)."""
    cache_subdir = cache_dir / "_github_dirs"
    cache_subdir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_subdir / (re.sub(r"[^\w.-]", "_", path) + ".json")
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{GITHUB_API_BASE}/{path}?ref=main"
    raw = _fetch_url_with_retry(url, extra_headers={"Accept": "application/vnd.github+json"})
    data = json.loads(raw.decode("utf-8"))
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    return data


def _find_rule_file_path(rule_id: str, cache_dir: Path) -> str:
    """Resolve a rule ID like "ARR30-C" to its repo-relative Markdown file path,
    e.g. "content/.../03.rules/03.arrays-arr/2.arr30-c.md", by listing the rules
    directory (to find the category subfolder ending in "-arr") and then that
    category's contents (to find the file ending in ".arr30-c.md"). Both listings
    are cached to disk."""
    abbr_match = re.match(r"^([A-Za-z]+)", rule_id)
    if not abbr_match:
        raise ValueError(f"Can't parse a category prefix from rule id {rule_id!r}")
    abbr = abbr_match.group(1).lower()

    rules_listing = _fetch_github_dir_listing(RULES_DIR, cache_dir)
    category_path = None
    for entry in rules_listing:
        if entry["type"] == "dir" and entry["name"].lower().endswith(f"-{abbr}"):
            category_path = entry["path"]
            break
    if category_path is None:
        raise ValueError(f"No rules category directory found for prefix {abbr.upper()!r}")

    category_listing = _fetch_github_dir_listing(category_path, cache_dir)
    target_suffix = f".{rule_id.lower()}.md"
    for entry in category_listing:
        if entry["type"] == "file" and entry["name"].lower().endswith(target_suffix):
            return entry["path"]
    raise ValueError(f"No rule file found for {rule_id!r} under {category_path!r}")


def _fetch_rule_markdown(rule_id: str, cache_dir: Path, rate_limiter: _RateLimiter) -> str:
    """Fetch the raw Markdown source for `rule_id`, using a local cache to avoid
    re-hitting GitHub on reruns.

    The cache file is named `{rule_id}.md` (e.g. "ARR30-C.md"), not a hash -- so
    you can also manually drop in a Markdown file under this exact name as a
    fallback if GitHub is ever unreachable from Colab.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{rule_id}.md"
    if cache_file.exists():
        return cache_file.read_text(encoding="utf-8")

    rel_path = _find_rule_file_path(rule_id, cache_dir)
    rate_limiter.wait()
    url = f"{GITHUB_RAW_BASE}/{rel_path}"
    text = _fetch_url_with_retry(url).decode("utf-8", errors="replace")
    cache_file.write_text(text, encoding="utf-8")
    return text


def _extract_code_examples(markdown: str, rule_id: str) -> list[dict]:
    """Pull out (heading, quality, code) triples. `quality="bad"` code-blocks are
    labeled as violations, `quality="good"` as compliant -- directly from the
    Nuxt Content component attribute, no heading-text inference needed. The
    nearest preceding `##` heading is attached purely for human-readable context."""
    headings = [
        (m.start(), _strip_html(m.group("heading")).strip())
        for m in _HEADING_RE.finditer(markdown)
    ]

    examples = []
    for m in _CODE_BLOCK_RE.finditer(markdown):
        code = m.group("code").strip()
        if not code:
            continue
        pos = m.start()
        heading = ""
        for h_pos, h_text in headings:
            if h_pos <= pos:
                heading = h_text
            else:
                break
        examples.append({
            "rule_id": rule_id,
            "heading": heading,
            "ground_truth_violation": m.group("quality") == "bad",
            "code": code,
        })
    return examples


def scrape_cert_c_rules(
    rule_ids: list[str],
    cache_dir: str = "data/raw/cert_c_cache",
    delay_seconds: float = DEFAULT_DELAY_SECONDS,
) -> list[dict]:
    """Fetch each CERT C rule's Markdown source from GitHub (cached to disk, rate
    limited) and extract labeled compliant/noncompliant code examples.

    Returns a list of dicts: {rule_id, heading, ground_truth_violation, code, source}.
    Does NOT keep the surrounding prose/explanation text (see module docstring) --
    downstream dataset code must generate its own explanation for each example.
    """
    cache_path = Path(cache_dir)
    rate_limiter = _RateLimiter(delay_seconds)

    all_examples: list[dict] = []
    for rule_id in rule_ids:
        try:
            markdown = _fetch_rule_markdown(rule_id, cache_path, rate_limiter)
        except Exception as e:  # network/lookup errors shouldn't kill the whole batch
            print(f"[cert_c_scraper] Failed to fetch {rule_id}: {e}")
            continue

        examples = _extract_code_examples(markdown, rule_id)
        for ex in examples:
            ex["source"] = "cert-c"
        print(f"[cert_c_scraper] {rule_id}: {len(examples)} labeled code examples")
        all_examples.extend(examples)

    return all_examples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule-ids", nargs="+", required=True,
                         help="CERT C rule IDs to scrape, e.g. ARR30-C INT30-C STR31-C")
    parser.add_argument("--cache-dir", default="data/raw/cert_c_cache",
                         help="Local dir to cache fetched HTML pages")
    parser.add_argument("--delay-seconds", type=float, default=DEFAULT_DELAY_SECONDS,
                         help="Minimum delay between live HTTP requests")
    parser.add_argument("--out", required=True, help="Output JSON file path")
    args = parser.parse_args()

    examples = scrape_cert_c_rules(args.rule_ids, cache_dir=args.cache_dir, delay_seconds=args.delay_seconds)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(examples, indent=2))
    print(f"[cert_c_scraper] Wrote {len(examples)} examples to {out_path}")


if __name__ == "__main__":
    main()
