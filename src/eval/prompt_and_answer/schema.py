"""Strict output schema for the code-review task.

Every model response (base or fine-tuned) must be coercible into this shape before
it can be scored. This is intentionally small — one violation verdict per snippet,
plus enough fields to compute detection, explanation, and fix-verification metrics
(RQ1-RQ3 in PLAN.md).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ReviewVerdict:
    """Parsed model output for a single code snippet."""

    has_violation: bool
    rule_id: str | None = None          # e.g. "MISRA-2012-21.17", "CWE-121", or null if clean
    explanation: str = ""
    fixed_code: str | None = None
    raw_response: str = ""              # keep the raw text for debugging / audit

    def to_dict(self) -> dict:
        return {
            "has_violation": self.has_violation,
            "rule_id": self.rule_id,
            "explanation": self.explanation,
            "fixed_code": self.fixed_code,
        }


@dataclass
class DevSetSample:
    """One labeled item in the dev/eval set."""

    sample_id: str
    code: str
    source: str                         # "juliet", "cppcheck-freertos", "cppcheck-zephyr", ...
    ground_truth_violation: bool
    ground_truth_rule_id: str | None = None
    cwe_id: str | None = None           # for Juliet-derived samples, used for CWE holdout splits
    metadata: dict = field(default_factory=dict)
