# Comments that moved between preserved passages

A reviewer asks about the fee. After an edit the same comment selects
the renewal date. Both passages survive, the reference count stays the
same and each file can pass a check on its own. Comparing the files
reports `FID021` ERROR for that comment.

The measurements below used the development code `FID020` for moved
comments. The integrated checker and [generator](measure.py) use `FID021`
for the same moves. `FID020` now identifies [lost list markers](../docx-style-lists/README.md).

## What counts as a move

- Match a unique, nonempty comment body with the same author. Compare
  normalized text in the primary XML view. A new comment ID, a change in
  run boundaries or an earlier paragraph added to the document can leave
  the same comment on the same passage.
- Require one range start, end and reference, in that order, in a single
  main-document paragraph in each file. Each selection must be nonempty
  and occur just once within that paragraph. Several different comments
  can share a selection.
- Both surrounding paragraphs must remain unique, plain and unchanged in
  both files, including an originally unmarked destination. In the same
  paragraph, the selections must be disjoint. Widening or trimming a
  range alone gives no finding.
- Paragraph IDs are optional. Without independent confirmation, the
  shorter sequence of paragraphs must survive in order. For equal counts
  the checker also accepts rewording elsewhere if no text disappears
  from one position and appears in another.
- An article inserted above a commented section can change its heading
  from “Article 2” to “Article 3” while the note stays with that section.
  When a series changes, the checker groups digits, letter suffixes,
  Roman numerals and single letters as possible numbering. This also
  covers a column of row numbers in a table. Two-word captions with the
  same first word can be a series such as “Section One” and “Section Two”.
  When the text immediately below both similar headings changes, the
  sections may have traded places and been rewritten.
- To resolve uncertain order or numbering, both paragraphs must retain
  matching, unique, nonzero eight-digit hexadecimal `w14:paraId` values.
  A paragraph ID that now identifies different text rules out the match.
- A reciprocal exchange between two uniquely occupied selections keeps
  its single `FID017` finding. Each other proved move gives one `FID021`,
  including moves in a chain or a longer cycle. A caller can
  [declare a specific move](../../docs/configuration.md#changes-the-edit-was-asked-to-make)
  by matching the comment and the old and new selections.

This is a narrow test of the main text. It skips point and multi-paragraph
comments, repeated or edited comment bodies, ambiguous ranges, fields,
tracked text and drawings in the affected paragraphs, text boxes, notes,
headers and footers. The existing work limit for searching a paragraph
with many ranges also applies. A move beside unrelated edits can be
missed when the paragraph identities are uncertain, including when
unrelated captions resemble a numbered series. Conversely, unfamiliar
numbering or moving and rewriting sections beyond the heading's immediate
context can look like a comment move. The files cannot establish the
editor's intent or distinguish an unchanged comment from a new one with
identical text and author.

## Generated controls

Run `.venv/bin/python evidence/docx-moved-comment-anchors/measure.py`
from the repository root with python-docx 1.2.0. The [generator](measure.py)
starts with one to four notes on separate clauses. It writes every way
to attach those notes to four clauses, including shared selections.
It computes the expected moves from the placement indices before reading
the output. It defines the character style used by the comment references
so an unrelated missing style does not affect the results.

On macOS arm64 with Python 3.12.16 and lxml 6.2.1, all 340 comparisons
matched those placements. The four unchanged controls had no findings.
The other comparisons gave 31 `FID017` findings and 877 `FID020` findings
in total. The [regression tests](../../tests/test_moved_comment_anchors.py)
also cover conditional cases such as overlapping selections, ID changes,
alternative markup, paragraph shifts and baseline identity.

## Comparison with the previous checker

Run `verify(output, against=source, coverage=False)` with `4506391` and
with this change. Compare the exit code, ordered findings and baseline
fingerprints using the same input label. The results agreed on the
following 1,283 saved pairs.

| Pairs | Source and output selection |
| ---: | --- |
| 784 | [Review history](../review-history-benchmark/README.md), each captured DOCX with its task's source |
| 220 | [DOCX beta](../docx-beta/manifest.json), all manifest pairs |
| 168 | [Saved comparisons](../docx-fid001-coalescence/candidate.json), each case's source and output |
| 40 | [Comment transfer](../../examples/docx-comment-transfer/), each output against its folder's source |
| 30 | [Revision edits](../docx-revisions/manifest.json), all manifest pairs |
| 28 | [Note references](../docx-note-references/manifest.json), all manifest pairs |
| 9 | [Review examples](../../examples/docx-review/), each tool's outputs against the shared source |
| 4 | [Comment stories](../docx-comment-stories/manifest.json), all manifest pairs |

Of these pairs, 25 retained a `FID000` comparison failure. No saved
pair produced `FID020`. These are regression checks. The generated cases
above supply the known moves. No Word or LibreOffice rendering, selection
behaviour or frequency in customer documents was measured.
