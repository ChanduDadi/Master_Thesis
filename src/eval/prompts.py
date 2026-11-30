"""Prompt templates for the code-review task.

Keep exactly one canonical prompt per task variant so base vs fine-tuned comparisons
are apples-to-apples. Do not tweak wording per-model.
"""

SYSTEM_PROMPT = (
    "You are an expert embedded C code reviewer. You check code for MISRA C:2012 "
    "violations and known security vulnerability patterns (e.g. CWE buffer overflows, "
    "uninitialized pointers, unsafe memory operations). "
    "Respond ONLY with a single JSON object, no markdown fences, matching this schema:\n"
    '{"has_violation": bool, "rule_id": string or null, "explanation": string, '
    '"fixed_code": string or null}\n'
    "If the code is compliant and safe, set has_violation to false, rule_id to null, "
    "and fixed_code to null."
)

REVIEW_PROMPT_TEMPLATE = (
    "Review the following C function:\n\n```c\n{code}\n```\n\n"
    "Return the JSON verdict now."
)


def build_review_prompt(code: str) -> list[dict]:
    """Return a chat-format message list ready for tokenizer.apply_chat_template."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": REVIEW_PROMPT_TEMPLATE.format(code=code.strip())},
    ]
