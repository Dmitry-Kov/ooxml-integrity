# Support matrix

This page describes [0.17.0](releases/0.17.0.md), including its changes from `0.16.0`.
The browser footer identifies its installed version.

**0.17.0** — DOCX comparisons report [moved comments](../evidence/docx-moved-comment-anchors/README.md),
[lost paragraphs](../evidence/docx-lost-paragraphs/README.md) and
[missing list numbers or bullets](../evidence/docx-style-lists/README.md).
[Revision checks](coverage.md#revision-checks-in-related-parts) now cover
notes, headers and footers. PPTX measurements use [inherited text
settings](../evidence/pptx-inherited-layout/README.md).

**0.16.0** — [Deleted text and tracked moves](../evidence/docx-revision-integrity/README.md)
have partial coverage in the primary view of the main document and related
headers, footers, footnotes and endnotes. `TXT003` checks XML edge whitespace
in `w:delText`, including inherited preservation. `REV005`–`REV007` check
ordered boundaries by direction and ID, partners by name and inline wrapper
placement. They allow different source and destination text. They cannot
recover whitespace or a whole move if all traces have disappeared.

**0.16.0** — [`CMT010`](../evidence/docx-comment-order/README.md) warns
on a reversed comment range. It requires a unique definition and one start,
end and reference for that ID in the story part. The markers may span
paragraphs but must share the same enclosing note or text box, if any.
Only the first branch of `mc:AlternateContent` counts. The check allows
point comments and does not test reference placement or the intended text.

Version 0.16.0 also reports a list marker that an edit escaped again (`FID019`),
counts tracked moves, warns about a reworded header, footer or note instead of
failing (`FID005`–`FID007`), and resolves styles and numbering through the main
document's relationships (`STY003`, `NUM005`).
Version 0.15.0 reports the first occurrence of a tracked construct in the
main Word document as `FID002` INFO. It adds [aggregate CI output](ci-summary.md)
and requires [baseline v4](configuration.md#migrate-to-baseline-v4), which
distinguishes partial and total losses and same-named PowerPoint shapes.
Version 0.14.2 checks Word comment and revision IDs numerically, reports
lost pending review changes in additional stories and resolves inherited
PowerPoint placeholder geometry. See the [rule tables](rules.md).
Version 0.14.1 recognises macro-enabled PowerPoint inputs by extension or main content type, reports `PKG006` ERROR and marks layout coverage as `unsupported`.
Version 0.14.0 adds `END001`–`END003` (ERROR for an endnote reference with no definition, an unreferenced ordinary endnote, and an endnotes relationship or part that cannot be read), reports each unreferenced footnote or endnote definition separately, treats a missing or non-decimal note `w:id` as matching nothing, compares endnote bodies and revisions through the endnotes relationship, adds the coverage item `docx.endnotes`, and writes baseline v3, refusing v1 and v2 files. Version 0.13.1 resolves footnotes through the footnotes relationship in the comparison with a source and compares footnote `w:id` values as decimal numbers. Version 0.13.0 adds `FID017` (ERROR when two unchanged comments exchange their selected passages in the main document), resolves footnote definitions through the main document's footnotes relationship (`FTN003` ERROR when that relationship or target is ambiguous or unreadable, kept active under `--introduced`) while reading footnote references from the primary branch of `mc:AlternateContent`, matches tracked comment/note/header/footer edits one-to-one within their own story slots (`FID004`–`FID007`), populates SARIF rule descriptions, `helpUri` links and canonical default levels, states directly when an `.xlsx`/`.xlsm` package is unsupported SpreadsheetML while refusing report paths over macro-enabled and workbook Office suffixes, adds `fix` and `doctor` tools to `ooxml-integrity mcp`, and defers browser presentation font downloads until the first `.pptx` check or `doctor` request.
Version 0.12.0 moves `fonttools` into the optional `[pptx]` extra (`pip install "ooxml-integrity[pptx]"`): without `[pptx]`, `.pptx` text measurement reports `PPT000` ERROR while package and geometry checks still run, and `doctor` reports `ready` (exit `0`) with `pptx.font-metrics` as `optional-missing`.
Version 0.11.0 reads a Word text box from the first branch of `mc:AlternateContent`, the copy Word shows, for comment anchors, `FID014` and the comparison with a source, where a loss confined to the fallback copy is a warning; reports `FTN002` for an unreferenced ordinary footnote numbered 0; keeps `FID000` out of baselines; no longer reports `PPT006` for the two columns of a Two Content slide that inherit their geometry from the layout; and refuses a report path that would replace a file the run reads, an Office file or a file with another hard link. Version 0.10.0 adds `--introduced`, which fails a comparison only on findings the source did not already have, `CMT007`, an ERROR finding for a comment id marked more than once in a story, and `FID015` and `FID016`, findings for bookmarks and fields an edit lost against its source, and counts endnote references and section breaks in `FID001`/`FID002`. Version 0.9.0 runs the package rules of `.docx` on `.pptx` decks, each message saying what PowerPoint does, and no longer reports a namespace name that is not a URI, as SharePoint writes, as malformed XML. Version 0.8.4 adds `PKG012`, an ERROR finding for an `Override` whose part name has an escape Word refuses, reports text in a `.pptx` box no taller than its insets, matches an `Override` to its part whatever the letter case, and reports `PPT000` when part of a shape's text has no font metrics. Version 0.8.3 adds `PKG011` and `REL004`, ERROR findings for a content type or relationship Id declared twice, gives empty `.pptx` paragraphs and lines their height with the anchor deciding whether blank rows show, and reports a config, baseline or report path that cannot be used as a usage error (exit 2). Version 0.8.2 fixes security defects of `anonymize` in custom XML markup, smart tags and parts that are not well-formed, and reads a paragraph boundary in comment and note texts as a space. Version 0.8.1 fixes security defects of `anonymize`, makes `fix` refuse non-unique repairs, reads hyphen, symbol and tab elements as text and matches globs segment by segment. Version 0.8.0 adds `FID014`, an INFO finding for each paragraph whose text an edit changed, with the text before and after, so an expectation can require the text an edit was asked to produce. Version 0.7.0 adds `PKG010`, an ERROR finding for a related part declared with another content type than its relationship type requires, and the [`fix`](fix.md) command, which writes a re-checked copy with the three repairs whose result is unique. Version 0.6.0 adds [`ooxml-integrity mcp`](mcp.md), a local MCP server that serves `check` and `compare` to an agent, and changes no check. Version 0.5.3 changes no check; its source distribution's test suite passes. Version 0.5.2 changes no check; its [`anonymize`](anonymize.md) also replaces a firm's own schema names. Version 0.5.1 adds `FID013`, a WARN finding for a tracked replacement that re-inserts more unchanged words than it changes. Version 0.5.0 adds the [`anonymize`](anonymize.md) command and changes no check. Version 0.4.9 adds `FID012`, an INFO finding listing the tracked changes an edit
added per story, kind and author, so an expectation can require a tracked edit
in the right place. Version 0.4.8 lets a caller declare the findings an edit was asked to cause
(`--expect`, `[[expect]]`, `expect()`); an expectation nothing matches is an
`EXP001` error. No check's scope changes. Version 0.4.7 adds `TXT002` (literal character references in text and list
labels) and `FID011` (text added under another author's pending insertion), makes
`INT001` an ERROR, and accepts tracked comment, note and header/footer edits next
to pending revisions; version 0.4.6 accepts them where the item had none; see
[DOCX fidelity against a source](#docx-fidelity-against-a-source). Version 0.4.5
reports undefined `w:next` and `w:link` style references as `STY002` INFO, names
the parser limit in `XML001` for a part nested deeper than 256 elements, and
counts text kept as new tracked deletions toward `FID003`.
Each table row defines
the scope of one check, including the parts and constructs it reads. A package
can be read successfully while some of its content remains unchecked.

## What the statuses mean

| status | meaning |
| --- | --- |
| **Supported** | The stated condition is checked directly. The status applies only to the parts, elements and preconditions named in the row. |
| **Partial** | A useful check exists, but only for a named subset, or its verdict depends on the producer, renderer, installed fonts or another stated limitation. |
| **Not checked** | The checker makes no claim about this surface. The package may still be opened or parsed while this content receives no semantic or layout check. |

When a file has no findings, none of the supported or partial checks that ran
found a problem. Content listed as **Not checked**, and unsupported variants
within a **Partial** row, may still be broken, missing or rendered differently.

Use `check ... --coverage` for a per-file inventory. It distinguishes a
supported surface that was checked, a supported surface that was not present,
an estimated result, a check that was skipped with a reason, and a recognised
construct that is unsupported. The default human view shows only confidence
gaps; `--coverage-details` shows every item, and `--json` adds the complete
machine-readable block. See [coverage and doctor](coverage.md).

## DOCX self-consistency

The DOCX inspector works on Transitional WordprocessingML namespaces. Unless a
row says otherwise, the Word-specific checks below inspect matching descendants
of the main document part: the target of the package `officeDocument`
relationship, which the rows call `word/document.xml`, its usual name.

### Package and relationships

| surface | status | current scope |
| --- | --- | --- |
| ZIP/package readability | **Supported** | Reports a missing file, an invalid or unsupported ZIP layout and a corrupt ZIP member. The supported single-disk ZIP/ZIP64 profile is defined in [archive resource limits](archive-limits.md). |
| XML well-formedness | **Supported** | Parses every package member whose name ends in `.xml` or `.rels` (ASCII-case-insensitively), every member declared with an XML content type (except image types such as SVG), the main document and story parts whatever their names, and existing main-document targets of the fifteen XML-required relationship types even when their declared content type is wrong. It reports XML syntax errors. A part nested deeper than 256 elements is reported as beyond the safe parser's limit and is not checked. A malformed part that no relationship reaches is a WARN, otherwise an ERROR. A namespace name that is not a URI, such as SharePoint's `$ListId:Shared Documents;`, is not a syntax error ([Word and PowerPoint check](../evidence/xml-namespace-names/README.md)). This is not schema validation. |
| DTDs and XML entities | **Supported** | OOXML parts are parsed with DTD loading, entity expansion and network access disabled. A part containing a `DOCTYPE` is rejected. |
| Archive resource budgets | **Supported** | Before allocating the ZIP index, checks archive bytes, central-directory bytes, declared and actual entry counts, and consistent directory/trailer bounds using fixed-size reads. Before member decompression, enforces total and per-entry expanded-byte limits and per-entry compression ratios. The same limits apply to DOCX, PPTX and both comparison inputs. Defaults, supported ZIP layout and measurements are documented in [archive resource limits](archive-limits.md). |
| Package part names | **Supported** | Rejects absolute, traversal-like, backslash-separated and otherwise non-canonical member names, plus names that collide after percent-decoding and OPC's ASCII-case-insensitive comparison. This is package-name validation, not malware scanning. |
| Content-type coverage | **Partial** | Requires `[Content_Types].xml` and checks that every other package member is covered by an extension default or part override; an uncovered item is `PKG005`, and Word asks to recover such a document. Since 0.8.4 an override covers its part whatever the letter case, as in Word; an override whose name escapes an unreserved character covers nothing, and Word refuses such a package ([case and escapes](../evidence/docx-case-overrides/README.md)). `PKG012` (0.8.4, ERROR) reports an override whose name escapes an unreserved character, a slash, a backslash or a non-ASCII character, or has a `%` that starts no escape; Word refused all eight such variants it was shown and opened the three escaping a space, `%` or `#` ([escaped names](../evidence/docx-escaped-part-names/README.md)). A relationship part with no content type is a `PKG004` ERROR; declaring every relationship part by `Override` instead of a `.rels` default is OPC-legal and a WARN. `PKG011` (0.8.3, ERROR) reports a second `Default` for an extension or `Override` for a part name, compared ASCII-case-insensitively (a part name also unescaped); Word for Mac refused all six variants it was shown ([Word check](../evidence/docx-opc-duplicates/README.md)). Whether a declared content type is the right one is the next row. |
| Related parts' content types (PKG010, 0.7.0) | **Partial** | For fifteen relationship types from the main document (`styles`, `numbering`, `settings`, `webSettings`, `fontTable`, `footnotes`, `endnotes`, `header`, `footer`, `comments`, `theme`, and Microsoft's `commentsExtended`, `commentsIds`, `commentsExtensible`, `people`), reports an ERROR when the target's declared content type is not the one Word writes for that relationship. Letter case and parameters are ignored, and since 0.8.4 an override's part name is matched whatever its letter case; a missing target or a part without a content type is left to `REL002` and `PKG005`. Templates, macro-enabled documents and Strict are not read, and coverage item `package.related-content-types` says so; relationships from other parts are not read. Word for Mac refused a document whose `commentsExtended` part had another type; the other types were not opened in Word. [Scope and corpus run](../evidence/docx-content-types/README.md). |
| Root office-document relationship | **Partial** | Requires `_rels/.rels` to contain an `officeDocument` relationship with a non-empty, non-external target, and the package-wide target check requires that target to exist. Its target is the main document part for the Word checks and fidelity; relationships to more than one part are `REL001`. The main part's content type is not checked. |
| Internal relationship targets | **Supported** | Checks `_rels/.rels` and every successfully parsed companion `*_rels/*.rels` present in the package. Every internal relationship must have a non-empty target that resolves to an existing package member. `REL004` (0.8.3, ERROR) reports one `Id` on two relationships of the same part, which Word for Mac refused in both variants it was shown. A malformed relationship part receives `XML001`; its targets cannot then be inspected. External targets are not fetched or tested. |
| Relationship references from XML | **Partial** | For each parseable XML source part, checks Transitional relationship attributes `r:id`, `r:embed` and `r:link` against that part's companion relationship set; a referenced id with no companion part does not resolve. Other relationship-bearing attributes and Strict OOXML namespaces are not covered. |
| Unused relationships | **Partial** | Emits informational `REL003` findings for explicit relationships unused by a parseable XML source part. Root relationships and known package-level/implicit relationship types are excluded. This is a diagnostic, not a proof that every declared relationship is necessary. |
| Full ECMA-376 schema validation | **Not checked** | The project does not bundle or run the complete OOXML XSD set. |
| Strict OOXML | **Not checked** | Strict namespace variants are not recognised by the Word-specific rules or by relationship-reference scanning. A Strict DOCX or PPTX reports `PKG009` ERROR: its checks were not run. |
| Encryption, signatures and broader package security | **Not checked** | Encryption validity, digital signatures, macros, embedded-object safety, external-link safety and malware are outside the current scope. Resource budgets constrain ZIP expansion but do not make the checker a malware scanner. |

The package-wide relationship checks cover missing targets and the named
relationship attributes in headers, footers and other XML parts. They do not
extend the Word semantic checks below to those parts.

In 0.4.4, the rows below that name `word/document.xml` apply
to the target of the package `officeDocument` relationship, whatever its name
(docx4j's Word Online sample uses `word/document22.xml`). Header, footer and
comments relationships are read from that part's relationship part. An
unrelated `word/document.xml` is not substituted: a missing target, or a target
whose root is not a WordprocessingML `w:document`, is `PKG006`, and
relationships to more than one part are `REL001`. Only when no usable
relationship names a part, itself `REL001`, are the checks run on
`word/document.xml`. That release read styles, numbering, footnotes and endnotes
under their conventional names. The self-check now follows the footnotes
relationship. Among 1,851 readable DOCX files in the
[public corpora](real-world-corpora.md), checked for 0.4.9, no styles,
numbering, footnotes, endnotes or comments relationship targets another name;
three name the main part differently, which is handled.

In 0.4.4, a malformed part that no relationship reaches is
an `XML001` WARN, while related parts keep the ERROR; Word for Mac 16.113
opened such a package without a prompt. Any item without a content type
stays a `PKG005` ERROR. [Office observations](real-world-corpora.md#checked-in-word-and-powerpoint).

In 0.4.4, a Strict DOCX gets one `PKG009` ERROR saying that
its Word checks were not run, instead of passing with only `REL003` INFO for
relationships whose Strict attributes are not recognised. A Strict comparison
fails with `FID000`. Word saves Strict files; to accept them unchecked, lower
the rule with `[severity] PKG009 = "warn"` in the project configuration.

### WordprocessingML structures

| surface | status | current scope |
| --- | --- | --- |
| Styles | **Partial** | Checks paragraph, run and table style references found in `word/document.xml` against the part named by the main document's typed internal styles relationship. A renamed part is supported. An absent relationship leaves references undefined even when an unlinked conventional `word/styles.xml` exists; undefined `pStyle`/`tblStyle` references are `STY001` errors because they can carry numbering and structure, and undefined `rStyle` references are `STY001` warnings, including comment reference marks. An absent styles part without main-document references is not a finding by itself. A malformed or unsafe related part receives `XML001`; style resolution is skipped without a cascade of undefined-reference findings. A wrong root or a malformed, ambiguous or external styles relationship receives `STY003` and skipped coverage. In a readable related part, an undefined `basedOn` reference is a `STY002` warning and undefined `next` and `link` references are `STY002` INFO. It does not compare style definitions with a source or predict rendered formatting. |
| Numbering | **Partial** | Checks `numId -> abstractNumId -> abstractNum` resolution and referenced levels for numbering found in `word/document.xml` against the part named by the main document's typed internal numbering relationship. A renamed part is supported; an unlinked conventional `word/numbering.xml` supplies no definitions (`NUM001`). It resolves levels inherited through `w:numStyleLink` through the related styles part and honours levels defined in `w:lvlOverride/w:lvl`. `numId="0"` removes numbering and is not a reference. Ids and levels are compared as numbers, so `02` names list `2`. Of `mc:AlternateContent`, on the paragraph, in the definitions and in a list style, the branch Word reads is used ([Word check](../evidence/docx-numbering-branches/README.md), [known namespaces](../evidence/word-choice-branches/README.md)). Since 0.17.0 the checker also resolves lists named only by a style used on a paragraph with text. It skips the level check for these references ([record](../evidence/docx-style-lists/README.md)). A malformed or unsafe related part receives `XML001`; numbering resolution is skipped without a cascade of `NUM001` findings. A wrong root or a malformed, ambiguous or external numbering relationship receives `NUM005` and skipped coverage. Numbering used in other package parts is not inspected semantically. |
| Footnotes | **Partial** | Checks primary main-document references against direct `w:footnote` definitions in the part named by the internal footnotes relationship. A renamed part is supported. If the relationship is absent, each reference gives `FTN001`. An unlinked `word/footnotes.xml` supplies no definitions. `FTN002` reports each unreferenced ordinary definition in the linked part, except footnote ID `-1`. References follow the first branch of `mc:AlternateContent` and separators are recognised by `w:type`. A failure to resolve or read the part during this check gives one `FTN003` and skipped coverage. `check --against` includes this check of the edited file. Source comparison of note bodies follows the same relationship in each input. Footnote layout and rendering are outside this check. |
| Endnotes | **Partial** | Checks primary main-document references against direct `w:endnote` definitions in the part named by the internal endnotes relationship. A renamed part is supported. If the relationship is absent, each reference gives `END001`. An unlinked `word/endnotes.xml` supplies no definitions. `END002` reports each unreferenced ordinary definition in the linked part, including an ordinary endnote with ID `-1`. References follow the first branch of `mc:AlternateContent` and separators are recognised by `w:type`. A failure to resolve or read the part during this check gives one `END003` and skipped coverage, and stays active under `--introduced`. `check --against` includes this check of the edited file. Endnote layout and rendering are outside this check. |
| Comments | **Partial** | Checks range starts, range ends and comment references in `word/document.xml` and in the header, footer, footnote and endnote parts it relates, against its typed internal comments relationship, including renamed parts. An absent relationship leaves references undefined (`CMT004`); ambiguous/invalid relationships and unreadable/wrong-root targets produce `CMT006` and skipped comment coverage. An unlinked conventional `word/comments.xml` is never substituted for the related part. `CMT007` (0.10.0, ERROR) reports a comment id with a second range start, range end or reference in one story; a marker in a later branch of `mc:AlternateContent`, such as the copy of a text box Word writes for older readers, does not count, and a comment anchored once in each of two stories is not reported. `CMT008` flags multiple definitions of a referenced ID. `CMT009` flags missing or invalid decimal IDs. Unlinked comment parts, modern threads, replies, resolved state and people metadata are not validated semantically. |
| Tracked changes | **Partial** | Checks the main document and related footnotes, endnotes, headers and footers. Decimal revision IDs are checked in the primary branch separately for each XML part (`REV001`, `REV004`). All branches receive the `w:t` and `w:delText` checks against the nearest insertion or deletion (`REV002`, `REV003`). [Scope and controls](../evidence/docx-story-revisions/README.md). Tracking intent and general author/date validation are outside the model. |
| Tables | **Partial** | Checks that tables in `word/document.xml` have `tblGrid` and compares each row's effective cell span, including `w:gridBefore`/`w:gridAfter` columns and cells inside `w:sdt` or `w:customXml`, with the grid width. Merges, layout, widths, borders and rendered appearance are not otherwise validated. |
| Content controls | **Partial** | Checks for `w:sdtPr` and `w:sdtContent` children of each `w:sdt` in `word/document.xml`. [Word for Mac](../evidence/docx-content-controls/README.md) restored missing children and changed some table structures. Bindings, custom XML, field semantics and displayed values are not checked. |
| Edge whitespace | **Partial** | Reports `w:t` nodes in `word/document.xml` with leading/trailing XML whitespace (space, tab, CR, LF) without effective `xml:space="preserve"`, including inheritance and nearer overrides. NBSP and other Unicode spacing characters alone are not XML whitespace. This is a preservation-risk heuristic, not proof of text loss in a particular renderer; general text normalisation is not checked. |
| Images, charts and embedded objects | **Partial** | Package-wide relationship checks can detect a missing internally related part when it is referenced through a covered attribute. Image/chart content, dimensions, cropping, accessibility and rendering are not checked. |
| Headers and footers | **Partial** | Includes XML, relationships, comment anchors and [revision checks](coverage.md#revision-checks-in-related-parts). An unresolved header or footer can give `REV008`. Styles, numbering, tables, general text checks and visual layout remain outside the main-story rules. |
| Document layout and pagination | **Not checked** | Page count, line and page breaks, clipping, overlap, font substitution and Word rendering are not predicted. |
| Fields, equations, citations and bibliography semantics | **Not checked** | These may be parsed as XML, but their correctness and displayed values are not evaluated. |

Footnote and endnote IDs accept an optional sign and one or more ASCII digits
after trimming surrounding XML whitespace (space, tab, CR and LF). A missing or
non-decimal `w:id` cannot match. Each such reference and each such ordinary definition gives its own
error, even if both carry the same invalid value. An ordinary definition has
`w:type` absent or set to `"normal"`. Typed separators with invalid IDs produce
no ID finding. Coverage counts the primary references and direct definitions,
including those with invalid IDs.

With a reference to `1`, definitions `1` and `01` give one finding for the later
spelling. Without a reference, those definitions give two findings, as do two
definitions both spelled `1`.

In 0.4.3, a plain whole paragraph directly under `w:body`
can have exactly two same-kind `ins` or `del` elements sharing an ID:
`p/pPr/rPr/ins|del` and `p/ins|del`. Matching nonempty author/date and matching
optional `w16du:dateUtc` are required. Nested/non-text revisions, mixed content,
table paragraphs, property history, moves and third occurrences are not exempt.
These are conservative exception conditions, not OOXML validity requirements;
unverified shared-ID cases can still be false alarms. [Details](paragraph-revision-ids.md).

In 0.4.5, an undefined `w:next` or `w:link` in `word/styles.xml`
is `STY002` INFO: ISO/IEC 29500-1 ignores both (17.7.4.10, 17.7.4.6), so the text
keeps its formatting. An undefined `w:basedOn` stays a WARN, because the style
then inherits no formatting (17.7.4.3).

In 0.4.4, the Comments row also reads comment ranges and
references in the header, footer, footnote and endnote parts that the main part
relates. A comment anchored only there is not `CMT005`. A range pairs within
one story, and `CMT001`–`CMT004` name the part they are in. If a related story
cannot be parsed, orphans are not decided and `docx.comments` coverage is
skipped. Headers and footers otherwise keep the scope of their row.
[Labelled pairs](../evidence/docx-comment-stories/README.md).

Since 0.11.0, comment ranges and references in
`mc:AlternateContent` are read from its first branch. A range in that branch
whose only matching reference is in `mc:Fallback` yields `CMT003`.

## DOCX fidelity against a source

Fidelity checks run when an edited DOCX is checked with `--against` or through
`compare(source, edited)`. They look for structural loss. The requested wording
or business change still needs its own review. An unreadable source produces
`FID000` as an error, which prevents a successful result at the default
threshold when the requested comparison could not run.

| surface | status | current scope |
| --- | --- | --- |
| Main-document construct counts | **Supported** | Compares counts of comment and footnote references, insertions, deletions, content controls, drawings, tables, hyperlinks, paragraph and character style references, numbered-list properties and table-header markers among descendants of the main document, with primary and backup representations counted separately. Since 0.10.0 it also counts endnote references (ERROR) and section breaks (WARN; the `w:sectPr` a tracked section change keeps as its record is not one). VML pictures (`w:pict`) are not counted: a producer may write or drop the VML fallback of a drawing, and no save of such a file was measured. Since 0.16.0 it also counts tracked moves (ERROR) by their `w:moveFromRangeStart`; a move without range markers is not counted. Loss and addition are reported separately. A lower insertion/deletion count is exempt only for positively matched plain inline coalescence; [scope and conservative fallbacks](../evidence/docx-fid001-coalescence/README.md). This does not compare all revision payloads when counts match. |
| Main-document revision text (0.4.2 FID009) | **Partial** | With equal same-kind wrapper counts, compares nonempty literal text in direct paragraph-level insertions/deletions. IDs, formatting, metadata and wrapper boundaries are not identities. Nested/empty/non-text revisions skip that kind; searches have a fixed work budget. Incidental wording elsewhere can mask loss. [Coverage and explicit limits](../evidence/docx-revision-text/README.md). |
| Literal numeric punctuation/symbol spellings (TXT002) | **Partial** | Parsed Word story text and conventional numbering level values are scanned for literal numeric references. These can be deliberate examples; split-node spellings and other Unicode categories are outside the heuristic. WARN only. [Scope](review-edit-warnings.md). |
| Tracked changes added (0.4.9 FID012) | **Supported** | Per story (`word/document.xml`, each effective header/footer slot, and the related footnotes and endnotes parts), lists the insertions, deletions and moves whose kind, author and effective date (`w16du:dateUtc` before `w:date`) no story revision in the source had, grouped by kind and author. Splitting or joining an existing revision adds nothing. INFO only. An edit stamped with an existing revision's author and date is not listed; comments' revisions are not read. |
| Bookmarks and fields (0.10.0 FID015, FID016) | **Partial** | In the main document, each effective header/footer slot, and the related footnotes and endnotes parts. A bookmark is its name, case ignored; a field is its kind and, for `REF`, `PAGEREF` and `NOTEREF`, the bookmark it points at. `FID015` reports a bookmark of the source that is gone: ERROR when a `REF`, `PAGEREF` or `NOTEREF` field of the edited file still points at it, WARN when only a `HYPERLINK \l` field or a `w:hyperlink w:anchor` does, and WARN when nothing does and the name does not start with `_`. `FID016` reports lost fields per story and kind: ERROR for `REF`, `PAGEREF` and `NOTEREF` and when none of a kind is left, else WARN. Not compared: field switches and results, the simple or complex form, a field inside another field's result (each entry of a table of contents or of figures), fields an edit added, bookmark ranges and ids, references that already dangled in the source, bookmarks in comments, a `TOC \b` bookmark, and the second copy of a text box in `mc:Fallback`. A `HYPERLINK` field that became a `w:hyperlink` element is not a loss. No save by Word of a document with fields was measured; LibreOffice's was. [Scope and corpus run](../evidence/docx-references/README.md). |
| Paragraph text an edit changed (0.8.0 FID014) | **Supported** | In the stories FID012 reads, each paragraph's text with tracked changes accepted and rejected, whitespace normalised; paragraphs aligned in reading order with the unchanged ones as anchors, a header or footer story read as the distinct texts its slots show. INFO for each paragraph changed, added or removed; empty paragraphs are left out. Since 0.17.0, WARN for a paragraph of 40 characters or more that is [gone from the main text](../evidence/docx-lost-paragraphs/README.md) with its words. | Tables are read paragraph by paragraph, not cell by cell; a block whose paragraph count changed is reported as removed and added paragraphs, not paired. The WARN compares words, not meaning: a clause replaced by one on another subject stays INFO, and a very free rewrite that also changes the number of paragraphs can be taken for a loss. |
| Tracked replacements wider than the change (0.5.1 FID013) | **Partial** | In the stories FID012 reads, a deletion and an insertion by one author that touch and that the source story did not have. Reports WARN when the whitespace-separated words they share at their start and end are at least four and outnumber the words that change. Shared words in the middle, replacements split by other text, moves and revisions reusing a source context are not read. [Scope](review-edit-warnings.md#fid013-a-tracked-replacement-wider-than-the-change). |
| Growth attributed to pending main-story insertions (FID011) | **Partial** | Plain source insertion context groups are projected after rejecting new revision contexts. Preserved source text plus surplus under old author/date metadata produces WARN. Altered/unsupported groups skip; same-metadata new wrappers and intentional continuations cannot be distinguished. [Scope and coverage](review-edit-warnings.md). |
| Footnote/endnote revision presence (0.4.2 FID010) | **Partial** | In the related footnotes and endnotes parts, compares how many notes retain insertion/deletion markup within nonempty, equally populated normalized text groups (`w:t` plus `w:delText`). IDs and within-note fragment counts may change. Empty/changed groups are skipped; partial removal within one note and reassignment across identical note text can be missed. Wrong note-part roots prevent comparison. [Scope and coverage](../evidence/docx-note-revisions/README.md). |
| Swapped comment anchors (FID017) | **Partial** | Reports one reciprocal swap between two comments with preserved authors and unique, unchanged text. Each range and its reference must be in a single main-document paragraph whose normalized text is unique and unchanged. The selected text must occur exactly once in that paragraph. Paragraph numbers help locate both selections after renumbering or inserting text above them. |
| Moved comment anchors (0.17.0 FID021) | **Partial** | Reports each other identifiable comment moved to a disjoint selection, even in a chain or cycle. Both passages must be unique and preserved in both versions. Paragraph IDs are optional. Both anchor checks exclude ambiguous matches, fields and tracked text in the affected paragraphs, drawings, text boxes, headers, footers and notes. [Matching criteria and limits](../evidence/docx-moved-comment-anchors/README.md). |
| Pending edits with unchanged text (FID018) | **Partial** | For uniquely matched current text in comments, notes and header/footer slots, compares the number of non-space characters by revision kind, author and date (`w16du:dateUtc` takes precedence over `w:date`). A decrease can reveal an accepted edit or a change in attribution. Since 0.16.0 replaced or reordered characters, a removed or added space between them and another place in the text are reported too. An insertion or a deletion of nothing but a space is compared as well. Characters added to a revision are not reported, nor is the order of a deletion and an insertion that touch, nor a space that matters only when neighbouring revisions are decided differently. Repeated identical texts, ambiguous matches and items without visible text are outside this check. [Scope and Word check](../evidence/docx-revision-places/README.md), [spaces](../evidence/docx-revision-borders/README.md). |
| List markers escaped again (0.16.0 FID019) | **Partial** | Compares the `w:lvlText` markers shown by paragraphs of the main document, effective headers and footers, and notes with those the source defines. Reports ERROR when one decodes, once, to a source marker. A list is found through the paragraph's `w:numPr`, its style chain, `w:lvlOverride` and list style links. Other marker, number format and list changes are not compared. [Scope and corpus run](../evidence/docx-list-markers/README.md). |
| Items that lost the number or bullet of their style (0.17.0 FID020) | **Partial** | For paragraphs of the main document that only a style put in a list, reports a WARN when the same paragraph shows no marker in the edited file. Lists may be renumbered, and items reworded, moved, added or removed. An item that shows another number, format or bullet, one that also changed so much that it cannot be recognised, and lists in headers, footers and notes are not reported. [Scope and corpus run](../evidence/docx-style-lists/README.md). |
| Comment, footnote and endnote bodies | **Supported** | Compares normalised body text as a multiset, independent of item ids. Comments, footnotes and endnotes follow the main document's typed relationships in each input; renaming any of these parts preserves identity and lost-body locations name the source part. An unresolved comments, footnotes or endnotes relationship/target, or comment/footnote/endnote anchors without that relationship, prevents comparison (`ValueError` from `compare()`, `FID000` in `verify(..., against=...)` and CLI `--against`). Whitespace-only reflow is ignored; losing one of two identical bodies is still detected. A body without pending insertions, deletions or moves also matches its tracked edit (below). |
| Header/footer story text | **Supported** | Resolves `default`, `first` and `even` header/footer references from every current `w:sectPr` through `word/_rels/document.xml.rels`, including [same-type inheritance from the preceding section](https://learn.microsoft.com/en-us/office/open-xml/word/how-to-replace-the-header-in-a-word-processing-document). Compares normalised descendant `w:t` text as a multiset of effective section slots; a story without pending insertions, deletions or moves also matches its tracked edit (below). Relationship ids and part names may change, and shared parts may be split or merged without a finding. Explicitly referenced empty stories remain distinct because they can suppress an inherited story. Activation through `w:titlePg` and `w:evenAndOddHeaders` is not modelled separately; referenced first/even stories are preserved conservatively even when those display options are off. Since 0.16.0 a rewording is a WARN; a text that another section of the source already showed in the same kind of slot is not a rewording but a loss. Two headers that trade places are not reported. |
| Header/footer tracked constructs | **Partial** | Within the same effective story slots, compares counts of the constructs listed for main-document fidelity: comments and footnotes, insertions and deletions, content controls, drawings, tables, hyperlinks, style references, numbering and table-header markers. This preserves supported audit/structure signals but is not a semantic comparison of fields, settings, section geometry or rendered appearance. |
| Footnote/endnote constructs | **Not checked** | Hyperlinks, drawings, tables and content controls inside notes are not counted against the source, and a comment anchor lost inside a note is reported only by `CMT005` when its comment is left with no anchor. Among the 582 public DOCX files with a footnotes part, checked for 0.4.9, three or four hold each of those constructs in their notes and none holds a comment anchor. |
| Main-document text volume | **Partial** | Reports when concatenated descendant `w:t` text in `word/document.xml`, plus text the edit added to tracked deletions, falls below 95% of the source's `w:t` length. This is a coarse loss detector, not a semantic diff. |
| Identifier preservation | **Not checked** | Legitimate renumbering is allowed. Except for self-consistency rules such as revision-id collision, fidelity does not require ids, relationship ids or header/footer part names to remain unchanged. |
| Other-part fidelity | **Not checked** | Apart from the comment, footnote, endnote, and relationship-referenced header/footer comparisons named above, glossary parts and other package parts are not compared with the source as fidelity surfaces. |
| Style, numbering, settings and relationship fidelity | **Not checked** | Definitions and package graphs are checked for some forms of self-consistency, but they are not compared source-to-output for semantic equivalence. |
| Media and embedded-part fidelity | **Not checked** | The comparison does not prove that images, charts, embedded files or custom XML retained the same bytes or meaning. |
| Intended edits and semantic correctness | **Not checked** | A structurally intact file can still contain the wrong amount, name, clause, slide text or other business content. |

For Word `mc:AlternateContent`, the first branch supplies the primary
content. Later branches supply the backup. Moving a comment reference
from the primary branch into the backup loses a primary anchor
(`FID001` ERROR). Missing backup constructs or text can produce warnings
with `extra.branch = "fallback"`. Accepting one of these warnings in a
baseline leaves the corresponding primary loss visible. Construct counts
and the main-document text-volume threshold apply within each representation.

Since 0.16.0, `FID019` finds the list of a paragraph as Word for Mac does: by
numeric id, through the paragraph's `w:numPr`, its style chain, the default
style, `w:docDefaults` and the table style, with `w:lvlOverride`, list style
links and the branch of `mc:AlternateContent` that Word reads. A level belongs to
one paragraph style. A note counts only when the text refers to it. When the
source defines both a marker and its spelled-out text, the paragraphs of the
edited file are found again in the source, by their text, their `w14:paraId`,
their list and then their place, and the marker they had there decides, item by
item. Lists and the levels of a list may be renumbered, ids may be missing or new,
and items may be added, removed or take over the text of another one. How long a list
is makes no difference, nor does one id that was lost or replaced, nor a new paragraph
without an id.

Where the texts and the ids of some paragraphs disagree, both readings are weighed: the
ids were kept and the texts changed under them, or the ids were given out again and each
text is the paragraph it was. The one with fewer changes counts, and the ids where both
need as many. An item that came, went, moved or got other words is one change. So is a
whole row of labels that moved on, as when each year becomes the next one, and a list that
was pasted once more. A text of more than three words is not taken for typed again in
another place, unless the texts of a row differ in at most two words or several items share
it. Words are counted as a reader does, in any script: an amount is one, also as
`1 234 567,89`, and so are two Chinese or Japanese characters. Answers that occur under
several questions go with the question beside them. In a form, the only item under a question
that is found by its text is the answer to it, when the answer occurs several times or is a
label that kept its text or its id. A question that is much like the one whose id it has does
not decide that: years can have moved on in the questions while the answers stayed.

Some files can come from two edits, and then the answer can be a false ERROR, a wrong
number or a miss:

- without ids, repeated texts and names that move on side by side;
- labels of up to three words, such as `2025`, when ids were given out again after a
  paragraph came or went;
- items that stand in another order, when the old ids were given out again in their old
  order. Ids that only count, as in 1, 2, 3, are seen to be new, except where two short
  labels that are alike traded places. A paragraph without an id does not change that;
- a row that moved on and whose last item went. It reads as if the first one went;
- a sentence that came first when the old ids were given out again and the last item has
  none. It reads as a row that moved on;
- two copies of a sentence, one of them reworded. The other one counts as the old item;
- items with numbers typed by hand that moved, when ids that count were given out again;
- an item that alone got other words and another id or none. It counts as a new one.

[Rules](../evidence/docx-list-marker-matching/README.md),
[items](../evidence/docx-list-marker-items/README.md),
[names](../evidence/docx-list-marker-names/README.md),
[short labels](../evidence/docx-list-marker-labels/README.md),
[long rows](../evidence/docx-list-marker-rows/README.md),
[lost ids](../evidence/docx-list-marker-partial-ids/README.md),
[new paragraphs](../evidence/docx-list-marker-new-paragraphs/README.md),
[similar sentences](../evidence/docx-list-marker-similar-sentences/README.md),
[two readings and limits](../evidence/docx-list-marker-two-readings/README.md),
[paragraphs without ids](../evidence/docx-list-marker-paragraphs-without-ids/README.md). Which branch Word
reads depends on [the namespaces it was asked about](../evidence/word-choice-branches/README.md).
If the source's numbering part cannot be read, the comparison reports
`FID000` ERROR alongside its other findings. When the source defines list
markers, the same applies to unreadable numbering or styles in the edited
file and, since 0.17.0, unreadable styles in the source.
Conditional formats of table styles are not read.
[Word's answers and limits](../evidence/docx-list-marker-resolution/README.md).

In 0.4.5, `FID003` adds the edit's new tracked-deletion text
(`w:delText` beyond the source's amount) to the edited length, so a tracked
replacement that shortens the main text is not reported as lost. Deletions
already pending in the source are not counted and cannot hide an untracked loss;
the message states how many characters were counted this way.
Since 0.16.0 the text of a tracked move counts once, where it stands now
(`w:moveTo`); its copy in `w:moveFrom` is neither text nor a kept deletion.

In 0.4.6, a comment, footnote, endnote or header/footer story
with no insertion, deletion or move of its own in the source also matches an
edited item whose text, with every revision rejected (inserted and moved-to text
left out, `w:delText` kept), is the source text. A tracked edit to it is
therefore not reported by `FID004`-`FID007`; the same edit made untracked still
is. An item with pending revisions can match on current text alone.
`FID018` separately checks for lost pending changes in unambiguous matches.
Each edited item accounts for at most one source item.

In 0.4.7, an item with pending revisions also matches an
edited item whose characters, deleted or not, with every revision the source
item did not have rejected, are the source item's characters under the same
revisions (kind, author, date) and paragraph marks. A tracked edit next to a
pending revision is therefore not reported; accepting, rejecting or re-dating a
pending revision, or an untracked change, still is.

Since 0.16.0, an untracked change to a footnote, endnote, header or footer is a
WARN when an edited item of the same kind (and, for headers and footers, the same
slot) keeps at least half of the source's visible words and every pending
revision, and the edit did not only take words out. Anything less is an ERROR.
Visible words are those shown with the source's pending changes accepted, so a
word in an old deletion does not count. They are counted without their order, and
a CJK character counts as a word. A pending revision is kept when its characters,
their order, its kind, author and date are the same, and so are the borders of
words around and inside it. A space may stand inside the revision or beside it.
It is lost when two words it kept apart run together for a reader who accepts or
who rejects the revisions. The same holds for an ordinary space beside a revision,
also when one or both of the words were replaced or a new word was typed there,
unless the reader sees the words joined without rejecting anything. So `sales` typed
onto a deleted `original` is an ERROR, and typed onto an inserted word it is a
rewording. So is `offers` for `offer` before a deletion: every reader sees that.
Signs belong to the words, so `always€ 20` and `due.Rent` run together as well. No space
is missed before `.` or `)`, behind `(`, beside a dash, a slash or an apostrophe that was
typed there, or in Chinese and Japanese text.
A pending space may stand on the other side of a new word. It counts as there only
while its revision holds as much whitespace, or as many spaces, up to the next word that
stayed. What that revision had in other places before is no sign of it. One that stands
alone and was the only space between two words may have other ordinary words around it now:
`30[ ]calendar days` can become `30[ ]days`. A whole revision
that moved to another place is still a
rewording, but not when a pending space did and two other words now run together or
part. It moved when words that stayed are on its other side now, whatever the words
beside its new place are. A word that only has other capitals stayed. The space did not
move when its own words went along, or when as many words as before stand on each side of
it, up to the next ones that stayed: these were replaced around it. So a space that went
past one word, which was replaced as well, can be a WARN. Runs and revision
ids may differ, and ordinary text may come and go between two revisions or inside
one. Characters that went from one revision to the next are a change. A text box
is a separate piece of text, not part of the word before it. The edit's own
tracked changes are read as rejected. Items are paired so that as many as possible
are kept and then as many as possible of the others count as reworded, whatever
their order in the part. When a repeated text is lost in several places, one that
is missing makes the finding an ERROR. A comment always stays an ERROR.
Measurements and limits: [the split](../evidence/docx-story-rewording/README.md),
[visible text and revisions](../evidence/docx-rewording-history/README.md),
[places of revisions](../evidence/docx-revision-places/README.md),
[spaces at their edges](../evidence/docx-revision-borders/README.md),
[every joint of a revision](../evidence/docx-revision-joints/README.md),
[new words beside one](../evidence/docx-revision-neighbours/README.md),
[pending spaces](../evidence/docx-revision-spaces/README.md),
[beside other pending text](../evidence/docx-revision-shared-spaces/README.md),
[their widths](../evidence/docx-revision-space-widths/README.md),
[their order](../evidence/docx-revision-space-order/README.md),
[whole rows of them](../evidence/docx-revision-space-rows/README.md),
[those that moved](../evidence/docx-revision-moved-spaces/README.md).

## PPTX layout

The PPTX reader currently models slide-level `p:sp` shapes with a `p:txBody`.
It does not run the DOCX package inspector over a presentation.

For [DrawingML percentages](../evidence/pptx-percentages/README.md), an
integer counts thousandths of a percent. For example, `120500` and `120.5%`
give the same line spacing. The model supports `a:spcPct` from 0% to 13200%
in `lnSpc`, `spcBef` and `spcAft`. On `a:normAutofit`, it supports
`fontScale` from 1% to 100% and
`lnSpcReduction` from 0% to 100%. The XML schema permits some values outside
these ranges. An unsupported or malformed percentage encountered while
reading a shape stops layout with `PKG002`, even if the text box is empty.

The model also applies stored line-space reduction to fixed line heights
in points. This can underestimate text height.

[Paragraph spacing and margins](../evidence/pptx-inherited-layout/README.md)
resolve independently through the paragraph and active list levels.
An explicit zero cancels an inherited value. Gaps in points stay fixed.
Percentage gaps use single spacing at the largest scaled size on the
paragraph's first line for space before and last line for space after.
Left and right margins constrain wrapping. A first-line indent affects
only the first line. The model reserves space for hanging bullets without
measuring the label.

Insets accept integer EMU and measures with units. Paragraph margins and
indents take integer EMU. A selected value outside the [supported
distances](../evidence/pptx-inherited-layout/README.md#reading-distances)
or a spacing element without a value stops layout with `PKG002`.

### Text and geometry

| surface | status | current scope |
| --- | --- | --- |
| Slide size and main slide order | **Supported** | Reads `p:sldSz` (built-in defaults if absent) and follows `p:sldIdLst` relationships from `ppt/presentation.xml` in Transitional PresentationML. One-based finding positions include hidden slides and do not depend on part names or ZIP order; unlisted parts are excluded. Invalid listed references/roots fail closed with `PKG002`. [Three native PowerPoint observations and regression limits](pptx-slide-order.md). Custom-show playback, footer numbering and relocated/Strict presentation roots are not supported. |
| Plain text shapes | **Supported** | Reads ungrouped slide-level `p:sp` geometry, text-body insets, wrapping, vertical anchor, paragraphs, ordinary `a:r` runs and hard `a:br` breaks. Since 0.8.3 the anchor decides whether blank rows above the first line of text and below the last count ([empty lines](pptx-empty-lines.md)); through 0.8.2 it was retained but did not change the fit calculation. |
| Placeholder inheritance | **Partial** | The slide matches a layout slot by numeric `idx` (default 0), with type breaking ties. The layout matches a master slot by type, including title and body variants. A unique layout match allows inheritance of geometry, anchor, individual insets, wrapping and stored shrink. Explicit slide values win. Text direction and rotation still read only the slide. A missing printable glyph reduces text-overflow confidence even when the font family matches exactly. |
| Effective font size, family, bold and italic | **Partial** | Resolves these four properties independently through run and paragraph defaults, active-level list styles, placeholder styles, master text styles and presentation defaults. Explicit false overrides inherited bold/italic. [Candidate-chain scope and font-selection regressions](pptx-run-properties.md). Shape-style `a:fontRef` selection is not implemented. East Asian and complex-script theme aliases still select the corresponding Latin major/minor family; script-specific supplemental faces and shaping are not resolved. |
| Owning-master Latin theme faces | **Supported, bounded** | Major/minor Latin families follow each slide's typed internal layout → master → theme relationships; literal fonts retain precedence. Unrelated themes and ZIP order do not affect selection. Invalid required dependencies or missing requested faces fail closed with `PKG002` and skipped coverage. Slide/layout font-scheme overrides are explicitly rejected, not modelled; color/effect appearance is not checked. [Eight native PowerPoint observations, inheritance tests and scope](pptx-master-themes.md). |
| Word wrapping and hard breaks | **Partial** | Uses greedy word wrapping, explicit hard breaks and emergency character wrapping of overlong basic Latin letters/digits. Run boundaries do not create word boundaries. Resolves `latinLnBrk` through paragraph and available list-style defaults; when enabled it can use the remaining line width. Insets, resolved paragraph indent, per-run sizes and stored scale participate. [Twelve PowerPoint for Mac observations](pptx-long-tokens.md) document this behaviour. Character boundaries within 5% reduce confidence. Other scripts, punctuation-aware breaking, fields (`a:fld`), hyphenation and tabs remain unmodelled; overwide unsupported tokens are reported as estimates. |
| Text-box height overflow | **Supported** | For measured horizontal `p:sp` text, compares calculated text height with the usable text-box height and reports clear or borderline overflow. Mixed run sizes, paragraph spacing, insets and stored line-space reduction are included within the implemented model. Since 0.8.3 an empty paragraph or empty line is as tall as the mark that ends it, there is no space below the last paragraph, and blank rows above or below the text count only where the anchor moves text by them; a placeholder inherits its anchor from its layout and master. [PowerPoint for Mac and LibreOffice measurements, corpus effect](pptx-empty-lines.md). Since 0.8.4 a box no taller than its top and bottom insets has no room, so text taller than the shape is an ERROR and text no taller than it a WARN ([thin boxes](pptx-thin-boxes.md); PowerPoint for Mac and LibreOffice drew every such probe box's text outside it); through 0.8.3 such a box reported nothing. |
| Horizontal overflow | **Supported / Estimated** | `PPT003` reports a measured line beyond the usable width with wrap off, or residual excess after supported character wrapping (e.g. one glyph wider than a whole line). Wrapped long Latin words normally produce extra lines and potentially `PPT001`, not a horizontal defect. More than 5% horizontal excess is required; approximate fonts or unmodelled breaking reduce severity to WARN. |
| Borderline fit | **Supported** | Predicted vertical overflow of up to 5% produces `PPT002`. Horizontal overflow of up to 5% of the box width does not trigger `PPT003`. Measurements near either limit may differ between renderers. |
| Off-slide geometry | **Partial** | Checks the unrotated rectangle of each read `p:sp`, with a 2pt tolerance. Other shape classes and the transformed bounds of rotated or grouped shapes are not covered. |
| Shape overlap | **Partial** | Checks axis-aligned overlap between two text-bearing, unrotated `p:sp` shapes and ignores intersections below 2% of the smaller rectangle. Z-order, transparency, clipping, visual glyph bounds and non-text shapes are not considered. |
| Rotated shapes | **Partial** | Rotation is read. Rotated shapes are excluded from overlap checks, and rotation is not applied to off-slide bounds. Text-direction and transformed-layout effects are not modelled. |
| Grouped shapes | **Not checked** | Group coordinate transforms are not composed. Nested `p:sp` elements are excluded from the plain-shape checks and the group is reported as `pptx.grouped-shapes: unsupported` in coverage output. |
| PowerPoint tables | **Not checked** | Text and geometry in `p:graphicFrame/a:tbl` are not read by the layout model. |
| SmartArt and charts | **Not checked** | Diagram and chart text, generated layout and related data are not measured. |
| Pictures, connectors, media and embedded objects | **Not checked** | Their bounds, overlap, clipping, relationships and content are not checked by `check_pptx`. |
| Master/layout-only objects | **Not checked** | Layout and master parts are consulted for placeholder inheritance, but objects that appear only on a master or layout are not independently checked for fit or geometry. |
| Vertical and non-horizontal text | **Not checked** | DrawingML vertical-text modes, text rotation within a body and other non-horizontal layout are not modelled. Recognised vertical modes are excluded from ordinary overflow measurement and reported as `pptx.vertical-text: unsupported` in coverage output. |

### Fonts and autofit

| surface | status | current scope |
| --- | --- | --- |
| Installed TrueType/OpenType metrics | **Partial** | Measures advances from `cmap`/`hmtx` and legacy `kern` tables in discoverable font files. 0.12.0 moves `fonttools` to the optional `[pptx]` extra (`pip install "ooxml-integrity[pptx]"`); without it, text measurement reports `PPT000` ERROR. Static TTC/OTC member indices are preserved from discovery through coverage and metrics, with synthetic TrueType/CFF tests and [six native PowerPoint TTC observations](font-collections.md). Encoded named variable instances are rejected; arbitrary weight matching, GPOS and complex shaping remain outside this model. No renderer is launched by the checker. |
| Exact installed face | **Supported** | An exact family match is treated as trustworthy for the implemented advance-width model. This does not add GPOS/GSUB shaping. |
| Metric-compatible substitution | **Partial** | Known substitutes are treated as trustworthy. Only the Calibri/Carlito pair has direct cross-machine measurements in this repository; other declared pairs have not received the same validation. |
| Similar or last-resort substitution | **Partial** | A measurement is still attempted, but the result is marked as an estimate through `PPT007`; affected overflow severity is reduced when the face is not trustworthy. |
| No usable fonts | **Supported** | Emits `PPT000` instead of reporting a clean text-layout result. Geometry checks can still run. Since 0.8.4, when only some of a shape's text runs have no metrics, `PPT000` names their fonts and the fit of the rest is still checked; through 0.8.3 that text was left out without a finding. |
| Embedded fonts | **Not checked** | Fonts embedded in a presentation are not loaded from the package by the layout model. |
| Kerning and shaping | **Partial** | Legacy `kern` pairs are applied. GPOS kerning, GSUB substitution, ligature shaping, bidirectional layout and complex-script shaping are not implemented. |
| Stored `normAutofit` result | **Partial** | The closest autofit choice replaces the entire parent choice. A slide-local request uses its stored settings and can give `PPT005` when no smaller scale is stored. An inherited choice applies `fontScale` and `lnSpcReduction` together only if the scale is below 100%. Ignoring inherited line-space reduction alone can overestimate height. |
| `spAutoFit` grow-shape behaviour | **Not checked** | A slide-local request skips the overflow verdict. [Coverage](coverage.md) counts these text shapes separately under `pptx.autofit-grow-shape`. Stored rectangles still receive supported geometry checks. A request only on the layout or master leaves ordinary overflow checks active. |

### Presentation integrity and fidelity

| surface | status | current scope |
| --- | --- | --- |
| PPTX ZIP readability and resource budgets | **Supported** | A missing file produces `PKG000`, a [corrupt member](archive-limits.md#member-read-errors) produces `PKG001` and an unreadable ZIP structure produces `PKG002`. The same `PKG007` resource budgets and `PKG008` name checks used for DOCX run before PPTX parts are loaded. |
| POTX and PPSX routing | **Partial** | Across 14 synthetic templates and slide shows from seven corpus presentations, ordered findings, coverage and CLI exit codes matched the source decks. On the 14 templates and shows that PowerPoint for Mac 16.115.3 saved from the same presentations, the findings equal those on the presentation it saved from each. The three supported presentation kinds share a reader. Nothing was rendered, no slide show was played, and no template or show made by other people was measured beyond three readable public files. [Deck-kind evidence, PowerPoint check and public files](../evidence/pptx-deck-kinds/README.md). |
| Macro-enabled PowerPoint presentations, templates and slide shows | **Not checked** | A macro extension (`.pptm`, `.potm`, `.ppsm`) or a macro-enabled content type on the main part produces `PKG006` ERROR on a readable package. The content type also identifies a macro-enabled input supplied as bytes. OPC package checks run and layout is unsupported. A requested source comparison reports `FID000`. [Main content types, MS-OFFMACRO2 §2.3.1.1](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-offmacro2/18138244-588d-4c8f-bd82-1b9a4aa2af38). |
| PPTX XML/package/relationship integrity | **Supported** | Since 0.9.0 the package rules of DOCX run on every deck: XML well-formedness of every part, content-type coverage, repeated declarations and escaped part names, relationship references, targets and repeated `Id`s, each message saying what PowerPoint for Mac does ([PowerPoint check](../evidence/pptx-package-rules/README.md)). A missing thumbnail or SmartArt drawing is a `REL002` WARN, since PowerPoint opens the deck without it. `PKG006`, `PKG009`, `PKG010` and `REL003` read Word's main part or relationship types and do not run on supported presentation formats; `read_deck` still reports a Strict deck as `PKG009`. Coverage reports `pptx.package-integrity` as `checked`. |
| Fidelity against a source PPTX | **Not checked** | An explicit `--against` emits `FID000` as an error with `comparison was NOT performed`; layout checks still run, but the default CLI result cannot pass without the requested comparison. |
| Notes, comments, transitions and animations | **Not checked** | Their presence, integrity and preservation are not evaluated. |
| Semantic correctness | **Not checked** | Correct text, numbers, chart data, reading order, accessibility and presentation intent are outside the current checks. |

In 0.4.4, a Strict PPTX gets `PKG009` ERROR, saying that its
layout checks were not run, instead of `PKG002`.

## Producer and platform evidence

The evidence below comes from the committed corpus and recorded observations.
It describes those files and application builds; it does not establish
compatibility with every file from the same producer.

| surface | evidence present | evidence not yet present |
| --- | --- | --- |
| Existing DOCX revisions | Separate [30-pair tranche](../evidence/docx-revisions/README.md): five synthetic sources, ten adeu 3.0.4 saves/edits, two Word Online edits and three Word for Windows no-op saves preserving review content; nine seeded defects (historical checker revision: 7 detected, 2 missed; 0.4.2 [FID009/FID010 follow-up](../evidence/docx-note-revisions/README.md): 9 detected, 0 missed), and six accept/reject characterizations excluded from preservation metrics. Payload/author/date/nesting and reference checks are independent of checker findings. Windows table-width changes are recorded, with a scoped content comparison. | Unchanged layout, broader Office review operations/builds, independent customer material/review. The recorded main-document substitution and note-wrapper removal are detected by FID009/FID010. Partial note revision removal and broader revision-identity loss remain gaps; `FID001` does not distinguish allowed acceptance from unrelated loss. |
| DOCX corpus | One byte-reproducible feature package; six clean and two defective real agent outputs; plus a [versioned synthetic beta tranche](../evidence/docx-beta/README.md) with 50 sources, 220 exactly labelled pairs, six document classes, and ten sources each from `python-docx`, LibreOffice, Word for Mac, Word for Windows and Word Online. Twenty pairs retain actual Windows saves and observed web edits with hashes and independent XML audits. | Customer distributions, other Office builds/web sessions, an independently supplied commercial/internal generator (where available), independent human review of Windows/web labels, and positive labels for rules marked not measured in the [rule-level result](../evidence/docx-beta/RESULTS.md). Synthetic equivalents meet the P0.5 beta scope; client documents and dual human review are optional confidence extensions. |
| DOCX observed rendering | The key detached-comment case was inspected in Word for Mac. Twenty mutation cycles produced PDFs through LibreOffice; conversion success was measured, not a structural or visual detection rate. [Windows Word](../evidence/docx-beta/WINDOWS.md) opened/saved ten synthetic sources with preserved XML facts. [Word Online](../evidence/docx-beta/ONLINE.md) accepted ten synthetic inputs, confirmed edits/saves, and returned audited downloads; all pages of inputs/downloads received supplementary local LibreOffice visual inspection. | Scored Windows/web visual fidelity, Google Docs and systematic DOCX checks in ONLYOFFICE. |
| PPTX corpus | One byte-reproducible reference deck built with `python-pptx`, containing 24 plain text-shape cases. Six additional synthetic decks cover [long tokens](pptx-long-tokens.md) (12 slides), [font collection members](font-collections.md) (6), [slide order](pptx-slide-order.md) (3), [master-specific themes](pptx-master-themes.md) (8), [empty paragraphs and lines](pptx-empty-lines.md) (33), and [boxes no taller than their insets](pptx-thin-boxes.md) (8). | Real customer decks, tables, SmartArt, grouped/rotated content, charts and broad producer diversity. |
| PowerPoint evidence | PowerPoint for Mac, Microsoft 365 on Apple Silicon, in editing view: 21 non-excluded reference shapes agreed with the predicted fit and line count. The four additional decks were opened in PowerPoint for Mac 16.112.3 and all 29 native slide exports were inspected, with results recorded in the linked reports. For 0.8.3, PowerPoint for Mac 16.114.1's PDF export of the [empty-lines deck](pptx-empty-lines.md) matched the model in all 18 anchor verdicts and in 12 heights within 1pt. | PowerPoint for Windows, PowerPoint Online, mobile clients and Slide Show mode; independent review of the four additional decks. |
| Other PPTX renderers | LibreOffice and ONLYOFFICE PDF exports agreed on line count for 23 of 24 reference shapes; the one disagreement is treated as renderer-dependent. For 0.8.3, LibreOffice's PDF export of the empty-lines deck matched the model in 12 heights (within 0.05pt) and 18 anchor verdicts. | Google Slides and broader decks across renderer versions and platforms. |
| Runtime platforms | The automated test matrix runs the Python package on Linux with Python 3.9 through 3.14, on Windows with 3.9, 3.12 and 3.14, and on macOS with 3.12. | Running on an operating system does not establish agreement with every Office renderer on that system. |
| Browser runtime | The [browser demo](../demo/README.md) pins a released package in Pyodide with bundled metric-compatible fonts. [Recorded checks](../demo/VALIDATION.md) include initial macOS Chrome/Safari/Firefox/in-app smoke tests and automated Chromium tests on macOS and Linux: examples, uploads, coverage/Doctor, blocked runtime/font startup with reload recovery, injected request latency, narrow layout, and real 60-second worker termination with UI/reload recovery. Candidate wheels use an isolated preview; local adapter tests also compare output with the CLI. | Physical mobile devices, bandwidth throttling of the entire startup, browser memory exhaustion and full offline startup. Injected delay and blocked individual resources cover specific network failures only. Browser execution does not add Office rendering coverage. |
