"""Convert unified harvest/Juliet/CERT-C records into the strict instruction-pair
format used for QLoRA fine-tuning:

    {code, question} -> {has_violation, rule_id, explanation, fixed_code}

Reuses the exact same prompt template as the eval harness (`src/eval/prompts.py`) so
what the model is trained on and what it is evaluated on are apples-to-apples.

IMPORTANT / known limitation: static-analysis findings (cppcheck/clang-tidy/
flawfinder) and raw Juliet "bad" functions only give us a rule ID + tool message, not
a human-quality explanation or a verified fix. `_template_explanation()` below
produces a short, mechanically-generated placeholder explanation from the rule ID and
message. This is NOT meant to be the final training signal quality-wise -- PLAN.md
Phase 2 flags "quality > quantity"; refining/validating a sample of these explanations
(and generating real `fixed_code` values, e.g. via Juliet's own good/bad pairing or an
LLM-assisted rewrite pass) is follow-up work, tracked here rather than silently done.

Usage (CLI):
    python -m src.dataset.instruction_pairs \\
        --records data/interim/freertos_findings.json data/interim/juliet_training.jsonl \\
        --out data/processed/instruction_pairs_v1.jsonl

Usage (import):
    from src.dataset.instruction_pairs import convert_records_to_instruction_pairs, save_instruction_pairs
    pairs = convert_records_to_instruction_pairs(records)
    save_instruction_pairs(pairs, "data/processed/instruction_pairs_v1.jsonl")
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from src.dataset.sanitize import read_code_lines, sanitize_snippet
from src.eval.prompts import REVIEW_PROMPT_TEMPLATE, SYSTEM_PROMPT


@dataclass
class InstructionPair:
    """One strict {code, question} -> {verdict} training example."""

    code: str
    question: str
    has_violation: bool
    rule_id: str | None
    explanation: str
    fixed_code: str | None
    source: str
    cwe_id: str | None = None
    metadata: dict = field(default_factory=dict)
    explanation_is_placeholder: bool = False

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "question": self.question,
            "target": {
                "has_violation": self.has_violation,
                "rule_id": self.rule_id,
                "explanation": self.explanation,
                "fixed_code": self.fixed_code,
            },
            "source": self.source,
            "cwe_id": self.cwe_id,
            "metadata": self.metadata,
            "explanation_is_placeholder": self.explanation_is_placeholder,
        }


def _template_explanation(rule_id: str | None, message: str | None, cwe_id: str | None) -> tuple[str, bool]:
    """Best-effort, mechanically-generated explanation. Returns (text, is_placeholder).

    Real prose from MISRA rule texts or CERT wiki pages is NOT used here (licensing --
    see cppcheck_runner.py / cert_c_scraper.py docstrings); only rule IDs + our own
    short paraphrase are stored.
    """
    if message:
        text = f"Violates {rule_id or cwe_id or 'a coding-standard rule'}: {message.strip()}"
        return text, True
    if cwe_id:
        return f"This code exhibits a pattern associated with {cwe_id}.", True
    return "No violation found; code appears compliant.", True


def build_instruction_pair(record: dict) -> InstructionPair:
    """Build one InstructionPair from a unified record dict. Accepts records from:
    - `src/harvest/repo_harvest.py` findings (fields: file, line, id, message, severity,
      repo, tool, scan_path) -- code snippet must already be attached by the caller
      under "code" (harvest findings are line-based, not snippet-based, by default).
    - `src/dataset/build_dev_set.py` / `build_training_set.py` DevSetSample dicts
      (fields: sample_id, code, source, ground_truth_violation, ground_truth_rule_id,
      cwe_id, metadata).
    - `src/harvest/cert_c_scraper.py` examples (fields: rule_id, heading,
      ground_truth_violation, code, source).
    """
    # Comments ("FLAW", "Compliant", ...) are label hints; strip them from every source
    # so no source keeps a comment style the others lack. Idempotent for pre-sanitized code.
    code = sanitize_snippet(record["code"])
    question = REVIEW_PROMPT_TEMPLATE.format(code=code.strip())

    has_violation = bool(record.get("ground_truth_violation", True))
    rule_id = record.get("ground_truth_rule_id") or record.get("rule_id") or record.get("id")
    cwe_id = record.get("cwe_id")
    message = record.get("message") or record.get("heading")

    fixed_code = record.get("fixed_code")  # only ever set by a future refinement pass
    if has_violation:
        explanation, is_placeholder = _template_explanation(rule_id, message, cwe_id)
    else:
        explanation, is_placeholder = "No violation found; code appears compliant.", True

    return InstructionPair(
        code=code,
        question=question,
        has_violation=has_violation,
        rule_id=rule_id if has_violation else None,
        explanation=explanation,
        fixed_code=fixed_code,
        source=record.get("source") or record.get("tool") or "unknown",
        cwe_id=cwe_id,
        metadata={k: v for k, v in record.items() if k not in {
            "code", "ground_truth_violation", "ground_truth_rule_id", "rule_id", "id",
            "cwe_id", "message", "heading", "fixed_code", "source",
        }},
        explanation_is_placeholder=is_placeholder,
    )


def convert_records_to_instruction_pairs(records: list[dict]) -> list[InstructionPair]:
    pairs = []
    skipped = 0
    for record in records:
        if not record.get("code") or not sanitize_snippet(record["code"]):
            skipped += 1
            continue
        pairs.append(build_instruction_pair(record))
    if skipped:
        print(f"[instruction_pairs] Skipped {skipped} records with no attached code snippet")
    print(f"[instruction_pairs] Converted {len(pairs)} instruction pairs "
          f"(system prompt reused unchanged: {len(SYSTEM_PROMPT)} chars)")
    return pairs


def save_instruction_pairs(pairs: list[InstructionPair], out_path: str) -> None:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for p in pairs:
            f.write(json.dumps(p.to_dict()) + "\n")
    print(f"[instruction_pairs] Saved {len(pairs)} instruction pairs to {out}")


def _load_records(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return json.loads(path.read_text())


# Analyzer findings that are not code defects: cppcheck/clang saying "I could not parse or
# resolve this" (missing headers from our scan config, syntax/preprocessor failures) or
# whole-program checks that are unreliable on a one-directory scan (`unusedFunction`
# cannot see callers outside the scanned path). Labelling these windows "violation" is
# label noise -- a model cannot learn a defect from a missing include. Measured on the
# 8-repo harvest: 31.5% of dev and 16.7% of train real-code "violations" were non-MISRA IDs.
NON_DEFECT_RULE_IDS = frozenset({
    "missingInclude", "missingIncludeSystem", "syntaxError", "preprocessorErrorDirective",
    "unknownMacro", "unusedFunction", "checkersReport", "toomanyconfigs",
    "normalCheckLevelMaxBranches", "unmatchedSuppression",
    # cppcheck MISRA addon: "checking is incomplete because of missing configuration"
    # (unresolved macro / unknown type). A tool meta-message, not a code defect; it was 57%
    # of the violations in the first private industrial evaluation set.
    "misra-config",
})
NON_DEFECT_RULE_PREFIXES = ("clang-diagnostic-",)


def is_non_defect_finding(finding: dict) -> bool:
    rule_id = str(finding.get("id") or "")
    return rule_id in NON_DEFECT_RULE_IDS or rule_id.startswith(NON_DEFECT_RULE_PREFIXES)


# Real MISRA rules whose violation cannot be decided from a ~13-line window because they
# are project-wide: 2.5 (unused macro: depends on every other file), 8.6 (exactly one
# external definition), 8.4 (a compatible declaration must be visible, usually in a header),
# 5.5 (identifier distinct from every macro name: the colliding macro is defined elsewhere;
# 21 of 200 dev real-code violations were 5.5, all FreeRTOS function definitions, and no model
# or baseline found them).
# A window of #define lines looks identical whether the macro is used elsewhere or not, so
# these labels teach nothing decidable. Measured: 33% of the real-code train violations in the
# first 8-repo build (1,530 of 4,634) and 75% of all raw findings (85,579 of 113,609; Zephyr was
# 95% rule 2.5). The final real-code train set shrank only 16% since balancing is limited by clean windows.
CONTEXT_DEPENDENT_RULE_IDS = frozenset({
    "misra-c2012-2.5", "misra-c2012-5.5", "misra-c2012-8.4", "misra-c2012-8.6",
})


def is_context_dependent_finding(finding: dict) -> bool:
    return str(finding.get("id") or "") in CONTEXT_DEPENDENT_RULE_IDS


def attach_code_snippets(
    findings: list[dict], context_lines: int = 6, drop_non_defects: bool = True,
    drop_context_dependent: bool = True,
) -> list[dict]:
    """Attach a small source-code window (± `context_lines` around the flagged line)
    to each raw static-analysis finding from `src/harvest/repo_harvest.py` (fields:
    file, line, id, message, severity, repo, tool, scan_path -- no "code" field yet).

    `finding["file"]` must be a real, currently-readable absolute path (i.e. this must
    run in the same session where the repo was cloned, right after `repo_harvest`).
    Findings whose file can't be read or whose line is missing/out of range are
    dropped (with a printed count), not silently kept as broken records.
    """
    attached = []
    skipped = 0
    dropped = 0
    dropped_ctx = 0
    file_cache: dict[str, list[str]] = {}

    for finding in findings:
        if drop_non_defects and is_non_defect_finding(finding):
            dropped += 1
            continue
        if drop_context_dependent and is_context_dependent_finding(finding):
            dropped_ctx += 1
            continue
        file_path = finding.get("file")
        line = finding.get("line")
        if not file_path or not line:
            skipped += 1
            continue

        if file_path not in file_cache:
            try:
                file_cache[file_path] = read_code_lines(file_path)
            except OSError:
                file_cache[file_path] = []
        lines = file_cache[file_path]
        if not lines or line > len(lines):
            skipped += 1
            continue

        start = max(0, line - 1 - context_lines)
        end = min(len(lines), line + context_lines)
        snippet = sanitize_snippet("\n".join(lines[start:end]))
        if not snippet:
            skipped += 1
            continue

        record = dict(finding)
        record["code"] = snippet
        record["ground_truth_violation"] = True
        attached.append(record)

    if dropped:
        print(f"[instruction_pairs] attach_code_snippets: dropped {dropped}/{len(findings)} "
              f"non-defect findings (missing includes, parser errors, unusedFunction, ...)")
    if dropped_ctx:
        print(f"[instruction_pairs] attach_code_snippets: dropped {dropped_ctx}/{len(findings)} "
              f"project-wide-rule findings (MISRA 2.5 / 5.5 / 8.4 / 8.6: not decidable from a window)")
    if skipped:
        print(f"[instruction_pairs] attach_code_snippets: skipped {skipped}/{len(findings)} "
              f"findings (unreadable file or out-of-range line)")
    return attached


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", nargs="+", required=True,
                         help="One or more .json (list) or .jsonl (one record/line) input files")
    parser.add_argument("--out", required=True, help="Output JSONL path")
    args = parser.parse_args()

    all_records: list[dict] = []
    for path_str in args.records:
        all_records.extend(_load_records(Path(path_str)))

    pairs = convert_records_to_instruction_pairs(all_records)
    save_instruction_pairs(pairs, args.out)


if __name__ == "__main__":
    main()
