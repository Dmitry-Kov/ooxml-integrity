# ibisOffice 0.8.13 kept the comment across the paragraph break

Word showed no comment in [the earlier file](../../examples/docx-ibis-0813/3eb7355f/inside.docx).
In [the new file](../../examples/docx-ibis-0813/v0.8.13/inside.docx), it
showed one question from Reviewer A across **final** and **schedule**,
even though the words were now in different paragraphs. Both files had one definition in `word/comments.xml`. Counting
definitions alone would miss the difference.

This independent retest of [ibisOffice #419](https://github.com/ibisjp/ibis-office/issues/419)
used synthetic files on 21 December 2026. The original reporter, masanork,
described the loss and linked a [proposed fix](https://github.com/sorane-dev/docs/commit/a74dbf9dad12c5cbbc7ea96c1d254b0019339052). Dmitrii Kovalev
[added reproductions](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7650262148).
The maintainer [reported testing those cases](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7847447178)
in [v0.8.13](https://github.com/ibisjp/ibis-office/releases/tag/v0.8.13).
Here we rebuilt both upstream snapshots without patching either writer.
The [earlier local patch experiment](../docx-review-examples/README.md#ibisoffice)
remains separate.

## What survived a direct DOCX save?

We checked marker kinds, IDs, order and positions in `word/document.xml`,
message authors and text, the reopened editor model and the placement of
CriticMarkup in Markdown exported **after reopening**. The expected markers
survived in 3 of 12 cases at [3eb7355f](https://github.com/ibisjp/ibis-office/commit/3eb7355f775abf32116d1f6ed84c59fd44a3fda6)
and all 12 at [8a651269](https://github.com/ibisjp/ibis-office/commit/8a651269b02cf44772925dcaaadf5a8f4f20ff0e).
Both builds retained the expected number of definitions in every case.
A second no-edit engine save reproduced all the first-save bytes, even
when the first save had lost the anchor.

The first six cases repeat the original experiment. All three earlier
failures now pass, and the three controls still pass. Positions below use
one-based body paragraph numbers and zero-based visible character offsets.
Spaces count. For each range the end and reference are at the same position.
The reference-only input deliberately has no range boundaries.

| Case | Operation | Prior saved markers | v0.8.13 saved position |
| --- | --- | --- | --- |
| [unchanged](../../examples/docx-ibis-0813/v0.8.13/unchanged.docx) | Save the [plan](../../examples/docx-review/source.docx) without edits | All | ¶2, 52–66 |
| [before](../../examples/docx-ibis-0813/v0.8.13/before.docx) | Split before “Please send the” | [None](../../examples/docx-ibis-0813/3eb7355f/before.docx) | ¶3, 16–30 |
| [inside](../../examples/docx-ibis-0813/v0.8.13/inside.docx) | Split before “schedule” | [Start only](../../examples/docx-ibis-0813/3eb7355f/inside.docx) | ¶2 at 52 to ¶3 at 8 |
| [after](../../examples/docx-ibis-0813/v0.8.13/after.docx) | Split before “by Friday.” | All | ¶2, 52–66 |
| [first](../../examples/docx-ibis-0813/v0.8.13/first.docx) | Annotated Markdown paragraph alone | All | ¶1, 0–26 |
| [second](../../examples/docx-ibis-0813/v0.8.13/second.docx) | Plain paragraph before the same Markdown | [None](../../examples/docx-ibis-0813/3eb7355f/second.docx) | ¶2, 0–26 |
| [boundary](../../examples/docx-ibis-0813/v0.8.13/boundary.docx) | Split immediately before the range start | None | ¶3, 0–14 |
| [twice](../../examples/docx-ibis-0813/v0.8.13/twice.docx) | Split before “schedule”, then after “sch” | Start only | ¶2 at 52 to ¶4 at 5 |
| [point](../../examples/docx-ibis-0813/v0.8.13/point.docx) | Split before “Room 12” in the [point input](../../examples/docx-comment-transfer/point/source.docx) | A only | B's three adjacent markers in ¶3 at 7 |
| [reference](../../examples/docx-ibis-0813/v0.8.13/reference.docx) | Same edit in the [reference-only input](../../examples/docx-comment-transfer/reference/source.docx) | A only | B's reference in ¶3 at 7 |
| [span](../../examples/docx-ibis-0813/v0.8.13/span.docx) | Split before “capacity” in an [existing span](../../examples/docx-comment-transfer/span/source.docx) | All of A, only B's start | B from ¶2 at 5 to ¶4 at 8 |
| [two](../../examples/docx-ibis-0813/v0.8.13/two.docx) | Two reviewers in a Markdown paragraph with “Café ☕” | None | ¶2, A at 0–7 and B at 7–14 |

In `point`, `reference` and `span`, Reviewer A's comment on **Friday** is a
control in ¶1. The plan's unrelated tracked insertion “short ” by Reviewer A
survived every direct save of that input. In the first two Markdown cases,
`first` and `second`, we used `Please send the schedule. {>>Reviewer A: Check the room list.<<}`
without and with a preceding “Workshop delivery plan” paragraph. The [prior](3eb7355f/model.json) and
[release](v0.8.13/model.json) logs include the full editor and reloaded Markdown,
plus ordered markers as `[paragraph, offset, kind, id]`.

## What Word displayed

In Microsoft Word for Mac 16.118 (16.118.26121439) on macOS 27.2.1
(26B131), we checked byte-identical copies via **Review → Reviewing**
and the comments UI. The three earlier failures from the original test
(`before`, `inside`, `second`) showed zero comments. Every new direct output
showed the expected author or authors and messages. We also inspected the
highlighted words in the three repaired cases and in `point`. The full
range moved to ¶3 in `before`. In `second`, the message appeared on
“Please send the schedule.” in ¶2.

The [Word observations](word.json) cover those 15 direct files and two
extra files below. All opened without a recovery prompt and were closed
without saving. The UI check records visible words where inspected.
Exact offsets and trailing spaces come from the XML and editor records.

## What changes after another Markdown import?

Exporting a comment token and importing it back into a new document are
different operations. We separately reimported four of the v0.8.13 exports
with the same build. All retained the comment messages. Three changed the
selection. This limits what an export check can establish about the range.

| Saved DOCX | After reimporting the exported Markdown | How checked |
| --- | --- | --- |
| [inside](../../examples/docx-ibis-0813/v0.8.13/inside.docx) | [Only “schedule”](../../examples/docx-ibis-0813/v0.8.13/reimport/inside.docx) remained selected. The insertion “short ” changed from Reviewer A to Author. | XML and Word |
| [point](../../examples/docx-ibis-0813/v0.8.13/point.docx) | [A selected “Please confirm Friday”](../../examples/docx-ibis-0813/v0.8.13/reimport/point.docx) instead of “Friday”. B selected “Room 12” instead of a point after it. | XML and Word |
| [reference](../../examples/docx-ibis-0813/v0.8.13/reference.docx) | The [new file](../../examples/docx-ibis-0813/v0.8.13/reimport/reference.docx) matched the reimported point file byte for byte. Both direct files had exported identical Markdown. | XML and hashes |
| [second](../../examples/docx-ibis-0813/v0.8.13/second.docx) | The [new file](../../examples/docx-ibis-0813/v0.8.13/reimport/second.docx) matched the direct output byte for byte. | XML and hashes |

In this Markdown path, the [exporter](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/markdown.rs#L6029-L6049)
writes the comment at the reference. The [importer](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/markdown.rs#L3748-L3781)
wraps the preceding run when available. If the selected words matter,
keep the DOCX and check the selection after conversion.

## Checker results and scope

We ran the published ooxml-integrity 0.15.0 Python API with its default
error threshold and no policy overrides. DOCX edits used the original as
`against`. Markdown inputs had no source DOCX. Each extra import was checked
against its direct DOCX. [Results](results.json) include every code, severity
and exit status.

All nine prior marker losses produced errors. No direct v0.8.13 output
produced an error or warning. Paragraph splits produced informational
`FID014` findings. On the three changed Markdown reimports, the `FID001`
error concerned lost character style references (`rStyle`). The scope
changes needed a separate check. These cases do not measure general
accuracy or product adoption.

The [replay guide](REPLAY.md) includes exact build commands, the eight
dedicated upstream tests and a separate debug assertion we encountered
in the broader Markdown test with a footnote. We exercised the Rust engine,
one build of Word and these synthetic documents. We did not test the ibisOffice desktop UI,
Word resaves, other Office builds or the full upstream suite.
