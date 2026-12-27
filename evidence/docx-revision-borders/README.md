# The spaces at the edges of pending revisions

A third independent review of the change behind
[places of pending revisions](../docx-revision-places/README.md) found two more ways
to lose a space unnoticed. Both were reproduced before anything was changed.
Nothing was released with them. This record covers `FID005`–`FID007` and `FID018`.

| What went wrong | Now |
| --- | --- |
| Two reviewers deleted `now ` and ` on` around the word `here`. An edit changed the weekday at the end and dropped the space after `now`. Rejecting gives `nowhere on`, and the rewording was a WARN with exit 0. | ERROR |
| An insertion `right ` between `now ` and `here` became ` right `, and the space before it went. The visible text is the same, but rejecting gives `nowhere`. Only `FID014` INFO noticed. | `FID018` ERROR |
| A baseline entry for a shorter insertion also hid that second case. | It has another key. |

The first case was wider than the review's example. It also happened when one
reviewer made both deletions, when the lost space was ordinary text beside a
deletion, and in a note when a revision that holds only a space was lost beside
another one of the same kind. The opposite was wrong too: a space that only went
from a deletion to the text beside it made a harmless rewording an ERROR.

## One rule for both

A space belongs to what it separates. The checker looks at each place where a
pending revision borders on something else, in two readings of the text: every
revision accepted, and every revision rejected. A border is lost when two
characters that whitespace separated stand side by side.

- **The visible text is the same (`FID018`).** Any border that is lost or new in the
  text with everything rejected is an ERROR. The revisions whose own spaces
  changed are named.
- **Something was reworded (`FID005`–`FID007`).** If a revision holds other
  whitespace than before, no border may change in either reading. An ordinary space
  may come and go with the words beside it. Between the same two words it may not
  change where only the reader who rejects the revisions would find out.

More whitespace in one place, or a space inside instead of beside a revision, is no
change in either case. [revision_borders.py](../../src/ooxml_integrity/revision_borders.py)
holds the second rule.

## Do the two rules agree?

The script writes 80,000 random texts with insertions and deletions of two
reviewers, and a second version of each in which spaces cross the borders of
revisions or disappear. When the visible text stays the same, it asks `FID018`.
Then it adds a sentence to both versions, with another weekday in the second, and
asks whether that is a rewording.

| Rejecting the revisions gives | Pairs | `FID018` | With another weekday |
| --- | ---: | --- | --- |
| the same text, and so does every other decision | 55,059 | no finding | WARN |
| another text | 8,633 | ERROR | ERROR |
| the same text, but accepting some and rejecting others does not | 3,417 | no finding | WARN |

Every pair of a row had the same answer. The last row is a limit, see below. The
texts are short and artificial, so these are kinds of change, not rates.

## Other measurements

Measured on 2026-12-23 with the development checkout after 0.15.0.

| Files | Before | After |
| --- | --- | --- |
| 636 review-history captures, at both thresholds, with and without declared edits | [recorded counts](../docx-revision-places/README.md#other-measurements) | the same, output by output |
| 220 labelled pairs, error level | 95 true positives, 0 false positives, 16 false negatives | the same |
| 1,811 public files, unchanged and with one story reworded or emptied | recorded counts | the same |
| Public headers and notes with pending revisions | recorded counts | the same |
| 26 synthetic files saved by Word 16.118 with their revisions pending | `FID008` in 4 | the same |

None of the captures and public files contains one of these cases, so this shows
only that nothing else moved. The false `FID008` is a known separate defect: Word
joins insertions of one reviewer that touch.

**Equal notes.** The review also measured that 800 equal notes, all reworded alike,
took a dictionary each. Equal notes now share one, and the search looks at it once.

| Equal notes, all reworded | Seconds before | Seconds now | Memory before | Memory now |
| ---: | ---: | ---: | ---: | ---: |
| 400 | 0.071 | 0.004 | 8.5 MiB | 0.1 MiB |
| 800 | 0.325 | 0.014 | 37.6 MiB | 0.2 MiB |
| 5,000 | not measured | 0.43 | not measured | 3.5 MiB |

"Before" is the review's own measurement of commit `10a8a70`. Past one million
possible pairs of notes there is no pairing, and every lost note stays a loss.

## Word for Mac

Word 16.118 read the files of the review with every revision accepted and with
every revision rejected. [Its texts](word-readings.json) are the review's
observations. They were compared with the files here, and Word was not opened again
for this change. The checker's result agrees with all of them:

- Where rejecting gives `nowhere` instead of `now here`, there is an ERROR.
- Where it gives `now here`, with one space or two, there is none.

## Limits

- A space that matters only when neighbouring revisions are decided differently is
  not reported. With `right ` and `very ` inserted by two reviewers, a space that
  goes from the first to the second is such a case.
- Characters added to a revision are not a loss. An insertion that takes over an
  ordinary word, `[right]` that becomes `[here right]`, is reported only by `FID014`
  INFO, although rejecting it now removes `here` as well.
- A word between two revisions that is removed while another one is typed before
  the space of the second revision reads as a space the first one lost. That is an
  ERROR.
- One build of Word for Mac was asked.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-revision-borders/measure.py --corpora corpora/ > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here. It also had `--word-saved`, a directory with the 26 files Word
saved, which are not in this repository.
