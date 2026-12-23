# How much whitespace a revision had, and where

An eighth independent review of
[a pending space beside another revision's space](../docx-revision-shared-spaces/README.md)
found a loss that still passed and an edit that no longer did. Both were reproduced
before anything was changed. Nothing was released with them. This record covers
`FID005`–`FID007`.

| What went wrong | Now |
| --- | --- |
| Two pending insertions have one author and one time: a space between `any` and `one.`, and two spaces behind the stop. The edit replaces `one` by `item` and takes the first insertion out. Accepting gives `anyitem.` instead of `any item.`, and the edit was a WARN with exit 0. | ERROR |
| `any`, a pending space, `one`, a pending ` listed`. The edit writes `another` for `any one` and moves the space of ` listed` out of the insertion, beside it. Both spaces are still there, and the edit was an ERROR. With another author it was a WARN. | WARN |

The first one was there in the versions before too. The second came with the last one.

## What is compared

When the word between two pending spaces is taken out, they come together in one place.
[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) allowed that when
the place is as wide as there are spaces. But two spaces behind a stop are two characters
already.

- **Whitespace is added up.** Two spaces are in one place only when it is at least as
  wide as both were together. One that stands alone there may be narrower than before.
  The same holds for a space that went to a place where another one stayed.
- **An edge is compared where it is.** Whitespace beside a character of a revision is
  followed to the same character in the edited text. It became ordinary text only when
  ordinary whitespace stands directly there now that did not before. So a space typed
  farther away does not pass for it, and a new word on the other side does not matter.

`w:id`, the number of elements and the author of the other revision tell nothing here,
as before.

## Random texts

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`9030bb6` of the same pull request. The script writes 24,000 texts with one to four
revisions, most of one author and time: one to three spaces, alone or at the edge of a
pending word. Half of the ordinary words are replaced. In some texts one lone space is
taken out, in some the word between two revisions is, and in some an edge becomes
ordinary text.

| Words | A lone space | What else | Texts | Now ERROR | WARN | Before ERROR | WARN |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| a few again and again | is gone | a word between two revisions is taken out | 275 | 275 | 0 | 260 | 15 |
| a few again and again | is gone | an edge became ordinary text | 615 | 615 | 0 | 609 | 6 |
| a few again and again | is gone | nothing else | 1,837 | 1,836 | 1 | 1,790 | 47 |
| a few again and again | all are there | a word between two revisions is taken out | 728 | 92 | 636 | 107 | 621 |
| a few again and again | all are there | an edge became ordinary text | 1,441 | 291 | 1,150 | 300 | 1,141 |
| a few again and again | all are there | nothing else | 3,104 | 78 | 3,026 | 78 | 3,026 |
| each occurs once | is gone | a word between two revisions is taken out | 523 | 523 | 0 | 502 | 21 |
| each occurs once | is gone | an edge became ordinary text | 1,251 | 1,251 | 0 | 1,240 | 11 |
| each occurs once | is gone | nothing else | 3,643 | 3,643 | 0 | 3,570 | 73 |
| each occurs once | all are there | a word between two revisions is taken out | 1,507 | 87 | 1,420 | 89 | 1,418 |
| each occurs once | all are there | an edge became ordinary text | 2,922 | 417 | 2,505 | 433 | 2,489 |
| each occurs once | all are there | nothing else | 6,154 | 0 | 6,154 | 0 | 6,154 |

Of the 8,144 losses 173 passed before, and one does now. In that text the words repeat, one
space is narrower than before and two others can have come together: the file does not
tell that one is gone. It was an ERROR before. Another 42 texts in which every space is
still there are no error any more, and no other answer changed.

The errors that are left where every space is there are the ones of the version before.
In the 14 of them that were read one by one, words run together or part for a reader who
rejects or accepts all: an ordinary space beside a revision came or went with the edit.
With repeated words, a whole word can also be found again on the other side of a pending
space.

The texts are short and artificial: these are kinds of change, not rates. The review's
own sweep replaces the word before two pending spaces 12 times. All 12 losses are found
now, one was before. The 36 edits that keep every space are a WARN, as before.

## Earlier measurements

The scripts of the earlier records were run again.

- [Beside another space](../docx-revision-shared-spaces/README.md), 80,000 random texts,
  [pending spaces](../docx-revision-spaces/README.md), 160,000,
  [new words beside a revision](../docx-revision-neighbours/README.md), 47,336, and
  [every joint](../docx-revision-joints/README.md), 37,861: every answer is the same as
  with `9030bb6`.
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. Only the times, the
  memory and the digest of the checker's code differ. This run had a low priority, so its
  times are longer. At normal priority the costliest case takes 8.3 seconds, and 8.2
  before.

The keys of `FID018` did not change: 15,165 random pairs of texts have the ones
`9030bb6` wrote. `fidelity.py` is the same file. 3,200 pending spaces with one of them
gone take half a second to compare, as before, and half as many take half as long.

## Word for Mac

Word was not opened for this change. The review read 15 of its files with Word 16.118,
with every revision accepted and with every revision rejected.
[Its texts](word-readings.json) have a digest of the parts of each file. In the 3 of 9
comparisons in which two words run together in Word that were apart for a reader who
accepts, the checker ends with exit 1. The other 6 end with exit 0.

## Limits

- One place grew by as much as another space was wide, and that space is gone. The file
  is the same as one in which it moved there, so it is a WARN if no words run together.
- A space of one author that is gone beside a space of another one is not reported while
  the words stay apart for a reader who accepts all and for one who rejects all. It
  matters only when the two are decided differently.
- When an edge became ordinary text and stays where a reader who rejects had none, the
  edit is an ERROR, as before.
- The limits of [the last record](../docx-revision-shared-spaces/README.md) stay.

## Reproduce

```sh
python evidence/docx-revision-space-widths/measure.py > NEW_PATH.json
```

This needs the development dependencies and takes about 40 seconds in one process.
[results.json](results.json) is the run described here, with `--earlier` naming the `src`
directory of `9030bb6`.
