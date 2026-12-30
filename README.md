# ooxml-integrity

[![CI](https://github.com/Dmitry-Kov/ooxml-integrity/actions/workflows/ci.yml/badge.svg)](https://github.com/Dmitry-Kov/ooxml-integrity/actions/workflows/ci.yml) [![PyPI](https://img.shields.io/pypi/v/ooxml-integrity)](https://pypi.org/project/ooxml-integrity/) [![Python](https://img.shields.io/pypi/pyversions/ooxml-integrity)](https://pypi.org/project/ooxml-integrity/) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.16.0/LICENSE) [![Dmitry-Kov/ooxml-integrity MCP server](https://glama.ai/mcp/servers/Dmitry-Kov/ooxml-integrity/badges/score.svg)](https://glama.ai/mcp/servers/Dmitry-Kov/ooxml-integrity)

After a script, library or AI agent edits a `.docx`, `ooxml-integrity` compares
the result with the original to flag lost comments, tracked changes and
footnotes. It also [checks whether text fits its box in a `.pptx`](#decks-does-the-text-fit-the-box).
Checks run locally, without rendering, network access or model calls.

```bash
pip install ooxml-integrity
ooxml-integrity check edited.docx --against original.docx
```

Two agents changed the fee in a contract from **EUR 12,000 to EUR 14,000**.
The first was asked to be quick, the second not to disturb anything else.
Word for Mac opened both copies without warning.

**Comment missing.** The edit removed the anchor. The note is still in the file,
but Word hides it.

<p><picture>
  <source srcset="docs/word-fee-detached.png">
  <img src="https://raw.githubusercontent.com/Dmitry-Kov/ooxml-integrity/main/docs/word-fee-detached.png" alt="The first copy shows EUR 14,000 in plain text with an empty margin.">
</picture></p>

**Comment visible.** Word shows M. Reviewer's note and the tracked change to the fee.

<p><picture>
  <source srcset="docs/word-fee-anchored.png">
  <img src="https://raw.githubusercontent.com/Dmitry-Kov/ooxml-integrity/main/docs/word-fee-anchored.png" alt="Word shows M. Reviewer's comment beside EUR 14,000 and tracks the change from EUR 12,000.">
</picture></p>

[Full Word screenshot](https://raw.githubusercontent.com/Dmitry-Kov/ooxml-integrity/v0.16.0/docs/word-comparison.png) ·
[See how a comment loses its anchor](https://dmitry-kov.github.io/ooxml-integrity/comment/)

To check the first copy, clone the repository and run the command from its root.

```bash
git clone --depth 1 https://github.com/Dmitry-Kov/ooxml-integrity
cd ooxml-integrity
ooxml-integrity check runs/t4_fast_table/agreement.docx --against corpus/base.docx
```

```text
runs/t4_fast_table/agreement.docx: 2 error(s), 0 warning(s), 5 info
  [ERROR] CMT005  comment id=1 is orphaned - present in comments.xml but anchored to nothing - the reviewer's note is invisible in Word
            -> word/comments.xml
  [ERROR] FID001  comment anchors: 2 -> 1 (1 lost)
  [INFO ] FID014  document: paragraph 15 changed: 'EUR 12,000' -> 'EUR 14,000'
            -> document/p15
  ...
```

The two errors give exit code `1`, which fails a CI job. Use `--json` for
machine-readable output or `--sarif report.sarif` for code scanning.

To let Claude Code check its own edits, add the [MCP server](docs/mcp.md).

```bash
claude mcp add ooxml-integrity -- ooxml-integrity mcp
```

**Who uses the checker?** [Adeu](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/tests/test_cross_platform_integrity.py#L75-L87)
checks edited DOCX files in CI.
[Lawgent](https://github.com/WenzhuoXu/lawgent/blob/070f1a08d6d300ee532d7c019371978f2b9ad0e8/legal_helper/documents/integrity.py#L105-L184)
includes findings in its edit reports.

We [retested fixes](docs/upstream.md#fixes-and-retests) in Python-Redlines,
Docxodus, ibisOffice and docx-cli. Browse
[56 discussions in 22 repositories](https://dmitry-kov.github.io/ooxml-integrity/adoption/#records)
or try [three examples from the December retests](docs/upstream.md#reports-from-the-december-retests).

**Editing contracts or review drafts?** Try a [30-minute DOCX pilot](docs/pilot.md)
with one before/after pair on your machine. You can
[describe the workflow](https://github.com/Dmitry-Kov/ooxml-integrity/issues/new?template=docx-pilot.yml)
without sharing a document. The issue is public.

**Next:** [browser demo](https://dmitry-kov.github.io/ooxml-integrity/) ·
[interactive demos & CI benchmark](#interactive-demos-and-ci-benchmark) ·
[CI action](#in-ci) · [MCP server for agents](docs/mcp.md) ·
[Python API](#from-python) · [`fix`](docs/fix.md) ·
[decks](#decks-does-the-text-fit-the-box) · [rules and coverage](docs/rules.md) ·
[how it started](docs/research.md#the-finding) ·
[limitations](docs/research.md#limitations)

## Two questions

A document can lose all its styles, footnotes and revisions and still be
internally consistent. The checker therefore supports two kinds of inspection.

**Are the internal references intact?** Check comments, footnotes, styles,
numbering, relationships and tracked changes within one file.

```bash
ooxml-integrity check report.docx
```

Since 0.16.0, the checker also flags unprotected
whitespace in deleted text and broken tracked moves. In one Word example,
rejecting a deletion produced “Pay oldfees.” even though the space was
still in the XML. [Examples, controls and corpus results](evidence/docx-revision-integrity/README.md).

**What did the edit lose?** Compare construct counts and text with the source.
This can find losses even when the edited file has no broken references.

```bash
ooxml-integrity check edited.docx --against original.docx
```

In 0.17.0, the comparison can also catch a review comment that
moved from the fee to the renewal date even though both passages and
the comment survived. [Moved comments and limits](evidence/docx-moved-comment-anchors/README.md).

When the original may already be broken, as with a document a user uploads to
an agent, add `--introduced` (0.10.0) to fail only on what the edit added. A
finding the original already has is listed as suppressed instead; lost content
always counts. [What counts as the same finding](docs/configuration.md#defects-the-source-already-had).

Exit codes are `0` for no findings at or above `--fail-on` (default `error`),
`1` when such findings exist, and `2` for a usage error. Use `--json` for
machine-readable output and `--quiet` to print only findings that fail the run.
Since 0.15.0, [`--summary-only`](docs/ci-summary.md) gives CI
the verdict and counts without file names or document excerpts on stdout.
If you use a baseline, [review the v4 migration](docs/configuration.md#migrate-to-baseline-v4)
before upgrading from 0.14.2 or earlier, and [which entries to record again](docs/releases/0.16.0.md#baseline-entries-to-record-again)
before upgrading from 0.15.0. For 0.17.0, [review the affected entries](docs/releases/0.17.0.md#review-your-baseline)
before accepting new results.

### Require the requested edit

An unchanged file can pass a comparison. To require a specific change, declare
it before editing. In this checkout, [milestones.toml](docs/milestones.toml)
requires paragraph 15 of the sample contract to show EUR 14,000 with changes
accepted and EUR 12,000 with changes rejected. Run from the repository root.

```bash
ooxml-integrity check runs/t2_pres/agreement.docx --against corpus/base.docx \
  --config docs/milestones.toml --coverage
```

| File to check against `corpus/base.docx` | Expected result |
| --- | --- |
| `runs/t2_pres/agreement.docx` | Exit 0. Both views match the request. |
| `runs/t2_bare/agreement.docx` | Exit 1. Rejecting revisions fails to restore the old amount (`EXP001`). |
| `runs/t4_fast_table/agreement.docx` | Exit 1. The same requirement fails and a comment loses its anchor (`CMT005`, `FID001`). |
| `corpus/base.docx` | Exit 1. The fee never changed (`EXP001`). |

The paragraph number belongs to this template. The example permits other
edits and does not verify the reviewer's identity. See the
[configuration guide](docs/configuration.md) for matching rules.

## Interactive demos and CI benchmark

These demos need no installation or document upload.

- **Which edit kept the comment?** [Compare two edits to the same cell](https://dmitry-kov.github.io/ooxml-integrity/comment/).
  The walkthrough replays recorded checks. Switch between the two copies to
  see which one kept the comment attached to EUR 14,000.
- **Did the review survive?** [Run three checks in your browser](https://dmitry-kov.github.io/ooxml-integrity/review/)
  with Pyodide or [repeat them in the CLI](examples/docx-review/README.md).
  Check a hidden reply in WordCraft, a paragraph split in ibisOffice and a
  rejected insertion in Jubarte. You can repair the WordCraft reply and
  download the rechecked DOCX.
- **Which operations kept both comments?** [Explore 40 DOCX outputs](https://dmitry-kov.github.io/ooxml-integrity/transfer/)
  from Pandoc, python-docx, docx-editor and docxcompose. Compare saved checker
  results with observations from Word for Mac, or
  [download the files and repeat the checks](evidence/docx-comment-transfer/README.md).

### What would CI catch?

We [replayed](evidence/docx-ci-thresholds/README.md) 636 saved outputs from 30
editing tasks on two contracts. At the default threshold (`error`) the checker
blocks:

| Attempts | 0.15.0 | 0.16.0 |
| --- | ---: | ---: |
| 69 that damaged the review history | 39 | 57 |
| the same 69, with the intended edits declared | 41 | 67 |
| 477 by external tools that did the task and kept the history | 116 | 56 |
| the same 477, with the intended edits declared | 12 | 12 |

With the edits declared, `--fail-on warn` blocks all 69 and the same 12, in both
versions. In earlier Word for Mac checks, five of those 12 files failed to open
and three hid a reply.

Two changes make the difference. [A reworded header or footnote](evidence/docx-story-rewording/README.md)
is a warning now, and in 60 of the 116 attempts that edit was the task.
[A bullet turned into the text `&#8226;`](evidence/docx-list-markers/README.md) is an
error. One tool, since fixed, wrote all 28 outputs with that damage, so the
higher numbers say little about other tools.

A block can have an unrelated cause. We developed rules on these examples,
so the counts cannot predict accuracy on new documents.
[Compare thresholds and review the 12 blocks](evidence/docx-ci-thresholds/README.md) ·
[Original benchmark](https://dmitry-kov.github.io/ooxml-integrity/benchmark/) ·
[Original evidence](evidence/review-history-benchmark/README.md)

## Three repairs, and no more

Most findings cannot be repaired from the file: putting back a lost comment,
style or tracked change means guessing what was there. `fix` makes only the
three repairs whose result is unique, and checks the copy again before writing
it.

```bash
ooxml-integrity fix edited.docx -o repaired.docx
```

- **anchor-replies** (`CMT005`): a reply whose parent comment is anchored is
  given its parent's range, in the order Word writes a thread. In Word for Mac,
  the reply appears in its thread only after the repair.
- **renumber-revisions** (`REV001`) assigns fresh numeric IDs to eligible
  duplicates in the main document. It leaves notes, headers, footers,
  ambiguous alternate representations and invalid IDs alone.
- **content-type** (`PKG010`): a related part's `Override` in
  `[Content_Types].xml` gets the content type its relationship type requires.
  Word for Mac refused all five Codex outputs that `fix` repairs this way, and
  opened the copy `fix` writes from one of them, with the reply in its thread.

Every other finding is listed as not repaired, with the reason. The input is
never changed. In the copy, only the repaired bytes differ, and every other ZIP
member is copied as stored. Exit `0` means a verified copy was written; `1`,
nothing to repair; `2`, a usage error or a package `fix` does not rewrite; `3`,
a failed re-check. [What it repairs, refuses and guarantees](docs/fix.md).

## Decks: does the text fit the box?

Text measurement for `.pptx` requires the optional `[pptx]` extra (`fonttools`):

```bash
pip install "ooxml-integrity[pptx]"
ooxml-integrity check deck.pptx
```

Without `[pptx]`, `check` still runs package and geometry checks on `.pptx`
files and reports `PPT000` (`ERROR`) because text widths could not be measured.

```
deck.pptx: 6 error(s), 4 warning(s), 1 info
  [ERROR] PPT001  text needs 144pt in a 40pt box - 104pt too tall (260% over), 3 line(s)
            -> slide1/OVER_huge_type_tiny_box
  [ERROR] PPT003  word wrap is off and the longest line is 304pt in a 182pt box
                  - 122pt runs outside the shape
            -> slide2/OVER_nowrap_single_line
  [WARN ] PPT004  shape extends 142pt past the right edge - content will be cut off
            -> slide3/OFFCANVAS_right
  [WARN ] PPT006  overlaps 'OVERLAP_upper_right' over 23% of the smaller shape
            -> slide3/OVERLAP_lower_left
```

Text fitting requires the effective font and size, which may be inherited
through runs, paragraphs, list styles, layout and master placeholders,
presentation defaults and themes. The checker resolves these values and reads
widths from the font's `hmtx`/`cmap` tables through `fontTools`. The related
[python-pptx discussion](https://github.com/scanny/python-pptx/issues/973)
describes the need for text measurement when fitting text.

In the reference-deck check against PowerPoint for Mac, all 21 checkable shapes
matched the predicted verdict and line count. Other renderers disagreed on a
shape close to its width limit. The checker reports predicted vertical
overflow of up to 5% as `PPT002 borderline`, and missing fonts as `PPT007`.
The [validation record](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.4.0/docs/powerpoint-validation.md)
gives the method and the limits of that comparison.

Later checks in `0.4.0` cover long basic-Latin words, TTC/OTC font members,
presentation slide order and each slide master's Latin theme fonts. Their
four dedicated decks add 29 recorded PowerPoint slide observations. The
[long-token](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.4.0/docs/pptx-long-tokens.md),
[font-collection](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.4.0/docs/font-collections.md),
[slide-order](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.4.0/docs/pptx-slide-order.md)
and [theme](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.4.0/docs/pptx-master-themes.md)
notes record the cases and their remaining limits.

## In CI

```yaml
- uses: Dmitry-Kov/ooxml-integrity@v0.16.0
  with:
    files: "out/**/*.docx"
    against: templates/master.docx   # optional, enables the fidelity check
    fail-on: error
```

Run the check after a generation script, agent edit or template merge, while
the source and edited files are still available for comparison.

The action writes a summary to the job page and can produce JSON and SARIF
reports. SARIF findings can appear as code-scanning annotations in a pull
request. The [configuration guide](https://github.com/Dmitry-Kov/ooxml-integrity/blob/v0.16.0/docs/configuration.md)
covers severity overrides, path-scoped ignores with a required `reason`, and
counted baselines for repositories that already have findings.

## From an agent

```bash
claude mcp add ooxml-integrity -- ooxml-integrity mcp
```

An agent can run the same checks on a document it has just edited, before it
returns the file. The local MCP server offers `check`, `compare`, `doctor` and
`fix`. The first two return a report with coverage and a one-line verdict.
`doctor` reports local capabilities. **`fix` can write a repaired DOCX copy**
to a specified output path. The server uses stdin and stdout and opens no socket.
The [MCP guide](docs/mcp.md) has the configuration for Claude Code, Codex and
OpenCode.

<!-- mcp-name: io.github.Dmitry-Kov/ooxml-integrity -->

## From Python

```python
from ooxml_integrity import check, compare

for f in check("edited.docx"):
    print(f.code, f.severity.value, f.message, f.where)

for f in compare("original.docx", "edited.docx"):
    print(f.code, f.message)
```

For a batch of DOCX files, import `check_many` from `ooxml_integrity` and
iterate over `check_many(inputs).items()`. Each input has its own entry in
order. For documents in memory, use a unique label such as
`LoadedPackage.open(data, label="contract.docx")` to keep the same key
across batches. See [how repeated names are handled](docs/compatibility.md#upgrading-from-0160-to-0170).

Python 3.9+. One core dependency: `lxml` (plus `tomli` on 3.10 and older,
only to read the config file); install `ooxml-integrity[pptx]` for `fonttools`
and `.pptx` text measurement. If the console script is not on your PATH,
`python -m ooxml_integrity check report.docx` works anywhere.

## What it reports

Every finding has a stable code and severity. The full rule tables for `.docx`
and `.pptx`, and how `--coverage` reports what was checked, are in
[docs/rules.md](docs/rules.md); the exact scope of each rule is in the
[support matrix](docs/support-matrix.md).

## Limitations

- The DOCX evidence corpus is 50 synthetic sources and 220 labelled pairs across
  five producers: 120 clean controls and 100 seeded-defect pairs, with 111
  error-level true positives and zero false positives or negatives
  ([recorded result](evidence/docx-beta/RESULTS.md)). The 100% precision and
  recall apply to that corpus and the 14 rules it labels. Version 0.16.0
  reports [16 of those 111 errors as warnings](evidence/docx-story-rewording/README.md#labelled-corpus). **Accuracy on customer
  documents has not been measured.**
- The [review-history benchmark](evidence/review-history-benchmark/README.md)
  used two contracts written for it, one version of each tool and agent, and one
  build of Word for Mac. It compares review content, not formatting or layout.
- PPTX evidence comes from PowerPoint for Mac; Windows and Slide Show mode are
  untested. Grouped shapes, tables, SmartArt and charts are not modelled,
  rotated shapes are only partially checked, and complex scripts are estimates.
- A separate [existing-revision tranche](evidence/docx-revisions/README.md) has
  30 pairs. Of its nine seeded defects the checker of the time found seven;
  0.4.2 finds all nine.
- The full list, with the numbers behind each, is in
  [docs/research.md](docs/research.md#limitations).

## Where this is going

The benchmark showed that tools and agents given the same request can
preserve or lose review information on the same document, and that a checker
told which change was requested separates the two. Its documents were written
for it. The next question is how the checker does on real reviewed documents
and the edits real pipelines make to them.

If your workflow includes automated DOCX edits followed by human review,
try a [30-minute pilot](docs/pilot.md) with one local before/after pair.
[Share feedback](https://github.com/Dmitry-Kov/ooxml-integrity/issues/new?template=checker-feedback.yml)
about a useful finding, false alarm, missed defect or setup problem. Include
the generator and checker versions, finding code and expected/actual behavior.
GitHub reports are public; attaching a document is optional.

**Keep confidential documents and their copies out of public issues.**
Describe the problem or attach a synthetic example. Review any report before
posting it, since filenames, author names and text may appear in the results.

For local troubleshooting, `anonymize` replaces supported content and checks
whether the findings reproduce. A successful scan can still miss sensitive
data in hidden fields, metadata or part names.

```bash
ooxml-integrity anonymize original.docx edited.docx -o share/
```

[What it replaces, what a reader can still learn, and how it was measured](docs/anonymize.md).

## Contributing and compatibility

See [CONTRIBUTING.md](CONTRIBUTING.md) for reproducible reports, development
setup, evidence requirements and the checks relevant to a PR.
[Compatibility and upgrades](docs/compatibility.md) explains rule codes,
severity, JSON/coverage versions, baseline migration and changes that can
affect a CI gate even in a patch release; each release's
[upgrade notes](docs/releases/) describe changed findings. For sensitive vulnerability reports,
use the private channel in [SECURITY.md](SECURITY.md).

## Repository layout

```
src/ooxml_integrity/   inspector, fidelity, fonts, pptx layout and checks,
                       coverage, doctor, policy, sarif, cli, MCP server
tests/                 labelled-corpus, story-fidelity and false-positive regressions
research/              corpus builders, mutators, calibration, renderer comparison
docs/                  research notes, configuration, support matrix, validation records
demo/                  browser checker, landing page, bundled fonts and examples
corpus/                reference .docx and .pptx, byte-reproducible
evidence/docx-beta/    50 producer sources and 220 labelled DOCX pairs
evidence/docx-revisions/  30 pairs with existing revisions and explicit known misses
evidence/review-history-benchmark/  frozen protocol, tool and agent captures, evaluation
runs/                  the first eight agent outputs, used as fixtures
action.yml             the GitHub Action
```

## License

MIT.
