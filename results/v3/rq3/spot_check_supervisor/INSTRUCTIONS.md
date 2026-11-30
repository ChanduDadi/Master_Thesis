# Second annotator: are these automatic C fixes correct?  (about 60 minutes)

**Background.** In my thesis, language models propose fixes for findings of static analyzers (MISRA C:2012 via the
cppcheck MISRA addon, cppcheck, clang-tidy) in open-source embedded C code (FreeRTOS, Zephyr, NuttX, lwIP, ...).
An automatic verifier first checks every fix: the finding is gone, no new findings, compile errors do not
increase, structure is intact. The fixes in this sheet **passed that automatic check**. The open question is how
many of them are really *correct*. So far an LLM labelled them; I need a C-experienced human to check how far those labels can be trusted.

**What to do.** `sheet.md` has 40 items. Each item shows:
- the analyzer finding (rule and flagged line), sometimes with a one-line summary of the rule;
- the proposed change as a diff of the 13-line snippet (`-` removed, `+` added; indentation-only changes are hidden).

For each item, write ONE letter in `labels.csv`, column `label`:

| label | meaning |
|---|---|
| **C** | correct: the reported problem is addressed **and** the program still does the same thing |
| **B** | behaviour changed / broken: logic deleted or altered, or it would not compile |
| **N** | not addressed: the change does not deal with the reported finding (cosmetic, unrelated, or nothing) |
| **U** | unsure: cannot be decided from the snippet (please use it rather than guess) |

The `note` column is optional (a few words are very helpful for B / N / U).

**Please note**
- Judge the *change*, not the quality of the original code.
- You only see the 13-line snippet, as the model did. If the answer depends on code outside it, use U.
- Items are shuffled and blind: you do not know which model (or which version) made the fix. Please judge on
  your own, without tools or other people. Your labels are compared with the existing labels (Cohen's kappa).
- Return only `labels.csv`.
