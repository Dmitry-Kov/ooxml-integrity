# Rule codes and coverage

Every finding has a stable code and severity, plus a part, shape or XPath
where one can be identified. Losses that hide content or its audit trail are
errors. Losses that affect only appearance are warnings.
Undefined paragraph and table styles remain errors because they can carry
numbering and structure; undefined character styles are warnings.
These tables include [unreleased changes](compatibility.md#unreleased-after-0160)
since [0.16.0](releases/0.16.0.md).
Version `0.4.0` treated undefined character styles
as errors; use `--fail-on warn` to keep them failing after upgrading.

The [README](../README.md) shows the two questions and how to run the checker;
the [support matrix](support-matrix.md) records the exact scope of each rule.

## `.docx`

| code | check |
|---|---|
| `PKG001-008` | OPC package integrity, content types, archive budgets, unsafe part names |
| `PKG009` | 0.4.4: Strict Open XML is not supported, so the Word checks were not run; reported as an error |
| `PKG010` | 0.7.0, ERROR: a part the main document relates is declared with another content type than its relationship type requires, as in Codex's `commentsExtended` parts that Word for Mac refuses; [scope and corpus run](../evidence/docx-content-types/README.md) |
| `PKG011` | 0.8.3, ERROR: a second `Default` for an extension or `Override` for a part name in `[Content_Types].xml`, compared as OPC compares them; Word for Mac refuses the package even when the second repeats the first; [Word check](../evidence/docx-opc-duplicates/README.md) |
| `PKG012` | 0.8.4, ERROR: an `Override` whose part name escapes an unreserved character, a slash, a backslash or a non-ASCII character, or has a `%` that starts no escape, which Word for Mac refuses; [Word check](../evidence/docx-escaped-part-names/README.md) |
| `XML001` | well-formedness of every XML part |
| `REL001-003` | `r:id` / `r:embed` / `r:link` references resolve; targets exist; unreferenced relationships |
| `REL004` | 0.8.3, ERROR: one `Id` on two relationships of the same relationship part, which Word for Mac refuses; [Word check](../evidence/docx-opc-duplicates/README.md) |
| `STY001` | undefined paragraph/table styles: error; undefined character styles: warning |
| `STY002` | undefined `basedOn` / `next` / `link` style references: warning; 0.4.5: `next` / `link` are info |
| `STY003` | ERROR (0.16.0). The styles relationship is malformed, ambiguous or external, or the related part is not a `w:styles` part; style coverage is skipped. The finding is not set aside by `--introduced` or a baseline. |
| `NUM001-004` | `numId` → `w:num` → `abstractNumId` → `w:abstractNum`; `ilvl` defined. Since 0.16.0 ids and levels are compared as numbers, so `02` and `+2` name list `2`, and `00` is `0`, no list. Of two definitions with one number the last counts. In `mc:AlternateContent` [the branch Word reads](../evidence/docx-numbering-branches/README.md) counts, chosen by [the namespaces Word was asked about](../evidence/word-choice-branches/README.md). Unreleased: `NUM001`–`NUM003` also follow [a list that only a paragraph style names](../evidence/docx-style-lists/README.md), if a paragraph with text uses the style. |
| `NUM005` | ERROR (0.16.0). The numbering relationship is malformed, ambiguous or external, or the related part is not a `w:numbering` part; numbering coverage is skipped. The finding is not set aside by `--introduced` or a baseline. |
| `FTN001-002` | ERROR. `FTN001` reports each primary main-document footnote reference with a missing or non-decimal `w:id` or no matching definition in the related part, including when the relationship is absent. `FTN002` reports each unreferenced ordinary definition, including each with an invalid ID. It exempts footnote ID `-1`. |
| `FTN003` | 0.13.0, ERROR. Footnote coverage is skipped when the relationships cannot be read, the declared footnotes relationship is ambiguous or invalid, or its target cannot be read as a footnotes part. The finding stays active under `--introduced` even when the source has the same failure. |
| `END001-002` | [0.14.0](releases/0.14.0.md#docx-footnotes-and-endnotes), ERROR. `END001` reports each primary main-document endnote reference with a missing or non-decimal `w:id` or no matching definition in the related part, including when the relationship is absent. `END002` reports each unreferenced ordinary definition, including each with an invalid ID. |
| `END003` | [0.14.0](releases/0.14.0.md#docx-footnotes-and-endnotes), ERROR. Endnote coverage is skipped when the relationships cannot be read, the declared endnotes relationship is ambiguous or invalid, or its target cannot be read as an endnotes part. The finding stays active under `--introduced` even when the source has the same failure. |
| `CMT001-006` | Comment ranges/references ↔ the related comments part; unresolved or unreadable comments parts |
| `CMT007` | 0.10.0, ERROR: a second `commentRangeStart`, `commentRangeEnd` or `commentReference` for one comment id in a story, as the closed python-docx [PR #1605](https://github.com/python-openxml/python-docx/pull/1605) wrote when setting the text of the first paragraph of a comment over two; a text box's copy in `mc:Fallback` does not count |
| `CMT008` | ERROR. A referenced comment ID has multiple direct definitions in the related comments part. An unreferenced ID still gets `CMT005`. |
| `CMT009` | ERROR. A comment definition, range marker or reference has a missing or non-decimal `w:id`. Such IDs cannot match. |
| `CMT010` | WARN (0.16.0). A unique comment range ends before it starts in the same text flow, with one matching reference and definition. Word may keep the message at a point. [Word observations and limits](../evidence/docx-comment-order/README.md). |
| `REV001` | ERROR. Revision IDs collide within the same XML part, outside the [paragraph-mark/content exception](paragraph-revision-ids.md). |
| `REV002` | ERROR. The nearest insertion or deletion around `w:t` is a deletion. Deleted text belongs in `w:delText`. |
| `REV003` | ERROR. The nearest insertion or deletion around `w:delText` is an insertion. A nested deletion can legitimately contain deleted text. |
| `REV004` | ERROR. An insertion, deletion or move in the primary view has a missing or non-decimal `w:id`. Comment and revision ID checks regard `1`, `01` and `+1` as the same number. [Parts and branches checked](coverage.md#revision-checks-in-related-parts). |
| `REV005` | ERROR (0.16.0). A move boundary has no decimal ID or a range lacks exactly one start followed by one end for its direction and ID. |
| `REV006` | ERROR (0.16.0). A move start lacks a usable `w:name`, or that name fails to link exactly one source and one destination. Their IDs may differ. |
| `REV007` | ERROR (0.16.0). An inline `w:moveFrom` or `w:moveTo` lies outside a range of its kind, overlaps several or straddles a boundary. [Move checks and limits](../evidence/docx-revision-integrity/README.md#what-the-checker-reads). |
| `REV008` | ERROR. A header or footer cannot be checked for revisions, for example because its relationship is external or the related XML has the wrong root. A missing target or malformed XML retains the package diagnostic. |
| `TBL001-002` | `tblGrid` present; cells per row vs grid columns, accounting for `gridSpan` |
| `SDT001-002` | ERROR. A main-document content control is missing its `w:sdtPr` (`SDT001`) or `w:sdtContent` (`SDT002`) child. An empty child counts as present. [Word save observations](../evidence/docx-content-controls/README.md). |
| `TXT001` | XML edge whitespace in main-document `w:t` without effective `xml:space="preserve"` |
| `TXT002` | WARN: literal numeric punctuation/symbol spellings after XML decoding, suggesting double escaping; [scope and intent ambiguity](review-edit-warnings.md) |
| `TXT003` | WARN (0.16.0). Leading or trailing XML whitespace in `w:delText` lacks effective `xml:space="preserve"`. Rejecting the change may join words. [Word examples and controls](../evidence/docx-revision-integrity/README.md). |
| `FID000` | requested source comparison could not run, or (0.16.0) could not compare every list marker; `extra.surface` then names that part. [How list markers are found](../evidence/docx-list-marker-resolution/README.md) |
| `FID001` | The count of a tracked construct fell relative to the source. Tracked constructs include endnote references and section breaks since 0.10.0 and [tracked moves](../evidence/docx-quiet-passes/README.md) since 0.16.0. |
| `FID002` | INFO. The count rose relative to the source. Since 0.15.0 this includes the first occurrence in the main document. |
| `FID003` | Drop in text volume relative to the source. Since 0.16.0 the text of a [tracked move](../evidence/docx-quiet-passes/README.md) counts once. |
| `FID004-006` | Comment, footnote or endnote text missing from the edited file, allowing for changed IDs. The checker follows the related part for comments (0.4.8), footnotes (0.13.1) and endnotes (0.14.0). Since 0.4.6 it allows tracked edits. Since 0.16.0 a note [reworded without tracking](../evidence/docx-story-rewording/README.md) is a WARN if its [visible text and pending revisions](../evidence/docx-rewording-history/README.md) allow; a comment stays an ERROR. |
| `FID007-008` | header/footer story missing or changed untracked (0.4.6); tracked constructs lost from headers/footers. Since 0.16.0 `FID007` is a WARN for a story [reworded without tracking](../evidence/docx-story-rewording/README.md) and an ERROR when it is missing or lost text, or when [another section's header](../evidence/docx-quiet-passes/README.md) stands in its place |
| `FID009` | 0.4.2: missing literal insertion/deletion text with equal wrapper counts in the supported main-document profile; [limits](../evidence/docx-revision-text/README.md) |
| `FID010` | 0.4.2: fewer notes retain insertion/deletion markup in equally populated footnote/endnote text groups; [limits](../evidence/docx-note-revisions/README.md) |
| `FID011` | WARN: preserved source insertion text plus additional characters under its old author/date context without a distinct new insertion context; [scope and intent ambiguity](review-edit-warnings.md) |
| `FID012` | 0.4.9, INFO: the tracked changes an edit added, per story (body, header/footer slot, notes), kind and author, so an [expectation](configuration.md#changes-the-edit-was-asked-to-make) can require a tracked edit in the right place |
| `FID013` | 0.5.1, WARN: a tracked replacement the edit added deletes and inserts again more unchanged words than it changes (at least four), so a reviewer sees unchanged text struck through and added again; [scope](review-edit-warnings.md#fid013-a-tracked-replacement-wider-than-the-change) |
| `FID014` | 0.8.0, INFO: a paragraph whose text the edit changed, with its text before and after, tracked changes accepted and rejected, so an [expectation](configuration.md#changes-the-edit-was-asked-to-make) can require the text the edit was asked to produce. Unreleased: WARN for a [paragraph gone from the main text](../evidence/docx-lost-paragraphs/README.md) without a tracked deletion |
| `FID015` | 0.10.0: a bookmark of the source is gone. ERROR when a `REF`, `PAGEREF` or `NOTEREF` field of the edited file still points at it, so Word prints "Error! Reference source not found." or "Error! Bookmark not defined." when fields update; WARN when only an internal link does, or nothing does; a hidden bookmark nothing points at (`_GoBack`, `_Hlk…`) is not reported; [scope and corpus run](../evidence/docx-references/README.md) |
| `FID016` | 0.10.0: fields of the source are gone, per story and kind (`REF`, `TOC`, `PAGE`, …). ERROR for a lost `REF`, `PAGEREF` or `NOTEREF` and when none of a kind is left, else WARN. A field is its kind and the bookmark it points at; switches, the simple or complex form, and fields inside another field's result (the entries of a table of contents) are not compared; [scope and corpus run](../evidence/docx-references/README.md) |
| `FID017` | 0.13.0, ERROR. With `check --against`, two unchanged comments have exchanged the passages they annotate in the main document. One finding identifies both comments and their selections before and after the edit. A document whose only defect is this swap now exits `1` at the default threshold. |
| `FID018` | ERROR. A pending change covers fewer non-space characters under the same revision kind, author and date even though the current text matches. Since 0.16.0 also when [it holds other characters or spaces, or stands in another place](../evidence/docx-revision-places/README.md), including an insertion that [runs two words together when it is rejected](../evidence/docx-revision-borders/README.md). Applies to unique matches in comments, footnotes, endnotes, headers and footers. A loss confined to fallback content is a warning. See [limits](support-matrix.md). |
| `FID019` | ERROR (0.16.0). A list marker of the source became the literal text of its character reference, such as `&#8226;`, and a paragraph shows it. `TXT002` covers the same text without a source. [Cases and limits](../evidence/docx-list-markers/README.md). |
| `FID020` | WARN (unreleased). Items of the main text that only their paragraph style put in a list no longer show a number or bullet. One finding for each style. A tracked change of format, an undefined list (`NUM001`–`NUM003`) and an item with another number or bullet are not reported. [Cases and limits](../evidence/docx-style-lists/README.md). |
| `FID021` | ERROR. With `check --against`, an unchanged comment moved between disjoint selections in preserved main-document text. One finding per comment, including in a chain or cycle. A pair already reported as `FID017` is excluded. [Cases and limits](../evidence/docx-moved-comment-anchors/README.md). |
| `INT001` | a check raised and did not complete: error; other checks still run, and coverage reports that check's surface as `skipped` |
| `EXP001` | 0.4.8: a declared expectation (`--expect` or `[[expect]]`) matched no finding, so the requested change did not happen; [expected changes](configuration.md#changes-the-edit-was-asked-to-make) |

For both note kinds, a reference matches by decimal value after trimming leading
and trailing XML whitespace (space, tab, CR and LF). If the referenced
ID has several ordinary definitions, each later spelling that differs from
the first gives `FTN002` or `END002`. For an unreferenced ID, every ordinary
definition gives a finding, even when the spellings are identical.
A repeat of the first spelling of a referenced ID produces no finding, the
footnote exemption applies to the canonical value `-1` (including `-01`), and
an invalid reference ID is reported as such even when the relationship is absent.

## `.pptx`

| code | check |
|---|---|
| `PKG006` | ERROR. A readable input with a `.pptm`, `.potm` or `.ppsm` path, or a macro-enabled PowerPoint main content type, receives OPC package checks only. This refusal stays active under `--introduced`. A requested comparison also reports `FID000`. |
| `PPT000` | text could not be measured; reported as an error |
| `PKG009` | 0.4.4: Strict Open XML is not supported, so the layout checks were not run; reported as an error |
| `XML001`, `PKG003-005`, `PKG011`, `PKG012`, `REL001`, `REL002`, `REL004` | 0.9.0: the package rules of `.docx`, saying what PowerPoint for Mac does; a missing thumbnail or SmartArt drawing is a `REL002` WARN; [PowerPoint check](../evidence/pptx-package-rules/README.md) |
| `PPT001` | text taller than its box, beyond the measurement tolerance |
| `PPT002` | predicted text height exceeds the box by up to 5% — borderline overflow |
| `PPT003` | line runs outside the usable width: wrap off, or a single overwide glyph |
| `PPT004` | shape extends past the slide edge, or sits entirely outside it |
| `PPT005` | WARN. The slide shape explicitly asks to shrink text without storing a smaller font scale. [Inherited requests alone](../evidence/pptx-inherited-layout/README.md) keep the ordinary overflow verdict. |
| `PPT006` | two text-bearing shapes overlap |
| `PPT007` | declared font unavailable; measurements for those shapes are estimates |
| `INT001` | a check raised and did not complete: error; other checks still run, and coverage reports that check's surface as `skipped` |

## Coverage

Use `--coverage` to see the scope of a result. It distinguishes
`checked`, `not-present`, `estimated`, `skipped` and
`unsupported` surfaces per file, and a result with a gap says
`no findings in checked surfaces`, not `clean`. `ooxml-integrity doctor`
reports which measurements are available on the current machine.
See the [support matrix](support-matrix.md) and
[coverage and doctor](coverage.md).
