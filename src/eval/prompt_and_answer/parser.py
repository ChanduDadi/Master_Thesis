"""Parse raw model text output into a ReviewVerdict.

Models will not always emit clean JSON (markdown fences, leading prose, trailing
commentary). Be defensive here rather than in every caller.
"""
from __future__ import annotations

import json
import re

from src.eval.prompt_and_answer.schema import ReviewVerdict

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_review_response(raw_response: str) -> ReviewVerdict:
    """Best-effort extraction of the JSON verdict from raw model text.

    Falls back to has_violation=False with the raw text preserved if parsing fails,
    so a malformed response counts as a scoring failure rather than crashing the run.
    """
    match = _JSON_BLOCK_RE.search(raw_response)
    if not match:
        return ReviewVerdict(has_violation=False, explanation="[PARSE_FAILED: no JSON found]",
                              raw_response=raw_response)

    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return ReviewVerdict(has_violation=False, explanation="[PARSE_FAILED: invalid JSON]",
                              raw_response=raw_response)

    return ReviewVerdict(
        has_violation=bool(obj.get("has_violation", False)),
        rule_id=obj.get("rule_id"),
        explanation=str(obj.get("explanation", "")),
        fixed_code=obj.get("fixed_code"),
        raw_response=raw_response,
    )
