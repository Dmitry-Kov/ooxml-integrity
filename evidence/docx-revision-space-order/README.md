# Pending spaces in a row of new words

A ninth independent review of
[how much whitespace a revision had](../docx-revision-space-widths/README.md) found a
loss that still passed. It was reproduced before anything was changed. Nothing was
released with it. This record covers `FID005`–`FID007`.

| What went wrong | Now |
| --- | --- |
| Three pending insertions have one author and one time: a space between `any` and `one.`, two spaces behind the stop, and a space before `confirm`. The edit replaces `one` and `Please` and takes the first insertion out. Accepting gives `anyitem.` instead of `any item.`, and the edit was a WARN with exit 0. | ERROR |

With `Please` in place, or another author, it was an ERROR before as well. The miss had
been there since pending spaces are compared one by one, for deletions too.

## What is compared

All words between the three spaces are new, so only their order and their widths tell
which is which. [revision_borders.py](../../src/ooxml_integrity/revision_borders.py)
gave the first place to the first space and the second one to the second. The first
place then looked one character too wide, and the third space was put there.

- **Between two words that stayed, the order holds.** A space that found no place there
  can only have gone past one of those words. It is not looked for in the same row again.
- **What a row has more is counted for the whole row.** One place that is wider beside
  one that is narrower is no room for a space from elsewhere.
- **A row that has all its whitespace lost nothing.** Two spaces can have met, one can be
  narrower, and the rest can stand in other places between new words.
- **Whole words decide whether a space is gone.** `letter` and `partner` have letters in
  common. That is no sign that a space went past them.

## Every row, and random ones

Measured on 2026-12-24 with the development checkout after 0.15.0. "Before" is commit
`20bcac9` of the same pull request. First every row of two to four spaces that are one to
three wide, as insertions and as deletions, with every choice of replaced words and with
every one of them gone or none. Then 16,000 random rows of two to six spaces between
English words.

| Rows | Pending spaces | Texts | Now ERROR | WARN | Before ERROR | WARN |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2 spaces, every row | all are there | 126 | 0 | 126 | 0 | 126 |
| 2 spaces, every row | one is gone | 252 | 252 | 0 | 252 | 0 |
| 3 spaces, every row | all are there | 810 | 0 | 810 | 0 | 810 |
| 3 spaces, every row | one is gone | 2,430 | 2,430 | 0 | 2,406 | 24 |
| 4 spaces, every row | all are there | 5,022 | 0 | 5,022 | 0 | 5,022 |
| 4 spaces, every row | one is gone | 20,088 | 20,088 | 0 | 19,734 | 354 |
| random, a word between two is taken out and one is narrower | all are there | 301 | 120 | 181 | 108 | 193 |
| random, a word between two is taken out and one is narrower | one is gone | 279 | 279 | 0 | 274 | 5 |
| random, a word between two is taken out | all are there | 1,608 | 10 | 1,598 | 11 | 1,597 |
| random, a word between two is taken out | one is gone | 1,649 | 1,649 | 0 | 1,605 | 44 |
| random, one is narrower | all are there | 925 | 2 | 923 | 2 | 923 |
| random, one is narrower | one is gone | 931 | 931 | 0 | 923 | 8 |
| random, words replaced | all are there | 5,197 | 2 | 5,195 | 2 | 5,195 |
| random, words replaced | one is gone | 5,110 | 5,110 | 0 | 5,030 | 80 |

All 30,739 losses are found, and 515 were missed before. Of the 13,989 edits that keep
every space 134 are an ERROR, and 123 were before. The 12 new ones have two spaces that
met in a place narrower than both were together. That is the same file as one in which
a space is gone and another one is wider, and
[the last record](../docx-revision-space-widths/README.md) counts it as gone. The others
come from words that share letters, as before.

These rows are made to be difficult: they are kinds of change, not rates. In the review's
own sweep all 48 losses with other words and all 27 with other widths are found now. 11
and 4 were missed before. All edits that keep the spaces are a WARN.

## Earlier measurements

The scripts of the earlier records were run again.

- [Widths](../docx-revision-space-widths/README.md), 24,000 random texts: the one loss that
  was still missed is found now. Every other answer is the same.
- [Beside another space](../docx-revision-shared-spaces/README.md), 80,000 random texts,
  [pending spaces](../docx-revision-spaces/README.md), 160,000,
  [new words beside a revision](../docx-revision-neighbours/README.md), 47,336, and
  [every joint](../docx-revision-joints/README.md), 37,861: every answer is the same as
  with `20bcac9`.
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. This run had a low
  priority, so its times are longer. At normal priority the costliest case takes 8.2
  seconds, as before.

The keys of `FID018` did not change: 15,165 random pairs of texts have the ones
`20bcac9` wrote. `fidelity.py` is the same file. 3,200 pending spaces in one row, one of
them gone, take a tenth of a second to compare, and the time grows with their number.

## Word for Mac

Word was not opened for this change. The review read 10 of its files with Word 16.118,
with every revision accepted and with every revision rejected.
[Its texts](word-readings.json) have a digest of the parts of each file. In 5 of the 7
comparisons they allow, two words run together for a reader who accepts, and those 5 end
with exit 1. The other 2 end with exit 0.

## Limits

- A row in which one place grew by as much as another space was wide, and that space is
  gone, is the same file as one in which it moved there. It is a WARN if no words run
  together for a reader who accepts all or rejects all.
- The limits of [the last record](../docx-revision-space-widths/README.md) stay.

## Reproduce

```sh
python evidence/docx-revision-space-order/measure.py > NEW_PATH.json
```

This takes about 40 seconds in one process with two versions. [results.json](results.json)
is the run described here, with `--earlier` naming the `src` directory of `20bcac9`.
