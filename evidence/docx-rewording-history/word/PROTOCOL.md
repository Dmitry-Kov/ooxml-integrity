# Word for Mac check of reworded text beside pending revisions

Written on 2026-12-22, before the first file was opened.

**Question.** Does the split between a warning and an error in `FID005`–`FID007`
and `FID018` follow what Word shows after a reviewer accepts or rejects the
pending changes?

**Files.** [cases.py](cases.py) writes seven synthetic pairs from
`corpus/base.docx` into a new directory and prints the expected text and SHA-256
of each. No other document is opened.

**Steps.** For each file, [read.applescript](read.applescript) opens the copy
read-only, accepts or rejects all revisions in memory, reads the header, the
last footnote or the first endnote, and closes it without saving. The hashes
are compared before and after.

| Pair | Action | Expected before → after | Expected finding |
| --- | --- | --- | --- |
| gone-header, gone-footnote, gone-endnote | accept | `Confidential` → nothing | ERROR, `missing` |
| tracked-deletion | reject | `Confidentiality agreement` → the same | none |
| changed-insertion | accept | `… fee 40 …` → `… fee 90 …` | ERROR, `missing` |
| changed-deletion | reject | `… March 31April` → `… March 13April` | `FID018` ERROR |
| kept-revisions | reject | only `the` → `a` differs | WARN, `changed` |

The base document has no endnotes, so [cases.py](cases.py) adds one with its
reference. A result that differs from this table is reported as it is, and the
rule is reconsidered.
