# DOCX review examples recorded on 2026-12-12

The [walkthrough](../../examples/docx-review/README.md) uses one fictional
workshop plan and nine outputs saved by editing engines on Apple Silicon.
The input has A's question on “final schedule” and A's pending insertion
“short ”. The names, text and edits are synthetic. These are independent
observations on specific builds. They measure neither product accuracy nor
adoption by the projects.

The [SHA-256 record](SHA256SUMS) identifies the exact files checked.
Paths are relative to `examples/docx-review/`. The Word observations below
used separate copies in Microsoft Word for Mac 16.115.3, Compatibility Mode.
The original engine outputs are preserved. The historical repair corpus and
review-history benchmark do not include this set.

## What the engines wrote and Word showed

### WordCraft

The [base and PR builds](https://github.com/storytold/wordcraft/compare/3c8524375de01e95b87c81be37a5ea0e27d1a00d...16925f606921c9a71339554dd3d108f8b5f5f108)
used the engine command `review.reply`. B answered A's question (ID 0) on
both builds. C's follow-ups used the PR build and started from the base
build's saved reply. The two follow-ups differed in the parent selected.

| File under `wordcraft/` | Parent of the new reply | Authors visible in Word | Authors retained after Word saved and reopened a copy |
| --- | --- | --- | --- |
| before-reply.docx | A | A | A |
| after-reply.docx | A | A, B | A, B |
| old-child.docx | B | A | A |
| old-root.docx | A | A, C | A, C |

All four files contained B's text before the Word save. In the last two,
the engine reopened all three messages. Only the reply to A gained a new
anchor. A separate `fix` run on `before-reply.docx` changed only
`word/document.xml`. Word retained A and B after saving that repaired copy.
[Report on PR #10248](https://github.com/storytold/wordcraft/pull/10248#issuecomment-7649995925).

### ibisOffice

On [3eb7355f](https://github.com/ibisjp/ibis-office/commit/3eb7355f775abf32116d1f6ed84c59fd44a3fda6),
`FlowCommand::InsertText` inserted a newline immediately before “schedule”.
The second build used the same checkout with only the changes to
`crates/ibis-formats/src/save/docx.rs` from the
[proposed patch](https://github.com/sorane-dev/docs/commit/a74dbf9dad12c5cbbc7ea96c1d254b0019339052).
Both builds reopened one comment definition. The uncompressed parts differed
only in `word/document.xml`.

In `ibisoffice/split.docx`, Word showed no question. In
`split-patched.docx`, Word displayed the question once across the paragraph
break. Both files were viewed read-only.
[Report on issue #419](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7650262148).

### Jubarte

With [CLI 0.21.0+e90681c](https://github.com/jandira-tech/jubarte/releases/tag/v0.21.0)
and `existing_revisions: "keep"`, B inserted “updated ” before “slides”,
commented on that insertion, and A replied. In `jubarte/thread-redline.docx`
both messages had all their markers inside B's insertion. Both rejection
commands selected B with `--author "Reviewer B"`.

Word displayed only A's original question in `thread-rejected.docx`.
With `--keep-nested-comment`, Word showed the additional thread in
`thread-kept.docx` at an empty anchor before “slides”. In a separate copy,
using Word's **Reject Change** on B's insertion and saving left one comment
definition and one complete anchor. A's “short ” was still pending.
[Report on issue #2510](https://github.com/jandira-tech/jubarte/issues/2510#issuecomment-7650384624).

## Checker results

The published ooxml-integrity 0.15.0 CLI ran with `--no-config` and the
default error threshold. Rows list active errors. Informational findings
do not affect the exit code.

| Target | Source and options | Exit | Active errors |
| --- | --- | --- | --- |
| source, after-reply | Each alone | 0 | None |
| before-reply | Alone | 1 | CMT005 on ID 1 |
| old-child | before-reply, `--introduced` | 1 | CMT005 on ID 2 |
| old-root | before-reply, `--introduced` | 0 | None |
| repaired copy of before-reply | source | 0 | None |
| split | source | 1 | CMT001, CMT003, CMT005, FID001 |
| split-patched | source | 0 | None |
| thread-rejected, thread-kept | Each alone | 0 | None |
| thread-rejected | source | 0 | None |
| thread-rejected | thread-redline, expect one fewer insertion | 1 | FID001 on comment anchors, FID004 on each lost message |
| thread-kept | thread-redline, same expectation | 0 | None |
| thread-redline | itself, same expectation | 1 | EXP001 |

The [regression tests](../../tests/test_docx_review_examples.py) run on
the stored bytes. They check marker locations and parent links separately
from checker verdicts. These examples do not test the WordCraft or ibisOffice
user interfaces, partial overlaps with rejected text, or other Office builds.
