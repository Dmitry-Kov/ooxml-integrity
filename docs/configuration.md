# Configuration, suppressions, baselines and CI output

This page explains how to introduce [`ooxml-integrity`](../README.md) into an
existing repository, account for known findings, and show results in pull
request reviews.

Before changing the checker version, read [compatibility and upgrades](compatibility.md)
for report contracts, severity changes and reviewing an existing baseline.

## Adopting it in a repository that already has findings

A repository may already contain findings when you first add the checker to
CI. You can adjust rule severity, ignore a rule on selected paths, or record
existing findings in a baseline. The choice depends on why you want to exclude
the finding.

**Change a rule's severity** when its default does not suit the project. Set
the override in `.ooxml-integrity.toml` (or `[tool.ooxml-integrity]` in
`pyproject.toml`):

```toml
fail-on = "error"

[severity]
PPT006 = "off"      # shapes overlap by design in our template
TXT001 = "error"    # and we care about this one more than the default
```

**Ignore a rule on selected paths** when the exception belongs to a particular
set of files. Each ignore uses a path glob and requires a `reason`, so a later
reviewer can understand why it was added:

```toml
[[ignore]]
code = "PPT004"
path = "decks/social/**"
reason = "these are cropped intentionally for Instagram export"
```

Each `[[ignore]]` entry takes two required fields, `code` and `reason`, and
one optional field, `path`. All three must be nonempty strings. Omitting
`path` applies the rule to every file. An unknown field such as `paths`
makes the CLI reject the configuration with exit code `2`.

An `[[ignore]]` glob is matched segment by segment against the file's path as given
on the command line. `*`, `?` and `[...]` match within one segment; `**` as a
whole segment matches any number of segments, including none; a pattern
ending in `/` covers everything under that directory, and `*` alone every
file. So `out/**/accepted/*.docx` covers `out/accepted/a.docx` and
`out/2026/q3/accepted/a.docx`, but not `out/a/accepted/old/a.docx`, and
`**/final.docx` covers `final.docx` at any depth but not `draft-final.docx`.
Backslashes count as separators, so a config written on Windows reads the
same elsewhere.

0.8.1 narrows patterns with `**`. Up to 0.8.0 such a pattern was matched
against the whole path at once, so its other `*` crossed separators too:
`out/**/accepted/*.docx` also covered `out/a/accepted/nested/file.docx`, and
`**/final.docx` also covered `draft-final.docx`; `**` inside a segment
(`**.docx`) crossed them as well, and a leading `.` was dropped from paths and
patterns (`hidden/*.docx` covered `.hidden/a.docx`). An `ignore` or `expect`
entry written with such a pattern now covers fewer files. A finding an
over-broad `ignore` hid can now appear and fail the run; on the files an
`expect` entry no longer applies to, its finding is no longer marked expected,
and a missing one no longer raises `EXP001`.

**Create a baseline** when existing findings should be recorded without blocking
new work. Record the current findings, then fail only on new ones:

```bash
ooxml-integrity check "out/**/*.docx" --against templates/master.docx \
    --write-baseline           # writes .ooxml-integrity-baseline.json
git add .ooxml-integrity-baseline.json
```

The baseline records findings before configuration is applied. This keeps old
findings from appearing as new regressions after a configuration change. It
also counts occurrences: a second overflow in a shape that already had one is
still new. Fingerprints exclude the message text because messages contain
measurements such as `needs 118pt in a 48pt box`. A small change in those
measurements should not invalidate the baseline entry.

Each fingerprint includes the input path and the rule code. Baseline v4 uses
both the package part (`part`) and the reported location (`where`) when both
are available, or whichever is present. This distinguishes the same XPath in
different parts.

For rules that can flag different items at the same location, v4 also uses an
internal item identifier. The baseline stores only the `item-sha256=` digest
of that identifier's canonical JSON. For example, a recorded `CMT005` for one
comment cannot suppress an orphaned comment with a different ID in the same
part. For a dangling relationship reference (`REL001`), the identifier includes
the relationship ID and the attribute that uses it, such as `r:embed` or
`r:link`. Fidelity rules with their own discriminators keep using those keys.

For a moved comment (`FID021`), the digest identifies its author, the
comment text, the old and new selections and both surrounding paragraphs.
The baseline stores no excerpts. Inserting a paragraph above the move
leaves the key unchanged. Moving the same note to the same quoted words
in a different clause requires a separate review.

For `PKG004` and `REL002`, the key includes the severity before project
overrides. For example, a missing optional drawing and a missing slide image
can share a relationship ID. Accepting the drawing warning still leaves the
image error visible. The same distinction protects `STY001` when the XPath
does not identify the style element, as can happen with a default namespace.

For `FID001` and `FID008`, losing the last occurrence of a construct has
a different key from losing only some occurrences. For `FID004`–`FID007`,
the same distinction applies to repeated comment, footnote, endnote,
header or footer text. For example, accepting the loss of one of two
identical comments still leaves a finding visible if both vanish. The key
also includes the rule's severity before project overrides. Exact counts
stay out of the key. A drop from 2 to 1 can match a drop from 200 to 199, but
neither matches a drop to zero. Use an expectation when the count matters.
Since 0.16.0 the key of a header, footer or note that is gone ends in
`change=missing`, also for the backup copy of a text box. An entry that accepted
a rewording does not hide a later loss.

### Additional paragraph losses

`FID003` has no amount in its key below a tenth of the text. From there on, since
0.16.0, the key names the tenths that are gone: accepting a loss of 8% accepts
neither 12% nor 90%. If the loss moves to another tenth, up or down, the
finding returns. While `FID003` reports the loss, the paragraph removals
stay at `FID014` INFO by default.

If the baseline accepts the main text's `FID003`, each newly missing
[paragraph that qualifies as a loss](../evidence/docx-lost-paragraphs/README.md)
gets a `FID014` WARN. This also applies when one paragraph returns and
another of the same length disappears. Use `--fail-on warn` to stop the
check. The default error threshold still passes that warning.

Short labels, moves, tracked deletions and edits within a paragraph do
not qualify. The check uses the main text, excluding the fallback copy.
An ignore or expectation for `FID003` alone does not trigger the warning.
Declare a requested removal with `change = "removed"` and the paragraph's
`before` text. Matching on `lost` would miss this warning because the
baseline adds that field after expectations run. Explicit severity settings
for `FID014` still apply.

New v4 baselines mark main-text removals that did not qualify as losses
with `lost=false`. This keeps a move from accepting a later loss of the
same paragraph. [Older entries can be ambiguous](compatibility.md#unreleased-after-0160).

### Other fidelity findings

For `FID018`, the key of a revision that is gone is the one 0.15.0 wrote. When
something is left of it, that text and its place are part of the key. Accepting
one change of a revision accepts neither another change nor its loss.

For tracked changes, `FID009` and `FID010` keep the number lost in the key.
They also distinguish partial from total loss. If the source changes, a
recorded loss of one of two identical insertions cannot hide the loss of
the only remaining insertion. The same applies to tracked deletions and
to revision presence in footnotes and endnotes.

For `FID016`, the key distinguishes whether any
fields of the same kind remain in the story. Losing one of two `REF` fields
and losing the only `REF` field are separate errors, even if the missing
field points to the same bookmark. The key keeps the number lost and the
bookmark names in a digest.

The baseline records only eligible findings. For example, a corrupt ZIP
(`PKG002`) prevents the checker from reading the document. The next run
must still report that failure even if an older baseline lists it.

### PowerPoint shape names

Two boxes named `Caption` on the first slide both appear as `slide1/Caption`.
If only the first extends beyond the slide, accepting its `PPT004` warning
should still let CI catch the second moving off the slide later.

When the name repeats on a slide, baseline v4 uses the shape ID
(`p:cNvPr/@id`) to distinguish the boxes. It tracks both shapes in an
overlap (`PPT006`) and the affected set for a missing font (`PPT007`).
Repeated uses of that font in one box count once. A uniquely named shape
keeps its baseline entry when its ID changes.

If the ID is missing, invalid or shared by namesakes, the checker uses
the shape's position among those names in slide XML. Review the baseline
if an editor reassigns IDs, reorders shapes that rely on position or
changes which names repeat. An editor that swaps IDs between namesakes
can move an allowance to another shape. `PPT000` remains an
[incomplete check](#incomplete-checks).

For text overflow (`PPT001`, `PPT003`), off-slide shapes (`PPT004`) and
overlap (`PPT006`), v4 uses the severity before project overrides. An
overlap can change size and still match an accepted warning. If it reaches
the error threshold, the checker reports it again. A change to a lower
severity also requires review. Use the same fonts when comparing results
because font substitution can affect overflow severity.

### Migrate to baseline v4

Versions since 0.15.0 read and write v4. Reading v1, v2 or v3 exits
with code `2`. A v3 file lacks the information needed to distinguish a
partial loss from a total loss. Changing the version number by hand cannot
recover it. Version 0.14.2 uses v3. When both baseline
options are supplied, the checker validates the input version
before writing. Use `--write-baseline` alone to create the new file.

1. Keep the old file for rollback. Check a known, reviewed revision of the
   inputs without `--baseline`. Use the same working directory, paths and
   comparison source as CI. Inspect the raw findings too, since the writer
   records them before policy filtering.
2. Fix unexpected losses before recording anything. Write a **new** file
   with `--write-baseline baseline-v4.json`. Exit `0` confirms the write.
3. Run with `--baseline baseline-v4.json --show-suppressed`. Review each
   hidden finding and check that a known regression still fails. Switch CI
   and the checker version together after review.

For example, use the same pair for all three commands.

```sh
ooxml-integrity check edited.docx --against original.docx --no-config
ooxml-integrity check edited.docx --against original.docx --no-config --write-baseline baseline-v4.json
ooxml-integrity check edited.docx --against original.docx --no-config --baseline baseline-v4.json --show-suppressed
```

For a project policy, see the [example config](example-config.toml).

### Incomplete checks

Neither a baseline nor an expectation can suppress a failed check
(`INT001`), an unavailable source comparison (`FID000`), an unmet request
(`EXP001`) or an error that prevents part or all of a file from being
checked (`PKG000`–`PKG002`, `PKG006`–`PKG009`, `XML001`, `CMT006`, `FTN003`,
`END003`, `STY003`, `NUM005`, `PPT000`, `REV008`). An `XML001` warning for an
unreachable part remains eligible. If the part later becomes reachable and
raises an error, that warning's baseline entry cannot hide it.

`--write-baseline` warns about omitted findings on stderr and exits `0`
when it writes the file. A subsequent check still reports the errors at
the default threshold, even with matching entries in the
baseline. A project can make an explicit exception in its config with a
scoped `[[ignore]]` and a reason, or change the rule's severity.

## Changes the edit was asked to make

Some edits remove what `compare()` protects, on purpose: accepting or rejecting
a named revision lowers the revision count (`FID001`), rewriting a header
without tracking changes that story (`FID007`), editing a note's text untracked
changes its body (`FID005`). Declare such a change as an expectation. The
checker lists a matching edit as expected and raises `EXP001` if a required
expectation matches nothing. [Incomplete checks](#incomplete-checks) remain
in `findings`. For example, `--expect FID000` leaves a failed comparison
visible and the default exit code remains `1`.

```toml
[[expect]]
code = "FID001"
path = "out/accepted/*.docx"
reason = "the pipeline accepts Counsel's pending insertion"
match = { tag = "ins", before = 2, after = 1 }

[[expect]]
code = "FID007"
reason = "the release step rewrites the draft number in the header"
match = { story_kind = "header", variant = "default" }
```

An `[[expect]]` path uses the same wildcard syntax as `[[ignore]]`. For
files on disk, relative patterns start in the **working directory of the checker**.
Finding a config in a parent directory or passing `--config ci/policy.toml`
does not move that starting point. Run from the project root for patterns
written relative to it. An absolute pattern fixes the location across runs.

For example, `path = "out/*.docx"` covers `out/fee.docx`, `./out/fee.docx`,
`out/../out/fee.docx` and the absolute path to that file. It excludes
`out/nested/fee.docx`, `other/out/fee.docx` and `out/../other/fee.docx`.
Use `./*` for files directly in the working directory and `./` for its
whole tree. Bare `*` and `**` cover every file. A leading `**/` can match
at any depth, including outside that tree.

The checker recognises aliases of the working directory and of the literal
directory prefix of an absolute pattern. Within that scope, names matter.
A shortcut called `copy.docx` to `out/fee.docx` does not match `out/*.docx`.
Parent steps use the host's path conventions. Put `..` before any wildcards
in a pattern. After a wildcard it only matches a literal `..` in the supplied path.

In Python, pass the edited path as `file` to `expect()` to select rules.
Omitting it applies all supplied expectations. For bytes and streams,
`verify()` matches the label as supplied, without looking it up on disk.

Since 0.15.0, the checker reports the first addition of a tracked construct
in the main document as `FID002` INFO. For example, use
`--expect FID002:tag=rStyle,before=0,after=1` to require exactly one first
character style reference. It checks the count only. The style name and
its location need separate verification.

`match` names values the finding must carry: `part`, `where`, or any key of its
`extra`, which `check --json` prints for every finding. The fidelity findings an
expectation usually names carry these:

| code | `extra` keys | values |
| --- | --- | --- |
| `FID001`, `FID002` | `tag`, `before`, `after` | `tag` is the counted element: `commentReference`, `footnoteReference`, `endnoteReference` and `sectPr` (both 0.10.0), `ins`, `del`, `moveFromRangeStart` for a tracked move (0.16.0), `sdt`, `drawing`, `tbl`, `hyperlink`, `pStyle`, `rStyle`, `numPr`, `tblHeader`; the counts are numbers |
| `FID003` | `before`, `after`, `tracked_deleted` | main-document text lengths in characters; `tracked_deleted`, when present, the text the edit kept as new tracked deletions |
| `FID004`-`FID006` | `body`, `author`, `lost`, `in_source` | `body` is the comment, footnote or endnote text, whitespace-normalised; for notes also `change` (0.16.0), as for `FID007`, in a backup copy of a text box too |
| `FID007` | `story_kind`, `variant`, `body`, `change`, `lost`, `in_source` | `header` or `footer`; `default`, `first` or `even`; `change` (0.16.0) is `changed` for a rewording, a WARN, and `missing` for a loss, an ERROR |
| `FID008` | `story_kind`, `variant`, `tag`, `before`, `after` | as `FID007`, with a `tag` as for `FID001` |
| `FID009`, `FID010` | `tag`, `body`, `lost`, `in_source` | `tag` is `ins` or `del`; `body` the revision text |
| `FID011` | `author`, `date`, `source_text_sha256`, `additional_text`, `additional_characters` | the earlier insertion's author and date, the text added under them |
| `FID012` | `story`, `tag`, `author`, `count` | `story` is `document`, `header/default` (and the other slots), `footnotes` or `endnotes`; `tag` is `ins`, `del`, `moveFrom` or `moveTo` |
| `FID013` | `story`, `author`, `unchanged_words`, `changed_words`, `deleted`, `inserted` | `story` as for `FID012` |
| `FID014` (0.8.0) | `story`, `change`, `before`, `after`, `before_original`, `after_original` | `story` as for `FID012`; `change` is `changed`, `added` or `removed`; the texts are the paragraph with tracked changes accepted (`before`, `after`) and rejected (`*_original`), whitespace normalised; `lost` is `true` on the WARN for a paragraph that is gone (unreleased), and absent otherwise |
| `FID015` (0.10.0) | `referenced`, `lost`, `references`, `names` | `referenced` is `fields`, `links` or `nothing`, what in the edited file still points at the lost bookmarks; `names` lists them; `references` is absent when nothing points at them |
| `FID016` (0.10.0) | `story`, `kind`, `before`, `after`, `lost`, `targets` | `story` as for `FID012`; `kind` is the field's kind, such as `REF`, `TOC` or `PAGE`; `targets` lists the bookmarks the lost fields pointed at |
| `FID018` | `story`, `body`, `tag`, `author`, `date`, `revision`, `lost`, `in_source` | `story` as for `FID012`; `body` is the visible text; `revision` (0.16.0) is `gone`, `shortened` or `altered`; `lost` counts the original characters no longer there in order, and is null for an altered revision too long to compare |
| `FID019` (0.16.0) | `before`, `after`, `paragraphs` | the marker in the source, the text it became, and how many paragraphs show it |
| `FID020` (unreleased) | `style`, `paragraphs` | the id of the paragraph style, empty when a table style or the defaults gave the list; the numbers of the paragraphs in the edited file |
| `FID021` | `story`, `comment`, `author`, `before`, `after`, `before_paragraph`, `after_paragraph`, `before_paragraph_sha256`, `after_paragraph_sha256` | `story` is `document`. Match `comment` and the selections `before` and `after` to allow a specific move. Paragraph numbers locate the selections. The digests distinguish equal quotes in different paragraphs. |

Values compare as text. In TOML, use strings, booleans or finite numbers
in `match`. Quote dates and times exactly as they appear in the finding,
for example `match = { date = "2026-08-14T16:20:00Z" }`. Parsing an unquoted
timestamp can lose the original spelling of the time zone or fractional
seconds. Unquoted dates and times, `nan` and infinities are configuration
errors, even on optional expectations.

Each entry needs a `reason`.
`required = false` allows a finding without requiring it, for a change the
checker may or may not report, such as `FID009` for a direct edit inside an
insertion that holds another author's nested deletion. On the command line,
`--expect FID001:tag=ins,before=2,after=1` declares one for every file checked;
values there cannot contain commas. The JSON report lists matched findings under
`expected` with the reason, SARIF marks them suppressed with it, and a baseline
never records or absorbs `EXP001`. In Python, `expect(findings, expectations)`
returns the kept findings, with any `EXP001`, and the expected ones.
When constructing an `Expectation` directly in Python, you can also pass
values such as `datetime.date` or `Decimal`. For a value that JSON cannot
represent, `EXP001` records the same text that the checker compared.

An expectation states which change is allowed, not what the result must look
like: `FID007` for a header accepts any change to that header's text, or only a
rewording with `change = "changed"` (0.16.0). Prefer that form: without it the
expectation also accepts a header that is gone. Combined
with the other checks it still caught, in the
[review-history benchmark](../evidence/review-history-benchmark/expectations/README.md),
tools that edited the document title instead of the requested header.

A correct tracked edit loses nothing, so it draws no error to expect. To check
that it landed where it was asked to, expect `FID012`, the INFO finding that
lists the tracked changes an edit added, per story (`document`, a header or
footer slot such as `header/default`, `footnotes`, `endnotes`), kind and author:

```toml
[[expect]]
code = "FID012"
reason = "the pipeline revises the header as Benchmark Editor, tracked"
match = { story = "header/default", author = "Benchmark Editor" }
```

A tracked edit made anywhere else leaves this unmatched and fails with `EXP001`.

Where the result is known, expect the text itself. `FID014`, an INFO finding
(0.8.0), lists every paragraph whose text the edit changed, with
the text before and after, tracked changes accepted and rejected. Declare the
paragraph the edit was asked to change as it read (`before`), the text it was
asked to produce (`after`), and that it was changed in place
(`change = "changed"`), with the text as `FID014` reads it: runs of spaces,
tabs and breaks as one space, none at either end, a non-breaking hyphen as
`-`, a soft hyphen as nothing:

```toml
[[expect]]
code = "FID014"
reason = "the task replaces 'disputed amount' with 'disputed sum'"
match = { story = "document", change = "changed", before = "Fees are payable within forty-five days of receipt of a valid invoice. The Client may withhold disputed amount.", after = "Fees are payable within forty-five days of receipt of a valid invoice. The Client may withhold disputed sum." }
```

An edit of another span or no edit at all leaves this unmatched and fails
with `EXP001`, and so does an edit of another paragraph. `after` alone is not
enough: it accepts any changed paragraph that ends up with that text. Given
`Pay within 30 days.` followed by `Legacy clause.`, an edit that leaves the
first alone and rewrites the second into `Pay within 60 days.` matches
`after = "Pay within 60 days."`; with `before = "Pay within 30 days."` it
fails. `change = "changed"` requires the paragraph to stand where it stood: an
edit that splits it, merges it with a neighbour, or deletes it and adds
another is listed as paragraphs removed and added, and fails. In the
review-history benchmark this expectation caught the two damaged outputs no
other rule or expectation reported: a tool rewrote the wrong words inside
another reviewer's pending insertion and lost nothing.

With `--fail-on warn`, a paragraph the edit was asked to remove has to be declared
too (unreleased). Each removed paragraph is a finding of its own:

```toml
[[expect]]
code = "FID014"
reason = "the task removes the clause on late fees"
match = { story = "document", change = "removed", before = "A late fee of 2% is due for every month of delay." }
```

What the match cannot tell:

- **Repeated paragraphs.** `before` names a paragraph by its text, not its
  place. Where two paragraphs read the same, an edit of either matches. Add
  `where`, the paragraph's number in the edited story as `FID014` reports it
  (`where = "document/p12"`), when the paragraphs before it do not change.
- **Numbering.** That number counts paragraphs in reading order, including
  empty ones. In `mc:AlternateContent`, `FID014` reads and numbers only the
  first branch. Editing just the fallback copy of a text box leaves the
  expectation unmatched. Adding or removing an earlier paragraph shifts
  the number.
  Automatic list numbers (`1.`, `(a)`) are not paragraph text: renumbering a
  list is no `FID014` change and cannot be expected this way.
- **Other changes.** The match says the named paragraph changed as asked, not
  that nothing else did. Every other changed paragraph is still listed as
  `FID014`, which does not fail the default gate: INFO, or WARN when a
  paragraph is gone from the main text (unreleased). To fail on those too,
  raise the rule: with `FID014 = "error"` under `[severity]`, each paragraph
  change no expectation names is an error, and the expected one is still
  listed as expected.

## Defects the source already had

A document an edit starts from can already be broken: a comment an earlier
tool orphaned, a style nobody defined. `check --against` reports those in the
edited copy too, so the edit fails for damage it did not do. A baseline cannot
help when every run brings a different document, as when an agent edits
whatever a user uploads. `--introduced` (0.10.0) checks the source as well and
fails only on what the edit added:

```bash
ooxml-integrity check edited.docx --against original.docx --introduced
```

A finding the source already has is listed as suppressed with the reason
`already in the source (--introduced)`, as config and baseline suppressions
are: in `--show-suppressed`, in the JSON report's `suppressed` list and in
SARIF. The JSON report also gets `"introduced": true`.

What counts as the same finding:

- **The same code, part and message.** The message names the item, such as the
  comment id, the style name or the relationship id, but not where it sits.
  Inserting a paragraph moves every later finding's XPath, so the location
  does not have to match.
- **Counted.** A source with one orphaned comment absorbs one finding. A second
  orphaned comment with the same message is still reported.
- **The same location first.** When the edited copy has more of a finding than
  the source, the ones reported are those at a location the source does not
  have.

Never set aside, whatever the source has:

- lost or changed content (`FID`), which describes the edit itself;
- a check that did not complete (`INT001`) and an expectation (`EXP001`);
- any finding that says part of the file was not checked: `PKG000`–`PKG002`,
  `PKG006`–`PKG009`, `XML001`, `CMT006`, `FTN003`, `END003`, `STY003`,
  `NUM005`, `PPT000` and `REV008`.

A source that cannot be read absorbs nothing, and its `FID000` still fails the
run. A `.pptx` comparison is not implemented, so its `FID000` fails the run
with or without `--introduced`.

What it cannot tell:

- **A message that carries a position.** `TBL001` and `TBL002` name the table
  and row by number (`table 1, row 1: ...`), so a table inserted earlier makes
  an inherited table finding look new. The run then fails; it does not pass
  on a finding that should fail.
- **An edit that fixes one and breaks another the same way.** If one paragraph
  of the source names a missing style, and the edit fixes it but gives another
  paragraph the same missing style, the counts balance and nothing is
  reported. The messages have to be identical: a comment finding names the
  comment id, so anchoring one comment and orphaning another is reported.

Config applies first, so an `ignore` or a severity of `off` removes a finding
before it is matched; expectations and the baseline apply after.
`--write-baseline` records eligible findings before `--introduced` is applied.

## Findings in the pull request, not in a log

Omit `fail-on` to use the same threshold as the CLI. An explicit input
overrides the project config. Starting with `v0.14.2`, the job summary
shows the effective threshold when findings fail the step.
The step still publishes reports for findings that fail the gate. A report
error fails the step even if the human-readable check passed. Give
`json-report` and `sarif` separate, writable file paths.

```yaml
- uses: Dmitry-Kov/ooxml-integrity@v0.16.0
  id: docs
  continue-on-error: true
  with:
    files: "out/**/*.docx"
    against: templates/master.docx
    sarif: ooxml-integrity.sarif

- uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: ooxml-integrity.sarif

- run: exit ${{ steps.docs.outputs.exit-code }}
```

A SARIF report makes findings available in the pull request review, alongside
the changes that caused them. Suppressed findings remain in the report with
their reasons, so reviewers can also inspect the exceptions.

## Before a commit

The [pre-commit](https://pre-commit.com) hook runs `ooxml-integrity check` on
staged `.docx` documents, `.pptx` presentations, `.potx` templates and
`.ppsx` slide shows.

```yaml
repos:
  - repo: https://github.com/Dmitry-Kov/ooxml-integrity
    rev: v0.16.0   # 0.10.0 and earlier have no hook
    hooks:
      - id: ooxml-integrity
```

The hook has no source to compare with, so it reports what one file shows on
its own: broken references, orphaned comments, text that does not fit its box.
What an edit lost needs `--against`, in CI or from the command line. The
project's config file applies as it does there, and `args` passes options:

```yaml
      - id: ooxml-integrity
        args: [--fail-on, warn]
```


## Bounded archive processing

DOCX and PPTX inputs are ZIP packages, so the checker applies finite resource
budgets before decompressing their members. The defaults allow 4,096 entries, a
256 MiB archive, 16 MiB central directory, 512 MiB total expanded data,
128 MiB in one expanded member, and a 1,000:1 per-member compression ratio.
Over-budget input is `PKG007`;
unsafe, traversal-like or duplicate normalised part names are `PKG008`.

The same limits cover `check()`, `check_pptx()`, and both files read by
`compare()`. They can be overridden in the project config or with an
`ArchiveLimits` object in the Python API. See [archive resource limits](archive-limits.md)
for the exact order of checks, configuration keys, and reproducible memory/time
measurements.

The [browser demo](../demo/README.md) uses the package's default archive limits
and runs without project configuration, severity overrides or baseline
suppressions. It also limits each input file to 25 MiB and each check to 60
seconds. Use the CLI or Python API when the workload needs custom limits or
repository policy.
