# Coverage and environment capability

A file can have no findings even when some of its content could not be checked.
Coverage records what the checker evaluated, what it estimated, and what it
could not assess for that file.

See [compatibility and upgrades](compatibility.md#machine-readable-formats) for
the distinction between the package, coverage, Doctor and baseline versions.

## Per-file coverage

Add `--coverage` to an ordinary check:

```bash
ooxml-integrity check edited.docx --against source.docx --coverage
ooxml-integrity check deck.pptx --coverage --json
```

The human output prints one count per status and expands only
`estimated`, `skipped`, and `unsupported` items. `--coverage-details` implies
`--coverage` and also prints `checked` and `not-present` items. When any
confidence gap exists, a file with no findings is described as `no findings in
checked surfaces`, not simply `clean`.

The CLI and `verify()` use the same DOCX revision comparisons for findings and
coverage. For PPTX they reuse the slide model and text layout confidence from
the overflow check. Each file in a batch has its own results. Calling
`coverage_for()` separately runs an independent inventory.

The five statuses are:

| status | meaning |
| --- | --- |
| `checked` | The supported implementation evaluated this surface. |
| `not-present` | The surface was recognised and did not occur in the file. |
| `estimated` | A result was produced with reduced confidence, such as substituted font metrics. |
| `skipped` | A check could not run; `reason` explains the missing precondition or failure. |
| `unsupported` | The file contains, or the user requested, a recognised surface outside the current model. |

Coverage describes confidence and leaves the check exit code unchanged. A
failed requested comparison and unavailable machine-wide PPTX font measurement
already produce error findings (`FID000` and `PPT000`). So does a check that
raised (`INT001`), and coverage reports that check's items as `skipped`
whatever the inventory found. Skipped or unsupported
informational surfaces appear in coverage without independently failing the
check, so exit codes retain their existing CI meaning.

With `--json`, each file gains this additive block:

```json
{
  "coverage": {
    "schema_version": 1,
    "summary": {
      "checked": 12,
      "not-present": 1,
      "estimated": 0,
      "skipped": 3,
      "unsupported": 2
    },
    "items": [
      {
        "id": "docx.fidelity.main-story",
        "status": "skipped",
        "reason": "source comparison was not requested"
      }
    ]
  }
}
```

All five summary keys are always present. Items always contain `id`, `status`,
and `reason`; `count` is present where a meaningful number of constructs or
package members is available. Coverage is omitted when it was not requested,
so existing JSON consumers retain the previous shape.

### Coverage identifiers

DOCX reports:

- `package.read`, `package.xml`, `package.content-types`, and
  `package.relationships`;
- `package.related-content-types` for `PKG010` (0.7.0): the parts the
  main document relates through fifteen relationship types, compared with the
  content type each requires. A template or macro-enabled main part is
  `unsupported`; a Strict or unreadable one, or unreadable content types or
  relationships, is `skipped`;
- `docx.styles`, `docx.numbering`, `docx.footnotes`, `docx.endnotes` (0.14.0),
  `docx.comments`,
  `docx.revisions`, `docx.tables`, `docx.content-controls`, and
  `docx.text-whitespace`;
- [revision checks in related parts](#revision-checks-in-related-parts) (0.17.0)
  (`docx.footnote-revisions`, `docx.endnote-revisions`,
  `docx.header-revisions`, `docx.footer-revisions`);
- `docx.deleted-whitespace` and `docx.move-ranges` (0.16.0) for
  [deleted text and tracked moves](../evidence/docx-revision-integrity/README.md)
- `docx.literal-entities` for the scoped numeric punctuation/symbol spelling
  heuristic; [limitations](review-edit-warnings.md);
- `docx.header-footer-semantics`, `docx.media-content`, and
  `docx.strict-wordprocessingml`;
- `docx.fidelity.main-story`, `docx.fidelity.revision-text`,
  `docx.fidelity.insertion-attribution`,
  `docx.fidelity.note-revisions`, `docx.fidelity.note-bodies`,
  `docx.fidelity.headers-footers`, and `docx.fidelity.list-markers`
  (0.16.0).

`docx.deleted-whitespace` and `docx.move-ranges` count primary-view
`w:delText` elements and move markers
(range starts, ends and inline wrappers) respectively across the main
document and related headers, footers, footnotes and endnotes. A paragraph
mark in `w:rPr` is excluded from the move count. A range crossing paragraphs
still has two boundaries. An unreadable story makes both items `skipped`.
Existing `docx.revisions` and `docx.text-whitespace` counts keep their
main-document scope.

#### Revision checks in related parts

The checker follows internal relationships with the Transitional types
for headers, footers, footnotes and endnotes, including renamed parts.
Repeated links to the same header or footer count once. Each related
part is checked even when no current section selects it. An unlinked
file named `word/header1.xml` is ignored. A Strict relationship type
in a Transitional document does not select a part for these checks.

Each kind of related part has its own coverage item. With no related
part, the item is `not-present`. A readable part with no tracked changes
is `checked` with count zero. If a required part cannot be resolved or
read, the item is `skipped` with a reason. Readable siblings can still
produce findings. `docx.header-footer-semantics` remains `unsupported`
for related headers and footers because layout and section behaviour
are outside these structural checks.

The count includes `w:ins`, `w:del`, `w:moveFrom` and `w:moveTo` in all
branches of `mc:AlternateContent`. The checker tests text element placement
in all branches (`REV002`, `REV003`). ID checks (`REV001`, `REV004`) use
only the first branch and restart for each XML part. These checks do not
compare an edit against its source. [Cases and limits](../evidence/docx-story-revisions/README.md).

#### Other DOCX coverage details

`package.xml` counts every member the loader parsed or attempted to parse as
XML, including a main-document related part whose declared content type is
wrong.

`docx.fidelity.insertion-attribution` counts source insertion wrappers assessed
for preserved text plus surplus under old author/effective-date contexts. Mixed
assessed/skipped groups are `estimated`; unsupported content and removed,
altered or reordered source groups are skipped. This is a narrow WARN witness,
not a general attribution or edit-intent guarantee. [Profile and gaps](review-edit-warnings.md).

The 0.4.3 [paragraph-mark/content ID correction](paragraph-revision-ids.md)
does not change `docx.revisions` coverage counts or schema v1: both revision
elements are still counted and assessed. `checked` means the scoped rules ran,
not that all shared IDs, metadata, review operations or OOXML schemas were
validated. The narrow exception does not expand `FID009` text coverage;
paragraph-mark revisions remain outside that literal inventory's supported shape.

The 0.4.2 `docx.fidelity.revision-text` item covers the bounded literal
text comparison behind `FID009`, separately for main-document insertions and
deletions with equal nonzero wrapper counts. Each kind requires nonempty plain
text in direct runs below paragraph-level revisions. Nested, property-only or
non-text content makes that kind ineligible. Exact payload matches are followed
by nonoverlapping literal searches across concatenated same-kind output text;
the searches share a budget of 64 × 1024 × 1024 scanned characters per assessment.
This is an internal bound, not a CLI setting.

`count` is the number of source revision payload occurrences assessed, including
those with a finding. All eligible occurrences assessed gives `checked`; a mix
of assessed and skipped occurrences gives `estimated`; none assessed gives
`skipped`, with unsupported content, changed counts or exhausted search budget
named in the reason. No source insertions/deletions gives `not-present`, count
zero. An absent/failed comparison gives `skipped` without a count. A checked
literal inventory does not establish revision identity, author/date, position,
formatting, edit intent or visual preservation. Incidental wording elsewhere
can mask loss. Coverage remains additive under `schema_version: 1` and does not
independently fail a gate; [scope and reproductions](../evidence/docx-revision-text/README.md).

The 0.4.2 `docx.fidelity.note-revisions` item covers FID010 in conventional
footnote/endnote parts. Non-housekeeping notes are grouped by normalized
concatenated `w:t` and `w:delText`. Only nonempty groups with equal note
multiplicity in both inputs are assessed. Each source note contributes once
for insertion presence and once for deletion presence, irrespective of wrapper
count. `count` is the number of these source note/kind records assessed, not
the number of revisions, notes matched by ID, or clean notes.

All records assessed gives `checked`; some assessed plus unmatched/empty groups
gives `estimated`; none assessed gives `skipped`. Reasons identify empty text
or changed text/group multiplicity. No source note revisions gives `not-present`,
count zero. An absent/failed comparison or unavailable source read for coverage
gives `skipped` without a count. Parsing
failure or an unexpected note-part root also prevents this assessment. The check
does not certify complete revision preservation: partial removal within a note
and reassignment across identically worded notes can remain invisible. This new
identifier is additive under schema v1; coverage alone does not fail a gate.
[Reproduction and scope](../evidence/docx-note-revisions/README.md).

`docx.styles` is `checked` when references in `word/document.xml` are evaluated
against the definitions in the part named by the main document's typed styles
relationship. An absent relationship leaves references without definitions,
even when an unlinked conventional `word/styles.xml` exists, and they receive
`STY001` findings. A renamed related part is followed. No related styles part
and no main-document references makes the surface `not-present`, without a
finding for the absent part alone. If the related part exists but cannot be
safely parsed, it receives `XML001` and this surface is `skipped`, even when
the main document has no style references. Its definitions are unknown; the
checker does not emit a cascade of `STY001`/`STY002` findings. A malformed,
ambiguous or external styles relationship also makes this surface `skipped`.
A related part with a wrong root element is reported as `STY003` and makes the
surface `skipped` as well.
For these skipped cases, `count` records the main-document references present,
not references evaluated. The JSON schema and identifiers are unchanged.

`docx.numbering` similarly evaluates numbered-list properties in
`word/document.xml` against the numbering part named by the typed relationship.
`count` holds those that name a list (`w:numId`) where Word reads it. A `w:numId` of
0, however spelled, takes a list away and refers to none, so it is not counted.
Since 0.17.0, a list named only by a style counts once per style
when a paragraph with text uses it.
An absent relationship leaves each `numId` without definitions (`NUM001`). If
the related part cannot be safely parsed, `XML001` is reported and the surface
is `skipped`; the checker does not turn every list into a false `NUM001`. A
wrong root or a malformed, ambiguous or external numbering relationship is
reported as `NUM005` and makes the surface `skipped`.

When source comparison runs, `docx.fidelity.headers-footers` covers effective
`default`, `first`, and `even` story slots resolved through section
relationships. It is `not-present` only when neither input references any such
story; relationship or part renumbering does not change the status.

`docx.fidelity.list-markers` counts the distinct list markers the source
defines, compared for characters an edit escaped again (`FID019`) and, in the main
text, for items that lost the marker of their style (`FID020`, 0.17.0). It is
`not-present` when the source defines none. It is `skipped`, with the reason, when
the source's numbering cannot be read, or the source defines markers and the
edited file's numbering or styles cannot be read. Since 0.17.0 the same holds for
the source's styles, which mattered in 0.16.0 only when an edited paragraph showed a
spelled-out marker that the source also defined. The comparison then also
reports `FID000` with `extra.surface` set to this item, whether or not coverage
was requested. Other fidelity items keep their own status.

PPTX reports:

- `package.read`, `pptx.package-integrity`, and `pptx.slide-order`;
- `pptx.font-metrics`, `pptx.text-overflow`, `pptx.autofit-grow-shape`,
  `pptx.off-slide-geometry`, and `pptx.text-shape-overlap`;
- `pptx.grouped-shapes`, `pptx.tables`, `pptx.smartart`, `pptx.charts`,
  `pptx.fields`, `pptx.rotated-bounds`, `pptx.vertical-text`, and
  `pptx.master-layout-objects`;
- `pptx.fidelity.source`.

For an input refused by `PKG006` because of a macro-enabled PowerPoint
extension or main content type, coverage reports `package.read` and
`pptx.package-integrity` for the OPC checks that ran. All other `pptx.*`
items are `unsupported`, with the reason for the refusal. An unreadable archive
has only the `package.read` item, marked `skipped`.

`pptx.autofit-grow-shape` is `skipped` when parsed, ungrouped text shapes
explicitly request `spAutoFit` on the slide, with their number in `count`.
Their overflow is **not checked**.
The setting does not establish that the text fits or that a viewer will resize
the box. This reason is reported even when font metrics are unavailable. With
no such text shapes, the item is `not-present`, count zero; empty shapes do not
require an overflow verdict. Groups and shapes without usable geometry retain
their existing coverage limitations. A grow request only on the layout or
master keeps the stored box in the [overflow check](../evidence/pptx-inherited-layout/README.md).

`pptx.text-overflow.count` excludes grow-shape autofit, as well as vertical text
and shapes without usable geometry. A deck containing only ordinary grow-shape
text has `skipped` overflow coverage, count zero. In a mixed deck, the status
describes the remaining eligible text shapes, and the reason names the excluded
grow-shape count. Font or geometry failures can still make this check `skipped`;
in that case its count is the number of eligible shapes, not completed verdicts.
Font confidence is reported separately and still considers grow-shape text.
Off-slide geometry and text-shape overlap continue to evaluate stored rectangles
where supported; they do not predict geometry after a viewer resizes a shape.
The new coverage identifier is additive under `schema_version: 1`; findings and
exit codes are unchanged.

`pptx.slide-order` is `checked` after the main `p:sldIdLst` resolves, including
hidden slides. An absent/empty list is `not-present`; unlisted parts are not
used as a fallback. A broken listed relationship or slide aborts reading with
`PKG002` and a skipped inventory. Order and layout are then left unchecked.
The package itself is `pptx.package-integrity`, below. See the
[slide-order contract and Office evidence](pptx-slide-order.md).

`pptx.package-integrity` is `checked` when the archive can be read: the XML
well-formedness, content types and relationships of every member were checked,
as for a Word document, apart from the Word rules `PKG006`, `PKG009`, `PKG010`
and `REL003`. It is `skipped` when one of those checks raised (`INT001`).
Through 0.8.4 it was `unsupported`
([PowerPoint check](../evidence/pptx-package-rules/README.md)).

Font metrics and overflow use families resolved from each slide's owning master
theme. A required theme chain or Latin face that cannot be resolved, or a
slide/layout font-scheme override outside the model, aborts reading with
`PKG002` and a skipped inventory. Layout has not been assessed in that case.
Literal-font text does not require unused theme dependencies. Successful theme resolution
does not upgrade font substitution or shaping confidence. See the
[master-theme contract and native Office evidence](pptx-master-themes.md).

These identifiers and status spellings are machine-facing contracts. New
identifiers may be added; incompatible meaning or schema changes require a new
`schema_version` and release notes.

## `doctor`

Run the environment report separately from a file check:

```bash
ooxml-integrity doctor
ooxml-integrity doctor --json
```

It reports:

- Python implementation, platform, `lxml`, libxml2, and fontTools versions;
- safe XML-parser and bounded-archive capabilities;
- how Calibri, Arial, and Times New Roman resolve on this machine, including
  the selected file and `exact`, `metric`, `similar`, or `fallback`
  confidence;
- checks known to be unavailable in this release.

The three font names provide a small sample of the machine's font setup.
Per-file coverage resolves the faces requested by the deck itself, which may
differ from these probes.

`doctor` exits `0` when all essential capabilities are available, including a
usable exact or metric-compatible font setup. 0.12.0
makes `fonttools` optional (extra `[pptx]`): when `fonttools` is not installed,
`doctor` reports `pptx.font-metrics` with status `optional-missing` and overall
status `ready` (exit `0`), because DOCX checks do not need font metrics. It
still exits `0` with status `degraded` when fonts are usable only as estimates,
because file checks will surface that reduced confidence. It exits `1` when an
essential capability is unavailable, or when `fonttools` is installed with no
usable font metrics at all. `doctor --json` uses `schema_version: 1`;
environment-specific paths and version strings are data, while capability and
unavailable-check identifiers are stable.
