# Where a pending revision stands is part of it

A second independent review of the change behind
[reworded headers and notes](../docx-rewording-history/README.md) found seven more
cases. All were reproduced before anything was changed. Nothing was released with
them. This record covers the correction to `FID005`–`FID007` and `FID018`.

| What went wrong | Now |
| --- | --- |
| A deletion of `1234` that became `9235` had the same baseline key as its complete loss. Accepting the first let the second pass with exit 0. | What is left of a revision is part of its key. |
| The message counted lost characters by the common start and end. It said that none of `1234` was left in `9235`. | The longest common sequence is counted: 2 of 4. |
| Text that moved from one side of an intact insertion to the other was an ERROR. | Only characters that went from one revision to the next count. |
| `March` before a text box with `Invoice` was read as `MarchInvoice` when the header had a pending revision, so changing it was an ERROR. | The box is read apart from the text around it. |
| When one note was edited with tracking and another without, the order of the notes in the part decided the result. | Kept notes and reworded notes are paired in one step. |
| Two deletions of one reviewer, `12` and `3`, could become `1` and `23`. Only `FID014` INFO noticed. | `FID018` ERROR. |
| `now here` could become `nowhere` inside a deletion, unnoticed. | `FID018` ERROR. |

## What FID018 compares now

It applies when the visible text of a header, footer, note or comment is the same.
Each pending revision must keep its characters, their order, the words they form
and their place in the visible text. Three outcomes are told apart in
`extra.revision`:

- `gone` and `shortened`: what is left is part of the original, in its place.
- `altered`: it holds other characters or spaces, or stands somewhere else.

None of the following is a finding: another division into runs or elements, new
revision ids, more or less whitespace in one place, a space inside instead of
beside the deletion, and a deletion and an insertion that touch in the other
order.

`FID008` and `FID010` report that a revision of some kind is gone. `FID018` still
reports beside them that another one was altered.

**The removed space** was outside the documented scope of `FID018`, which counted
non-space characters. It is included because the text a reviewer gets back is
different, as Word shows below, and because the measurements found no false alarm.

## Against what a review decides

The script writes 100,000 random texts with insertions and deletions of two
reviewers, and a second version of each with the revisions divided, moved,
shortened or changed. When the visible text stays the same, it rejects every
combination of the revisions in both versions and compares the results.

| Is the result the same for every combination? | Pairs | `FID018` |
| --- | ---: | ---: |
| Yes | 64,827 | 0 |
| No | 27,445 | 27,445 |
| No, but a deletion only got longer | 1,411 | 0 |
| No, but only when some are accepted and others rejected | 1,086 | 0 |

The last two rows are the limits below. The texts are short and artificial, so
these are counts of kinds of change, not rates for real documents.

## What an accepted finding can hide

The key of a revision that is gone is the one 0.15.0 wrote. Every other key holds
what is left of the revision, where it stands and the spaces around it. Version
0.15.0 counted characters only, so accepting the loss of `4` from `1234` also
accepted the loss of `1`. This was not in the review. It showed when the script
made two different changes to each random text and accepted the findings of the
first.

| Findings of the second change after accepting those of the first | Pairs |
| --- | ---: |
| At least one is left | 9,532 |
| None is left, and every decision gives the same text for both changes | 1,130 |
| None is left, and the second change did less damage | 55 |
| None is left, and only one of the two kinds listed under "Limits" differs | 19 |
| None is left, and only a space beside a deletion that is gone differs | 4 |

## Pairing

The best pairing has as many kept notes as possible and, among those, as many
reworded ones as possible. Taking the kept ones first and pairing the rest does
not reach it: a kept note may hold the only candidate for another one although a
second was free. [assignment.py](../../src/ooxml_integrity/assignment.py) builds a
rank-maximal matching instead. Tests compare it with an exhaustive search, and
notes are numbered by content, so their order in the file cannot matter.

The limits on work stay: 10,000 pairs of different texts and 10 million characters
for rewordings. A hundred notes with one revision each against a hundred that hold
all of these revisions take about 4 seconds here. 5,000 equal notes with one gone
take 0.01 seconds.

## Other measurements

Measured on 2026-12-22 with the development checkout after 0.15.0.

| Files | Before | After |
| --- | --- | --- |
| 636 review-history captures | 57 of 69 damaged and 56 of 477 completed blocked by default, 67 and 12 with declared edits | the same, output by output |
| 220 labelled pairs, error level | 95 true positives, 0 false positives, 16 false negatives | the same |
| 1,811 public files, unchanged and with one story reworded or emptied | [recorded counts](../docx-story-rewording/README.md#public-documents) | the same |
| 9 pending text elements in public headers and notes: one character replaced | 8 ERROR | 8 ERROR |
| The same 9: runs split, ids renumbered, part rewritten | no finding | no finding |

None of these files contains one of the seven cases, so this shows only that
nothing else moved.

## Word for Mac

Word 16.118 on macOS 27.3 read all 26 files of 13 synthetic pairs, in two rounds
with a [protocol](word/PROTOCOL.md) written before each. Every expected difference
in the text appeared, and none where the protocol expected none. In the two files
with a text box Word returns a `/` where the box is anchored, which the protocol
did not foresee. [Texts and hashes](word/observed.json) include a digest of the
unpacked parts, so the files can be written again and compared.

Word also saved each file under a new name with its revisions pending. Comparing
the original with that copy gives no `FID018` and no `FID005`–`FID007`.

It does give a false `FID008` in four of the 26. Word joins two insertions of one
reviewer that touch, and `FID008` counts elements: 3 became 2. Version 0.15.0 does
the same. This is a separate defect and is not changed here.

The first reading of the two pairs of notes put no space before the separator in
the script's output. The script was changed and all files were read again.

## Limits

- Text added to a deletion is not reported when all of its characters are still
  there. `FID014` INFO lists the paragraph.
- A space lost between a deletion and an insertion that touch is not reported. It
  matters only when one is accepted and the other rejected.
- A note whose whole text is a pending deletion is not compared, nor is one whose
  visible text occurs more than once.
- A baseline entry 0.15.0 recorded for a revision that got shorter no longer
  matches.
- When a deletion is gone, a space lost at the edge of its neighbour is not
  reported beside it.
- Two insertions of one reviewer that touch are read as one when a text was also
  reworded, because no decision tells them apart.
- `extra.lost` is null for a revision and a replacement whose lengths multiply to
  more than 10 billion.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-revision-places/measure.py --corpora corpora/ > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here. Without `--corpora` the script uses only this repository.
