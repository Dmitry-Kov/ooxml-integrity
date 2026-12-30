# Compatibility and upgrades

This policy describes the public interfaces of the research-alpha `0.x`
releases. A compatible report format does not promise identical findings:
correcting a missed defect can make an existing CI job fail. Check the
[0.17.0 release notes](releases/0.17.0.md) before changing a version pin.

## Upgrading from 0.16.0 to 0.17.0

**Pass raised archive limits again when reusing a package.** Python checks
now apply the same [archive limits](archive-limits.md#reusing-a-loaded-package)
to a `LoadedPackage` as to a path. If a trusted file needs higher limits,
call `verify(pkg, limits=pkg.limits)` or supply a policy with those limits.
Otherwise a previously accepted package can now give `PKG007`, or `FID000`
when it is the comparison source.

**Recheck slides that use placeholders or lists.** Inherited insets and
wrapping, paragraph margins, first-line indents and percentage gaps can
change line breaks and overflow verdicts. A stored font shrink from the
layout or master can make a previous finding disappear. An inherited
autofit request alone cannot downgrade an overflow or skip the check.
The [PowerPoint measurements](../evidence/pptx-inherited-layout/README.md)
include a case where a word near the line boundary wrapped differently.
An unreadable inset, paragraph margin, indent, interval or shrink setting
selected for measurement now gives `PKG002` with the part that supplied
it. This prevents a malformed override from exposing a parent's value.

**Review comments that changed selections.** A DOCX comparison that
previously passed can now exit `1` with `FID021` when a comment moves to
another preserved passage in the main text. Each moved comment has its
own finding. A reciprocal exchange keeps its single `FID017` finding and
baseline key. To allow an intentional move, [declare the comment and
both selections](configuration.md#changes-the-edit-was-asked-to-make).
Checking the edited file alone cannot detect this change.

If you tested the development branch that reported moved comments as
`FID020`, change any expectations, ignores and severity overrides for those
moves to `FID021`. Review the moves again before updating their baseline
entries. `FID020` now identifies missing list numbers or bullets.

**Review tracked changes in notes, headers and footers.** A check that
passed before can now fail on a repeated revision ID (`REV001`), misplaced
text in a deletion or insertion (`REV002`, `REV003`), or a missing or
invalid ID (`REV004`). IDs are compared within each XML part. Two footnotes
in one part share an ID space. Separate headers can reuse the same number.
An unresolved header or footer that prevents inspection can produce
`REV008`. [Coverage](coverage.md#revision-checks-in-related-parts) adds
one item per kind of related part. Main-document baseline keys and the
`docx.revisions` count retain their scope. [Automatic renumbering](fix.md)
still applies only to the main document.

**Recheck slides that reported `PKG002` for a percentage.** Line spacing,
font scale and line-space reduction now accept [both DrawingML
spellings](support-matrix.md#pptx-layout). A slide that previously failed
to load can now report an overflow. A missing `val` on a line-spacing
`a:spcPct` or a value outside the supported range stops layout with `PKG002`.
For example, excessive line-space reduction could previously produce
a negative text height and hide an overflow. Check the part named in
the finding, which can be the source of an inherited style.

**Quote dates and times in [expectations](configuration.md#changes-the-edit-was-asked-to-make).**
In TOML `match` tables, use the exact text from the finding, for example
`date = "2026-08-14T16:20:00Z"`. An unquoted date could match in some
files and interrupt the JSON report in others. Unquoted dates and times
and non-finite numbers now fail configuration loading, including for
`required = false`. The CLI exits with code `2` before checking any files
or starting the MCP server. Quoted values and finite numbers keep their
existing comparison rules.

**Check the source package if a comparison now reports `FID000`.** A failed
[ZIP member read](archive-limits.md#member-read-errors) stops comparison
even when the document text can still be read. Previously, a retry that
read only the parts needed for comparison could overlook a damaged image.
The edited document still gets its own checks. The report format is unchanged.

**Check every entry returned by Python's `check_many()`.** The dictionary now
keeps each result in the order supplied. Previously a later document with the
same label could overwrite earlier findings. Paths keep their spelling and
pre-opened packages use their labels. Raw `bytes`, `bytearray` and
`memoryview` inputs use `<bytes>`. A stream uses its nonempty string or
`Path` name, or `<stream>` when neither is available.

Repeated labels get numbered keys such as `<bytes> #1` and `<bytes> #2`.
The first direct `str` or `Path` input for a given path keeps its original
key, even if a package label or stream name also uses it. For example, if
the path is `fee.docx`, extra entries start at `fee.docx #2`. Numbering
skips names supplied anywhere in the batch. For stable keys across
reordered batches, pass a distinct `label` to `LoadedPackage.open()` for
each in-memory document.

`FID014` is a WARN when a paragraph is gone from the main text without a tracked
deletion. It was INFO, so a job with `--fail-on warn` can now stop on output that
passed before. If the removal was asked for,
[declare it](configuration.md#changes-the-edit-was-asked-to-make). The default gate
and rule code are unchanged. Other paragraph changes stay INFO.
[Cases and measurements](../evidence/docx-lost-paragraphs/README.md).

**Review [path-scoped expectations](configuration.md#changes-the-edit-was-asked-to-make).**
For files on disk, `[[expect]]` now handles absolute paths and parent steps
consistently with paths relative to the checker's working directory.
A missed edit can now fail with `EXP001`. A matching finding can also move
from `findings` to `expected`, even with `required = false`. Keep `match`
specific. A path that leaves the selected directory through `..` no longer
inherits its rule. Use `out/*.docx` for a project folder. A leading slash
in `/out/*.docx` selects a folder at the filesystem root. An explicit `./`
limits a pattern to the working directory tree. This fix leaves report
paths, `[[ignore]]` matching and baseline keys unchanged.

In Python, `expect(..., file=...)` interprets strings and `Path` objects as
filesystem paths. For bytes and streams, `verify()` still matches the label
as supplied.

**Existing v4 baselines remain readable.** The file format and counts are
unchanged. Ambiguous keys no longer match, so the following findings need
one review when upgrading from 0.16.0 or an earlier v4 writer.

- All `PKG004` and `REL002` entries, including accepted warnings. The key
  now records the original severity. This also applies to `STY001` when
  the XPath is missing or its last step is a wildcard.
- All `FID016` entries, including partial losses. The key now distinguishes
  losing the last field of a kind from losing some of them, even when both
  findings are errors.
- A `FID014` entry for a move still covers the move. A standalone warning
  for a lost paragraph needs fresh review, even if 0.16.0 recorded the removal.

**If your baseline accepts a main-text `FID003`**, a newly lost paragraph
in the same range can now [stop a check with `--fail-on warn`](configuration.md#additional-paragraph-losses).
Previously accepted removals still match. Older v4 records used the same
removal key for a move and a loss covered by `FID003`. If you accepted
a move alongside that finding, the old key can still hide a later loss
of that paragraph. Review the original edit and refresh that baseline
from the approved files to distinguish them.

This change leaves other keys alone. Fix unexpected changes first. For findings you
accept, [write and check a new baseline](configuration.md#migrate-to-baseline-v4)
using the reviewed inputs and the same paths as CI.

`NUM001`–`NUM003` also report a list that only a paragraph style names, when the list is
not defined and a paragraph with text uses the style. **This ERROR can fail the default
gate on output that passed before.** There is one finding for each style and list, in
the styles part. `--introduced` sets it aside if the source has the same mistake.

New `FID020` WARN: list items that showed a number or bullet of their style in the source
show none in the edited file. The default gate does not change; a job with
`--fail-on warn` can stop. Declare a change you asked for with
`--expect FID020:style=NAME`.

A comparison now also fails, with `FID000`, when the source defines list markers and its
styles cannot be read: they tell which paragraphs were list items. Coverage of
`docx.numbering` counts the lists that styles name, so a document without any `w:numPr`
in its text can be `checked` where it was `not-present`.
[Cases and measurements](../evidence/docx-style-lists/README.md).

## Upgrading from 0.15.0 to 0.16.0

`FID019` (ERROR when a comparison finds a list marker escaped a second time) can
fail the default gate on output that passed before. The document is damaged:
Word prints `&#8226;` in place of the bullet. Fix the writer, or
[accept the finding](configuration.md#changes-the-edit-was-asked-to-make) while
it is being fixed. Coverage v1 adds `docx.fidelity.list-markers`, and baseline v4
still applies. [Cases and measurements](../evidence/docx-list-markers/README.md).

A comparison also fails, with `FID000`, when the source's numbering part cannot be
read, or when the source defines list markers and the edited file's numbering or
styles cannot be read. Version 0.15.0 did not compare markers and passed such a
source. `compare()` returns this finding with the others instead of raising.
A source without a numbering part is compared as before.

An untracked rewording of a header, footer, footnote or endnote
(`FID005`–`FID007`) is now a WARN and no longer fails the default gate. Losing the
text stays an ERROR. **If a header or note must not change**, use
`--fail-on warn` or set the rule's severity to `error`. Expectations that name
these rules keep matching either severity. A baseline v4 entry recorded for such
an edit no longer matches, because the key holds the severity: with
`--fail-on warn`, review the finding and record it again.
[Cases and measurements](../evidence/docx-story-rewording/README.md).

Accepting or rejecting a pending tracked move in the main text now always fails
the default gate (`FID001` ERROR with the tag `moveFromRangeStart`). Declare a
requested one with `--expect FID001:tag=moveFromRangeStart`. In a header or footer
it already failed with `FID007`; `FID008` with the same tag now comes with it. A new
tracked move in the main text adds one `FID002` INFO.
`FID003` counts moved text once, so it can appear where a move used to make up for
lost text, and disappears where a move was accepted and nothing was lost.
**Baseline v4 entries to record again:** those 0.15.0 wrote for a lost or reworded
header, footer or note (`FID005`–`FID007`), and those for a text loss (`FID003`) of a
tenth or more. Each such finding returns once.
[Cases and measurements](../evidence/docx-quiet-passes/README.md).

`FID018` now also fails when a pending revision holds other text, lost a space
between two words or stands in another place, and the visible text stayed the
same. A baseline v4 entry 0.15.0 recorded for a revision that is gone still
matches. One for a revision that got shorter does not, because it held only the
number of characters and would accept the loss of others. The finding returns
once: review it and record it again. A lost backup copy of a text box (`FID005`–`FID007`
with `extra.branch = "fallback"`) has `change=missing` in its baseline v4 key. An
entry 0.15.0 recorded for such a loss no longer matches and the warning returns.
An entry recorded for a rewording still matches, and no longer hides a loss.
Details: [text](../evidence/docx-rewording-history/README.md),
[places and spaces](../evidence/docx-revision-places/README.md),
[spaces at the edge of a revision](../evidence/docx-revision-borders/README.md),
[its joints](../evidence/docx-revision-joints/README.md).

`anonymize` takes a few attributes out of its copies and replaces values in more
places, so copies differ from those of 0.15.0. It can also exit 1 where 0.15.0
exited 0: the leak scan reports a kept value that reads like content, and the
JSON report marks its `where` with `(kept, no rule)`. Look at that value before
you share the copy. [Which values](anonymize.md#how-the-result-is-checked).

Check the edited DOCX before saving it in Word. A save can discard an
unprotected space or rewrite part of a move. [Examples and measurements](../evidence/docx-revision-integrity/README.md)
show what remains detectable. Broken move ranges, partners and inline
wrappers (`REV005`–`REV007`) can now cause exit `1` at the default
threshold. Unprotected deleted text (`TXT003`) can cause exit `1` with
`--fail-on warn`. Coverage v1 adds two identifiers. Baseline v4 still
applies. Review the findings before adding any new baseline entries.

A [reversed comment range](../evidence/docx-comment-order/README.md) adds
a `CMT010` warning in the edited DOCX. The default error threshold is
unchanged. A job using `--fail-on warn` can fail. Review the original
selection before opening and saving the output in Word. A save can leave
a point comment with ordinary marker order. Baseline v4 still applies.

- Styles and numbering are resolved through the main document's typed
  relationships. A document that passed only because it carried an unlinked
  conventional `word/styles.xml` or `word/numbering.xml` can now report
  `STY001` or `NUM001`; renamed related parts are followed. `docx.styles`
  and `docx.numbering` coverage use the same relationships.
- `NUM001`–`NUM004` compare list ids and levels as numbers, so false errors for
  a spelling such as `02` disappear. Codes, severities and messages are
  unchanged, and baseline v4 still applies. A file that defines one number
  twice, as `2` and `02`, is now checked against the last definition and can
  get a `NUM003` or `NUM004` it did not have. So can a list style that points
  to a list numbered 0 (`NUM004`).
- `NUM002`–`NUM004` read the branch of `mc:AlternateContent` that Word reads: the
  first `mc:Choice` whose namespaces it knows, else the `mc:Fallback`. Errors for
  a definition inside such a group disappear. A paragraph's list that stands only
  in a skipped branch is no longer checked or counted in coverage, and a
  definition there no longer counts as defined. A namespace is known when
  [Word read a choice that requires it](../evidence/word-choice-branches/README.md).
  `docx.numbering` coverage no longer counts list properties that name no list, or
  that take one away with `w:numId` 0. A document with only those is `not-present`.
- XML parts with an `.XML` suffix, an XML content type, or a main-document
  relationship that requires XML are parsed, including when a related part's
  declared content type is wrong. A malformed related part therefore stays an
  `XML001` error under `--introduced` and a baseline. `package.xml` coverage
  counts these parts, and `fix` reads character styles through the styles
  relationship.
- New `STY003` (styles) and `NUM005` (numbering) ERROR findings report a
  malformed, ambiguous or external relationship, or a related part with the
  wrong root. They are never set aside by `--introduced` or a baseline, and
  their coverage surfaces are skipped. The baseline format is unchanged.
- `anonymize` keeps a binary part as an embedded font only when its content
  type declares Word's obfuscated font. Other binaries under `word/fonts/`
  or with a font extension are now replaced or emptied. Shared copies should
  be regenerated with this version.

## Upgrading from 0.14.2 to 0.15.0

- **Baseline v4 requires regeneration.** A recorded partial loss no longer
  hides total loss of the same construct or repeated body (`FID001` and
  `FID004`–`FID010`). Supplying a v1–v3 file to `--baseline` exits with
  code `2`, even with `--write-baseline`. Follow the
  [migration steps](configuration.md#migrate-to-baseline-v4).
- For [PowerPoint shapes with the same name](configuration.md#powerpoint-shape-names)
  on one slide, baseline v4 distinguishes the affected shapes. Review affected
  entries created with earlier development builds. `PPT007` can report more
  affected shapes and use a count in place of a single location.
  A change in the original severity of `PPT001`, `PPT003`, `PPT004` or
  `PPT006` also makes the finding visible again.
- A main-document count increase from zero now produces `FID002` INFO.
  Review `--fail-on info`, severity overrides and broad `--expect FID002`
  rules. Narrow expectations with `tag`, `before` and `after`. See the
  [saved comparisons](../evidence/docx-first-addition/PROTOCOL.md).
- [`check --summary-only`](ci-summary.md) writes aggregate JSON to stdout.
  The existing detailed reports retain their fields. The CLI now respects
  accepted abbreviations of `--fail-on` and treats names after `--` as files.

## Upgrading from 0.14.1 to 0.14.2

- A malformed `[[ignore]]` entry, including `paths` instead of `path`, exits 2.
  Use one string `path` per entry. Repeat the entry for another pattern.
- An unreadable input, unsupported format or failed comparison stays visible
  under both `--baseline` and `--expect`. This includes previously recorded
  `PKG006` refusals for macro-enabled presentations. Existing v3 files remain
  readable in 0.14.2. Review [incomplete checks](configuration.md#incomplete-checks) before enabling CI.
- Decimal IDs are compared numerically. `CMT008`, `CMT009`, `REV004` and
  `FID018` can expose ambiguous references, invalid IDs or lost pending
  revisions. See [rule scopes](rules.md). The repair command skips ambiguous
  reply chains and revision groups in alternate representations.
- A presentation with inherited placeholder geometry can now report overflow
  on a shape previously skipped. Missing glyph metrics lower confidence.
- `anonymize` refuses Strict documents with relocated or UTF-16 main parts.
  Changed bindings can fail a run even if both selections have equal size.
  Review the [limits of the scan](anonymize.md#limits).
- SARIF encodes path characters in artifact URIs. A severity override keeps
  the adjusted `properties.severity` and includes `properties.originalSeverity`
  when the two differ. CLI JSON retains its existing fields.

## What a release can change

| Change | Release handling |
| --- | --- |
| Fix a missed defect, false alarm, severity assignment or resource-limit bypass | May ship in a patch release. Release notes must describe affected inputs, changed findings or thresholds, and any action needed. |
| Add a rule, optional report field or coverage identifier | Consumers must tolerate additions. New findings can affect a gate; document them in the changelog. |
| Remove or rename a public CLI/API field, change its type, or repurpose a rule code | An incompatible interface change needs explicit release notes and migration guidance; during `0.x`, normally use the next minor release. |
| Change coverage/Doctor schema meaning or baseline identity incompatibly | Increment the corresponding format version and document migration, independently of the package version. |

Security fixes may require rejecting previously accepted inputs in a patch.
Document that restriction and its reason. Do not silently reuse a published
package version or replace a release tag; see the [release procedure](releasing.md).

For example, `0.4.1` reports undefined styles even when `word/styles.xml` is
absent. A file that passed `0.4.0` can now produce `STY001` and exit `1`.
The same patch changes undefined *character* styles from error to warning;
those alone pass the default error threshold. These are finding changes with
unchanged CLI exits and JSON field types. Baseline v2 remains compatible.

The 0.4.2 [FID001 coalescence correction](../evidence/docx-fid001-coalescence/README.md)
can remove an ERROR when a lower inline revision-wrapper count is explained by
preserved content. Such a pair can change from exit 1 to exit 0. Codes, remaining
severities, report fields, coverage and baseline v2 identities are unchanged;
no baseline regeneration is required. An obsolete baseline entry may remain
unused. This does not authorize accepting revisions or certify a clean document.

## Rule codes, severity and exit status

0.14.1 reports `PKG006` ERROR for a readable file with a
`.pptm`, `.potm` or `.ppsm` extension or an effective macro-enabled PowerPoint
content type on its main part. Paths with a macro extension previously went
through Word checks and could report unused relationships. Macro-enabled
content passed as bytes or under a supported presentation extension previously
received layout findings and could exit `0`. It now exits `1` at the default
threshold, including under `--introduced`. A requested comparison with such
an input as either source or edited file reports `FID000` ERROR. An ordinary
presentation or Word document renamed to a macro extension is refused by
path. Its bytes still receive the checks for its content. Users of baseline
v3 can keep their existing baseline when upgrading from 0.14.0.

0.14.0 adds `END001`–`END003` ERROR for dangling endnote references,
unreferenced ordinary definitions and unusable endnotes relationships.
Comparison now follows the typed relationship in both documents. Missing
endnote text or tracked markup in a renamed part can fail the gate, and a
primary endnote reference without a relationship prevents the comparison
(`FID000` ERROR). A missing or non-decimal ID cannot match for either note
kind. Each unreferenced ordinary definition counts separately, so adding
another can turn a passing `--introduced` check into exit `1`. A baseline
that accepted one item now leaves findings about a different item visible.
The previous baseline formats, v1 and v2, produce exit `2` until the
baseline is regenerated. [Exit changes and baseline migration](releases/0.14.0.md).

0.13.1 resolves footnotes through the main document's typed `footnotes`
relationship in `compare()` and `coverage_for()` as well as `check()`: a pair
with a renamed footnotes part (for example `word/annotations.xml`) whose
footnote text was wiped now reports `FID005` ERROR (and `FID010` ERROR when a
pending revision wrapper in that part is unwrapped) and changes from exit `0`
to `1`, while broken or unlinked footnote relationships fail closed in
comparison (`FID000` ERROR in CLI). `FTN001` and `FTN002` compare decimal
`w:id` values canonically (`"01"` matches `"1"`), so a valid document with
zero-padded decimal footnote IDs changes from false exit `1` to `0`, while
colliding ordinary definitions (`"1"` and `"01"` in one part) still report
`FTN002`. SARIF `runs[].tool.driver.rules` default levels align with emitted
severities for `CMT001` (`error`), `CMT002` (`error`), `PPT004` (`warning`) and
`PPT007` (`note`); `doctor` reports active `policy.archive` limits in both CLI
and MCP; and the MCP `fix` tool marks `destructiveHint: true`.

0.13.0 adds `FID017` (ERROR when `compare()` sees two unchanged comments
exchange their selected passages in unchanged main-document paragraphs) and
`FTN003` (ERROR when the main document's footnotes relationship or target is
unreadable or ambiguous, never set aside by `--introduced`). Footnotes are now
resolved through the main document's footnotes relationship rather than a hard-coded
`word/footnotes.xml` path, and footnote references are read from the primary
branch of `mc:AlternateContent` (`FTN001`/`FTN002`). `FID004`–`FID006` match
overlapping tracked edits one-to-one across comment and note bodies (which can
turn a false `FID004` exit `1` into `0`), and `FID007` matches headers and
footers within their own kind and variant slots (which can report a lost header
a matching footer previously masked, turning exit `0` into `1`). SARIF rule
descriptors now include `shortDescription`, `helpUri`, and deterministic
`defaultConfiguration.level` values; report-writing flags also refuse existing
`.xlsx`, `.xlsm`, `.xltx`, `.xltm`, `.docm`, `.dotx`, `.dotm`, `.pptm`, `.potm`
and `.ppsm` paths (exit `2`).

0.12.0 moves `fonttools` into the optional `[pptx]`
extra (`pip install "ooxml-integrity[pptx]"`). This is an incompatible install
change for `.pptx` users: a plain `pip install ooxml-integrity` now installs
only `lxml` (plus `tomli` on Python 3.10 and older), so checking a `.pptx` deck
without `[pptx]` emits `PPT000` ERROR and exits `1` under the default threshold
(package and geometry checks still run). Install `ooxml-integrity[pptx]` where
presentations are checked; `action.yml` and `.pre-commit-hooks.yaml` include it
automatically. Without `fonttools`, `doctor` now reports overall status `ready`
(exit `0`) and capability `pptx.font-metrics` with status `optional-missing`
instead of `unavailable`, so DOCX-only environments remain ready. The PyPI
`sdist` also omits the repository-only `evidence/` and `research/` trees:
tests that require `research/` or `evidence/` are not collected when running
from an unpacked `sdist`, and the full test suite runs only from a Git
checkout.

In 0.10.0 `CMT007` is a new ERROR finding of `check()`: one comment id with
more than one `commentRangeStart`, `commentRangeEnd` or `commentReference` in a
story part. A document that passed the default gate can now exit 1; none of
1,903 public Word files has one. It belongs to the coverage item
`docx.comments`; its baseline v2 identity is file, code and the story part, as
for `CMT001`–`CMT004`. Its message carries the counts, so `--introduced` sets
aside a repeat the source already had and reports one the edit made worse.

In 0.9.0 `check_pptx`, and the `check` command on a deck, run the package rules
`XML001`, `PKG003`–`PKG005`, `PKG011`, `PKG012`, `REL001`, `REL002` and `REL004`,
which ran on Word documents only. A deck that passed can exit 1: of 610 public
decks, 5 get an ERROR, each of which PowerPoint for Mac refused, and 17 a WARN.
The coverage item `pptx.package-integrity` is `checked` instead of `unsupported`,
and `doctor` no longer lists it as unavailable. Baseline v2 identities are the
general ones ([PowerPoint check](../evidence/pptx-package-rules/README.md)).

In 0.8.4 a `.pptx` text box no taller than its insets gets `PPT001`, an
ERROR when the text is taller than the shape and a WARN otherwise, where
through 0.8.3 it got nothing. A deck that passed can exit 1. Codes, report
fields, coverage and baseline v2 identities are unchanged
([details](pptx-thin-boxes.md)).

In 0.8.4 `PKG005` and `PKG010` match an `Override` to its part without
regard to letter case. A part an `Override` names in other letters is no
longer `PKG005` (exit 1 can become 0), and a wrong content type on such an
`Override` is `PKG010` instead of `PKG005`. No public file changes
([Word check](../evidence/docx-case-overrides/README.md)).

In 0.8.4 a `.pptx` shape some of whose text has no font metrics gets
`PPT000` ERROR, where it got at most a `PPT001` WARN on the rest of its text,
and its coverage items `pptx.font-metrics` and `pptx.text-overflow` are
`skipped` instead of `estimated`. No public deck changes.

0.8.4 adds `PKG012`, a new ERROR finding of `check()`: an `Override` whose
part name has an escape Word refuses. A document that passed the default gate
can now exit 1; none of 1,903 public Word files has one. It belongs to the
coverage item `package.content-types`; its baseline v2 identity is file, code
and the `Override`'s location.

In 0.9.0 a part whose parse reports nothing but a namespace name that is
not a URI, such as SharePoint's `$ListId:Shared Documents;`, no longer gets
`XML001` ERROR, so a document or deck that failed can exit 0. No public file
changes ([Word and PowerPoint check](../evidence/xml-namespace-names/README.md)).

0.8.3 changes `PPT001` and `PPT002` where a `.pptx` text box has
empty paragraphs or empty lines. Empty paragraphs between lines of text now
take height, so a deck that passed can exit 1. Blank rows below the text of a
top-anchored box, and the last paragraph's space after, no longer count, so a
deck that failed can exit 0. Line counts and heights in the messages change
for shapes with empty lines. Codes, severities, report fields, coverage and
baseline v2 identities are unchanged. Of 605 public decks, 8 change their
findings ([details](pptx-empty-lines.md)).

0.8.3 adds `PKG011` and `REL004`, new ERROR findings of `check()`: a
content type declared twice for an extension or part name, and a relationship
`Id` used twice in one relationship part. A document that passed the default
gate can now exit 1; Word for Mac refuses such documents, and none of 1,903
public Word files has either. Coverage items are unchanged: the rules belong
to `package.content-types` and `package.relationships`. Their baseline v2
identity is the general one: file, code and the location of the second
declaration.

In 0.8.3 a config, baseline or report path that cannot be used exits 2
with a one-line reason, where it raised a traceback and exited 1, the code for
findings. A CI step that told the two apart by exit code now sees a usage
error. A baseline whose counts are not whole numbers of at least 0 is refused;
`--write-baseline` never wrote one, but a count edited by hand into a string
such as `"2"` was read before.

0.8.2 changes what the comment, note and header and footer texts read
between paragraphs, and what `anonymize` replaces:

- `FID004`–`FID006` and `FID010` read a paragraph boundary in a comment,
  footnote or endnote as a space; through 0.8.1 the paragraphs were joined
  with nothing between them. A reflow of a body's paragraphs into one is no
  longer reported (exit 1 can become 0). Joining two paragraphs without a
  space joins two words and is reported now (exit 0 can become 1), and
  `FID010` compares, and can report, the tracked changes of a reflowed note
  it skipped before as changed text.
- `FID007` reads the paragraphs of a text box in a header or footer once,
  apart from the paragraph that holds the box; through 0.8.1 they were read
  twice, once glued to that paragraph.
- A finding on a body of several paragraphs, or on a story with a text box,
  carries another `body`. Its baseline v2 identity, which hashes `body` for
  `FID004`–`FID007` and `FID010`, changes: review and regenerate the
  baseline. An expectation that names such a `body` must name the new text.
- `anonymize` replaces more of a firm's names and values (custom XML markup,
  smart tags and their settings; values in parts that are not well-formed),
  so a copy made with the same seed can differ from 0.8.1's. A data binding
  path in a part that is not well-formed that cannot be mapped is refused
  (exit 2), as one in a well-formed part already was. The leak scan reads
  more places word by word, so a run can fail with leak reports (exit 1)
  where 0.8.1 passed; its `leaks` counts change. `urn:schemas:contacts`, the
  namespace Office's person name smart tag writes, is no longer replaced.

0.7.0 adds `PKG010`, an ERROR finding of `check()`: a part the main
document relates whose declared content type is not the one its relationship
type requires. A document that passed the default gate can now exit 1; among
3,283 files in this repository and the public corpora that happens only to the
five Codex outputs Word for Mac refuses. Projects that accept such files can
lower or turn off the rule with a reason in their [configuration](configuration.md).
Coverage gains the identifier `package.related-content-types`, additive under
schema v1. Its baseline v2 identity is the general one: file, code and part.

0.8.1 changes what some findings read and what some patterns cover:

- Path globs in `ignore` and `expect` match segment by segment (`**` spans
  whole segments, every other segment matches one). A pattern that matched
  more in 0.8.0 covers fewer files: a finding it hid can appear and fail the
  run, and an expectation no longer applies outside it.
- `FID004`–`FID007`, `FID010`, `FID013` and `FID014` read a non-breaking
  hyphen, a symbol and an absolute tab as text and tabs and breaks as
  whitespace. A finding whose text holds one of these gets another baseline
  v2 identity, since those codes hash their texts; review and regenerate the
  baseline. `FID013` can now report a replacement it missed across a tab.
- `anonymize` refuses an output that is or links to an input (exit 2), and
  fails a run whose copy breaks a data binding (exit 1); some binding paths
  are refused. Its JSON report gains `bindings`.
- `fix` refuses a reply range or a content type whose repair is not unique
  (exit 1, nothing written).

0.10.0 adds two findings of `compare()` and two counted
constructs. `FID015` (a bookmark of the source is gone) and `FID016` (fields
of the source are gone) are ERROR or WARN as the [support matrix](support-matrix.md)
says, and `FID001`/`FID002` now also count endnote references (ERROR when
lost) and section breaks (WARN). A comparison that passed can now fail (exit 0
can become 1) when the edit lost a bookmark a field still points at, a `REF`,
`PAGEREF` or `NOTEREF` field, every field of another kind in a story, or an
endnote reference, and `FID002` INFO appears where an edit adds a section. An intended removal is declared as an
[expectation](configuration.md#changes-the-edit-was-asked-to-make), for
example `--expect FID016:story=document,kind=TOC`. `--introduced` never sets
these aside. No public file changes shape; `extra` of the new findings holds
`names`, `lost` and `referenced` (`fields`, `links` or `nothing`; `FID015`) and `story`, `kind`, `before`,
`after`, `lost` and `targets` (`FID016`).

0.8.0 adds `FID014`, an INFO finding of `compare()`: one per paragraph
whose text the edit changed, added or removed, with the text before and after.
It never fails the default gate; a `--fail-on info` gate that compares an edit
now fails on the paragraphs it changed, as it already did on `FID002` and
`FID012`. Its baseline v2 identity hashes the story, the kind of change and
the texts in both views, so no document text enters the baseline.

In 0.11.0 `FID014` reads the first branch of
`mc:AlternateContent` in both views. A change confined to a fallback copy
stops producing that finding. A required expectation for that change now
fails with `EXP001`. For documents with alternate content, review the
reported text and paragraph numbers used in `where` expectations. Regenerate
affected baseline entries if the corrected findings should still be accepted.
Baseline v2 includes both the paragraph location and the text digest.

0.5.1 adds `FID013`, a WARN finding of `compare()`: a tracked
replacement the edit added that deletes and inserts again more unchanged words
than it changes, at least four. It does not fail the default gate. A
`--fail-on warn` gate comparing the output of a tool that rewrites whole
sentences or notes as tracked replacements now fails; declare it with an
expectation or turn it off with a reason. Its baseline v2 identity hashes the
story, author and both texts.

0.4.9 adds `FID012`, an INFO finding of `compare()`: one per story, kind
and author of tracked changes an edit added. It never fails the default gate;
a `--fail-on info` gate that compares a tracked edit already failed on
`FID002` for body edits and now also fails on header, footer and note edits.
Its baseline v2 identity hashes the story, kind and author, not the count.

0.4.8 expectations (`--expect`, `[[expect]]`, `expect()`) add `EXP001`, an
ERROR raised only when a declared expectation matches no finding; without
expectations nothing changes. The JSON report gains a per-file `expected` list
only when expectations are declared, SARIF lists expected findings as suppressed
with their reason, and a baseline never records or absorbs `EXP001`. Config
files with an `expect` key are rejected by earlier versions as an unknown key.

0.4.7 adds `TXT002` and `FID011`, new WARN findings for suspected double
escaping and insertion-context growth respectively. They can affect warning
gates and configured severity overrides, but not the default error-only gate
by themselves. Two coverage identifiers are additive under schema v1. Intent
ambiguity and skipped comparison groups are explicit; [profiles and limits](review-edit-warnings.md).

In 0.4.7 `INT001` is an ERROR rather than a WARN. It means a check raised
and did not complete, which previously passed the default gate. Such runs
change exit 0 to 1, and coverage reports that check's items as `skipped`. The
message names the exception type, and the finding gains `extra.check` and
`extra.exception`. The code and baseline v2 format are unchanged.

The 0.4.5 parser-limit correction changes messages only: `XML001` names
the 256-element nesting limit of the safe parser, and `PKG006` says that an
unparseable main part was not checked rather than missing. Codes, severities,
parts and baseline v2 identities are unchanged.

The 0.4.5 style-link correction lowers `STY002` to INFO for undefined
`w:next` and `w:link` references, which ISO/IEC 29500-1 ignores. The default
error threshold is unaffected; `--fail-on warn` gates can change exit 1 to 0.
An undefined `w:basedOn` stays a WARN. Messages now state the consequence;
codes, parts and baseline v2 identities are unchanged.

The 0.4.5 text-volume correction stops `FID003` from counting text kept as
a new tracked deletion as lost. A tracked replacement that shortens a short
document can change exit 1 to 0; untracked losses are reported as before. When
tracked deletions are counted, the message says so and the finding carries
`tracked_deleted`. Codes, severities and baseline v2 identities are unchanged.

The 0.4.6 tracked-story correction stops `FID004`-`FID007` from reporting
a comment, note or header/footer as lost when every change to it is a tracked
revision and it had no pending insertion, deletion or move in the source. Such
pairs can change exit 1 to 0; untracked edits are reported as before. Codes,
severities, messages and baseline v2 identities are unchanged.

The 0.4.7 correction extends this to items that already had pending
revisions, when every pending revision keeps its characters, kind, author and
date. Such pairs can change exit 1 to 0; accepting, rejecting or re-dating a
pending revision is reported as before. Codes, severities, messages and
baseline v2 identities are unchanged.

The 0.4.4 [real-world corrections](real-world-corpora.md) remove false
errors and warnings: separator footnotes are recognised by `w:type`
(`FTN002`), `numId="0"` is not a reference (`NUM001`/`NUM002`), list-style
and override levels are defined (`NUM004`), `[Content_Types].xml` is not a part
(`PKG005`), skipped grid columns and wrapped cells count (`TBL002`), and an
Override-only declaration of relationship parts is a `PKG004` WARN. Affected
inputs can change exit 1 to 0; genuine defects are still reported. Codes,
report fields, coverage schema v1 and baseline v2 identities are unchanged.

The 0.4.4 Strict correction adds `PKG009` ERROR for a Strict Open XML
DOCX or PPTX: its Word or layout checks were not run. A Strict DOCX, which
passed with only `REL003` INFO, changes exit 0 to 1; a Strict PPTX keeps exit
1, with `PKG009` in place of `PKG002`. A Strict comparison raises `ValueError`,
reported by the CLI as `FID000`. Projects that accept Strict files unchecked
can lower the rule in their [configuration](configuration.md). Other codes,
report fields, coverage schema v1 and baseline v2 identities are unchanged.

The 0.4.4 [package correction](real-world-corpora.md#checked-in-word-and-powerpoint)
lowers `XML001` to WARN for a malformed part that no relationship reaches,
which can change exit 1 to 0. Related parts, and packages with an unreadable
relationship part, keep the ERROR. `PKG005` and `PKG002` keep their
severities; their messages now say that Word asks to recover the document
and count the bytes after a ZIP end record. Messages are not part of baseline
fingerprints; codes, parts and baseline v2 identities are unchanged.

The 0.4.4 main-part correction reads the main document part through the
package `officeDocument` relationship. Packages that name it otherwise, such
as docx4j's `word/document22.xml`, change from `PKG006` alone to a full check
and can change exit 1 to 0. A relationship to a part whose root is not
`w:document`, or `officeDocument` relationships to more than one part (new
`REL001`), can change exit 0 to 1; one to a missing part is `PKG006` even when
an unrelated `word/document.xml` exists. Findings in a renamed main part name
it; findings in `word/document.xml` keep their parts and baseline v2
identities. Without a main part, `compare()` raises `ValueError` naming it
instead of `KeyError`, and the CLI still reports `FID000`. Coverage reasons
name the part; schema v1 is unchanged.

The 0.4.4 [comment-story correction](../evidence/docx-comment-stories/README.md)
reads comment ranges and references in the header, footer, footnote and
endnote parts that the main part relates. A comment anchored only there no
longer raises `CMT005`, which can change exit 1 to 0. `CMT001`–`CMT004` in
those parts are new findings that name the part; findings in the main part
keep their parts and baseline v2 identities. An unreadable related story
suppresses `CMT005`, while its `XML001` remains an error, and skips
`docx.comments`. That item's reference count now includes story references;
coverage schema v1 is unchanged.

The 0.4.3 [paragraph revision ID correction](paragraph-revision-ids.md)
removes `REV001` ERROR only for the verified plain whole-paragraph mark/content
pair. Such inputs can change exit 1 to 0 at the default threshold. Other shared
IDs retain their severity; new wording avoids a universal Word repair claim.
`FID002` wording also no longer equates duplication solely with colliding IDs.
No code, report field, coverage schema/count or baseline v2 identity changes.
Messages are excluded from baseline fingerprints, so no regeneration is needed;
an entry for an exempted pair may become unused. Published pins are unchanged.

The 0.4.2 [note-revision correction](../evidence/docx-note-revisions/README.md)
adds `FID010` ERROR when fewer notes retain insertion/deletion presence within
equally populated footnote/endnote text groups. An intentional acceptance can
also remove this audit signal; unchanged words do not establish authorization.
Unexpected roots in conventional note parts now prevent comparison (`FID000`).
These cases can change exit 0 to 1. New `docx.fidelity.note-revisions` coverage
is additive under schema v1; empty/changed groups are explicit gaps. Baseline v2
retains its format and existing identities; FID010 keys distinguish note part,
revision kind, normalized body digest and missing multiplicity. Review any new
finding before accepting it into a baseline. No automatic baseline migration
is performed; package and demo versions are recorded separately.

The 0.4.2 [revision-text correction](../evidence/docx-revision-text/README.md)
adds `FID009` ERROR. With a source and equal same-kind revision counts, loss of
supported main-document literal revision text can change exit 0 to 1 at the
default threshold. It does not infer authorized revision rewrites or acceptance.
The new `docx.fidelity.revision-text` coverage item is additive under schema v1;
unsupported/unequal-count cases and exhausted searches remain explicit gaps.
Baseline v2 keeps its format and all existing identities. The new rule's key
includes insertion/deletion kind, a SHA-256 digest of the original wording and
the missing occurrence count, so accepting one loss cannot hide a greater loss
of the same wording. No migration or automatic regeneration is required; review
new findings before recording a scoped exception. Check the installed version
or demo footer to establish which checker ran.

The 0.4.2 [adeu pilot corrections](../evidence/adeu-pilot-followup/README.md)
can remove false CMT004/FID004 errors for renamed comments parts, expose genuine
FID004 losses in those parts, and add CMT006 ERROR for invalid/ambiguous comments
resolution. Unresolvable fidelity is FID000 rather than a clean comparison.
REL002 no longer rejects ASCII case-equivalent target names. TXT001 no longer
warns for Unicode non-XML spaces alone or inherited preservation. All of these
can change a gate; no existing severity or schema version changed.

CLI stdout JSON now uses ASCII JSON escapes: JSON parsers recover exactly the
same Unicode values. Human stdout/stderr retain the stream encoding and use
backslash escapes for unencodable characters. UTF-8 report files remain UTF-8.
Successful serialization restores the documented exit behavior on legacy streams.
Baseline v2 remains readable. Locations for genuinely lost renamed comments now
name their actual source part, so such entries need review; do not regenerate a
baseline automatically. Existing conventional-part locations and TXT001 paths
are retained.

Use `code`, such as `CMT005`, as the rule identifier. Codes retain their
documented purpose; a different kind of check should receive a different code.
The [rule list](rules.md) and [support matrix](support-matrix.md)
describe current scope. Correcting or extending a rule within that scope can
add or remove findings. Message wording, measurements, finding order, XPath
locations and optional `extra` details are diagnostic data, not stable keys
for a consumer to parse.

Severity is attached to each finding. The same code can have different
severities for different cases: `STY001` is error for an undefined paragraph
or table style, but warning for an undefined character style. Policy can also
override severity or turn a rule off. Read the reported `severity`; do not
infer it from the code alone. Values are `error`, `warn`, and `info`, in that
order of importance.

For an ordinary CLI `check` invocation:

| Exit | Meaning |
| --- | --- |
| `0` | No remaining finding reaches the selected failure threshold. |
| `1` | At least one remaining finding reaches that threshold. JSON/SARIF can still be produced. |
| `2` | A handled usage or configuration error prevented the requested run; a normal JSON report is not guaranteed. |

The default threshold is `error`; `--fail-on warn` also fails on warnings,
and `--fail-on info` includes all three levels. Config can change the default;
an explicit CLI threshold takes precedence. Policy and baseline suppressions
are applied before the exit decision. `--quiet` affects human display only.
A missing named input is a `PKG000` finding, whereas a missing `--against`
source is a usage error. Process crashes or termination are not valid reports.

If the destination of `--sarif`, `--json-out` (0.12.0) or `--write-baseline` points to an input
document or the `--against` source, including through a symbolic or hard
link, `check` exits with usage code `2` before writing. It also refuses to
overwrite any existing `.docx`, `.pptx`, `.potx` or `.ppsx` file, or to share
the same destination between `--sarif` and `--json-out`. When both report
paths already resolve to the same file, `check` exits `2` before writing
either; when both paths are new and the file system maps them to one file
once the first exists (for example, case-insensitive or Unicode-normalizing
names), `check` detects the collision via the file system after writing
`--sarif`, leaves `--sarif` intact, does not write `--json-out`, and exits
`2`. This also protects documents when a shell expands a glob after the option
and the first matching filename becomes its output path. Putting
`--write-baseline` last writes the default `.ooxml-integrity-baseline.json`.

```sh
ooxml-integrity check edited/*.docx --write-baseline
```

CLI and GitHub Action report destinations with multiple hard links also
cause exit `2`. This includes refreshing a baseline that has another name
linked to the same file. Use a new report path or a baseline with a single
hard link. When the Action publishes JSON and SARIF, `.github/publish_json_report.py`
validates both destinations before publishing and repeats the file-system
identity check before publishing the second report, leaving the first intact
and exiting `1` if both names resolve to one file, which the `action.yml` step
reports as exit `2`.

`--write-baseline` is a separate recording operation: it writes eligible raw
findings and exits `0` even when they include errors. It returns before normal
JSON, SARIF and coverage output. That exit does not mean the document passed.
`doctor` has its own [capability exit semantics](coverage.md#doctor).

`fix`, new in 0.7.0, keeps `0` for success and `2` for usage errors and
adds `3`. `0` means a repaired copy was verified and written. `1` means nothing
was written, because no finding could be repaired. `2` also covers a package
`fix` does not rewrite (unreadable, Strict, malformed). `3` means a repair
failed its re-check and nothing was written. See [fix](fix.md#exit-codes).

## Machine-readable formats

These versions identify different things:

| Output | Version in 0.17.0 | Meaning |
| --- | --- | --- |
| `check --json` / `--json-out` | Top-level `version: "0.17.0"` | Installed checker package version and multi-file `files[]` envelope. There is no separate top-level JSON schema version. |
| [`check --summary-only`](ci-summary.md) | No version field | Aggregate counts and verdict. Record the package version separately. |
| `verify().to_dict()` (0.12.0) | `schema: "ooxml-integrity.verification-report.v1"`, `schema_version: 1` | Provisional single-document Python API report (may change before 1.0); distinct from `check --json`. |
| Per-file coverage | `schema_version: 1` | Coverage shape, statuses and identifier meanings. |
| `doctor --json` | `schema_version: 1` and `version: "0.17.0"` | Capability schema and checker package, respectively. |
| Baseline file | `version: 4` | Counted finding identities. [Migration from v1–v3](configuration.md#migrate-to-baseline-v4). |
| SARIF | `version: "2.1.0"` | SARIF format; `runs[].tool.driver.version` identifies the checker. |

`anonymize --json`, new in 0.5.0, has no schema version yet; its fields can change
until a release documents them. Its replacement words are random in every run,
so two runs on the same files write different copies; its exit codes are those
above.

`fix --json`, new in 0.7.0, has no schema version yet: its fields can
change until a release documents them. It names the checker `version`, and the
input and output by path and SHA-256. Its changes, refusals and re-check are
described in [fix](fix.md#json-report). Given the same input and the same zlib,
it writes the same output bytes.

The [MCP server](mcp.md) (`ooxml-integrity mcp`), new in 0.6.0, has no
contract of its own yet: its tool names, arguments and the shape of a result
around the report can change until a release documents them. The report inside
a result is the `check --json --coverage` report described below, and keeps
that contract. Since 0.7.0 the server reads its config once, when it starts,
not on every call; restart it to apply a config you changed.

The `verify()` Python API added in 0.12.0, `VerificationReport`, and its
`to_dict()` JSON format are provisional and may change before `1.0`. The
`to_dict()` payload carries `"schema": "ooxml-integrity.verification-report.v1"`
and `"schema_version": 1` so callers can tell it apart from the multi-file
`check --json` envelope (`to_cli_report()`), which keeps the contract below.

The detailed `check --json` and `--json-out` reports always have `version`,
`fail_on`, `config`, `baseline`, and `files`.
`config` and `baseline` are null when unused. Since 0.10.0,
`introduced: true` is present when `--introduced` set aside the source's own
findings, and absent otherwise. Each file has `path`, `summary`,
`worst`, `findings`, and `suppressed`. Summary contains all three severity keys
and counts the retained findings; `worst` is null when there are none.
Suppressed findings are separate and include `suppressed_because`, even without
`--show-suppressed`. A finding has `code`, `severity`, and `message`; empty
`where`, `part`, and `extra` are omitted. New optional fields may be added.
Baselines use the item identifier internally and preserve the report fields.

Version 0.15.0 adds [`check --summary-only`](ci-summary.md).
Its JSON object contains `status`, `file_count`, `fail_on`,
`by_severity` and `by_code`. It omits individual file reports and paths.

Request `--coverage` (or `--coverage-details`) to add each file's `coverage`.
Otherwise that field is absent. Coverage is computed from the raw check and
does not become complete when policy hides a finding. Its summary counts
inventory items, not a percentage of document correctness; an item's optional
`count` has the meaning documented for that surface. New identifiers may appear
within schema v1. The five status spellings and incompatible-change policy are
defined in [coverage and Doctor](coverage.md). Coverage does not independently
change the exit status.

SARIF uses each finding's code as `ruleId` and maps error/warn/info to
error/warning/note. It retains suppressed results and their reasons. Prefer
each result's `level` over a rule descriptor's default: severity can vary by
finding. Rule descriptors include rules seen in the run, not a complete catalog.
Locations identify the document artifact; they do not provide source-code line
numbers inside its ZIP parts.

Consumers should ignore unknown optional fields and handle unknown codes or
coverage identifiers without discarding their reported severity/status. Check
known schema versions, allow absent optional fields, and avoid assertions on
array order or human message text. An unknown schema should produce a visible
unsupported-format result, not an assumed pass. Store the package version with
the report so a changed result can be traced to the checker that produced it.

The browser demo returns the adapter's JSON response, including its own error
responses; it is not the CLI envelope described above. Its footer identifies
the installed package. See the [demo integration notes](../demo/README.md).

## Configuration and baselines

The CLI discovers `.ooxml-integrity.toml` or the relevant `pyproject.toml`
section by searching upward from the working directory. Use an explicit
`--config PATH`, or `--no-config` for an independent raw comparison. The
[configuration guide](configuration.md) defines overrides, scoped ignores,
archive budgets and baseline use. Unknown top-level or archive config keys are
errors; check a config change against the checker version that will read it.

Baseline v4 counts occurrences by input path,
rule code and location. The location uses both `part` and `where` when
supplied, or whichever is present.
For rules that can identify several items at one location, the baseline
records only the SHA-256 digest of the internal item identifier. For a
dangling relationship reference (`REL001`), that identifier includes the
relationship ID and the attribute that contains it. The fingerprint excludes
message text. Fidelity rules retain the construct tag, story role or digest
of a lost body where applicable. For `FID001` and `FID004`–`FID010` the key
also records whether any instances survived. The key retains the number
lost for `FID009` and `FID010`. These loss rules and the layout rules
`PPT001`, `PPT003`, `PPT004` and `PPT006` use the severity before policy
overrides. Other keys ignore severity. Moving a file or changing a reported
location can make a finding new. An extra occurrence beyond its recorded
count remains visible.

Reading v1, v2 or v3 exits with code `2` since 0.15.0.
[Review and regenerate the baseline](configuration.md#migrate-to-baseline-v4)
before re-enabling it in CI.

A baseline is applied only when requested with `--baseline`; creating the
default-named file alone does not activate it. It is written before policy
filtering but applied to findings retained by policy. A matching baseline can
therefore continue suppressing a finding after a project severity override. Compare
an upgrade without suppressions as well as with the project's normal policy.

### Baseline v2 history

Since 0.4.7 a baseline never records or absorbs `INT001`: a
baselined defect is still checked on every run, but a baselined crash would
stop that check on that file. `--write-baseline` reports the left-out
findings on stderr. Accepting a known crash takes a config `ignore` with a
reason or a severity override.

A baseline also skips `FID000`, which means the checker could not perform
the requested source comparison. If an older v2 baseline contains its key,
`check --baseline` ignores that entry and exits `1` under the default policy
when the comparison fails again. The existing v2 file needs no migration.

The [v1-to-v2 migration](releases/0.4.0.md#breaking-change-baseline-v2)
describes the earlier change to fidelity identities.

## Upgrade a CI integration

1. Record the old and candidate package versions, command, config, baseline,
   original/edited pair, and `doctor --json` output. Keep both inputs unchanged.
   For PPTX, record fonts and dependencies too: the same package version can
   measure differently on machines with different font files.
2. Install each version in a separate environment and run the same pair first
   with `--no-config --coverage --json` and no baseline. Compare codes,
   severities, locations and coverage. Review every new, removed or changed
   finding against the intended edit and the release notes.
3. Run again with the normal config, baseline and failure threshold. Review
   suppressions separately; migrate a baseline only when needed and after
   reviewing what it accepts.
4. Update the version pin in a trial branch, retain the reports, and require
   the CI run to finish before adopting the upgrade.

For a published package, pin explicitly, for example
`python -m pip install "ooxml-integrity==0.17.0"`. With the GitHub Action, pin
the Action ref and, when using PyPI, set the `version` input explicitly as in
the [pilot guide](pilot.md#try-it-after-generation-in-ci). The optional `source`
input takes precedence over `version`; with neither override the Action
installs from its selected ref. A checkout of `main` is not a
published release even when it still declares the same package version.

The Python API exported from `ooxml_integrity` is the intended library surface;
the CLI's configuration discovery and baseline filtering are not automatically
applied by `check`, `compare`, or `check_pptx`. Apply policy deliberately when
embedding them. Internal helpers and research scripts are not stable APIs.
The current package requires Python 3.9+; CI tests Python 3.9–3.14 on Linux and
3.12 on Windows/macOS. That matrix does not establish support for every newer
interpreter, Office renderer or font environment.
