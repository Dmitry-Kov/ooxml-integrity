# Changelog

## 0.17.0 — 2026-12-30

[PyPI](https://pypi.org/project/ooxml-integrity/0.17.0/) and
[GitHub](https://github.com/Dmitry-Kov/ooxml-integrity/releases/tag/v0.17.0)
carry the [verified release files](evidence/releases/0.17.0/publication.json).
The Action examples and browser demo in this checkout use `0.17.0`.

[Upgrade notes](docs/releases/0.17.0.md). Review the baseline entries that
can return and the new errors for moved comments, tracked changes and lists.
Pass raised archive limits again when checking an open package.

- When a baseline accepts `FID003`, a [newly lost paragraph](docs/configuration.md#additional-paragraph-losses)
  in the same range now gives `FID014` WARN. `--fail-on warn` stops the
  check. [Review older baselines](docs/compatibility.md#upgrading-from-0160-to-0170)
  that accepted a move alongside the volume loss.
- Python checks now enforce [archive limits](docs/archive-limits.md#reusing-a-loaded-package)
  on a previously opened `LoadedPackage`, including media that was streamed
  and discarded. Pass raised limits again to keep using them.
- DOCX comparisons now align repeated table cells faster when the text is
  unchanged or a single edit can be located unambiguously. List checks
  resolve the table style once even when table properties are absent.
- [Coverage](docs/coverage.md#per-file-coverage) now reuses DOCX revision
  comparisons and PPTX layout results from the same check. If the overflow
  check fails, coverage reports it as skipped without retrying layout.
- PPTX overflow checks now use [inherited insets, wrapping and stored font
  shrink](evidence/pptx-inherited-layout/README.md), paragraph margins,
  first-line indents and percentage gaps. A layout or master asking for
  autofit alone still leaves the slide's text subject to overflow checks.
  Unreadable [distances](evidence/pptx-inherited-layout/README.md#reading-distances)
  selected for measurement give `PKG002`.
- `SDT002` identifies the missing content element without predicting that
  the field disappears. [Word for Mac](evidence/docx-content-controls/README.md)
  kept the controls but changed which text some enclosed. Both content
  control rules remain errors.
- Comparing a DOCX with its source now flags a [moved review comment](evidence/docx-moved-comment-anchors/README.md)
  when both passages are still identifiable. Each move gives a `FID021`
  error, including moves in a chain or cycle. A reciprocal exchange still
  gives one `FID017`.
- A DOCX can now fail on [tracked changes](docs/compatibility.md#upgrading-from-0160-to-0170)
  in a footnote, endnote, header or footer. The checker looks for misplaced
  text and invalid or repeated revision IDs within each related XML part.
  [Coverage](docs/coverage.md#revision-checks-in-related-parts) reports
  these checks separately. Automatic renumbering still covers the main
  document only.
- The [PPTX layout check](docs/support-matrix.md#pptx-layout) now reads
  percentage strings, including fractions, for line spacing and stored
  autofit settings. A [missing required value or unsupported percentage](docs/compatibility.md#upgrading-from-0160-to-0170)
  reports `PKG002` with the XML part that supplied it.
- [Quote dates and times](docs/configuration.md#changes-the-edit-was-asked-to-make)
  in TOML `match` tables. Unquoted dates and times and non-finite numbers now
  give a configuration error before the CLI writes any reports. The
  [MCP server](docs/mcp.md#protocol) keeps the session open when it cannot
  encode a reply as JSON.
- A [damaged ZIP member](docs/archive-limits.md#member-read-errors) in a DOCX or
  PPTX now produces `PKG001` with the part name. Batch checks continue to the
  next file. An unreadable DOCX comparison source produces `FID000`, even
  when only a media part failed to decompress.
- Python's [`check_many()`](docs/compatibility.md#upgrading-from-0160-to-0170)
  keeps a separate result for each input, even when labels repeat. Keys for
  binary inputs no longer contain document bytes or object addresses.
- [Path-scoped expectations](docs/configuration.md#changes-the-edit-was-asked-to-make)
  now apply to the same file whether the CLI, MCP server or Python caller
  gives an absolute path or a path relative to the working directory, including
  parent steps. A required edit that was skipped can now raise `EXP001`.
  Use `out/*.docx` for a project folder and `/out/*.docx` for one at the filesystem root.
  [Review the scope of accepted changes](docs/compatibility.md#upgrading-from-0160-to-0170).
- A baseline can no longer hide a new error for a relationship part
  (`PKG004`), a relationship target (`REL002`) or an ambiguous style location
  (`STY001`) behind a warning. Losing the last field of a kind (`FID016`)
  and losing a previously moved paragraph (`FID014`) also require separate
  review. [Existing v4 baselines remain readable](docs/compatibility.md#upgrading-from-0160-to-0170).
  The CLI and Python verdict now count baseline and config suppressions separately.
- A paragraph that an edit drops from the main text is now a [warning](evidence/docx-lost-paragraphs/README.md)
  (`FID014`). Before, a clause below 5% of a long document passed also with
  `--fail-on warn`. The default gate does not change. A clause that was moved, split,
  joined or rewritten stays INFO, and so does one that was replaced by another subject.
  **With `--fail-on warn`, declare a removal you asked for:**
  `--expect "FID014:change=removed,before=..."`.
- Lists that only a [paragraph style numbers](evidence/docx-style-lists/README.md) are
  checked. `NUM001`-`NUM003` (ERROR) also follow the list a style names, so **an edited
  file can fail the default gate** that passed before. The new `FID020` (WARN) names
  items that no longer show the number or bullet of their style.
- A comparison ends in `FID000` ERROR when the source defines list markers and its styles
  cannot be read. Before, only the styles of the edited file mattered.

## 0.16.0 — 2026-12-28

The [published package](https://pypi.org/project/ooxml-integrity/0.16.0/),
Action examples and browser demo now use `0.16.0`.
[Publication record](evidence/releases/0.16.0/publication.json).

[Upgrade notes](docs/releases/0.16.0.md). Decide whether a reworded header or
footnote may pass your job, and record some baseline entries again. Copies made
with `anonymize` should be made again.

- A header, footer, footnote or endnote [reworded without tracking](evidence/docx-story-rewording/README.md)
  is now a warning (`FID005`–`FID007`) and no longer fails the default gate. **If
  these texts must not change, use `--fail-on warn`.** It stays an error when fewer
  than half of the words are left, when words were only taken out, or when
  [a pending revision lost text or a space](evidence/docx-rewording-history/README.md).
  The new `change` value, `changed` or `missing`, tells an expectation which it is.
  Reworded comments remain errors.
- `FID019` is a new error for a list marker that an edit [escaped a second time](evidence/docx-list-markers/README.md),
  so that Word prints `&#8226;` in front of every item. It needs `--against` and
  compares the marker each paragraph shows, [found as Word for Mac finds it](evidence/docx-list-marker-resolution/README.md).
  If numbering or styles cannot be read, the comparison ends in `FID000` ERROR and
  keeps its other findings. Coverage gains `docx.fidelity.list-markers`.
- Together these two changes block 56 instead of 116 of 477 completed external
  attempts in the review-history captures, and 57 instead of 39 of 69 damaged
  ones. The gain on damaged files comes from one tool, since fixed.
- The comparison no longer passes over [four kinds of loss](evidence/docx-quiet-passes/README.md).
  Accepting or rejecting someone's pending tracked move is an ERROR (`FID001`)
  in a text of any length. A tracked move no longer makes up for text
  that is gone, since `FID003` counts its text once. A section that shows another
  section's header is a loss and not a rewording. A baseline entry for a small
  text loss, or one 0.15.0 wrote for a reworded header or note, no longer hides a
  larger loss.
- `FID018` also reports a pending revision that [holds other text or stands in
  another place](evidence/docx-revision-places/README.md), or [lost a space at its edge](evidence/docx-revision-borders/README.md),
  while the visible text stayed the same. This error can fail the default gate.
  The new `revision` value is `gone`, `shortened` or `altered`.
- `FID005` and `FID006` no longer say that a note is gone when it only lost some
  text or a pending revision. Codes and severities are unchanged.
- Baseline entries 0.15.0 wrote for a reworded or lost header or note, a text loss
  of a tenth or more, a shortened revision or a lost text box copy no longer match.
  [Review and record them again](docs/compatibility.md#upgrading-from-0150-to-0160).

- DOCX checks now report [deleted spaces and broken tracked moves](evidence/docx-revision-integrity/README.md).
  `TXT003` warns when rejecting a change can lose whitespace in `w:delText`.
  `REV005`–`REV007` report errors for broken range boundaries, missing or
  ambiguous move partners and misplaced inline moves. These errors can
  fail the default gate. The warning can fail `--fail-on warn`.
  Coverage gains `docx.deleted-whitespace` and `docx.move-ranges`.

- [External validation and upstream contributions](docs/upstream.md) documents
  how Adeu and Lawgent use the checker, which fixtures Adeu reused and which
  upstream fixes were independently retested. The [searchable index](https://dmitry-kov.github.io/ooxml-integrity/adoption/#records)
  links to the original issues, comments and pull requests. It includes the
  [retest replies and three new reports](evidence/external-validation/2026-12-21T1210Z/README.md)
  on deleted spaces, moved clauses and footnote separators.

- [Compare 40 DOCX outputs](https://dmitry-kov.github.io/ooxml-integrity/transfer/)
  from Pandoc, python-docx, docx-editor and docxcompose. The [saved inputs,
  Word for Mac observations and CLI results](evidence/docx-comment-transfer/README.md)
  show when a comment disappeared or lost its selection.

- `CMT010` warns when a comment range ends before it starts. In the
  [Word for Mac examples](evidence/docx-comment-order/README.md) the message
  remained visible but the intended words were no longer selected. Jobs
  using `--fail-on warn` can now fail on this input.

- The [interactive review examples](https://dmitry-kov.github.io/ooxml-integrity/review/)
  have English and Russian controls. Compare saved DOCX
  outputs, inspect the text and JSON reports and download a rechecked copy
  of the hidden reply example.

- [Three DOCX examples](examples/docx-review/README.md) show how to isolate
  a new hidden reply, detect a broken range across paragraphs and allow a
  requested rejection while still checking for lost messages. The regression
  tests use saved WordCraft, ibisOffice and Jubarte outputs.

- **Security fix** — `anonymize` no longer keeps hidden copies and names in
  attributes it did not know. A shape's encoded second copy (`o:gfxdata`),
  which can hold pictures and a chart's whole Excel workbook, and the password
  hash of a protected document are taken out. Signature lines, reactions to
  comments, SVG pictures, aliases of built-in styles and about twenty rarer
  places are replaced. The leak scan now also reports a kept value that reads
  like content, so a run can exit 1 where it passed before.
  Copies made by 0.5.0 through 0.15.0 [can hold all of this](SECURITY.md#anonymized-copies):
  make them again. [What was measured](evidence/anonymize-attributes/README.md),
  [what can still stay](docs/anonymize.md#limits).
- **Security fix** — `anonymize` keeps a binary part as an embedded font only
  when its content type is
  `application/vnd.openxmlformats-officedocument.obfuscatedFont`. Pictures or
  other binaries that merely sit under `word/fonts/` or have a font extension
  are now replaced or emptied like any other binary.
- `check` resolves styles and numbering through the main document's typed
  relationships. An unlinked conventional `word/styles.xml` or
  `word/numbering.xml` no longer supplies definitions: references receive
  `STY001` or `NUM001`. Renamed related parts are used, and a malformed
  related numbering part receives `XML001` without a cascade of `NUM001`
  findings. `docx.styles` and `docx.numbering` coverage follow the same
  relationships.
- `NUM001`–`NUM004` compare list ids and levels as numbers and read
  [the branch of `mc:AlternateContent` that Word reads](evidence/docx-numbering-branches/README.md),
  which [depends on whole namespaces](evidence/docx-numbering-references/README.md).
  False errors for a list written `02`, or defined inside such a branch,
  disappear. A definition that stands only in a skipped branch is reported.
  [What else changes](docs/compatibility.md#upgrading-from-0150-to-0160).
- XML parts are parsed by their declared content type and by an
  ASCII-case-insensitive `.xml`/`.rels` suffix, so a related styles or
  numbering part with a `.XML`, `.data` or other XML-content name is no
  longer skipped. New `STY003` and `NUM005` errors report a styles or
  numbering relationship that is malformed, ambiguous or external, or a
  related part with the wrong root; coverage is skipped and the findings stay
  visible under `--introduced` and a baseline.
- Main-document targets of XML-required relationships are parsed even when
  their declared content type is wrong, so later XML damage remains an
  `XML001` error under `--baseline` and `--introduced`. `package.xml` coverage
  counts every parsed part, and `fix` resolves character styles through the
  styles relationship rather than a conventional path.

## 0.15.0 — 2026-12-12

The [published package](https://pypi.org/project/ooxml-integrity/0.15.0/),
Action examples and browser demo now use `0.15.0`.
[Publication record](evidence/releases/0.15.0/publication.json).

[Upgrade notes and validation](docs/releases/0.15.0.md). If CI uses a
baseline, regenerate it from reviewed inputs before switching the job to
0.15.0.

- **Breaking change** — baseline v4 distinguishes partial and total losses
  for `FID001` and `FID004`–`FID010`. It also records their severity before
  project overrides. [Review and regenerate older files](docs/configuration.md#migrate-to-baseline-v4).
  Supplying an incompatible `--baseline` now stops a refresh before any write.
- Baseline v4 distinguishes [PowerPoint shapes with the same name](docs/configuration.md#powerpoint-shape-names)
  on one slide. An accepted warning on one box can no longer hide a new
  warning on another with a different ID. `PPT007` counts both boxes when
  they need the same missing font.
- A recorded `PPT001`, `PPT003`, `PPT004` or `PPT006` finding matches only
  at its original severity. An accepted overlap warning can no longer hide
  a later error on the same two boxes.
- `FID002` INFO reports first additions in the main document. This lets
  `--expect` match an increase from zero. See the
  [comparison with saved outputs](evidence/docx-first-addition/PROTOCOL.md).
- [`check --summary-only`](docs/ci-summary.md) prints aggregate JSON counts
  and the verdict without file paths or individual findings.
- `check` uses the parsed failure threshold. An accepted abbreviation of
  `--fail-on` takes effect, and a filename following `--` cannot override it.
- `check` reports unreadable input paths as findings. Invalid option paths
  and parser limits on configuration or baseline files produce exit code
  `2` and leave an existing baseline intact.

## 0.14.2 — 2026-12-12

The [published package](https://pypi.org/project/ooxml-integrity/0.14.2/),
Action examples and browser demo now use `0.14.2`.
[Publication record](evidence/releases/0.14.2/publication.json).

[Upgrade notes and validation](docs/releases/0.14.2.md). Existing baseline
v3 files remain readable. Check the findings before changing CI pins.

- DOCX checks now compare decimal IDs numerically and report ambiguous
  references and lost pending revisions. Repair skips ambiguous groups.
- PPTX checks follow placeholders through layouts and masters. Missing glyph
  metrics lower the confidence of layout estimates.
- `anonymize` masks additional DOCX values and compares the actual nodes
  selected by XML bindings. It refuses selections outside the store root.
  Share only synthetic or already public files in public issues.
- Incomplete checks remain visible under `--baseline` and `--expect`.
  The CLI rejects malformed ignore entries. SARIF preserves the original
  severity of adjusted findings. The Action reports its effective threshold.
  See the [upgrade notes](docs/compatibility.md).

## 0.14.1 — 2026-12-11

The published wheel and sdist match the local candidate byte for byte.
A fresh installation from public PyPI passed the release smoke checks. The
public Action examples and browser worker now pin `0.14.1`.
[Upgrade notes and verified publication](docs/releases/0.14.1.md).

- Updating the pre-commit hook's `rev` to `v0.14.1` adds checks for staged `.potx` templates and `.ppsx` slide shows. The Action input descriptions now list these formats and explain which existing Office files JSON and SARIF reports protect from overwrite.

- Checks now report `PKG006` ERROR for a readable file with a `.pptm`, `.potm` or
  `.ppsm` path or a macro-enabled PowerPoint main content type, including byte
  inputs. Coverage records the package checks and marks layout unsupported.
  A macro-enabled deck that previously passed layout checks now exits `1`.
  Using such an input on either side of `--against` reports `FID000`.

- On 14 synthetic `.potx` and `.ppsx` variants, findings, coverage and CLI exit codes matched their source presentations, and on the 14 templates and shows PowerPoint for Mac 16.115.3 saved from the same decks the findings equal those on the presentation it saved from each. [Deck-kind evidence](evidence/pptx-deck-kinds/README.md).

- A recheck of the published `0.14.0` and `0.13.1` packages found identical findings on all 2,497 files in the pinned public corpora. [0.14.0 corpus receipt](evidence/releases/0.14.0/public-corpora.json).

## 0.14.0 — 2026-12-10

The published wheel and sdist match the candidate archives. A fresh install
from public PyPI passed the release smoke checks. The public Action examples
and browser worker now pin `0.14.0`. [Upgrade notes and verified publication](docs/releases/0.14.0.md).

- [Footnote and endnote evidence](evidence/docx-note-references/README.md) measures 28 labelled pairs, reviews six confirmed orphaned footnotes in 986 stored tool outputs, and records what Word for Mac 16.115.3 does with the 29 files of the pairs.

- **Fix footnote and endnote ID matching.** Two ordinary
  definitions with the same unreferenced decimal ID now produce two `FTN002`
  or `END002` findings, even if their spellings are identical. With
  `--introduced`, adding the second definition now fails the default check.
  A reference and an ordinary definition with a missing or non-decimal `w:id`
  each produce an error, even when their raw values match. The messages identify
  the missing attribute or quote the invalid value. Only XML whitespace (space,
  tab, CR and LF) is trimmed from a `w:id`: one padded with another space
  character, such as a no-break space, matched its number in `0.13.1` and is now
  invalid. The existing `FTN002` exemption for footnote ID `-1` still applies.

- **Check endnotes through the main document's relationship (`END001`–`END003`).**
  Primary main-document `<w:endnoteReference>` elements (from the first branch
  of `mc:AlternateContent`) are now checked against direct `<w:endnote>`
  definitions in the part named by the main document's typed `endnotes`
  relationship, matching footnote checking. Missing definitions — including when
  the relationship is absent even if an unlinked `word/endnotes.xml` exists —
  report `END001` ERROR; unreferenced ordinary endnotes (`w:type` absent or
  `"normal"`, with separators recognised by `w:type` and `ST_DecimalNumber`
  `w:id` values compared canonically while colliding spellings such as `"1"` and
  `"01"` still report a duplicate) report `END002` ERROR; ambiguous, invalid or
  unreadable endnotes relationships or targets report `END003` ERROR, skip
  endnote coverage, and remain active under `--introduced`. Renamed endnotes
  parts are supported. Coverage reports gain the item `docx.endnotes`; the
  coverage schema stays at version `1`. When a source or edited document contains primary
  `<w:endnoteReference>` elements without an `endnotes` relationship,
  `compare()` raises `ValueError` while `verify(..., against=...)` and CLI
  `--against` fail closed with `FID000` ERROR (matching footnotes) rather than
  continuing and counting those references only under `FID001`.
  Comparison and coverage also follow the related endnotes part for note
  bodies, tracked revisions, paragraphs and references. Wiping text in a
  renamed endnotes part can now produce `FID006` ERROR, and removing a
  tracked revision wrapper there can produce `FID010` ERROR.

### Breaking change: baseline v3

A v2 baseline could accept an orphaned footnote and then suppress a different
orphaned footnote in the same part after the first was fixed. Baseline v3
distinguishes these findings using an internal item identifier. The baseline
stores only its SHA-256 digest, and finding reports keep their existing fields.
The fingerprint uses both the package part and the location within it when
both are available, or whichever is present. For dangling relationship
references (`REL001`), it also distinguishes the relationship ID and the XML
attribute that contains it. For findings at the same slide location, `PPT006`
distinguishes the overlapping shape by name and `PPT007` uses the missing
font family.

The checker rejects v1 and v2 baselines with exit code `2`. Changing the version
field by hand cannot recover the item identities from an old baseline.

1. Keep the previous baseline in version control or make a backup.
2. Run the same check from the same working directory, with the same input
   paths and source comparison. Omit `--baseline` and use `--json` to review
   the findings, including any hidden by policy. Repair any defects you do
   not intend to accept.
3. Repeat that command with `--write-baseline PATH` to record the reviewed
   findings in v3 format.
4. Review the new baseline and run the check with `--baseline PATH`. Commit
   the reviewed baseline and restore the CI gate.

## 0.13.1 — 2026-12-04

[Upgrade notes and verified publication](docs/releases/0.13.1.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **Resolve footnotes through the main document's relationship in `compare()` and
  `coverage_for()`.** Note-body fidelity (`FID005`), note-revision presence
  (`FID010`), story revision/paragraph/reference inventories (`FID012`–`FID016`)
  and `docx.fidelity.note-bodies` / `docx.fidelity.note-revisions` coverage now
  follow the main document's typed `footnotes` relationship instead of reading
  `word/footnotes.xml` by filename. A pair with a renamed footnotes part (such
  as `word/annotations.xml`) and preserved text exits `0`; wiping a footnote's
  text now reports `FID005` ERROR naming the source part and exits `1`. Broken
  or missing footnote relationships fail closed (`FID000` ERROR in CLI). Verified
  on synthetic DOCX pairs.
- **Canonical decimal footnote `w:id` comparison (`FTN001`, `FTN002`).**
  `ST_DecimalNumber` values on `<w:footnote>` and `<w:footnoteReference>` are
  compared canonically (`"01"` and `"+1"` match `"1"`), preventing false
  `FTN001` + `FTN002` pairs on zero-padded decimal IDs while still reporting
  colliding ordinary footnote definitions (`"1"` and `"01"` in one part) under
  `FTN002`. Verified on synthetic DOCX files.
- **MCP `fix`/`doctor` metadata and SARIF default rule levels.** The MCP `fix`
  tool now sets `destructiveHint: true` (since `force=True` replaces an existing
  `output` file). `doctor` reports active `policy.archive` limits in both
  `ooxml-integrity mcp` and `ooxml-integrity doctor` (`--config` /
  `--no-config`). SARIF `RULE_METADATA` aligns `defaultConfiguration.level` with
  emitted severities for `CMT001` (`error`), `CMT002` (`error`), `PPT004`
  (`warning`) and `PPT007` (`note`).
- **Bound presentation font downloads in the browser demo.** Presentation font
  downloads in `demo/worker.js` abort after 30 seconds via `AbortController`
  without terminating the Pyodide worker, so a never-completing TTF response
  unlocks `.docx` checks and allows `Doctor` and `.pptx` checks to retry in the
  same tab. Verified in Chromium.
- **GitHub Marketplace Action description length.** Shorten the top-level
  `description` in `action.yml` below GitHub Marketplace's 125-character limit
  and enforce that limit in `tests/test_action_contract.py`.

## 0.13.0 — 2026-12-03

[Upgrade notes and verified publication](docs/releases/0.13.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- The browser demo can check a DOCX or compare two DOCX files as soon as
  Python is ready. The first PPTX check or Doctor request downloads the
  presentation fonts. A failed font download can be retried in the same
  tab, and DOCX checks still work. Verified in Chromium on the bundled
  examples with their usual findings and exit codes.
- **Match overlapping tracked edits to separate comment bodies.** When a
  revised comment ends up with another comment's original text, comparison
  can now account for both. If the resulting `FID004` was the only error,
  the default check now exits with `0`. Remove any expectation that required
  the former loss. Footnotes and endnotes use the same matching rule.
  The overlapping comment edits were verified on synthetic documents.
- **Keep tracked header and footer edits in their own slots.** A footer
  could previously conceal the loss of a header with matching revision
  history. Comparison now checks each kind and variant separately, so such
  a document can report `FID007` and exit with `1` at the default threshold.
  Restore the affected header or footer, or declare its intentional change
  with a scoped expectation. This case was verified on synthetic documents.
- **Detect two review comments that exchanged their selections.** With
  `--against`, an exchange in unchanged main-document paragraphs now gives
  one `FID017` ERROR. If this is the only defect, the default check changes
  from exit `0` to `1`. Restore the comments to their intended passages or
  record the intentional exchange in a baseline. The swap was verified on
  synthetic DOCX pairs, including a contract opened in LibreOffice.
- **Check footnote references in the primary branch of AlternateContent.**
  If a footnote's last reference survives only in the fallback, `check`
  now reports `FTN002` ERROR and exits `1` at the default threshold.
  Restore the reference in the primary branch. A stale ID confined to
  the fallback no longer triggers `FTN001`, and coverage counts only
  primary references. Verified only on synthetic documents.
- **Follow the main document's footnotes relationship.** Losing this
  relationship now gives `FTN001` for each active reference, even if
  `word/footnotes.xml` still exists. A previously clean document now exits
  `1` at the default threshold. Restore the relationship to the intended
  part. A correctly linked, renamed part now passes if unresolved references
  were its only errors. An ambiguous or unreadable relationship or target
  gives `FTN003` ERROR and skipped footnote coverage. Repair the target or
  relationship before rerunning, including with `--introduced`. Verified
  on synthetic DOCX files.
- **SARIF rule descriptions and deterministic default levels.** Each rule in
  `runs[].tool.driver.rules` now carries a human-readable `shortDescription`,
  `helpUri` pointing to `docs/rules.md`, and a canonical `defaultConfiguration`
  level that no longer depends on which finding instance appeared first.
  Individual `results[].level` entries continue to reflect post-policy severity.
- **Explicit SpreadsheetML diagnostic and broader Office report-overwrite guard.**
  Checking an `.xlsx`/`.xlsm` workbook now states directly in `PKG006` (and in
  skipped `--coverage` and `FID000` messages) that SpreadsheetML is not
  supported and only `.docx` and `.pptx` are checked. Report-writing flags
  (`--sarif`, `--json-out`, `--write-baseline`) also refuse to overwrite
  existing `.xlsx`, `.xlsm`, `.xltx`, `.xltm`, `.docm`, `.dotx`, `.dotm`,
  `.pptm`, `.potm` and `.ppsm` files.
- **PyPI classifier.** `pyproject.toml` lists `Development Status :: 4 - Beta`.
- **`fix` and `doctor` tools in `ooxml-integrity mcp`, plus `[pptx]` guidance.**
  Agents connected over MCP can now call `fix` to write a verified repaired
  copy of a `.docx` (`CMT005` orphaned replies, `REV001` duplicate revision
  ids, `PKG010` related Override content types — never in place) and `doctor`
  to inspect runtime capabilities and `.pptx` font availability, with explicit
  `ooxml-integrity[pptx]` / `uvx` guidance when `fonttools` is absent.

## 0.12.0 — 2026-12-02

[Upgrade notes and verified publication](docs/releases/0.12.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **Evidence:** the [post-release recheck](evidence/review-history-recheck/README.md)
  adds docx-cli 0.29.0. Every verdict is 0.28.0's: 10 of 56 outputs are
  damaged, and the whole-note tracked edit (K7n) and the header edit that
  `--track` applies directly (K7h) are unchanged. No output is byte for byte
  0.28.0's: a new tracked change on S2 no longer takes the id of a header
  revision, which no oracle fact and no checker rule records; new comments are
  registered in the comment sidecars (docx-cli#33); S1's comments get random
  paragraph ids; S2's comment parts are kept as the source has them. The
  recheck records ids shared across parts as a new probe. Checker 0.11.0
  scores the earlier captures as 0.8.4 did. The
  [fix record](evidence/fix-repairs/README.md) scans the new captures; no
  entry changes.
- **Incompatible change: `fonttools` is now in the optional `[pptx]` extra.**
  `pip install ooxml-integrity` installs only `lxml` (plus `tomli` on Python
  3.10 and older) for `.docx` checks. Checking a `.pptx` deck without `[pptx]`
  now reports `PPT000` ERROR (text measurement unavailable; package and
  geometry checks still run) and exits `1` at the default threshold. Install
  `pip install "ooxml-integrity[pptx]"` wherever `.pptx` decks are checked.
  The GitHub Action (`action.yml`) installs `[pptx]` automatically, the
  pre-commit hook (`.pre-commit-hooks.yaml`) adds `fonttools>=4.40`, and the
  browser demo already loads `fonttools` from Pyodide.
- **`doctor` reports `ready` (exit `0`) when optional `fonttools` is absent.**
  Without `[pptx]`, `doctor` records `runtime.fonttools` as `unavailable`,
  `pptx.font-metrics` with status `optional-missing` and confidence
  `unavailable`, overall status `ready`, and exits `0` so DOCX-only
  environments are not flagged as broken. When `fonttools` is installed but no
  usable system fonts are found, `doctor` still reports overall status
  `degraded` with `pptx.font-metrics` status `unavailable` (exit `1`).
- **Slimmer PyPI source distribution (`sdist`).** The `sdist` excludes the
  repository-only `evidence/` and `research/` directories while keeping the
  package, core tests, `corpus/`, `runs/`, `docs/` and integration metadata.
  Tests that require `research/` or `evidence/` are not collected (or are
  skipped) when running from an unpacked `sdist`; the full test suite runs
  only from a Git checkout.
- **Single-pass `LoadedPackage` and in-memory `PackageSource` inputs.**
  `LoadedPackage.open()`, `check()`, `compare()`, `coverage_for()`,
  `introduced()` and `check_pptx()` now accept `bytes`, `bytearray`,
  `memoryview` (enforcing `ArchiveLimits` on `nbytes`, including multibyte
  formats), seekable binary streams and pre-opened `LoadedPackage` objects.
  CLI and MCP runs open each checked document and `--against` source once
  instead of re-reading the ZIP across check, fidelity, coverage and
  `--introduced`. Binary media members are stream-verified in 64 KiB chunks
  for ZIP budgets and CRC integrity without retaining their raw bytes in
  memory unless `include_media=True` is requested (calling
  `LoadedPackage.open(pkg, include_media=True)` on an in-memory package that
  skipped media raises `ValueError`). Measured Python heap peak via
  `tracemalloc` — excluding native C `libxml2` tree allocations — on
  synthetic `corpus/base.docx` copies with stored media
  ([evidence](evidence/loaded-package-memory/README.md), `0.11.0` `58733a6` ->
  `2bedf23`): `cli check --against --coverage --introduced` fell from
  40.14 MiB to 2.13 MiB on a 20 MiB pair and from 20.17 MiB to 2.18 MiB across
  a 5×10 MiB batch against a 10 MiB source (standalone `compare()`: 0.14 MiB
  vs 0.15 MiB).
- **Unified `runner.py`, public `verify()` API, and single-pass `--json-out`.**
  `verify()` returns a frozen `VerificationReport` with `to_dict()` /
  `to_json()` / `to_text()` / `to_sarif()` / `to_cli_report()` over paths,
  `bytes`, seekable binary streams or `LoadedPackage`. `verify()`,
  `VerificationReport` and its JSON shape are provisional and may change before
  `1.0`; `VerificationReport.to_dict()` carries its own explicit schema
  identifier (`schema: "ooxml-integrity.verification-report.v1"`,
  `schema_version: 1`) so consumers can distinguish it unambiguously from the
  existing multi-file `check --json` envelope (`version` + `files[]`,
  unchanged). `check --json-out PATH` writes the JSON report to disk without
  replacing human stdout and applies the same destination safety checks as
  `--sarif`; OS errors while inspecting or writing `--sarif` or `--json-out`
  exit `2` without a traceback, and if `--sarif` and `--json-out` resolve to
  one file on the file system (including two new names that alias on a
  case-insensitive or Unicode-normalizing volume), the CLI and Action refuse
  to overwrite the first report with the second and exit `2` (in the Action,
  `.github/publish_json_report.py` exits `1` and the `action.yml` step reports
  that failure as exit `2`), leaving the completed `--sarif` report intact
  when the collision is only visible once it exists. A report destination
  spelled as a directory (a trailing separator, or a final `.` or `..`) is
  refused with exit `2` and nothing is written: Windows opened the file
  before `\.`, and the Action's publisher copied a report over the file
  before `/` or `/.` on every platform. `action.yml` probes `check --help` for `--json-out`
  to run in a single pass on newer checkers and falls back to two passes when
  `version` or `source` installs an older release (`0.11.0` or earlier). `cli.py`,
  `mcp_server.py`, `anonymize.py` and `demo/bridge.py` all delegate to
  `runner.py` with no private `cli._*` imports. The one exception is the
  adapter `demo/bridge.py` had before `verify()`: it is kept, with that
  release's internal helpers, only for the `0.11.0` the demo pins, which has
  no `verify()`, and goes when the pin moves.

## 0.11.0 — 2026-11-20

[Upgrade notes and verified publication](docs/releases/0.11.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **A pre-commit hook.** `.pre-commit-hooks.yaml` lets a repository run
  `ooxml-integrity check` on the `.docx` and `.pptx` files of a commit, with
  `rev` set to 0.11.0 or later. The hook has no source to compare with, so it
  reports what one file shows on its own
  ([configuration guide](docs/configuration.md#before-a-commit)).
- **Type annotations are checked.** The package ships `py.typed`; CI now runs
  mypy over it. No check, message or exit code changes.
- **Protect documents when writing a report or baseline.** `check --sarif`
  and `check --write-baseline` exit with code `2` before overwriting an input,
  the `--against` source, or an existing `.docx`, `.pptx`, `.potx` or `.ppsx`
  file. This protects the first document in a shell-expanded glob when the
  option consumes its name as the output path.
- **Keep failed source comparisons visible.** `FID000` means the checker
  could not perform the requested `--against` comparison. Writing a baseline
  skips this finding and exits `0` on success. An ordinary check now exits
  `1` under the default policy even if an older v2 baseline recorded the
  same `FID000`. Existing v2 baselines can be used as they are.
  A `.pptx`, `.potx` or `.ppsx` deck checked with `--against` always gets
  `FID000`, because source comparison is not implemented for decks. Such a
  run now fails until `--against` is left out for decks or a config `ignore`
  with a reason accepts `FID000`.
- **Check the requested edit in the primary text of a Word text box.**
  `FID014` now reads the first branch of `mc:AlternateContent`. If only the
  fallback copy changes from “30 days” to “60 days”, an expectation requiring
  that edit now fails with `EXP001` (exit `1`). Apply the edit to the primary
  text as well. Paragraph numbers after a fallback copy can shift. Review
  expectations that name a paragraph by number and baselines for affected
  documents.
- **Fix a false `PPT006` on Two Content slides.** When both columns inherit
  their geometry from the layout, the checker now uses each column's
  placeholder index. It previously placed both columns in the left rectangle.
  Decks whose only error was this overlap now pass the default gate. Remove
  any required expectation for the former overlap to avoid an unmet
  expectation. This inheritance case was verified only on synthetic slides.
- **Use the project's failure threshold in the GitHub Action.** With the
  `fail-on` input omitted, projects configured to fail on warnings or info
  now fail CI whenever a finding reaches that threshold. Set the Action input
  to `error` to keep the previous threshold. A failed report write also fails
  the step on an otherwise clean run. Give JSON and SARIF separate, writable
  file paths. The Action's Bash step was checked locally with the
  [benchmark DOCX that reports `TXT002`](evidence/review-history-benchmark/captures/docx-cli-1/K1-S1-plain.docx)
  and an unwritable report destination.
- **Protect input documents when the GitHub Action publishes JSON.** A workflow
  whose `json-report` points to a checked document or its `against` source,
  directly or through a symbolic or hard link, now exits with code `2` and
  preserves the document. Set `json-report` to a separate file, such as
  `check-results.json`. Verified with the Action's Bash step on temporary
  copies of the synthetic `corpus/base.docx` fixture.
- **Check comment anchors in the primary version of a Word text box.** When a
  comment range in `mc:Choice` has a reference only in `mc:Fallback`, `check`
  reports `CMT003` and exits `1` at the default threshold. It also reports
  `CMT005` if the comment has no reference in any checked story. Restore the
  matching `w:commentReference` in the primary text. A document whose only
  error was a reference to an unknown comment ID in the fallback now passes.
  This behavior was verified only on synthetic documents.
- **Align Word coverage counts with `check`.** Coverage counts comment
  references in the primary copy of a text box. It counts comment and
  footnote definitions only when they are direct children of their respective
  part roots. Verified on synthetic documents.
- **Skip reply anchors that require editing both copies of a text box.**
  When a reply's thread has markers inside `mc:AlternateContent`, `fix`
  reports the reason for skipping that reply and continues with other
  repairs. If another repair succeeds and the copy passes verification,
  `fix` writes it and exits `0`. Restore the skipped anchor in both copies
  of the text box. Verified on synthetic text boxes.
- **Preserve the files a check reads when writing reports.** The CLI and
  GitHub Action exit `2` if a report would overwrite the input baseline or
  the loaded config. Action reports also protect existing `.docx`, `.pptx`,
  `.potx` and `.ppsx` files outside the checked inputs. Give each report a
  separate path. To refresh a baseline, `--write-baseline` can still use
  the same path as `--baseline`. Verified with copies of synthetic corpus
  documents through the CLI and the Action's Bash step.
- **Restore reply anchors when a fallback contains a copy of the comment.**
  Like `check`, `fix` reads only direct `w:comment` children of
  `w:comments`. If a copy in `mc:Fallback` was the only reason for refusal,
  `fix` now writes the verified repair and exits `0`. Two direct definitions
  with the same reply ID still prevent that repair. Verified on synthetic
  variants of a captured DOCX.
- **Report an unreferenced ordinary footnote with ID zero.** `check` now
  reports `FTN002` ERROR and exits `1` at the default threshold when the
  footnote has lost its last reference. Restore its reference in the text.
  Typed separators still pass. The ordinary footnote with ID zero was
  verified only on synthetic documents.
- **Preserve files with multiple hard links when writing reports.** The CLI
  and GitHub Action exit `2` if a report destination has another hard link,
  including when refreshing a baseline under its own name. The Action checks
  both destinations before publishing either report. Choose a fresh output
  path or update a baseline that has only one hard link. Verified with a
  synthetic DOCX and a JSON baseline through the CLI and the Action's Bash step.
- **Compare both representations of a Word text box separately.** With
  `check --against`, moving a comment reference from the first branch of
  `mc:AlternateContent` into `mc:Fallback` now produces `FID001` ERROR.
  Main-document text loss uses the existing volume threshold in each
  representation. Loss confined to the backup produces a warning, so it
  passes the default gate and fails with `--fail-on warn`. Restore the
  missing content in the affected branch. Review baseline entries that
  previously accepted losses counted across both copies. Verified only
  on synthetic documents and synthetic variants of captured documents.

## 0.10.0 — 2026-11-10

[Upgrade notes and verified publication](docs/releases/0.10.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **`--introduced`: fail only on what the edit added.** `check --against`
  reported every finding of the edited copy, including those its source
  already had, so an edit of a document that arrived with an orphaned comment
  failed for damage it did not do. A baseline cannot cover that when every run
  brings another document, and a project that depends on the checker wrote
  this filter around it. With `--introduced` the source is checked too, and a finding it
  already has, same code, part and message, counted, is suppressed with the
  reason `already in the source (--introduced)`. Positions are not compared,
  since an inserted paragraph moves every later XPath. Lost content (`FID`), a
  check that did not complete and every finding that says part of a file was
  not checked are never set aside. Without `--against` it is a usage error.
  The same is `introduced()` in Python, `"introduced": true` on the MCP
  `compare` tool and `introduced: "true"` in the Action. The JSON report gains
  an optional top-level `introduced: true`. Without the flag nothing changes.
  [What counts as the same finding, and what it cannot tell](docs/configuration.md#defects-the-source-already-had).
- **`CMT007` (ERROR): a comment marked more than once.** A second
  `commentRangeStart`, `commentRangeEnd` or `commentReference` for one comment
  id in a story. Every start still had an end and a reference, so `CMT001` to
  `CMT003` passed such a file, and against its source it was only `FID002` INFO
  (`comment anchors: 1 -> 2`). The closed python-docx
  [PR #1605](https://github.com/python-openxml/python-docx/pull/1605) writes it
  when `Paragraph.text` is set on the first paragraph of a comment that spans
  two: the end and the reference again, while the second paragraph keeps its
  own. Markers in a later branch of `mc:AlternateContent`, where Word repeats
  a text box for older readers, are copies and do not count. With
  `--introduced` a repeat the source already had is set aside; one the edit
  added, or a count it raised, is reported. None of 1,903 public Word files
  and no file in this repository has one; such a file was not opened in Word.
- **Metadata for MCP catalogs.** The MCP server could be found only by reading
  this repository. `server.json` now describes it in the MCP Registry format
  as `io.github.Dmitry-Kov/ooxml-integrity`: the PyPI package, started with
  the argument `mcp`, over stdio. The README carries the `mcp-name:` line the
  registry looks for in the README published on PyPI, as an HTML comment, so
  this is the first version that can be listed; 0.9.0 and earlier cannot. A
  test fails when `server.json` and the package version differ. The server
  itself is unchanged. [Catalogs](docs/mcp.md#catalogs).
- **Bookmarks and fields against a source: `FID015`, `FID016`.** "See clause
  4.2" is a `REF` field pointing at a bookmark, a table of contents is a `TOC`
  field, a page number is a `PAGE` field. An edit that rebuilt a paragraph
  dropped them and `check --against` reported nothing, since it counted
  neither. `FID015` reports a bookmark of the source that is gone: ERROR when
  a `REF`, `PAGEREF` or `NOTEREF` field of the edited file still points at it,
  where Word prints "Error! Reference source not found." when fields update;
  WARN when only an internal link does, or nothing does; nothing for a hidden
  bookmark such as `_GoBack` that nothing points at. `FID016` reports lost
  fields per story and kind: ERROR for a lost `REF`, `PAGEREF` or `NOTEREF`
  and when none of a kind is left, else WARN. A field is its kind and the
  bookmark it points at. Switches are not compared, because LibreOffice
  rewrites them on every save, and a field inside another field's result,
  such as the `PAGEREF` of each entry of a table of contents, is not counted.
  `FID001`/`FID002` also count endnote references (ERROR when lost) and
  section breaks (WARN). A comparison that passed can now fail. On the public
  corpora the new findings report none of 1,841 files against themselves and
  none of 1,816 python-docx saves, 188 of 278 files after `paragraph.text` was
  assigned where a field or bookmark stood (the other 90 lost nothing the
  rules compare), and 38 of 385 LibreOffice saves, each for a field, bookmark
  or section break the save did change. No save by Word of a document with
  fields was measured.
  [Scope, corpus run and limits](evidence/docx-references/README.md).

## 0.9.0 — 2026-11-02

[Upgrade notes and verified publication](docs/releases/0.9.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **The package rules run on `.pptx` decks.** `check_pptx` read only what
  its layout checks need, so a deck without `[Content_Types].xml` or
  `_rels/.rels`, with a declaration written twice or a relationship to
  nothing, was reported clean. `XML001`, `PKG003`–`PKG005`, `PKG011`,
  `PKG012`, `REL001`, `REL002` and `REL004` now run on decks, each message
  saying what PowerPoint does. PowerPoint for Mac refused a deck with each
  defect Word refuses, and opened those Word opens; a picture whose
  relationship is broken it shows as one it can't display, and a missing
  thumbnail or SmartArt drawing it does without, so that is a `REL002` WARN
  ([evidence](evidence/pptx-package-rules/README.md)). `PKG006`, `PKG009`,
  `PKG010` and `REL003` are Word's and do not run on decks. Of 610 public
  decks, 5 get an ERROR, each of which PowerPoint refused, and 17 a WARN;
  coverage reports `pptx.package-integrity` as `checked`.
- **A namespace name that is not a URI is not malformed XML.** SharePoint
  writes `xmlns:ns3="$ListId:Shared Documents;"` into custom XML parts, and
  libxml2 2.14 reports it at error level, so `XML001` called such a part not
  well-formed (ERROR). Word and PowerPoint for Mac open such packages without a
  prompt ([evidence](evidence/xml-namespace-names/README.md)). A part whose
  parse reports nothing else is now read; any other error still fails it. No
  file of the public corpora or this repository changes: no DOCX has such a
  part.
- **Evidence:** PowerPoint for Mac drew the boxes without room of the
  [thin-box fixture](docs/pptx-thin-boxes.md) as 0.8.4 reports them, as
  LibreOffice did, and its placement follows the OOXML rule that moves
  insets that meet. The fixture's tests check the model against both renderers.
- **Evidence:** the [post-release recheck](evidence/review-history-recheck/README.md)
  adds docx-cli 0.28.0. Its fix for docx-cli#22, reported from the recheck,
  makes the untracked edit next to another reviewer's nested deletion change
  the requested words: 10 of 56 outputs are damaged (0.27.0: 12), and every
  other output has 0.27.0's facts. The
  [fix record](evidence/fix-repairs/README.md) scans the new captures; no
  entry changes.

## 0.8.4 — 2026-10-25

[Upgrade notes and verified publication](docs/releases/0.8.4.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **A `.pptx` text box no taller than its insets is reported.** It leaves no
  room for text, and the overflow ratio of such a box was taken as 0, so text
  in it was never reported while a box 0.8pt taller was. Text taller than the
  shape itself is now `PPT001` ERROR; text no taller than the shape is a WARN,
  because OOXML moves insets that meet, and where such text is drawn depends
  on the renderer. LibreOffice drew the text of every box without room outside
  it ([evidence](docs/pptx-thin-boxes.md)). Of 605 public decks, three
  LibreOffice inset tests gain 70 WARN and one deck 2 ERROR.
- **An `Override` covers its part in any letters.** `PKG005` and `PKG010`
  compared an `Override`'s part name with the part's exactly, so without an
  `xml` `Default` an `Override` for `/WORD/COMMENTS.XML` left
  `word/comments.xml` "not covered" (`PKG005` ERROR), which Word opens, and a
  wrong type on such an `Override` was reported as `PKG005` instead of
  `PKG010`, which `fix` repairs. Names are now compared without regard to
  case, as OPC and Word do, and not unescaped: Word refuses an `Override` that
  escapes an unreserved character ([Word check](evidence/docx-case-overrides/README.md)).
  No public file changes.
- **`PPT000` when part of a shape's text has no font metrics.** A run whose
  font could not be read was left out of the layout, and the shape counted as
  measured because another run was, so a fit verdict on the rest passed
  silently; coverage said only "approximate font metrics". The shape now gets
  `PPT000` ERROR naming the fonts left out, and its fit is still checked on the
  rest. A font is missing only when a found font file cannot be read, so no
  public deck changes.
- **`PKG012` (ERROR): an `Override` with an escape Word does not accept.** An
  `Override` whose `PartName` escapes an unreserved character (`%6E` for `n`),
  a slash, a backslash or a non-ASCII character, or has a `%` that starts no
  escape. Word for Mac refuses such a package even when the `Override` names a
  part the package lacks, and opens one that escapes a space, `%` or `#`
  ([Word check](evidence/docx-escaped-part-names/README.md)). Before, no rule
  reported it. No public file has one.

## 0.8.3 — 2026-10-24

[Upgrade notes and verified publication](docs/releases/0.8.3.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- **Empty paragraphs and empty lines in `.pptx` text take height.** An empty
  paragraph added none, so text pushed out of its box by empty paragraphs
  between bullets was reported as fitting; an empty line between breaks or
  after a trailing break was always 18pt. An empty line is now as tall as the
  mark that ends it: the paragraph's `a:endParaRPr`, inherited when absent, or
  the break's run properties. An empty paragraph keeps its spacing; there is no
  space below the last paragraph, as there was none above the first. Blank
  rows above the first line of text or below the last count only where the
  anchor moves text by them: below it for bottom-anchored text, above it for
  top-anchored text, and their difference for centred text. A placeholder
  without an anchor inherits its layout's or master's. Before, a top-anchored
  title followed by breaks was reported as overflowing when nothing was drawn
  outside its box. PowerPoint for Mac's and LibreOffice's renders of the new
  [fixture](docs/pptx-empty-lines.md) match the model in all 18 anchor
  verdicts, and in 12 heights within 1pt and 0.05pt. Of 605 public decks, 8
  change: 14 `PPT001` and 2 `PPT002` go, 8 `PPT001` and 1 `PPT002` come.
- **`PKG011` (ERROR): a content type declared twice.** A second `Default` for
  an extension or `Override` for a part name in `[Content_Types].xml`, compared
  as OPC compares them: letters without regard to case, a part name also
  unescaped. **`REL004` (ERROR): a relationship `Id` used twice** in the same
  relationship part. A script that adds a part or a relationship without
  reading what is declared writes these. Word for Mac refuses all eight
  single-change variants of a Word-saved document, also those whose second
  declaration repeats the first ([Word check](evidence/docx-opc-duplicates/README.md));
  the checker reported nothing on six of them. Over 1,903 public Word files
  neither rule fires.
- **A config, baseline or report path that cannot be used is a usage error
  (exit 2).** A config that is not valid TOML or not UTF-8, a directory given
  as a config or baseline, a `severity` that is not a table, an `ignore` or
  `expect` that is not an array of tables, a `[tool.ooxml-integrity]` that is
  not a table, a baseline that is not JSON or whose findings are not counts,
  and a `--write-baseline` or `--sarif` path that cannot be written raised a
  traceback and exited 1, the code for findings. They now name the file and
  the problem and exit 2, in `check` and in `mcp`. A baseline count must be a
  whole number of at least 0; a count written as a string was read before.

## 0.8.2 — 2026-10-24

[Upgrade notes and verified publication](docs/releases/0.8.2.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

Security fix to `anonymize`. Copies made by 0.5.0 to 0.8.1 of documents with
custom XML markup or smart tags in a firm's namespace, or with the settings
that go with them, or with a part that is not well-formed XML, keep the names
and values listed below;
[SECURITY.md](SECURITY.md#copies-made-by-050-to-081) says what to check
before sharing one.

- **Custom XML markup and smart tags.** `<w:customXml w:element="ClientName">`
  around runs, paragraphs, table rows or cells, and a smart tag in a firm's
  namespace, kept their element names, the names of their attributes
  (`w:attr w:name`) and the custom XML placeholder text, while their
  namespace URIs and attribute values were replaced. The names are now
  renamed as the same names are in the firm's custom XML data, so the markup
  still names the data's elements and attributes; an element without a
  namespace is renamed too, and the placeholder text is replaced like text.
  Office's own smart tags keep their names (`City`, `PersonName`,
  `ProductID`), and so does Exchange's contact schema,
  `urn:schemas:contacts`, which Office's person name smart tag writes: its
  URI is no longer replaced.
- **Settings for custom XML.** A smart tag type's name, namespace and
  recognizer address (`w:smartTagType`), the schema library's namespace and
  its schema and manifest locations (`sl:schema`), and the identifier of the
  transform a document is saved through (`w:saveThroughXslt`) are replaced.
  Before, the names, addresses, locations and identifier stayed, and so did
  a namespace nothing else in the package named.
- A part that is not well-formed XML loses the same names and values, and the
  namespace URIs of its custom XML markup and smart tags.
- The leak scan reads all of these: a firm's names in custom XML markup and
  smart tags word by word, that markup's values and placeholder text like
  text, and every custom namespace URI and schema location, less the scheme a
  replacement keeps. Office's smart tag names count as kept structure.
  Before, it looked there for two consecutive words of the text at most.
- **Parts that are not well-formed XML.** Such a part, which the report lists
  as read as raw text, kept values a well-formed part loses: hyperlink
  addresses on VML shapes (`href`, `o:href`), external relationship targets,
  shape names that VML repeats as ids and the references to them, numbering
  formats, custom style ids and names and their uses, the names of form
  fields, building blocks and mail merge fields, data binding paths, and the
  attached schema and the schema library's namespace and locations when no
  well-formed part named that namespace. The leak scan looked there for two
  consecutive words of the text at most. They are now replaced as in a
  well-formed part, found by their local names; a data binding path there
  that cannot be mapped is refused, as in a well-formed part. A styles part
  with a `DOCTYPE`, which stopped the run with an error, is read as raw text
  like any other.
- The leak scan reads external addresses (hyperlinks on VML shapes,
  relationship targets) word by word, less the scheme a replacement keeps,
  and so the attributes that are replaced as text wherever they occur
  (bookmark names, tooltips, document variables, form field and drawing
  names; a field instruction less its field type and switches), in any
  part. Before, it looked there for two consecutive words of the text at
  most, and not at all in a relationship's target or a form field's name.
- The [measurement](evidence/anonymize/README.md) was rerun: the same summary
  as 0.8.1's. Of 2,908 copies, ten differ: those of LibreOffice's
  `tdf168017.docx` and the Open XML SDK's `simpleSdt.docx`, which 0.8.1 left
  with a document management system's smart tag names and a custom XML
  element name, and eight of LibreOffice test documents with several XML
  files pasted into one part that is not well-formed, which kept custom
  style names, Word's default shape names and the level text of bullets
  there. Seven of those eight report fewer words of the text left; every
  other row is 0.8.1's.
- **A paragraph boundary reads as a space.** A comment, footnote or endnote
  of several paragraphs read its paragraphs joined with nothing between
  them: "First." and "Second." read "First.Second.", so an edit that
  reflowed them into one paragraph, "First. Second.", was reported as a
  lost comment or note (`FID004`–`FID006`, an error) although no word
  changed, and `FID010` skipped the note's tracked changes as changed text.
  These texts now read a paragraph boundary as whitespace, as they read a
  tab or a break, so the reflow is not reported and `FID010` compares the
  note's tracked changes; two paragraphs "Confirm this" and "figure." joined
  into "Confirm thisfigure." are a changed comment. Header and footer
  stories (`FID007`) already read their paragraphs apart, but read a text
  box's paragraphs twice, once glued to the paragraph that holds the box;
  each is now read once, on its own, so the same reflow inside a text box no
  longer changes the story. Which paragraph a word stands in is still
  reported, as `FID014` information. `fix` quotes a reply of several
  paragraphs the same way. Among 2,732 distinct DOCX files in this
  repository and the public corpora, 23 comment and footnote bodies in 8
  files and 43 header and footer parts with text boxes in 32 files read
  differently; none is in this repository's evidence, whose records are
  unchanged. A finding on such a text gets another baseline identity: see
  [compatibility](docs/compatibility.md#rule-codes-severity-and-exit-status).

## 0.8.1 — 2026-10-12

[Upgrade notes and verified publication](docs/releases/0.8.1.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

Security fixes to `anonymize`, from an external review of 0.8.0. Copies made
by 0.5.0 to 0.8.0 may hold the values listed below;
[SECURITY.md](SECURITY.md#copies-made-by-050-to-080) says what to check
before sharing one.

- **An input is never overwritten.** An output that is an input, or is linked
  to one (the same path, a symbolic or hard link), is refused before anything
  is written, with or without `--force` (exit 2), and each output is checked
  against both inputs of a pair. Before, `anonymize(["share/document.docx"],
  "share")` replaced the original with its copy, as the command did with
  `--force`; and since the originals' findings were read after the copies
  were moved into place, that run compared the copy with itself. The
  originals are now read first, and every check runs on the copies before
  they are moved.
- **Attribute values in a firm's namespace.** An attribute in a custom
  namespace is the firm's data in any part, not only in a custom XML part:
  its value is replaced like text. Before, `<w:p a:client="Acme">` had its
  namespace and name replaced and kept `Acme`. A part that is not well-formed
  XML, whose markup is kept as written, loses those values too, and the leak
  scan reports the firm's names its markup keeps.
- **Data binding paths.** The string literals of a binding's path are
  replaced the way the values they compare with are, so
  `[@name='Acme']` still selects the replaced client; before, the literal
  stayed and the path selected nothing. A step inside a predicate is renamed
  too. A path whose replacement could select other data (functions other
  than `position()`, `last()` and `not()`, ordering or arithmetic on values,
  unions, variables) is refused; one public test document, whose path
  compares element names with `name()`, is refused now. A new check
  evaluates every binding against its data in the original and in the copy:
  one that selects another number of nodes fails the run (exit 1) and is
  listed (`bindings` in the JSON report; `passed` is the exit-0 condition).
- **Namespace prefixes.** A prefix bound to a custom namespace
  (`<Acme:Contract xmlns:Acme=...>`) gets a generic name, `ns0`, `ns1`, ...,
  in its declaration, tags, attributes and markup compatibility lists (an
  ignorable namespace stays ignorable), and so does one a binding declares,
  in its mappings and its path. A prefix that already is generic is kept. A
  renamed part must parse to the same tree, or it is refused.
- The leak scan reads all of these: attribute values in custom namespaces
  word by word, prefixes, and a binding's literals, custom steps and
  prefixes. In a part that is not well-formed XML it now reads attribute
  values; since 0.5.0 it had read the attributes' names instead, so values
  such a part keeps were never reported. A step whose prefix a binding does
  not declare is renamed like the data, not kept.
- The [measurement](evidence/anonymize/README.md) was rerun, and its
  LibreOffice sample is now converted one file at a time with a time limit.
- Every text rule reads run content alike. `FID014`'s paragraphs, `FID013`'s
  replacements and the header, footer, comment and note texts of
  `FID004`–`FID007` and `FID010` read a non-breaking hyphen
  (`w:noBreakHyphen`) as `-`, a soft hyphen as nothing, a symbol (`w:sym`) as
  its character code and an absolute position tab (`w:ptab`) as a tab, and
  tabs and breaks as whitespace. 0.8.0's `FID014` did not report `non`,
  a non-breaking hyphen and `compete obligation` becoming
  `noncompete obligation`; it now does. `FID009` and `FID011` still read only
  runs of plain text and skip, with a reason, a revision holding anything else.
- `FID013` separates words at a tab or a break inside a tracked replacement:
  `one<TAB>two<TAB>three<TAB>four<TAB>old` replaced by the same with `new` was
  read as one changed word and not reported; it is now, with four unchanged
  words and one changed. A tab or a break between a deletion and an insertion
  separates them, as other text does. `deleted` and `inserted` keep a tab or a
  break as `\t` or `\n`.
- No recorded evidence changes: none of the 1,470 DOCX in this repository
  holds a hyphen, symbol or absolute tab element, or a tab or break inside a
  tracked change, and the DOCX beta, comment-story, revision-text and
  review-history recheck gates, the benchmark expectations and the anonymize
  measurement report the same findings as 0.8.0. A baseline entry for a finding whose text holds one
  of these elements (`FID004`–`FID007`, `FID010`, `FID013`, `FID014` hash their
  texts) no longer absorbs it; regenerate it after reviewing the finding.
- `ignore` and `expect` path globs match segment by segment: `**` as a whole
  segment matches any number of segments, every other segment exactly one.
  0.8.0 matched a pattern with `**` against the whole path, so
  `out/**/accepted/*.docx` also covered `out/a/accepted/nested/file.docx` and
  `**/final.docx` covered `draft-final.docx`; it also dropped a leading `.`
  (`hidden/*.docx` covered `.hidden/a.docx`). Such patterns now cover fewer
  files: a finding an over-broad `ignore` hid can appear and fail the run, and
  an `expect` entry no longer marks findings expected, or raises `EXP001`,
  outside its pattern. Backslashes count as separators on every platform
  ([configuration](docs/configuration.md#adopting-it-in-a-repository-that-already-has-findings)).
- The `FID014` expectation recipe names the paragraph the edit was asked to
  change (`before`), the text it was asked to produce (`after`) and
  `change = "changed"`: `after` alone also accepted an edit of another
  paragraph that produced that text. The guide explains what the match cannot
  tell (repeated paragraphs, paragraph numbers, other changes) and how raising
  `FID014`'s severity fails on unrequested paragraph changes
  ([configuration](docs/configuration.md#changes-the-edit-was-asked-to-make)).
  The review-history benchmark's fourth reading declares the same keys; its
  [results](evidence/review-history-benchmark/expectations/README.md#fourth-reading-the-text-the-edit-was-asked-to-produce)
  are unchanged, row for row (69 of 69 damaged outputs caught, 12 of 537
  correct outputs flagged), and their `checker` label no longer says 0.7.0.
- `fix` refuses two repairs whose result is not unique. 0.8.0 made them, and
  its re-check passed the wrong result (found by an external audit, on
  synthetic changes of repository files):
  - anchor-replies, when anything but comment marks lies between the end of
    the parent's range and the end of the thread's last reference run, such
    as text after the reference in that run. The reply's range would cover it
    and its parent's would not. The re-check now also reads both ranges from
    the written copy, apart from the repair, and fails unless the reply's
    covers what its parent's covers.
  - content-type, when the part's root element is not the one its
    relationship type's parts have (a table next to `PKG010`'s, in
    `content_types.ROOTS`). 0.8.0 declared a styles part related as
    `settings` a settings part; which side is wrong is not unique.
- `fix` without `--force` never replaces a file that appears at the output
  while it runs. Where hard links are not supported, 0.8.0 checked that the
  output did not exist and then renamed over it; it now creates the output
  exclusively (`O_CREAT | O_EXCL`), copies the verified bytes into it and
  removes it if the copy fails ([guarantees](docs/fix.md#what-it-guarantees)).
- No repository file's `fix` result changes: the
  [record](evidence/fix-repairs/README.md)'s 55 entries are the same.

## 0.8.0 — 2026-10-11

[Upgrade notes and verified publication](docs/releases/0.8.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `FID014` (INFO): a paragraph whose text the edit changed, added or removed,
  with its text before and after, read with tracked changes accepted and
  rejected, whitespace normalised; empty paragraphs are left out and a header
  or footer story is read as the distinct texts its slots show. An
  expectation can now require the text an edit was asked to produce
  ([configuration](docs/configuration.md#changes-the-edit-was-asked-to-make)).
  In the review-history benchmark, expecting each replacement's text catches
  the two damaged outputs nothing reported, docx-cli's plain edit of the
  wrong span inside another reviewer's pending insertion: 69 of 69 damaged
  outputs, with flagged correct outputs still 12 of 537, and 12 more outputs
  of tools that reported success without making the edit
  ([analysis](evidence/review-history-benchmark/expectations/README.md#fourth-reading-the-text-the-edit-was-asked-to-produce)).
  The saved-output gate declares it as an addition, like `FID012`, and the
  anonymize measurement still reproduces every finding on every copy.
- README: the Codex issue on the content type and the unanchored reply.
- Post-release [recheck](evidence/review-history-recheck/README.md) of two
  benchmark tools, kept outside the frozen evaluation: docx-cli 0.27.0
  damages 12 of 56 outputs (0.26.0: 38). Its fixes for the two issues reported
  from the benchmark removed the literal `&#8226;` bullets and the tracked edit
  credited to another author inside that author's insertion; an untracked edit
  next to a nested deletion still changes the wrong words, and a tracked note
  edit still rewrites the whole note. adeu 3.0.7's outputs have 3.0.6's facts.
  The [fix record](evidence/fix-repairs/README.md) covers the new captures:
  `fix` renumbers the repeated revision id in adeu 3.0.7's four `K4` outputs
  (55 files, 33 repaired), with the oracle's verdict unchanged.
- The record of the Word for Mac check behind `fix`'s evidence is published
  ([word-check](evidence/fix-repairs/word-check/README.md)): the protocol
  written before the first file was opened, Word's prompts, comments and
  revisions per file, the 102 accept/reject actions, the thread placement
  and the automation. `fix` writes 12 of those 18 repaired copies byte for
  byte, so they can be rebuilt; the screenshots stay unpublished.

## 0.7.0 — 2026-10-11

[Upgrade notes and verified publication](docs/releases/0.7.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `ooxml-integrity fix IN -o OUT`: a repaired copy of a `.docx`, with only the
  three [repairs](docs/fix.md) whose result is unique.
  - **anchor-replies** (`CMT005`): a reply whose parent comment is anchored
    gets its parent's range, in the order Word writes a thread.
  - **renumber-revisions** (`REV001`): every repeated revision id after the
    first gets a fresh id.
  - **content-type** (`PKG010`): a related part's `Override` in
    `[Content_Types].xml` gets the content type its relationship type
    requires; only that value changes. A part typed only by a `Default` is
    refused, because changing the `Default` would retype other parts. On the
    five Codex K5-S1 outputs, which Word for Mac refused, it runs with
    anchor-replies; from codex-2 `fix` writes the copy Word opened, byte for
    byte.
  - **Never content.** Lost content is never restored or invented. Every
    finding not repaired is listed with the reason.
  - **Never in place.** The copy is written to a temporary file, checked again
    with `check` and `compare` (and against `--against SOURCE`), and only then
    renamed.
  - **Byte-preserving.** Only the repaired bytes of a part change, and every
    other ZIP member is copied as stored.
  - **Exit codes:** `0` repaired and verified; `1` nothing written, because
    nothing could be repaired; `2` usage error or a package fix does not
    rewrite; `3` the re-check failed.
  - **JSON:** `--json` has no schema version yet.
  - **Evidence:** on the repository's 51 DOCX with one of the three
    findings, 29 were repaired and 22 refused with their reasons
    ([evidence](evidence/fix-repairs/README.md)). Of the 17 repository copies
    that Word for Mac 16.113.4 and LibreOffice 25.8.4.2 were given in the
    fixability survey, `fix` writes 12 byte for byte. The other five are the
    Codex K5-S1 copies Word refused, which lacked the content-type repair.

- `PKG010` (ERROR): a part the main document relates is declared with another
  content type than its relationship type requires, such as a `commentsExtended`
  part declared `application/vnd.ms-word.commentsExtended+xml`. Codex wrote
  this in all five of its K5-S1 outputs in the review-history benchmark. Word
  for Mac refuses those files as unreadable and opens them with only that type
  corrected ([Word check](evidence/review-history-benchmark/word-check-content-type/README.md)).
  No earlier rule reported it, and the frozen oracle counts them as correct.
  Fifteen relationship types are read, from a document main part only;
  templates, macro-enabled documents and Strict are not. Across 3,283 files in
  this repository and the public corpora it fires on these five only; every
  other finding is unchanged ([run](evidence/docx-content-types/README.md)).
  The new coverage item `package.related-content-types` says when the main part
  was not read.

- `ooxml-integrity mcp` reads its config once, when it starts, instead of on
  every call. The client starts the server before the agent edits anything, so
  a config the agent writes or edits afterwards, such as an `[[ignore]]` for
  the finding it caused, is no longer applied; the verdict says the config
  changed since the server started. The verdict names the findings a config
  suppressed and the file (`1 finding(s) suppressed by config
  .ooxml-integrity.toml: CMT005`), where it gave only a count. The
  [guide](docs/mcp.md) says how to run a check the agent cannot influence
  (`--config` outside the repository, or `--no-config`) and that a path is not
  confined to the project.
- The package ships `py.typed`, so type checkers read its annotations.
- CI also runs on Windows with Python 3.9 and 3.14. CPython 3.14 for Windows
  deflates with zlib-ng, which writes other bytes than the zlib the fixtures
  were built with, so the three tests that rebuild fixtures byte for byte and
  CI's byte-identity check of the rebuilt fixtures skip there and nowhere else. Dependabot also proposes the browser tests'
  Playwright update and runtime dependency ranges a new release falls outside.

## 0.6.0 — 2026-10-10

[Upgrade notes and verified publication](docs/releases/0.6.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `ooxml-integrity mcp`: a local [MCP server](docs/mcp.md) on stdin and
  stdout, so an agent can check a document it edited before returning it. Two
  tools: `check(path)`, which is `check PATH --json --coverage`, and
  `compare(source, edited)`, which adds `--against SOURCE` and takes the
  changes the edit was asked to make as `expect` entries. Each returns the
  CLI's JSON report and a one-line verdict that says `clean` only when
  coverage has no estimated, skipped or unsupported item. Only local files
  are read; URLs and network paths are rejected. The config is the CLI's, set
  when the server starts; a call cannot turn a rule off. No new dependency:
  the protocol subset is implemented in the package. The guide has the
  configuration for Claude Code, Codex and OpenCode.

## 0.5.3 — 2026-10-09

[Upgrade notes and verified publication](docs/releases/0.5.3.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- The source distribution's tests pass. Its include list matched `demo/README.md`
  and `runs/README.md` as well as the top-level README, so an unpacked sdist had
  those directories with nothing else in them, and the tests that skip without
  the demo ran and failed; the agent run fixtures were missing. The list is
  anchored at the root, `runs/`, `action.yml` and `.github/` are shipped, the
  demo is not, and CI runs the suite from the built sdist.
- The README's opening no longer names a version. It named the release the
  demo pinned, which changes only after publication, so each release's PyPI
  page announced the one before it.
- [`--expect`](docs/configuration.md) documents the `extra` keys and values of
  every fidelity finding.
- The [results page](https://dmitry-kov.github.io/ooxml-integrity/benchmark/)
  states what 0.4.8 and 0.4.9 did from the expectations analysis run with those
  published wheels, no longer from this checkout's run without later rules.
  Every attempt gives the same codes, so its numbers stay.

## 0.5.2 — 2026-10-09

[Upgrade notes and verified publication](docs/releases/0.5.2.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `anonymize` replaces a firm's own schema names: the namespace URIs and the
  element and attribute names of custom XML data and SharePoint columns, the
  same way in the data, its properties and the data binding paths, which
  still resolve. Before, a bank's template kept `http://schemas.<bank>/...`
  and names such as `ClientName`. Field instructions keep their field type and
  switches and lose their arguments; a made-up field type made LibreOffice
  refuse one copy. Numbering formats lose their words and keep `%1`. The leak
  scan also reads part names and custom names. Every finding of the 1,062
  labelled pairs and 1,848 public documents is still reproduced, with no leak
  report; 75 public documents use custom namespaces.
  [SECURITY.md](SECURITY.md#anonymized-copies) says what the copies keep and
  how to report a leak.

## 0.5.1 — 2026-10-08

[Upgrade notes and verified publication](docs/releases/0.5.1.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `FID013` (WARN): a tracked replacement the edit added that deletes and
  inserts again more unchanged words than it changes, at least four, counting
  the words the two texts share at their start and end. A reviewer sees the
  unchanged words struck through and added again under the editor's name; no
  other rule reported it, since nothing is lost. In the review-history
  benchmark docx-cli edits a footnote this way: the damaged outputs caught
  rise to 61 of 69 without expectations and to 67 with them. It fires on no
  correct output and on no other of the 1,051 labelled pairs compared; a real
  agent's sentence rewrite that keeps its first four words is not reported.
  [Scope](docs/review-edit-warnings.md#fid013-a-tracked-replacement-wider-than-the-change).

## 0.5.0 — 2026-10-06

[Upgrade notes and verified publication](docs/releases/0.5.0.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `ooxml-integrity anonymize SOURCE [EDITED] -o DIR`: copies of a document or
  a pair with the content replaced and the structure kept, so a defect can be
  shared. Each word becomes a random word of the same length and character
  classes, the same in both files; authors become `Author 1`, ...; dates move
  by one offset; properties, external addresses, custom names and custom XML
  are replaced; pictures become 1x1 placeholders and embedded objects empty.
  The checks then run on the originals and the copies, and a leak scan looks
  for words of the original text; the report says whether every finding was
  reproduced and holds no text itself. `.docx` only. [Details](docs/anonymize.md),
  [measurement](evidence/anonymize/README.md).
- The GitHub Action sets up Python with `actions/setup-python` v7 instead of
  v5. It runs on Node 24: a self-hosted runner needs runner v2.327.1 or later;
  GitHub-hosted runners already have it.

## 0.4.9 — 2026-10-04

[Upgrade notes and verified publication](docs/releases/0.4.9.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `FID012` (INFO): the tracked changes an edit added, per story (the body, each
  header/footer slot, footnotes, endnotes), kind and author. A revision is new
  when its story had none of the same kind, author and date in the source, so
  splitting an existing one adds nothing. A correct tracked edit loses nothing,
  so until now nothing distinguished it from the same tracked edit made in the
  wrong place: in the review-history benchmark docxengine edited the document
  title instead of the requested header, with tracked changes, and passed. An
  expectation on `FID012` for `header/default` now fails it with `EXP001`.
  The saved-output gate declares the 80 `FID012` findings it now sees on stored
  editor outputs; every recorded finding still matches.
- Support matrix: two limits measured on the public corpora. Styles,
  numbering, notes and comments parts are still read under their conventional
  names; none of 1,851 readable DOCX files names them otherwise. Constructs
  inside notes are not compared with the source; three or four of 582 files
  with footnotes hold any, and none holds a comment anchor.

## 0.4.8 — 2026-10-03

[Upgrade notes and verified publication](docs/releases/0.4.8.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- Expected changes: `--expect CODE:key=value,...`, `[[expect]]` in the config
  and `expect()` in Python declare a finding the edit was asked to cause, such as
  `FID001` for accepting a named revision or `FID007` for an untracked header
  rewrite. A matching finding is listed as expected and does not fail the run;
  an expectation that matches nothing is a new `EXP001` error, because the
  requested change did not happen. Re-reading the review-history benchmark with
  expectations derived from each task's declaration: of 537 correct outputs,
  130 were flagged and 12 still are (all true reports outside the oracle's
  scope: unanchored replies, a repeated revision id, an undefined style); of 69
  damaged outputs, 59 were caught and 63 are - the 4 added are tools that edited
  the document title instead of the requested header. [Expected changes](docs/configuration.md#changes-the-edit-was-asked-to-make),
  [analysis](evidence/review-history-benchmark/expectations/README.md).
- Research: a [results page](https://dmitry-kov.github.io/ooxml-integrity/benchmark/)
  for the review-history benchmark, deployed with the demo and generated from the
  committed evaluation by `research/build_benchmark_page.py`.

## 0.4.7 — 2026-10-02

[Upgrade notes and verified publication](docs/releases/0.4.7.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `INT001` (a check raised) is an ERROR instead of a WARN. A check that crashed
  used to pass the default error gate with exit 0, and `--coverage` still
  reported its surface as `checked`; a deliberately raising styles check
  reproduced both. The finding now names the check and the exception type
  (`extra.check`, `extra.exception`), that check's coverage items are `skipped`,
  and the other checks still run. A baseline never records or absorbs
  `INT001`: `--write-baseline` leaves it out and says so on stderr, and an
  existing baseline entry does not hide it. A known crash can still be turned
  off with a config `ignore` and its reason, or a severity override. None of
  the 1,050 DOCX/PPTX files committed to this repository produces `INT001`;
  runs that do change exit 0 to 1.

- `TXT002` (WARN): text or a list label that still reads like `&#8226;` after
  XML decoding. In wave 1 of the review-history benchmark docx-cli wrote S1's
  bullet labels as `&amp;#8226;`, and Word for Mac shows the literal `&#8226;`
  in place of each bullet; 0.4.6 reported nothing. Scanned: text in the main
  document, headers, footers and notes, and `w:lvlText` in `numbering.xml`.
  Only references to punctuation and symbol characters count, because a
  document about XML can quote one on purpose.
- `FID011` (WARN): with a source, text added inside another author's pending
  insertion without a tracked insertion of its own, so Word shows the new words
  as that author's. docx-cli's tracked replacement inside A. Counsel's insertion
  left `professional liability insurance` as A. Counsel's insertion. Insertions
  are grouped by author and date, and the old text must survive intact and in
  order. A same-author continuation with the same date cannot be told apart,
  hence a warning. `docx.fidelity.insertion-attribution` coverage counts the
  insertions compared and says why the others were skipped.
  Both warnings can fail `--fail-on warn` gates; the default error gate is
  unaffected. [Scope and limits](docs/review-edit-warnings.md).

- `FID004`-`FID007` also accept a tracked edit to a comment, note or
  header/footer that already had pending revisions. In the review-history
  benchmark a correct tracked edit to S2's header, next to Reviewer A's pending
  change of the draft number, was reported as a lost story (`FID007`). The item
  now matches when the edited item, with every revision the source item did not
  have rejected, holds the same characters under the same pending revisions
  (kind, author and date). Accepting, rejecting or re-dating a pending revision
  still changes that record and is reported as before. Affected pairs can change
  exit 1 to 0.

- Research: the [review-history benchmark](evidence/review-history-benchmark/README.md)
  asks what survives an ordinary edit to a reviewed DOCX and whether the checker
  reports what does not. A frozen protocol declares 30 tasks on S1 and the Word
  for Mac review record S2; an independent oracle and a four-axis evaluator are
  checked on seeded mutations and a reference control first. In wave 1,
  python-docx's `Paragraph.text`/`_Cell.text` setters damaged 14 of 28 outputs
  (comment anchors, footnote references, a pending header revision) and 0.4.6
  reported all 14; the `Run.text` path preserved all 28. On correct edits 0.4.6
  raises false alarms for requested accept/reject (`FID001`), untracked header
  and note edits (`FID007`/`FID005`) and a tracked header edit next to a
  pending revision (corrected above). adeu 3.0.6 completes and preserves every
  tracked replacement it ran; it resolves both halves of a same-author
  replacement as one unit by design, so the K6 tasks, which name one half, are
  not completed as declared. docx-mcp preserves everything it ran. The checker
  misses damage of kinds it does not model: docx-cli double-escapes a bullet's
  `lvlText` and writes edits inside another author's insertion as that author's,
  and Office-Word-MCP-Server and docxengine edit the document title instead of
  the requested header; it reports docxengine's malformed `comments.xml`. The
  benchmark itself changes no checker behaviour.
  Wave 2 gave the same tasks, as prompts, to three coding agents in sealed
  containers: Claude Code (Opus 5.5) and Codex (gpt-6.1-sol) completed and
  preserved all 150 attempts each; OpenCode with a local Qwen3.8 27B completed
  29 of 30, and on the 30th accepted another author's pending insertion while
  editing it (0.4.6: `FID001`). Codex and OpenCode leave comment replies with no
  anchor in the document, which Word for Mac does not display (`CMT005`); the
  frozen completion rule does not require one.

## 0.4.6 — 2026-09-30

[Upgrade notes and verified publication](docs/releases/0.4.6.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- `FID004`-`FID007` no longer report a comment, footnote, endnote or
  header/footer as lost when every change to it is a tracked revision. Word for
  Mac's own review of the new S2 source changed `1 September` to `15 September`
  in an endnote and `Draft 3` to `Draft 4` in the header, both tracked, and
  `compare()` reported `FID006` and `FID007` errors although the old text stays
  as `w:delText`. An item with no insertion, deletion or move of its own in the
  source now also matches an edited item whose text, with every revision
  rejected, is the source text. Items that already had pending revisions keep
  the exact match, because rejecting one of them restores the same text while
  losing the revision. Untracked edits are reported as before. Affected pairs
  can change exit 1 to 0. [S2 source and capture](evidence/review-history-benchmark/sources/README.md).

## 0.4.5 — 2026-09-28

[Upgrade notes and verified publication](docs/releases/0.4.5.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- CI also tests Python 3.14 on Linux, and the package lists it in its
  classifiers. The requirement stays Python 3.9+; dependencies are unchanged.

- `STY002` is INFO for an undefined `w:next` or `w:link` style: ISO/IEC
  29500-1 (17.7.4.10, 17.7.4.6) ignores both, so a new paragraph keeps the
  style and the style is simply not paired; the text keeps its formatting. An
  undefined `w:basedOn` stays a WARN, because the style then inherits no
  formatting (17.7.4.3); its message now says so. On the public corpora, 73 of
  the 79 `STY002` warnings become INFO. Gates at `--fail-on warn` can change
  exit 1 to 0.

- `XML001` names the safe parser's limit when a part is nested deeper than 256
  elements, instead of calling it not well-formed, and `PKG006` says that a
  main part which could not be parsed was not checked, instead of calling it
  missing. POI's `deep-table-cell.docx` gets both. Codes and severities are
  unchanged; the parser limit itself stays.

- `FID003` no longer counts text kept as a new tracked deletion as lost. In
  adeu's `01_basic_text_modification` scenario a tracked replacement shortened a
  28-character document to 26 visible characters and was reported as 7% of
  content lost. The edit's new `w:delText` now counts toward the edited length;
  deletions already pending in the source do not, so they cannot hide an
  untracked loss. Untracked losses are reported as before, and the message says
  when tracked deletions were counted. Affected pairs can change exit 1 to 0.

- Corrected the agent-run summary in `docs/research.md`: five of the six
  careful runs recorded their edits as tracked changes under a separate
  author; `runs/t2_bare` changed the table without tracking. Run outputs,
  labels and checker results are unchanged.

## 0.4.4 — 2026-09-25

[Upgrade notes and verified publication](docs/releases/0.4.4.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- Fixed three structural false positives seen in public real-world DOCX
  (LibreOffice's `ooxmlexport` test corpus, Word 2007 files, a LibreOffice 24.2
  save): separator and continuation-separator footnotes are now identified by
  `w:type`, not by ids `-1`/`0`, so LibreOffice and Word 2007 notes (`0`/`1`)
  no longer raise `FTN002`; `w:numId w:val="0"`, which removes numbering
  per ECMA-376, no longer raises `NUM001`/`NUM002`; `[Content_Types].xml`
  itself is no longer reported as an uncovered part (`PKG005`). Genuine orphaned
  notes, undefined non-zero `numId` values and uncovered parts are still
  reported. Affected inputs can change exit 1 to 0.

- `TBL002` now counts grid columns skipped by `w:gridBefore`/`w:gridAfter`
  and cells wrapped in content controls (`w:sdt`) or `w:customXml`. On 1,887
  public real-world DOCX this removed 282 of 306 warnings. Rows that are
  genuinely short of cells are still reported.

- `NUM004` resolves `w:numStyleLink` to the levels of its list style, through
  `w:styleLink` or the numbering style's `numId` in `styles.xml`, and accepts
  levels that a `w:num` defines in `w:lvlOverride/w:lvl`. Levels that no
  definition provides, such as `ilvl=9`, are still reported.

- `PKG004` is an ERROR only when a relationship part has no content type at
  all. A package that declares every relationship part by `Override` instead of
  `<Default Extension="rels">` is OPC-legal and is now a WARN; 86 public
  real-world DOCX, mostly older LibreOffice exports, have this layout. Word
  for Mac 16.113 opened such a package without a prompt. Affected inputs can
  change exit 1 to 0.

- `PKG002` names an OLE compound file (an encrypted OOXML document or a
  legacy binary Office file) instead of reporting a missing ZIP end record.
  Text output shows the package part when a finding has no XPath, for example
  for `FTN002` and `XML001`; JSON is unchanged.

- The DOCX checks, `compare()` and coverage find the main document part
  through the package `officeDocument` relationship instead of by the name
  `word/document.xml`, and read header, footer and comments relationships from
  that part. docx4j's Word Online sample (`word/document22.xml`) and a
  LibreOffice test (`word/trial.xml`) got only `PKG006` and `compare()` raised
  `KeyError`; both are now checked. An unrelated `word/document.xml` is never
  substituted: a missing target, or one whose root is not `w:document` (for
  example a presentation passed to `check()`), is `PKG006`, and
  `officeDocument` relationships to more than one part are a new `REL001`
  ERROR. The conventional name is still assumed when no usable relationship
  exists, which is itself `REL001`. Affected inputs can change exit 1 to 0 or
  0 to 1.

- `CMT001`–`CMT005` read comment ranges and references in the header, footer,
  footnote and endnote parts that the main part relates, not only in the main
  part. A comment anchored only in a header or a footnote is no longer
  `CMT005`. A range still pairs within one story, and `CMT001`–`CMT004` name
  the part they are in. When a related story cannot be parsed, orphans are not
  decided and `docx.comments` coverage is skipped; its reference count includes
  those stories. [Labelled pairs](evidence/docx-comment-stories/README.md).
  Affected inputs can change exit 1 to 0.

- `XML001` is a WARN for a malformed part that no relationship reaches, such
  as a text dump named `*.xml`: Word for Mac 16.113 opened such a package
  without a prompt. It stays an ERROR for related parts and when a
  relationship part cannot be read. `PKG005` stays an ERROR for any item
  without a content type, related or not, and now says that Word asks to
  recover the document. `PKG002` counts the bytes after a ZIP end record;
  PowerPoint for Mac 16.113.2 offered to repair a deck with one trailing
  newline. [Office observations](docs/real-world-corpora.md#checked-in-word-and-powerpoint).
  Affected inputs can change exit 1 to 0.

- Added `PKG009` ERROR for Strict Open XML (ISO/IEC 29500 Strict), which the
  rules do not read: a Strict DOCX passed with only `REL003` INFO although
  nothing was checked, and a Strict PPTX was called unreadable (`PKG002`).
  Both now get one finding saying that their checks were not run; a Strict
  comparison fails with `FID000`. On the public corpora, 17 Strict DOCX, all
  saved by Word, change exit 0 to 1, and 4 Strict PPTX keep exit 1. Lower the
  rule in configuration to accept Strict files unchecked.

- Added `research/realworld_scan.py` and a [record of its results](docs/real-world-corpora.md)
  on six public test corpora (1,887 DOCX, 605 PPTX): structural noise by rule,
  python-docx no-op round trips, and destructive and careful edits applied to
  the real documents.

## 0.4.3 — 2026-09-20

[Upgrade notes and verified publication](docs/releases/0.4.3.md). Published
package, GitHub Release archives and checksums agree; public consumer/demo pins
are updated after the publication smoke test.

- Corrected `REV001` for a narrowly verified whole-paragraph insertion/deletion:
  one paragraph-mark revision and one plain content revision may share an ID
  when their author/date metadata match. Unrelated duplicates and unverified
  structures remain errors. The diagnostic no longer predicts a Word repair
  warning from the ID count alone. `FID002` now describes only a count increase.
  Affected inputs can change exit 1 to 0; report/coverage schemas and baseline
  v2 identities are unchanged. [Scope and evidence](docs/paragraph-revision-ids.md).
- Updated the demo pin and current consumer examples to published 0.4.2 after
  release verification. Historical candidate and browser receipts are retained.

## 0.4.2 — 2026-09-14

Published at 20:55 UTC after verification on `ffbf4bb`. The public demo
and consumer pins move from 0.4.1 in a separate post-publication change.
[Upgrade notes and verification](docs/releases/0.4.2.md).

- Release validation now checks installed source bytes and FID009/FID010 from
  both distributions. Corpus evaluation can save a new receipt with `--output`
  without overwriting historical metrics; the published-metrics equality check
  replays its archived checker while current corpus gates remain active.

- Added `FID010` ERROR when footnote/endnote text groups retain their note
  multiplicity but fewer notes contain insertion or deletion markup. Note and
  revision IDs and fragment counts are not identities; partial removal inside
  one note remains outside this presence check. Empty or changed text groups
  are explicit gaps in new `docx.fidelity.note-revisions` coverage. An unexpected
  conventional note-part root now fails a requested comparison with `FID000`.
  These errors can change exit 0 to 1; baseline v2 and coverage schema v1 retain
  their formats. [Protocol, current results and limits](evidence/docx-note-revisions/README.md).

- Added `FID009` ERROR for lost literal text in simple main-document insertions
  and deletions when same-kind wrapper counts are unchanged. IDs and run/wrapper
  fragmentation are not identities; incidental repeated wording can still mask
  a loss. Unsupported content, changed counts and bounded-search omissions are
  explicit in new `docx.fidelity.revision-text` coverage. This can change exit 0
  to 1. Baseline v2 remains compatible; the new rule distinguishes kind, wording
  and loss multiplicity. [Protocol, separate current results and limits](evidence/docx-revision-text/README.md).

- Fixed redirected CLI output on legacy encodings such as Windows cp1252:
  JSON escapes Unicode losslessly; human diagnostics escape characters the
  selected stream encoding cannot represent instead of crashing mid-report.
- Resolve main-document comments through their typed internal relationship in
  structural checks, fidelity and coverage. Renamed parts no longer trigger
  false CMT004/FID004 findings, and body loss in such parts is detected. New
  `CMT006` ERROR reports ambiguous, invalid or unreadable comments relationships
  or targets; an unresolvable source comparison remains `FID000`. `REL002`
  accepts ASCII case-equivalent package targets, consistently with OPC names.
- `TXT001` now checks XML whitespace only and respects inherited `xml:space`.
  Non-breaking spaces alone no longer trigger it. Computing warning locations
  counts siblings once per parent, avoiding quadratic work on large stories.
  These fixes can change CI outcomes; [local pilot follow-up and limits](evidence/adeu-pilot-followup/README.md).

- Fixed a `FID001` false loss report when Word coalesces plain inline insertion
  or deletion fragments. A lower wrapper count is exempt only when an ordered
  text/author/effective-time/direct-format/paragraph-position comparison agrees;
  unsupported structures and genuine count losses retain the existing ERROR.
  No code, severity, report, coverage or baseline schema changed, but affected
  comparisons can now exit 0 instead of 1. Header/footer `FID008`, count-neutral
  revision changes and accept/reject intent remain outside this fix.
  [Scope, captured Word regression and compatibility](evidence/docx-fid001-coalescence/README.md).

- Documented compatibility for rule codes, per-finding severity, CLI/JSON/SARIF,
  coverage/Doctor and baseline versions, including patch fixes that change a
  CI result. Added contribution and security-reporting guides with a private
  GitHub reporting channel. The source distribution now includes both guides;
  the release checklist links the compatibility and maintenance policy.

- Added a DOCX pilot guide and voluntary feedback form linked from the browser
  demo. Feedback covers generator/checker versions, finding codes and
  expected/actual behavior; document attachments are optional. Opening the
  link sends no selected file, filename or report content. Browser checks
  cover the navigation boundary and feedback layout.

- Added a separate [existing-revision corpus](evidence/docx-revisions/README.md)
  with five synthetic sources and 30 labelled pairs: 15 review-content controls
  from adeu/Word Online/Word for Windows, nine seeded defects and six
  accept/reject characterizations. The three Windows no-op saves retain revision
  payloads/authors/dates/nesting; changed table widths and XML serialization are
  recorded separately. A guarded content-comparison profile applies only to
  these cases; unchanged layout is not claimed.
  The historical report retains two preservation misses from its checker
  revision; the separate FID009/FID010 follow-ups above detect both seeded
  defects. Accept/reject is excluded from preservation metrics. The original
  220-pair corpus is unchanged.

- Updated the public demo pin and current Action examples to published `0.4.1`
  after release verification. The browser suite checks the exact public PyPI
  package before the Pages deployment. Historical browser receipts are retained.

## 0.4.1 — 2026-09-11

Upgrade notes: [severity, archive limits and compatibility](docs/releases/0.4.1.md).
Published at 23:00 UTC. Package metadata and release Action pins identify `0.4.1`.
At publication, the public demo and consumer examples still used `0.4.0`;
their pin update is a separate website change.

- Added a reusable distribution workflow that validates candidate PRs and the
  release's exact publishable artifacts. It builds the wheel from sdist,
  validates metadata, checks fresh installs and config/baseline/report paths,
  then runs the real browser suite on that wheel. Checksums and browser receipts
  are retained. Release publication requires this workflow and a successful
  consumer Action-tag check; candidate preparation alone does not publish.
- Pinned the browser demo to `ooxml-integrity==0.4.0`; startup checks both
  distribution and module versions before enabling checks. Startup failures
  stop the worker and show connection/reload guidance. Added real Chromium /
  Pyodide checks for examples, uploads, JSON/coverage, Doctor, startup failures,
  delayed loading, narrow layout and the 60-second worker deadline with reload
  recovery. Pages deployment requires the same suite to pass for the pinned
  release and an isolated preview of a built checkout wheel. The preview
  override never edits the public worker; test receipts record page hashes,
  package/runtime/browser versions and results. [Browser checks](tests/browser/README.md).
- Fixed PPTX run-property inheritance stopping as soon as size and family were
  resolved, losing bold or italic from lower-priority defaults. All four
  properties now resolve independently through the existing style chain;
  explicit `b=0` / `i=0` still overrides inherited true. Correct flags reach
  font selection and text measurement, which can add or remove overflow
  findings for affected text. Rule codes, severity thresholds, report schemas
  and font substitution grades are unchanged. [Scope and regressions](docs/pptx-run-properties.md)
  include separate paragraph/list/layout/master/presentation defaults and
  synthetic TTC/OTC cases where inherited style changes the measured width.
- Corrected the demo's evidence claims: six controlled mutations are separate
  from eight agent-run observations; XML parsing, a namespace/root/body check
  and PDF creation are labelled by the operations actually performed. Full
  XSD validation and systematic visual review have no measured detection rate
  here. Renderer, font and DOCX corpus numbers now state their conditions and
  link to the evidence. Research-script labels and README/support notes match.
  Fixed installation-grid overflow and narrow navigation; the comparison table
  scrolls within its own region. The browser worker and package version policy
  are unchanged; [browser validation](demo/VALIDATION.md) records the B1 check.
- PPTX coverage now explicitly reports `spAutoFit` text as
  `pptx.autofit-grow-shape: skipped`, including when font metrics are unavailable.
  These shapes are excluded from `pptx.text-overflow.count`; a deck with only
  grow-shape text gets skipped overflow coverage with count zero. Mixed decks
  retain overflow coverage for eligible text and separately report the skip.
  Supported checks of stored off-slide/overlap rectangles still run. This is
  an additive coverage identifier under schema version 1, with no change to
  findings or exit codes and no new claim about renderer behaviour. Regression:
  [autofit coverage](tests/test_pptx_autofit_coverage.py).
- ZIP metadata is now checked before `ZipFile` loads the full index. A bounded
  scan counts actual central-directory records, so forged small EOCD/ZIP64
  counts cannot cause excess `ZipInfo` allocation before `PKG007`. The new
  `max-directory-bytes` budget defaults to 16 MiB and includes names, extra
  fields and member comments. Existing five-argument `ArchiveLimits` calls
  retain their meaning. Directory/trailer sizes, offsets and counts must agree;
  malformed or unsupported layouts produce `PKG002`. The supported ZIP profile,
  compatibility restrictions and reproducible allocation measurements are in
  [archive limits](docs/archive-limits.md). DOCX, PPTX, comparison sources and
  member-name/selected-member reads share the preflight. Report formats and
  baseline v2 remain unchanged.
- Fixed a DOCX false negative when `word/styles.xml` and its package declarations
  are removed but main-document style references remain. Self-check and
  `--against` now report `STY001` for those references, with the paragraph/table
  ERROR and character WARN severities below. Missing styles without references
  remain clean. Malformed or unsafe styles XML produces `XML001` and skipped
  style coverage without duplicate undefined-reference findings. Coverage now
  marks references to an absent styles part as checked. JSON/coverage schema,
  SARIF and baseline v2 formats are unchanged; an existing baseline may expose
  newly detected references at other locations. Regression:
  [missing styles](tests/test_missing_styles.py).
- Changed `STY001` for undefined character styles (`rStyle`) from ERROR to WARN,
  including comment reference marks. Undefined paragraph and table styles
  (`pStyle`/`tblStyle`) remain ERROR because they can carry numbering and
  structure. Character-style findings no longer fail the default
  `--fail-on error` threshold; use `--fail-on warn` to retain a failing result.
  The seven measured STY001 cases are paragraph styles, so the committed corpus
  labels and metrics are unchanged.
- Added a [browser demo](demo/README.md) served by GitHub Pages. A Pyodide worker
  runs the released package from PyPI for DOCX checks, DOCX source comparison,
  PPTX layout, coverage and Doctor. Selected files remain in browser memory;
  startup downloads the runtime, package and bundled metric-compatible fonts.
  Inputs are limited to 25 MiB each and checks to 60 seconds.
- Added three public examples, human and JSON reports, CLI adapter-parity tests,
  and [recorded smoke tests](demo/VALIDATION.md) in Chrome, Safari, Firefox and
  the in-app browser on macOS. The optional `run_integrity_example` WebMCP tool
  runs only those examples.
- Expanded the demo into the project's landing page, with the detached-comment
  example, research results, installation instructions and documented limits.
- Browser report headings and JSON paths now show the filename without the
  worker's internal `input/` directory. Input and source paths remain separate,
  including when the files have the same name.
- Excluded the local audit plan from version control and package distributions.

The run-property inheritance, autofit coverage, ZIP preflight, missing-styles fix
and STY001 severity change are included in `0.4.1`. Release `0.4.0` still loses inherited
bold/italic when size and family are already resolved, skips references when the
styles part is missing, and reports undefined character styles as errors when it
is present. The other changes above affect the website, research tooling,
browser adapter and repository packaging.

## 0.4.0 — 2026-09-06

Upgrade notes: [baseline v2 migration and release scope](docs/releases/0.4.0.md).

### Added

- A versioned DOCX beta evidence tranche with 50 synthetic source documents and
  220 exactly labelled source/output pairs. Ten sources each were created or
  saved by `python-docx`, LibreOffice, Word for Mac, Word for Windows and Word
  Online. Twenty pairs retain actual Windows saves and observed web edits with
  sanitised provenance and independent XML audits. The
  evaluator publishes per-rule TP/FP/FN, verifies every source/output hash, and
  makes all 120 clean controls permanent false-positive regressions. External
  documents, other builds/web sessions, independently supplied generators and
  independent dual human review remain explicit evidence gaps. The original
  corpus records and bytes are preserved.
- `check --coverage` adds a versioned per-file coverage inventory to JSON and a
  concise human summary. `--coverage-details` expands it to every surface.
  Stable identifiers distinguish checks that ran, absent surfaces, estimates,
  skipped checks and recognised unsupported constructs.
- `doctor` reports parser/runtime versions, archive-limit enforcement,
  representative usable font faces with confidence classes, and checks that
  are unavailable in this release. `doctor --json` emits the versioned report.
- DOCX source comparison now follows effective `default`, `first`, and `even`
  header/footer section relationships. `FID007` detects a missing or changed
  normalised story (including meaningful empty stories), and `FID008` detects
  lost tracked constructs. Relationship ids and part names may be renumbered;
  shared parts may be split or merged without a false loss.
- A release workflow builds and checks wheel and sdist installations, verifies
  the pinned Action, publishes to PyPI through Trusted Publishing with
  attestations, and attaches the same artifacts and checksums to GitHub Releases.
  The procedure is documented in [releasing](docs/releasing.md).

### Changed

- Grouped PowerPoint shapes and vertical-text shapes are excluded from the
  ordinary ungrouped/horizontal layout model. Their transforms and text direction
  require checks outside that model.

### Breaking

- Baselines now use format version 2. Version 1 fingerprints could allow one
  accepted fidelity loss to hide a different new loss with the same rule code.
  Version 1 is therefore rejected with an instruction to regenerate it.

### Security

- OOXML parts are parsed with DTD loading, entity expansion and network access
  disabled, and parts containing a `DOCTYPE` are rejected.
- DOCX, PPTX and source-comparison ZIPs now have configurable limits for entry
  count, archive bytes, total and per-entry expanded bytes, and compression
  ratio. Budgets are checked before member decompression and produce `PKG007`.
- Absolute, traversal-like, backslash-separated and duplicate normalised ZIP
  member names are rejected with `PKG008` before package parts are loaded.
- Composite Action inputs are passed to the shell through environment variables
  instead of being interpolated into shell source.

### Fixed

- PPTX major/minor Latin fonts now resolve through each slide's own layout,
  master and theme. Literal fonts retain precedence; unrelated themes and ZIP
  order cannot select another master's face. Missing required dependencies or
  faces and unsupported font-scheme overrides fail closed with `PKG002` and
  skipped coverage. Eight native PowerPoint exports document three fixed omissions
  and one false positive. The layout model adds per-slide theme diagnostics;
  the legacy `Deck.theme_fonts` summary now contains only common resolved faces.
  Font confidence and rule thresholds are unchanged. Also removed the stale
  `doctor` claim that main slide order is unavailable.
- PPTX layout now follows the main `p:sldIdLst` and its slide relationships,
  preserving presentation positions even with reordered, gapped or nonnumeric
  part names. Hidden slides retain their editor positions; unlisted parts are
  excluded from layout checks. Broken listed references/roots fail closed
  with `PKG002`. Slide-order coverage is now checked when resolved. Three
  native PowerPoint exports confirm the ordering and correct finding location.
  Existing baselines with old incorrect slide locations may need review and
  regeneration; the baseline format is unchanged.
- TTC/OTC discovery and metrics now retain the selected collection member,
  including substitutions and character-coverage caches. Lazy collection
  streams stay open through enumeration, and later Light/Heavy faces no longer
  overwrite canonical Regular styles. Fontconfig indices are retained;
  unsupported named variable instances are not silently measured as member
  zero. `doctor --json` includes `face_index`. Synthetic TrueType/CFF tests and
  six native PowerPoint exports document two fixed omissions and one false positive.
- PPTX long basic-Latin words now wrap by character when wider than a complete
  usable line, preserving run sizes, insets and stored font scaling. This closes
  vertical-overflow false negatives without flagging tall clean controls.
  `latinLnBrk` inheritance and run-spanning words are respected. `PPT003` also
  detects residual horizontal excess with wrap on, such as one overwide glyph.
  Near-boundary or unmodelled character breaking is explicitly estimated/WARN
  and reflected in coverage. Twelve pinned PowerPoint for Mac PNG exports and
  a synthetic PPTX record the observed line breaks and verdicts.
- DOCX relationships are checked package-wide, including the root
  `officeDocument` entry point and relationships owned by headers, footers and
  other XML parts.
- An explicit `--against` now fails closed when the comparison cannot run or is
  requested for a PowerPoint file, where source comparison is not implemented.
- The composite Action installs the checker from its selected Action ref by
  default, so pinning the Action no longer silently installs the latest PyPI
  release. Explicit `source` and `version` inputs remain available as overrides.
- Directories, permission failures and other package I/O errors are reported as
  findings instead of escaping the CLI as a traceback.

### Documentation

- Added a support matrix that separates supported, partial and unchecked
  surfaces for DOCX self-consistency, DOCX fidelity and PPTX layout.

## 0.3.1

### Added

- `python -m ooxml_integrity` as an entry point for machines where pip's scripts
  directory is not on PATH. The issue appeared on the first machine that
  installed 0.3.0: `pip install --user` succeeded, but the console command could
  not be found. Module invocation uses the selected Python installation directly.

## 0.3.0

Renamed from `docx-integrity` to `ooxml-integrity`, keeping the same project,
author and history. The old name hid the presentation checks, which had taken
most of the development work and included comparisons with PowerPoint,
LibreOffice and ONLYOFFICE.
The new name covers the shared OPC packaging, XML parts and DrawingML used by
`.docx` and `.pptx`, and leaves room for possible `.xlsx` support.

PDF remains outside the scope. It has a different file structure, and a PDF
checker would share little beyond the `Finding` type and CLI.

### Breaking

- The import is `ooxml_integrity`, not `docx_integrity`.
- The command is `ooxml-integrity`.
- `pip install docx-integrity` still resolves, but that name stops receiving
  updates at 0.2.0. PyPI names cannot be released, so it stays reserved.
- The default baseline file is `.ooxml-integrity-baseline.json`. Point
  `--baseline` at the old one if you have it, or regenerate.

### Not breaking, on purpose

- `.docx-integrity.toml` and `[tool.docx-integrity]` remain supported, so existing
  configuration keeps working after the rename. The new spellings take
  precedence when both are present; tests cover both forms.

## 0.2.0

Added the configuration needed to use the checker in an existing repository:
rule overrides, path-specific exceptions, baselines and review annotations.

### Added

- **Config** in `.docx-integrity.toml`, or `[tool.docx-integrity]` in
  `pyproject.toml`, found by walking upwards from the working directory.
  `fail-on` sets the default threshold; `[severity]` re-grades a rule or turns
  it `off`.
- **Path-scoped ignores**, with a required `reason` so a later reviewer can
  understand the exception. A config without one is rejected. Globs use shell
  semantics: `*` stays inside a path segment, unlike plain `fnmatch` matching.
- **Baseline**: `--write-baseline` records what a repository already reports,
  `--baseline` then fails only on new findings. Entries are recorded before
  configuration is applied, so a config change does not make old findings
  appear as regressions. Occurrences are counted: a second overflow in a shape
  that already had one is still new. Fingerprints exclude message text, whose
  measurements may change after a small layout adjustment.
- **SARIF 2.1.0** via `--sarif`, for findings in pull request reviews.
  Suppressed findings are included with their reasons, so reviewers can inspect
  the exceptions as well.
- `--show-suppressed` prints what was hidden and why; `--no-config` ignores any
  config that would be found.
- The GitHub Action gained `config`, `baseline` and `sarif` inputs, and a
  `sarif` output.
- `docs/example-config.toml`, a worked config explaining when to use an
  override, a path-specific ignore, or a baseline of existing findings.
- CI tests policy handling end to end: the default run fails, the baseline
  makes it pass, the same content at a different path still fails, and the
  SARIF output parses. These checks catch suppressions that would otherwise
  hide a finding while leaving CI green.

### Changed

- `tomli` is a dependency on Python 3.10 and older, only to read the config
  file. 3.11+ uses `tomllib` from the standard library.
- `Policy` is exported from the package, so an API user gets the same
  suppression semantics as the CLI rather than reimplementing them.

## 0.1.3

### Fixed

- Replacing one comment with another escaped the fidelity check because the
  construct counts stayed equal. When the anchor and `comments.xml` entry were
  replaced together, self-consistency checks also found no orphaned item. The
  tool reported `0 error(s), 0 warning(s), 0 info - clean` even though the
  original reviewer's note was gone.

  `FID004` / `FID005` / `FID006` now compare the body text of every comment,
  footnote and endnote in the source against the edited file, as a multiset, so
  losing one of two identically worded items is still a loss. Matching is on
  normalised text, allowing legitimate id renumbering.

  An outside review found the gap while the 99 tests were passing. The
  reproduction is now `tests/test_fidelity.py::
  test_a_swapped_comment_is_caught_even_though_counts_match`, which asserts up
  front that no count changes. All eight real agent runs were checked for
  false positives, including the two that rewrote paragraphs wholesale; none
  were found.

### Added

- `research/calibrate_pptx.py` takes `--renderer` (`soffice`, `x2t`, or a path),
  `--json`, and a `--build-probe` / `--from-pdf` pair for renderers with no
  usable command line: it writes one deck with a single shape per slide, so a
  PDF exported by hand from a GUI can be measured page by page with each result
  attributed to its source shape. The new path was cross-checked against the
  old one on the same renderer, with identical numbers on all 24 shapes.
- `research/compare_renderers.py` and `docs/calibration/` - several renderers
  side by side from the same measurement code, and the raw numbers behind the
  results. ONLYOFFICE matches the 1.2 line-spacing constant to 0.000026% median,
  a difference at the level of floating-point noise. It was not used to
  establish that constant.
- Renderer comparison clarified the borderline band. `FIT_mixed_run_sizes`
  fills 99.2% of its box: this model and PowerPoint put it on two lines,
  LibreOffice and ONLYOFFICE on three. The same text therefore has different
  valid layouts across engines. The README was corrected to describe this
  renderer dependence; the earlier explanation had attributed the band to the
  model's measurement precision.

### Changed

- Prior work now describes the overlap with `docx-mcp`. The README's claim that
  no other tool addresses source comparison was removed.

## 0.1.2

The first CI matrix run found both fixes below after the 99 tests had passed
on Linux.

### Fixed

- Dot-prefixed system faces were still reachable through the style key. The
  `.aqua kana` guard in 0.1.1 covered the plain family key, but the composed
  key (`family:italic`) was written by a second line that skipped it. So
  `.sf ns mono` was correctly rejected while `.sf ns mono:italic` was indexed,
  and an internal macOS system face remained selectable for any italic run.
  `_index_font_dirs` now has exactly one writer, which owns both keys.

  The failure appeared on the macOS runner, where these system families were
  present. `tests/test_pptx.py::test_styled_system_faces_are_excluded_too` now
  creates such a face with fontTools so the regression can run on every platform.

- `research/build_corpus.py` produced different bytes on Windows.
  `ZipInfo.__init__` defaults `create_system` to 0 on Windows and 3 elsewhere,
  and the value is written into the central directory - so identical content
  produced a different file there. The value is now fixed. `build_pptx_corpus.py` gained
  the same treatment plus a timestamp pass: `python-pptx` stamps entries with
  the current time, so the deck had never been byte-reproducible.

### Added

- `research/assert_deck.py` - asserts the reference deck reports its exact set
  of finding codes, and that text measurement was available at all. The
  previous CI step tested only the exit code. A runner with no fonts could pass
  it while reducing layout errors to warnings.
- `research/outline_deck.py` and `research/powerpoint_checklist.py` - draw a
  visible outline on every text box and print the per-shape predictions, so the
  overflow predictions can be compared visually with a renderer.
- CI installs metric-compatible fonts on Linux and macOS, and fails if Calibri
  or Cambria resolve to anything but an exact or metric-compatible face.
- `docs/powerpoint-validation.md` - the overflow model checked against real
  PowerPoint for the first time. 21 of 21 checkable shapes agreed, with the line
  count exact on all of them, reading the same `Calibri.ttf` PowerPoint renders
  with. It also found that PowerPoint recomputes neither autofit mode on open,
  which puts two current severity choices in question.

## 0.1.1 - unreleased

### Fixed

- Text measurement could be skipped on macOS and Windows because font discovery
  relied on `fc-match`, which neither ships. On a Mac nothing was
  found, `layout_shape` skipped every paragraph, and a deck with seven
  overflowing shapes came back as `0 error(s), 3 warning(s)` - the three
  geometry findings. The report did not say that the text had gone unchecked.
  Running the built wheel on a Mac exposed the problem; the tests had missed it.

  The fix adds font discovery and an explicit measurement failure:

  - `fonts.FONT_DIRS` and `_index_font_dirs()`: when there is no fontconfig,
    the standard font directories for macOS, Windows and Linux are scanned and
    indexed by the family names in each face's `name` table. Filenames are not
    family names: `Times New Roman` lives in `Times.ttc`, so the `name` table
    is read, and `.ttc`/`.otc` collections are expanded. The scan is deferred
    until fontconfig has already failed and cached for the process.
  - `PPT000` and `fonts.measurement_available()`: when text cannot be measured
    at all, the report returns an error explaining that measurement was unavailable.

  Regression tests in `tests/test_pptx.py::TestMeasurementUnavailable` cover
  all three states: fontconfig present, fontconfig absent but fonts present,
  and no fonts at all.

- The macOS fallback picked a Japanese system font to measure English. With
  the directory scan working but no substitute installed, the last-resort branch
  sorted the index alphabetically and took the first entry - `.aqua kana`, a
  dot-prefixed internal macOS face. Two checks now prevent this: dot-prefixed families are never
  indexed, and a fallback must have basic Latin coverage. `LAST_RESORT` also
  gained the faces that actually exist on macOS and Windows, since it previously
  listed only Linux ones and therefore never matched on either.

- Corrected the `METRIC_SUBSTITUTES` docstring, which claimed "IDENTICAL advance
  widths". Measurements of Carlito and real Calibri on two machines showed
  exact digit widths, while Carlito's letters were 0.26-0.58% wider. The source
  now records these measurements. The difference is of the same order as the
  GPOS-kerning gap and tends toward false positives, so `BORDERLINE` is unchanged.

- Suppressed fontTools diagnostics during metric loading. Reading macOS system faces
  printed lines like `144733 extra bytes in post.stringData array` to stderr,
  in the middle of a check report. These messages did not affect advance widths.
  The first attempt silenced only the file
  open; TTFont is lazy, so the `kern` table's "subtable longer than defined"
  warning still escaped when that table was read further down. The whole read
  is inside the quiet block now.

- Font discovery now includes Microsoft Office's cache. Microsoft 365 on macOS keeps Calibri,
  Cambria and Segoe UI in `~/Library/Group Containers/UBF8T346G9.Office/
  FontCache` rather than in a font directory, so a machine with Word installed
  was still measuring with a substitute. With this, a Mac that has Office
  can measure with the real fonts, allowing direct verification of the
  metric-compatibility pairings.

## 0.1.0 — unreleased

First installable package. The original finding and experimental harness predate it.

### Added

- **`.pptx` layout checks.** `check_pptx()` and the CLI on a `.pptx` answer
  whether each shape's text fits its box, whether shapes overlap, and whether
  any hangs off the slide. This needs the effective font size, which is resolved
  through the full DrawingML inheritance chain: run, paragraph, the shape's list
  style, the layout and master placeholders, the master's text styles, the
  presentation defaults, and the theme font scheme.
- Text measurement (`fonts.py`) from the font's own `hmtx`/`cmap` tables, with
  graded font substitution: a metric-compatible clone counts as accurate, a
  merely similar face is reported as an estimate, and the report says which was
  used.
- `research/calibrate_pptx.py`: renders each shape alone with LibreOffice and
  compares against extracted glyph positions. Line pitch agrees to a median of
  0.05%; line count is exact on 23 of 24 shapes.
- `pip install docx-integrity`, Python 3.9+, `lxml` and `fonttools` the runtime
  dependencies.
- `docx-integrity check` CLI with `--against`, `--fail-on`, `--json`, `--quiet`
  and CI-shaped exit codes (0 clean, 1 findings, 2 usage error).
- Python API: `check()`, `compare()`, `Finding`, `Severity`.
- GitHub Action (`action.yml`) with job-summary output and a JSON report.
- 62 tests, including regressions for the three false positives that real agent
  runs exposed.
- `research/add_settings.py`: injects `word/settings.xml` into an existing
  package while asserting every other part stays byte-identical.
- The reference corpus can now be rebuilt byte-for-byte.

### Changed

- Defined the severity model: losing something that makes content or an audit
  trail invisible is an error; a loss affecting only appearance is a warning. This
  promoted orphaned comments (`CMT005`), unreferenced footnotes (`FTN002`) and
  comment ranges with no reference (`CMT003`) from warning to error, so
  these losses now fail CI at the default threshold.
- Fidelity losses carry a per-construct severity instead of one blanket rule.
- A glob matching nothing is a usage error; a *named* path that does not exist
  is a finding about that file. Previously both produced "file not found:
  *.docx", leaving the cause unclear.

### Fixed

- DrawingML line spacing is modelled as 1.2 x font size. Rendering six faces at
  two sizes gave a pitch of exactly 1.2000 x size every time, while the faces'
  own metrics range from 0.80
  to 1.22. Using vertical font metrics, as for Word body text, was giving a
  consistent +1.7% error.
- Line layout is run-aware: each line takes its height from the tallest run
  *on that line*. Measuring a mixed-size paragraph at one size overstated the
  height of a 32pt-plus-12pt paragraph by 45%.
- `SIMILAR_SUBSTITUTES` split out from `METRIC_SUBSTITUTES`. DejaVu Sans was
  being graded metric-compatible with Segoe UI, which claims width accuracy the
  pairing does not have.
- `REV003` no longer flags `w:ins > w:del` nesting, which is legal OOXML meaning
  "inserted by one author, deleted by another before acceptance".
- `PKG005` no longer flags zip directory entries, which are not OPC parts.
- `FID002` (a construct count going up) is informational because an
  agent may legitimately add a clause. Duplication is caught by colliding
  revision ids (`REV001`).
