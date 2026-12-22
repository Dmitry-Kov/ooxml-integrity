# What survives when an editor rewrites a tracked change?

In [the fee example](../../examples/docx-redlines-320/api-3.2.0/pay-comment.docx)
the deleted text still ends with a space in the XML. Rejecting the deletion
in Word produced “Pay oldfees.” Restoring only `xml:space="preserve"`
[restored the separation](../../examples/docx-redlines-320/controls/pay-space.docx).
In [the move example](../../examples/docx-redlines-320/api-3.2.0/move-edit.docx)
the destination has both boundaries, but the source is gone. Reject All
left the clause before “Middle” instead of after it.

These are [earlier observations in Word for Mac 16.118](../docx-redlines-320/README.md).
The runs below used saved packages and the development checker, Python
3.12.16 and lxml 6.2.1. No new Word operations were performed. The
[space report](https://github.com/JSv4/Docxodus/issues/1998) and
[move report](https://github.com/JSv4/Docxodus/issues/1999) include small
reproductions. The rules apply to files from any producer.

## What the checker reads

Run `ooxml-integrity check` on the output **before a Word save**. No
source file is required. Use `--against source.docx --introduced` to
set aside matching findings already present in the source.

| Rule | Condition | What to inspect |
| --- | --- | --- |
| `TXT003` WARN | An edge of `w:delText` contains an XML space, tab, CR or LF without effective `xml:space="preserve"`. | Compare the deleted run and its neighbours with the source. Rejecting the change may join words. |
| `REV005` ERROR | A range marker lacks a decimal `w:id`, or the direction and numeric ID do not identify one start followed by one end. | Check both boundary positions, including siblings after the closing paragraph. |
| `REV006` ERROR | A start lacks a usable `w:name`, or the exact name fails to identify one source start and one destination start. | Recover the other side from the original before trusting Reject All. |
| `REV007` ERROR | An inline `w:moveFrom` or `w:moveTo` falls outside its own kind of range, lies inside multiple such ranges or contains a boundary of that kind. | Inspect the placement of the run and the boundaries around it. |

The check reads Transitional XML in the main part and related headers,
footers, footnotes and endnotes. It follows internal relationships and
uses the first representation of `mc:AlternateContent`. Move ranges stay
within one text flow. Each note and text box has its own flow. A range
may cross paragraphs. A paragraph mark in `w:rPr` can precede its range
start and is excluded from the inline check.

- [XML whitespace handling](https://www.w3.org/TR/xml/#sec-white-space)
  lets an ancestor set preservation until a closer declaration overrides
  it. `default` cancels inherited preservation. Interior spaces and
  nonbreaking spaces alone do not trigger `TXT003`. The warning identifies a
  risk. A single file cannot show whether the attribute was ever present.
- The [source](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.movefromrangestart?view=openxml-3.0.1)
  and [destination](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.movetorangestart?view=openxml-3.0.1)
  can use different range IDs. A start with `+005` pairs with an end
  with `5` on the same side. The destination can come first. The
  [inline move](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.movefromrun?view=openxml-3.0.1)
  has its own revision ID. Text, author, run counts and wrapper IDs do
  not pair ranges.
- Missing ends leave the starts available for name checks. In an interval
  with ambiguous boundaries the checker avoids attributing the same defect
  to every wrapper. A missing end can leave the rest of that direction
  ambiguous, and a missing start can affect preceding runs. Two definitely
  overlapping ranges still trigger `REV007` on a shared inline move.

The checks cannot detect a space already stripped from the text, a move
removed in full, or every change to the contents of two surviving ranges.
They do not require identical text on the two sides or infer the intended
move from empty containers. They do not evaluate custom XML moves, comments,
all markup compatibility choices or Word's full accept/reject semantics.
`fix` leaves these findings for review. A warning trips `--fail-on warn`.
An error trips the default gate.

## Corpus and false alarms

[Corpus results](corpus.json) cover every tracked DOCX at
[19d4c8c](https://github.com/Dmitry-Kov/ooxml-integrity/tree/19d4c8ce55cb2f13301eec19b6f084cfc026f16d).
The [scanner](corpus.py) checks each Git blob against that snapshot and
runs the checker once per SHA-256 of the ZIP bytes. It fails on an
incomplete new check. The digest of the existing findings matched the
parent checkout using the same Python environment.

| Population | DOCX | With deleted text | With move markup | Any new rule |
| --- | ---: | ---: | ---: | ---: |
| Paths | 1,820 | 1,379 | 595 | 13 |
| Distinct ZIP bytes | 1,167 | 806 | 346 | 12 |
| Distinct outside `examples/docx-redlines-320/` | 1,071 | 766 | 320 | 0 |

We reviewed every flagged path against the saved XML and controls.
**No unexpected findings were identified.** All 13 paths belong to the
Redlines series. The two `pay-comment.docx` outputs are byte-identical.
The counts overlap.

- Eleven paths have `TXT003`. The unprotected endings are “old ”,
  “EUR 40,000 ” and the nested “any ”. The three corresponding
  [space controls](../../examples/docx-redlines-320/controls/) have
  preserved endings. The [end-only control](../../examples/docx-redlines-320/controls/word-ends.docx)
  still has the space risk.
- One [17.2.0 output](../../examples/docx-redlines-320/cli-17.2.0/word-body.docx)
  has two `REV005` errors for missing ends, IDs 5 and 8. Restoring the
  two ends removes both errors. The [3.2.0 output](../../examples/docx-redlines-320/api-3.2.0/word-body.docx)
  already has both ends.
- Four paths have `REV006`. In `heading` and `move-edit` only the destination
  survives. In `move-target` only the source survives. The
  [Word resave of heading](../../examples/docx-redlines-320/word/heading-resave.docx)
  still has the lone destination range even though Word rewrote the
  wrappers as insertions. The [spacer control](../../examples/docx-redlines-320/api-3.2.0/move-spacer-edit.docx)
  has both sides.
- No captured file triggered `REV007`. [Synthetic tests](../../tests/test_revision_integrity.py)
  exercise orphan, overlapping and split wrappers, as well as clean
  cross-paragraph, inherited-space and alternate-representation controls.

## Paired controls and mutations

We also ran [in-memory variations](controls.py) of the documents outside
the Redlines series. The script selects the first directly protected
`w:delText` with an XML space character at an edge in each eligible
document. For moves it uses the intact single-move examples. Each series
starts from the original. All controls and mutations check the exact
codes, severities, counts and part names for the four new rules.

| Change from the preceding state in each series | Files | Expected result |
| --- | ---: | --- |
| Move `xml:space="preserve"` up to the run | 716 | No new finding |
| Override it with `default` on the text | 716 | `TXT003` |
| Rename both sides and use `+000201` and `201` on the source boundaries | 320 | No new finding |
| Remove the source end | 320 | `REV005` |
| Also remove the source start, keeping the moved run | 320 | `REV006` and `REV007` |
| Also remove the source wrappers and paragraph mark | 320 | `REV006` |

The [recorded run](controls.json) had no false alarms on 1,036 controls
and no mismatches on 1,676 mutations. These are tests of XML structure.
The files include deliberate damage elsewhere and many variants of the
same source. Most unmodified files have no independent label for these
new conditions. Neither exercise estimates a population false-positive rate.

## Replay of saved comparisons

[Results](redlines.json) for two sets of captures agreed. Each row counts
comparison outputs, including duplicates. [The earlier observations](../docx-redlines-320/observations.csv)
record unprotected deletions, the surviving side and the end position
independently of the new rules. [Replay](replay.py) predicts the additions
from those fields and verifies all previous findings, XML measurements
and decompressed part hashes. “New exit 1” counts changes from exit 0 to 1
at the default threshold with the original input supplied.

| Engine | Outputs | TXT003 | REV005 | REV006 | Any new rule | New exit 1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Python-Redlines API 3.0.0 | 9 | 0 | 0 | 0 | 0 | 0 |
| Python-Redlines API 3.1.1 | 9 | 0 | 0 | 0 | 0 | 0 |
| Python-Redlines API 3.2.0 | 54 | 17 | 0 | 3 | 18 | 2 |
| Docxodus CLI 17.2.0 | 54 | 14 | 18 | 3 | 20 | 11 |
| Docxodus CLI 17.3.0 | 54 | 17 | 0 | 3 | 18 | 2 |

The engines ran different cases. Accepting earlier changes can also
remove the markup that these rules need. The table cannot rank engines.

## Reproduce

Use the development installation from [CONTRIBUTING.md](../../CONTRIBUTING.md)
in a checkout with the snapshot in Git history. The first commands use
only tracked files. Replay without `--runs` checks the 21 archived engine
outputs, the saved Word files and the controls.

```sh
kit=evidence/docx-revision-integrity
python "$kit/corpus.py" | diff -u "$kit/corpus.json" -
python "$kit/controls.py" | diff -u "$kit/controls.json" -
python "$kit/replay.py"
python -m pytest tests/test_revision_integrity.py tests/test_docx_redlines_retest.py
```

For the parent digest use the same environment with that commit's package
first on the Python path. Compare with `prior_findings_sha256` in the JSON.

```sh
base=$(mktemp -d)
git archive 19d4c8ce55cb2f13301eec19b6f084cfc026f16d src | tar -x -C "$base"
PYTHONPATH="$base/src" python "$kit/corpus.py" --previous
```

For all 180 comparisons, follow the [capture instructions](../docx-redlines-320/REPLAY.md)
with the published checker in its separate environment. Then use this
checkout's Python and the directory that contains all five captures.

```sh
python "$kit/replay.py" --runs "$work/runs" | diff -u "$kit/redlines.json" -
```
