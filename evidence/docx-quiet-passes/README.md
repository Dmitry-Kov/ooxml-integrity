# Four losses the comparison passed over

Checking an outside review of the checker turned up four ways to lose content or
a review mark while the default gate stays green. The third one came with a change
after 0.15.0; the others are in 0.15.0 too. Measured on 28 December 2026 with
Python 3.12.16 and lxml 6.2.1.

| What happened to the document | Before | Now |
| --- | --- | --- |
| Someone's pending tracked move was accepted or rejected in a long main text | `FID014` INFO, exit 0 also with `--fail-on warn` | `FID001` ERROR, "tracked moves: 1 -> 0" |
| A clause was deleted untracked while another one was moved with tracking | INFO, exit 0: the moved text counted twice and made up for the loss | `FID003` ERROR |
| A section shows the header of another section, and the two headers share half of their words | `FID007` WARN as for a rewording, exit 0 | `FID007` ERROR, as in 0.15.0 |
| A baseline accepted a small loss, then a larger one followed | exit 0 | exit 1 |

The last row has two cases. The key of `FID003` held no amount, so an accepted
loss of 8% of the text hid a loss of 90%. And 0.15.0 recorded a reworded header or
note with the same key as a lost one, so that entry still hid the loss.

## What changed

- `w:moveFromRangeStart` is one of the counted constructs, in the main text and in
  headers and footers. Word writes one for each move, however many pieces its text
  has. Accepting a move on request is declared like any other lost construct:
  `--expect FID001:tag=moveFromRangeStart`.
- The text volume counts a moved text once, where it stands now. Before, accepting
  a move in a short document was reported as lost text. Nothing was lost.
- A header whose text the source already shows in another section of the same kind
  is no rewording. Notes are not affected: one note may be corrected to say what
  another one says.
- The baseline key of `FID003` names the tenths of the text that are gone, from one
  tenth on. A smaller loss keeps the key of 0.15.0. The key of a lost header,
  footer or note now ends in `change=missing`.

The baseline format is still v4. Entries for a text loss of a tenth or more, and
for a lost or reworded header, footer or note, match no longer: the finding returns
once and can be recorded again.

## Measurements

[results.json](results.json) is this change, [results-before.json](results-before.json)
the checkout before it (`1a864ef`), [results-0.15.0.json](results-0.15.0.json) the release.

**Saved outputs.** Of the 636 review-history captures none changes its exit code, at
either threshold, with declared edits or without. So this finds nothing new there,
and blocks nothing more.

**Saved Python-Redlines outputs.** Four of the 21 outputs in
[an earlier record](../docx-redlines-320/README.md) no longer have the tracked move
of their source, all from the API of version 3.2.0. Each now gets
`FID001` ERROR for it. In one of them, `move-edit`, `FID003` had said that text was
lost, which was only the struck-out copy. All four already failed for other reasons,
so no exit code changes. [The replay](../docx-revision-integrity/replay.py) of that
record predicts this from its own reading of the XML; its observations and
[counts](../docx-revision-integrity/redlines.json) are unchanged.

**Public documents.** 1,840 of 1,887 could be compared.

| Case | Documents | 0.15.0 | Before | Now |
| --- | ---: | ---: | ---: | ---: |
| compared with itself: WARN or ERROR | 1,840 | 0 | 0 | 0 |
| opened and saved by python-docx: WARN or ERROR | 1,816 | 0 | 0 | 0 |
| one word changed in a header or footer: ERROR | 114 | 113 | 0 | 0 |
| the first section's header shown in every section: ERROR | 12 | 12 | 6 | 12 |
| tracked moves accepted: ERROR | 10 | 10 | 10 | 10 |

The moves in these ten documents are a large part of a short text, so accepting
them was an ERROR before as well, but for the wrong reason: `FID003` said that text
was lost. Now it is `FID001`.

## Limits

- The case with a long text and the baseline cases rest on synthetic files
  (`tests/test_tracked_move_losses.py`, `tests/test_story_rewording.py`,
  `tests/test_baseline_losses.py`), and the moves and headers of the public files
  were edited by a script, not by an editor.
- A move without range markers is not counted. `REV007` reports such a file.
- Two headers that trade places between sections are still not reported.
- Within one tenth a larger loss still matches the entry: 11% can become 19%.
  A loss that shrinks to another tenth returns as new.
- An untracked loss of less than 5% of the text, such as one clause of a long
  contract, is still `FID014` INFO.
- Nothing was opened in Word for this record.

```sh
python evidence/docx-quiet-passes/measure.py --corpora CORPORA > results.json
```

`CORPORA` is filled by `research/realworld_scan.py fetch`. `--source` names the
`src/` directory of another version.
