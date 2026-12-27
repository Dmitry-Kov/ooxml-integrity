# A rewording must not change what a reviewer proposed

[The first version](../docx-story-rewording/README.md) of the warning for reworded
headers and notes let some losses through as warnings. An independent review of
that change reproduced them in Word and on a public document. Nothing was
released with it. This record covers the correction to `FID005`–`FID007` and
`FID018`.

| What went wrong | Now |
| --- | --- |
| Words of an old pending deletion counted towards the half that must be left. `Confidential` beside a deleted `ity agreement` could disappear with a warning. | Only text that shows with the source's pending changes accepted counts. |
| Pending revisions were compared by their number of characters. `Draft 4` could become `Draft 9` inside another reviewer's insertion. | The characters, their order, the spaces between them, the kind, author and date must match. |
| A pending deletion could get other text of the same length while the visible text stayed the same. Only `FID014` INFO noticed. | `FID018` ERROR. This gap was older than the first version. |
| Two edited notes were paired in the order of the part, so the same edit could pass or fail. | As many notes as possible are paired. When not all can be, those that kept most of their text come first. |
| A baseline entry for a reworded backup copy of a text box also hid its later loss, and a note's backup finding had no `change`. | The loss has its own key, and `change` is set for notes too. |

An untracked rewording beside revisions that survive is still a warning.
Splitting a revision into runs, renumbering it, or adding text beside it changes
nothing.

## Review-history captures and labelled corpus

Measured on 2026-12-22 with the development checkout after 0.15.0. All 636
outputs get the same exit code, errors and warnings as before the correction.
None of them contains one of these defects, so this shows only that nothing else
moved.

| Original classification | Outputs | Default, error | Default, warn | Planned, error | Planned, warn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Review history damaged | 69 | 57 | 61 | 67 | 69 |
| History preserved, task incomplete | 30 | 4 | 8 | 22 | 26 |
| History preserved, task completed by external tool or agent | 477 | 56 | 116 | 12 | 12 |
| History preserved, task completed by reference implementation | 60 | 6 | 14 | 0 | 0 |

The 220 labelled pairs also give the same result: 95 true positives, 0 false
positives and 16 false negatives at error level.

## Public documents

The [earlier edits](../docx-story-rewording/README.md#public-documents) of the
1,811 comparable files give the same counts. Four of these files, all from
LibreOffice's tests, have text in a pending revision of a header or note. The
script changed each of the nine text elements in turn.

| Edit | Before | After |
| --- | --- | --- |
| One character of a pending insertion replaced (4) | 3 ERROR, 1 WARN | 4 ERROR |
| One character of a pending deletion replaced (5) | 5 without a finding | 4 `FID018` ERROR, 1 without a finding |
| Run split, revisions renumbered, part rewritten (9 each) | no finding | no finding |

The deletion that is still missed is a footnote deleted as a whole, in
`tdf141660.docx`. It shows no text to recognise it by.

## Word for Mac

Word 16.118 on macOS 27.3 read all 14 files of [seven synthetic pairs](word/PROTOCOL.md)
as the protocol expected. The files were opened read-only and are unchanged.
[Texts and hashes](word/observed.json).

| Pair | Word shows | Checker |
| --- | --- | --- |
| Visible word removed beside an old deletion, in a header, footnote and endnote | the word, then nothing | ERROR |
| The same word deleted with tracking | rejecting restores it | no finding |
| Digit changed inside a pending insertion | `fee 40`, then `fee 90` | ERROR |
| Digits changed inside a pending deletion | rejecting gives `March 31`, then `March 13` | `FID018` ERROR |
| Only the text beside the revisions changed | the revisions are the same | WARN |

The first reading returned no text because of a variable name in the script. The
script was fixed and the same files were read again.

## Limits

- Text added inside another reviewer's insertion with that reviewer's author and
  date is an ERROR. So is a second tracked edit by a tool that gives every edit
  the same author and date, because the two cannot be told apart. Version 0.15.0
  reports both the same way.
- A run of whitespace counts as one space, as in every text rule. A removed space
  is a change.
- Moving a whole revision to another place in its text is a warning.
- A note whose whole text is a pending deletion is not compared by `FID018`.
- When the lost and new texts of one part make more than 10,000 pairs, or their
  revised texts more than 10 million characters to read, every loss stays an ERROR.
- The public sample has only nine such text elements, from one project.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-rewording-history/measure.py --corpora corpora/ > NEW_PATH.json
```

[results.json](results.json) is the run described here. Without `--corpora` the
script replays only the files in this repository.
