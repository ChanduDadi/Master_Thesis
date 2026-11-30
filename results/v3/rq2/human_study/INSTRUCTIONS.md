# Rating explanations of code-review findings  (about 90 minutes, can be split into sessions)

**Background.** For my master's thesis, language models review short pieces of embedded C code (13 lines from
open-source projects such as Zephyr, FreeRTOS, NuttX, lwIP) and explain problems that static analyzers report
(MISRA C:2012 via the cppcheck MISRA addon, cppcheck, clang-tidy). I want to know which explanations are better
for a developer. Your ratings are the human part of the evaluation; they are reported only as averages.

**What you see.** `sheet.html` (open it in any browser) has 60 items. Each item shows:
- the **analyzer finding** - treat it as the truth: rule, message (for MISRA only the rule number, because the addon
  prints no text) and the flagged line, highlighted in the code;
- the **13-line code snippet**;
- **Explanation A** and **Explanation B**, each with the model's verdict (violation / no violation) and its text.

A and B come from two different systems, in random order. Please judge each one on its own merits.

**What to do.** Open `ratings_template.csv` (Excel or any editor), save it as `ratings_<your initials>.csv`, and
fill in one row per item:

| column | question | scale |
|---|---|---|
| `A_correct`, `B_correct` | Is the explanation **technically correct** about the reported finding? | 1 = wrong or misses it, 3 = partly right, 5 = fully correct |
| `A_clear`, `B_clear` | Is it **clear** and easy to understand? | 1 = confusing, 5 = very clear |
| `A_useful`, `B_useful` | Would it **help a developer** understand and fix the problem? | 1 = not at all, 5 = very helpful |
| `prefer` | Which explanation would you rather get in a code review? | `A`, `B` or `=` (no difference) |
| `note` | optional, a few words | free text |

**Please note**
- If an explanation says "no violation" although the analyzer reports one, rate correctness 1. Rate clarity
  and usefulness as you see them.
- If an explanation describes a *different* but real problem in the snippet, give at most 2 for correctness, and
  add a note.
- You may look up the MISRA rules in the standard. Please do not use AI tools, and do not discuss the items with
  other raters.
- Return only your `ratings_<initials>.csv`.

Thank you!
