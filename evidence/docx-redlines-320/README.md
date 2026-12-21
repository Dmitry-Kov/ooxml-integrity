# Which earlier edits can Word still undo?

[Python-Redlines 3.2.0](https://github.com/JSv4/Python-Redlines/releases/tag/v3.2.0)
with [Docxodus 17.3.0](https://github.com/JSv4/Docxodus/releases/tag/v17.3.0)
fixed both follow-ups in [#41](https://github.com/JSv4/Python-Redlines/issues/41).
With `preserve_input_revisions=True`, Word showed the insertion across
a change in XML indentation and both entries for the moved list item.
We also found two cases where **Reject All** can give a different result
from rejecting the original. A word can lose a separating space, and a
moved clause can stay in the wrong place.

We ran this independent retest on 21 December 2026, following the
[earlier Word reproduction](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7659064800)
and the [maintainer's Linux XML check](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7888838464).
An agent operated Microsoft Word for Mac 16.118 (16.118.26121439) through
macOS accessibility on Apple Silicon, macOS 27.2.1 (26B131). The files
are synthetic. [Replay instructions](REPLAY.md) include the pinned engines,
[180 comparisons](observations.csv), [Reviewing Pane counts](word.csv)
and [57 Word saves](word-saves.csv). This experiment is separate from
the frozen review-history benchmark.

## The original two examples

We used python-docx 1.2.0 to replace “Effective Date” with “Commencement
Date” in one run, saved the modified input and compared it with the
original. The new reviewer was **Benchmark Editor**. Both current engines
tracked “Commencement” and “Effective” separately from the earlier edits.

| Original and modified inputs | 17.2.0 CLI with preservation | 3.2.0 API with preservation | What Word showed in the new result |
| --- | --- | --- | --- |
| [base.docx](../../corpus/base.docx) · [modified](../../examples/docx-redlines-320/inputs/base-body.docx) | [0 of 3](../../examples/docx-redlines-320/cli-17.2.0/base-body.docx) | [3 of 3](../../examples/docx-redlines-320/api-3.2.0/base-body.docx) | 3 insertions, 2 deletions, no formatting changes, 2 comments |
| [word-review.docx](../review-history-benchmark/sources/word-review.docx) · [modified](../../examples/docx-redlines-320/inputs/word-body.docx) | [8 of 8, both move ends missing](../../examples/docx-redlines-320/cli-17.2.0/word-body.docx) | [8 of 8, both ranges complete](../../examples/docx-redlines-320/api-3.2.0/word-body.docx) | 5 insertions, 5 deletions, 2 moves, 2 formatting changes, 3 comments |

These fractions count earlier `w:ins` and `w:del` elements with the same
part, kind, author, `w:date`, raw text and enclosing revision. The paragraph
and raw text offset also matched in both current examples. A space can
still disappear when Word reads that XML, as shown below.

- In **base**, A. Counsel's insurance clause and the fee replacement
  survived. The older output had five `w:pPrChange` elements in numbered
  paragraphs. Word listed four formatting changes. The current output
  has zero by either measure. Editing just the XML bytes of the date
  phrase kept all three revisions even in 17.2.0.
- In **word-review**, the body kept Reviewer A's change from “thirty”
  to “forty-five” and the inserted sentence containing Reviewer B's
  deletion of “any ”. The header kept Reviewer A's change from Draft 3
  to 4. The endnote kept Reviewer B's change from 1 to 15 September.
  The four body text revisions lost the optional `w16du:dateUtc`
  attribute, as did the four move nodes and two property changes in
  the body. The header and endnote retained it on all four text revisions.
  The original `w:date` values survived.
- Reviewer A moved “Comply with the Client's information security policy.”
  from body paragraph 11 to 8. The destination (`moveTo` 5) and source
  (`moveFrom` 8) share `move241584387`. Both start inside the paragraph
  and end immediately after it in `w:body`. Word showed zero moves in the
  old output and two after [restoring only the two ends](../../examples/docx-redlines-320/controls/word-ends.docx).
  The [new Word save](../../examples/docx-redlines-320/word/word-320-resave.docx)
  kept both paired ranges and their text, renumbered to 7 and 10.
  The [old Word save](../../examples/docx-redlines-320/word/word-172-resave.docx)
  contained ordinary additions and deletions. Both old and new outputs
  gave the expected clause order when accepting or rejecting everything.

### XML indentation

The [first input](../../examples/docx-redlines-320/inputs/ins-lf.docx)
has one line feed before the run in a revision. The
[second input](../../examples/docx-redlines-320/inputs/ins-compact.docx)
omits just that byte from `word/document.xml`. Word showed one insertion
in both inputs, [zero in 17.2.0](../../examples/docx-redlines-320/cli-17.2.0/ins-lf-compact.docx)
and [one in 3.2.0](../../examples/docx-redlines-320/api-3.2.0/ins-lf-compact.docx).
We crossed insertion or deletion, LF present or absent on each side, and
a separate date edit or no edit. The older CLI lost the revision in
the eight mismatched pairs. Both current engines kept it in all 16 cases.
See [Docxodus #1938](https://github.com/JSv4/Docxodus/issues/1938) and
[the fix for the move ends](https://github.com/JSv4/Docxodus/pull/1993).

## What Accept All and Reject All did

The comparisons below use fresh copies saved, closed and reopened in
Word. The results refer to the text in the body, headers, footers and
notes. Comments remained after these operations.

| Comparison | Accept All | Reject All |
| --- | --- | --- |
| [word-review with preservation](../../examples/docx-redlines-320/api-3.2.0/word-body.docx) | [Commencement, forty-five, Draft 4, 15 September, clause first](../../examples/docx-redlines-320/word/word-320-accept.docx) | [Effective, thirty, Draft 3, 1 September, clause last](../../examples/docx-redlines-320/word/word-320-reject.docx) |
| [Same edit, default](../../examples/docx-redlines-320/api-3.2.0/word-body-default.docx) | [Same text as accepting the modified input](../../examples/docx-redlines-320/word/word-default-accept.docx) | [Effective, forty-five, Draft 4, 15 September, clause first](../../examples/docx-redlines-320/word/word-default-reject.docx) |
| [Fees paragraph with preservation](../../examples/docx-redlines-320/api-3.2.0/word-local.docx) | [Fees become payable within forty-five days](../../examples/docx-redlines-320/word/word-local-accept.docx) | [Fees are payable within forty-five days](../../examples/docx-redlines-320/word/word-local-reject.docx) |
| [base with preservation](../../examples/docx-redlines-320/api-3.2.0/base-body.docx) | [EUR 44,500 per annum](../../examples/docx-redlines-320/word/base-320-accept.docx) | [EUR 40,000per annum](../../examples/docx-redlines-320/word/base-320-reject.docx) |

Changing “are” to “become” in a [paragraph with existing revisions](../../examples/docx-redlines-320/inputs/word-local.docx)
accepted all four earlier body edits there. The header and endnote kept
their four. Changing the header alone or the endnote alone kept six of
eight. [Rejecting the header edit](../../examples/docx-redlines-320/word/header-reject.docx)
restored Draft 4 and 1 September. [Rejecting the endnote edit](../../examples/docx-redlines-320/word/endnote-reject.docx)
restored Draft 3 and 15 September. Editing a different footnote or footer
kept all eight. The [preservation guide](https://github.com/JSv4/Python-Redlines/blob/v3.2.0/README.md#keeping-the-earlier-reviewers-changes)
describes the changed-paragraph limitation.

Changing only a revision ID in the modified input kept all eight with
one new ID. Changing an author's name, changing earlier deleted text or
adding a trailing space with `xml:space="preserve"` to “forty-five” left
four. These are controlled XML variations. We did not open every
variation in Word.

### Defaults and identical inputs

The 3.2.0 default accepted the old edits even for byte-identical reviewed
files. It emitted one `PendingRevisionsWarning` naming the affected parts
and a note on stderr for each input. With preservation enabled, the same
identical inputs returned byte-for-byte copies without warnings. On
different reviewed inputs, the API still warned about the preservation
limits, even when every earlier text revision survived. A warning alone
does not tell which edits survived. [Exact examples](notices.json) include
the earlier 3.0.0 and 3.1.1 keyword errors. Both earlier versions returned
identical files unchanged by default. For the date edit, 3.0.0 silently
accepted the earlier revisions and 3.1.1 warned.

## Remaining case 1. A space inside deleted text

[Pay](../../examples/docx-redlines-320/inputs/pay.docx) contains one
deletion. The [other input](../../examples/docx-redlines-320/inputs/pay-comment.docx)
adds a one-byte ZIP comment. All decompressed parts are identical.
This bypasses the identical-file shortcut without changing a single XML
byte. Both standalone CLIs and the 3.2.0 API preserve the raw trailing
space but drop `xml:space="preserve"` from `w:delText`.

| File | Deleted text in XML before Word | After Reject All in Word |
| --- | --- | --- |
| Both inputs | `<w:delText xml:space="preserve">old </w:delText>` | [Pay old fees.](../../examples/docx-redlines-320/word/pay-source-reject.docx) |
| [3.2.0 output](../../examples/docx-redlines-320/api-3.2.0/pay-comment.docx) | `<w:delText>old </w:delText>` | [Pay oldfees.](../../examples/docx-redlines-320/word/pay-320-reject.docx) |
| [Only the attribute restored](../../examples/docx-redlines-320/controls/pay-space.docx) | `<w:delText xml:space="preserve">old </w:delText>` | [Pay old fees.](../../examples/docx-redlines-320/word/pay-space-reject.docx) |

The same control repairs [the fee in base](../../examples/docx-redlines-320/word/base-space-reject.docx).
On **word-review**, rejecting everything also removes the whole inserted
sentence. To isolate its nested deletion we rejected only Reviewer B's
“any ”. The output read [“anydisputed amount”](../../examples/docx-redlines-320/word/word-320-reject-any.docx).
[Restoring only the attribute](../../examples/docx-redlines-320/controls/word-space.docx)
gave [“any disputed amount”](../../examples/docx-redlines-320/word/word-space-reject-any.docx).
Even a Word Save As without accepting or rejecting edits removed the
final space from the unprotected deletions.

One place to investigate is [NormalizePreservedClone](https://github.com/JSv4/Docxodus/blob/v17.3.0/Docxodus/Ir/Diff/IrMarkupRenderer.cs#L12392-L12418).
It drops non-WordprocessingML attributes on [tracked elements](https://github.com/JSv4/Docxodus/blob/v17.3.0/Docxodus/Ir/Diff/IrPreservedSources.cs#L41-L43),
which [include deleted text](https://github.com/JSv4/Docxodus/blob/v17.3.0/Docxodus/RevisionProcessor.cs#L3278-L3290).
That also covers the XML namespace of `xml:space`. We tested the attribute
control on files, without patching the engine.

## Remaining case 2. One side of a move survives

In the [modified input](../../examples/docx-redlines-320/inputs/heading.docx)
only the heading after the source paragraph changes, from “3. Reporting”
to “3. Reporting!”. Both inputs still have intact moves. The
[output](../../examples/docx-redlines-320/api-3.2.0/heading.docx) keeps the
complete destination, ID 5. The source, including both boundaries and both
`moveFrom` nodes, disappears. Word displayed one move and “Moved (insertion) [0]”.
After rejecting all changes the clause remained
[first](../../examples/docx-redlines-320/word/heading-reject.docx).
It was [last in the original](../../examples/docx-redlines-320/word/word-source-reject.docx)
and [last in the modified input](../../examples/docx-redlines-320/word/heading-modified-reject.docx)
after the same operation. On a separate [Save As with markup](../../examples/docx-redlines-320/word/heading-resave.docx),
Word kept both destination boundaries but rewrote the two `moveTo`
nodes as insertions.

A smaller [four-paragraph input](../../examples/docx-redlines-320/inputs/move.docx)
and [one punctuation change](../../examples/docx-redlines-320/inputs/move-edit.docx)
reproduce this. Reject All puts “Keep this clause.” [before Middle](../../examples/docx-redlines-320/word/move-reject.docx)
instead of [after it](../../examples/docx-redlines-320/word/move-source-reject.docx).
One unchanged spacer paragraph in both inputs
[restores the order](../../examples/docx-redlines-320/word/spacer-reject.docx).
The engine [groups a removed paragraph mark with its successor](https://github.com/JSv4/Docxodus/blob/v17.3.0/Docxodus/Ir/Diff/IrPreservedSources.cs#L340-L362),
including [a moved-from mark](https://github.com/JSv4/Docxodus/blob/v17.3.0/Docxodus/Ir/Diff/IrPreservedSources.cs#L438-L444).
This is a possible explanation for the adjacency effect.

A separate stress case edits only the [destination text](../../examples/docx-redlines-320/inputs/move-target.docx)
to “data retention policy”. The two halves then carry different text.
Word showed two move entries in this input and kept one clause on rejection.
The [redline](../../examples/docx-redlines-320/api-3.2.0/move-target.docx)
retained only the source. Accept All kept one updated clause.
Reject All left [two copies of the original clause](../../examples/docx-redlines-320/word/target-reject.docx).
The unchanged-move heading example above is the stronger reproduction.

## What the checker saw

We ran published ooxml-integrity 0.15.0 against the **original** input.
The one-paragraph space loss produced no findings, even with the earlier
deletion present. The older missing range ends produced no warning or
error on `word-review`. The heading case produced two `FID001` warnings,
and the smaller move case produced a `FID003` error. These diagnostics
depend on the document. The [records](observations.csv) retain the codes
and severities, including the misses.

This is a bounded retest on one Word build. We did not test other Office
versions, evaluate page layout or establish when the remaining behaviours
first appeared. Neither a successful checker exit nor matching revision
counts establish that Word can restore the earlier wording.
