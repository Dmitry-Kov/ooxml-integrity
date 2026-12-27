# A pending space beside another revision's space

A seventh independent review of the change behind
[pending spaces between new words](../docx-revision-spaces/README.md) found a loss that
still passed. It was reproduced before anything was changed. Nothing was released with
it. This record covers `FID005`–`FID007`.

| What went wrong | Now |
| --- | --- |
| Two pending insertions have one author and one time: a space between `any` and `one`, and ` listed` behind it. The edit replaces `one` by `item` and takes the first insertion out. Accepting gives `anyitem listed` instead of `any item listed`, and the edit was a WARN with exit 0. | ERROR |

With another author, or one second later, it was an ERROR before as well. The miss was
there in the versions before too.

## What is compared

A pending space can come together with a character of its own revision when the word
between them is taken out, so
[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) also looks for it
there. The space before `listed` was there all the time and passed for the one that is
gone. Whitespace that a revision had beside its own characters was only left out when it
stood between two of the spaces in question.

Now all of it counts that stands between the same two words that stayed. What is left
over can be a space that came from beside it. When no word stands between them any more
and the space of the other one is ordinary text now, that one is left out: a space may
stand inside a revision or beside it.

`w:id` tells nothing here, because Word gives new ones while saving. How the insertion
is divided into elements tells nothing either.

## Random texts

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`626359a` of the same pull request. The script writes 80,000 texts with one to four
revisions, most of one author and time. Some are only a space, others are words with or
without a space at their edges. Half of the ordinary words are replaced. In some texts
one of the lone spaces is taken out.

| Words | A pending space | Texts | Now | Before |
| --- | --- | ---: | --- | --- |
| each occurs once | is gone | 11,801 | ERROR in all | WARN in 448 |
| each occurs once | all are there | 28,199 | WARN in all | WARN in all |
| a few again and again | is gone | 12,022 | ERROR in all | WARN in 555 |
| a few again and again | all are there | 27,978 | ERROR in 945 | ERROR in 945 |

The errors in the last line are the first limit of
[the last record](../docx-revision-spaces/README.md): a whole word is found again on the
other side of a pending space. The texts are short and artificial: these are kinds of
change, not rates.

The review's own sweep replaces a word beside such an insertion 132 times on each side.
All 264 losses are found now with one author and time, 24 before. The 264 edits that
keep the space are a WARN, as before.

## Earlier measurements

The scripts of the earlier records were run again.

- [Pending spaces](../docx-revision-spaces/README.md), 160,000 random texts,
  [new words beside a revision](../docx-revision-neighbours/README.md), 47,336, and
  [every joint](../docx-revision-joints/README.md), 37,861: every answer is the same as
  in [the last record](../docx-revision-spaces/README.md).
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. Only the times, the
  memory and the digest of the checker's code differ.

The keys of `FID018` did not change: 15,203 random pairs of texts have the ones
`626359a` wrote. `fidelity.py` is the same file. 3,200 pending spaces of one revision in
one note take 5.5 milliseconds to look up, and twice as many take twice as long.

## Word for Mac

Word 16.118 read the files of the review with every revision accepted and with every
revision rejected. [Its texts](word-readings.json) are the review's observations, with
a digest of the parts of each of the 36 files. Word was not opened again for this
change. In 18 of the 28 comparisons they give, two words run together in Word that were
apart, and those 18 end with exit 1. The other 10 end with exit 0.

## Limits

- A pending space is gone, and a word was typed into the insertion beside it behind its
  first space. That space then stands alone and passes for the one that is gone. The
  file is the same as one in which the first space moved behind the new word.
- The limits of [the last record](../docx-revision-spaces/README.md) stay.

## Reproduce

```sh
python evidence/docx-revision-shared-spaces/measure.py > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here, with `--earlier` naming the `src` directory of `626359a`.
