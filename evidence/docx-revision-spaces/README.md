# Pending spaces between new words

A sixth independent review of the change behind
[new words beside a pending revision](../docx-revision-neighbours/README.md) found one
harmless edit that failed. It was reproduced before anything was changed. Tests of the
fix then turned up a loss that passed. Nothing was released with either. This record
covers `FID005`–`FID007`.

| What went wrong | Now |
| --- | --- |
| A pending insertion of one space stands between `net` and `charges`, beside an ordinary space. Both words are replaced and both spaces stay: `the`, `network fees`. Nothing runs together in either reading, and the edit was an ERROR. The same with `a deposit` and `the annual fee`. | WARN |
| Two pending spaces of one author stand near each other. The words between them are replaced and one of the two is gone. The one that is left was taken for both, and the edit was a WARN. | ERROR |

Both were there in the versions before as well.

## What is compared

A pending space has no letters, so
[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) finds it again by
the words around it. Some letters of a replaced word can be the same: a word that was
cut in two or closed up is still that word. But `net` is also the beginning of
`network`. The checker took the space for one that had moved, and looked for it inside
the new word.

- Whole words and the characters of revisions now tell where a pending space stands.
  Letters that two other words have in common are left out of that.
- Such letters on the other side of a pending space that stayed are not the same
  letters.
- Two pending spaces of one revision can still come together when the word between them
  is taken out. Then as many characters of whitespace are left. When there are fewer,
  one is gone.

## Random texts

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`f7b3b99` of the same pull request.

In the first kind both words around one pending space or phrase are replaced by two of
twelve words, some of which hold others, such as `net`, `network` and `cabinet`. The
text with everything rejected tells whether words ran together.

| Words joined only when rejecting | Texts | Now | Before |
| --- | ---: | --- | --- |
| no, or visible when accepting too | 67,416 | WARN in all | ERROR in 549 |
| yes | 11,965 | ERROR in all | ERROR in all |

In the second kind only spaces are pending, up to five of them. The words are a few
short ones that occur again and again, which is hard on a matching by words.

| What happened | Texts | Now | Before |
| --- | ---: | --- | --- |
| a pending space is gone | 31,901 | ERROR in all | WARN in 1,895 |
| an ordinary space beside a pending insertion is gone | 3,081 | ERROR in all | WARN in 2 |
| neither | 45,018 | ERROR in 3,218 | ERROR in 6,271 |

The errors in the last line are listed under Limits. The texts are short and
artificial: these are kinds of change, not rates.

## Earlier measurements

The scripts of the earlier records were run again.

- [New words beside a revision](../docx-revision-neighbours/README.md), 47,336 random
  texts, and [every joint](../docx-revision-joints/README.md), 37,861: every answer is
  the same as in [the last record](../docx-revision-neighbours/README.md).
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. Only the times, the
  memory and the digest of the checker's code differ.

The keys of `FID018` did not change: 15,203 random pairs of texts have the ones
`f7b3b99` wrote. `fidelity.py` is the same file.

**Time.** The pending spaces of one revision were all looked at again for each of them.
3,200 in one note took 185 milliseconds and now take 5, and the whole check of that
file 0.2 seconds instead of 0.4. Twice as many now take twice as long.

## Word for Mac

Word 16.118 read the files of the review with every revision accepted and with every
revision rejected. [Its texts](word-readings.json) are the review's observations, with
a digest of the parts of each of the 40 files. Word was not opened again for this
change. In 8 of the 32 comparisons they give, rejecting everything in Word runs two
words together, and those 8 are an ERROR. The other 24 are a WARN.

## Limits

- When a whole word is found again on the other side of a pending space, the space
  counts as one that moved. `the`, space, `net` that becomes `net`, space, `a` is an
  ERROR when no ordinary space stands there: rejecting gives `neta`, and before `net`
  stood apart from the word behind it.
- A pending space that directly follows its own revision, or another one's space after
  it, belongs to that revision. Words typed on both sides of it are not reported when
  rejecting joins them.
- The limits of [the last record](../docx-revision-neighbours/README.md) stay.

## Reproduce

```sh
python evidence/docx-revision-spaces/measure.py > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here, with `--earlier` naming the `src` directory of `f7b3b99`.
