# Pending spaces that went past other words

[Whole rows of pending spaces](../docx-revision-space-rows/README.md) let a space stay where
it is when only new words stand around it. A review found that this also excused a space
that had gone somewhere else, and that a deleted space could always go. Nothing was released
with either. This record covers `FID005`–`FID007`. `[ ]` is a pending insertion of one space
and `< >` a pending deletion.

| Edit | `ebdecde` | `91f2681` | `51158d6` | Now |
| --- | --- | --- | --- | --- |
| `data[ ]base records and signed papers` → `data base records and Signed[ ]Papers`. Rejecting gives "SignedPapers". | WARN | ERROR | WARN | ERROR |
| The same with `approved[ ]lists` at the end. | WARN | ERROR | WARN | ERROR |
| `data< >base records and signed papers` → `data base records and signed< >papers`. Accepting gives "signedpapers". | WARN | WARN | WARN | ERROR |
| `data[ ]base records and signed papers` → `data[ ]base records and Signed Papers`. The space is there. | WARN | WARN | WARN | WARN |
| `within 30[ ]days of receipt` → `within days[ ]weeks of receipt`. Both words were replaced, and one of the new ones stood on the other side. | WARN | ERROR | ERROR | WARN |
| `The Board[ ]meets in the town hall on Monday morning.` → `On[ ]Monday morning the Board meets in the town hall.` A clause moved, and the space is in another one. | WARN | ERROR | WARN | ERROR |
| `EUR[ ]500 per month and EUR 6000 per[ ]year` → `EUR 6000 per[ ]year and EUR[ ]500 per month`. Two items traded places, each with its space. | WARN | WARN | WARN | WARN |

`ebdecde` is the published state of the pull request, and the others are earlier commits of
it. Each example stands in a longer note of which more than half of the words stay. The
correction was searched twice for wrong answers before anybody else read it. The sixth row,
and more like the last one that an earlier state of the correction got wrong, came from there.

## What is compared

[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) pairs the words of a row
and the spaces in it that stand alone. These things changed.

- **A space between two new words stayed only when something tells that.** Two words more
  than before stand there: they were typed around it, as in `60[ ]days instead of 30 days`.
  Or as many words as before stand on each side of it, up to the next ones that stayed on
  their side: these were replaced, and one of the new ones can read as one from the other
  side did. Where the new words replace two others and nothing tells more, only the space went.
- **The two words around a space tell which one it is.** When they stand together once in each
  text, a space between them is the same one, wherever they are. When they stand together
  without it, and it is beside another word that had none there, it moved.
- **A space that is on the other side of words that stayed went there.** That counts when it
  was the only one between two words, or is now. When words traded places, a word that occurs
  several times, like "the", is no proof that a space went past it.
- **A deleted space is a space between two words.** For a reader who accepts, `data< >base` is
  one word, and the comparison had looked only at that. Now it tries both and keeps what
  leaves more of the text the same.

A word that only has other capitals is the same word. One letter alone is not: `A` and `a`
can be two clauses.

## Every place in six sentences

Measured on 2026-12-26 with the development checkout after 0.15.0. The space goes to every other
place between two words in three English sentences, a German, a French and a Russian one. Or it
stays. The two words around its old place and the two around the new one stay, get other
capitals or are replaced. The script makes the edit, so it knows whether the space moved.

| Edit | Texts | `ebdecde` | `91f2681` | `51158d6` | Now |
| --- | ---: | ---: | ---: | ---: | ---: |
| The space went past two words or more that stayed | 15,480 | 0 ERROR | 4,639 ERROR | 2,346 ERROR | 15,480 ERROR |
| It went past one word that stayed | 4,396 | 0 ERROR | 1,441 ERROR | 890 ERROR | 4,382 ERROR |
| It went to other words, and none that stayed stands between | 5,084 | 0 ERROR | 610 ERROR | 0 ERROR | 3,776 ERROR |
| It stayed, and the same words were changed | 25,528 | 25,528 WARN | 25,520 WARN | 25,528 WARN | 25,528 WARN |

With another word reworded, the published version calls none of these moves a loss. In the
third row 1,308 texts are a WARN now: no word that stayed stands between the two places, so the
file also reads as if the words around the space had been replaced. The 14 in the second row
went past one word, and words at both places or at one of them were replaced as well.

These are kinds of change, not rates.

## Earlier measurements

The scripts of the earlier records were run again.

| Record | Random texts | Every space is there and an ERROR, `51158d6` | Now |
| --- | ---: | ---: | ---: |
| [Pending spaces](../docx-revision-spaces/README.md) | 160,000 | 1,130 | 720 |
| [Beside another space](../docx-revision-shared-spaces/README.md) | 80,000 | 375 | 187 |
| [Widths](../docx-revision-space-widths/README.md) | 24,000 | 912 | 894 |

No loss that was an ERROR passes in them. The other texts of the first two records come from
eleven words that occur again and again, so a new word often reads as one that stood there.

- [Whole rows](../docx-revision-space-rows/README.md), 47,586 texts: 10 answers differ, all
  among the 1,736 in which the spaces that are left could hold the missing one. No answer is
  counted as right or wrong there.
- [The order of pending spaces](../docx-revision-space-order/README.md),
  [new words beside a revision](../docx-revision-neighbours/README.md) and
  [every joint](../docx-revision-joints/README.md): every answer is the same.
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. The times in it were
  measured at the lowest priority.

`FID018` does not use the changed code, so its findings and their keys are the same.

## Word for Mac

Word was not opened for this change. The review read notes of the first, third and fourth
kind in Word for Mac 16.118, after accepting and after rejecting everything. What it
showed is what this record says there.

## Limits

- A space that went past one word, while that word or both words at the new place were
  replaced as well, can be a WARN. The file is the same when only words were replaced.
- A new word that reads like one from the other side of the space, beside other new words, can
  make an ERROR of a rewording. A move of one word gives the same file.
- When two clauses with the same words around the space trade places, nothing tells which of
  the two places it had. The answer can be either.
- The limits of [the last record](../docx-revision-space-rows/README.md) stay.

## Reproduce

```sh
python evidence/docx-revision-moved-spaces/measure.py > NEW_PATH.json
```

It takes about half a minute. [results.json](results.json) is the run described here.
[results-ebdecde.json](results-ebdecde.json), [results-91f2681.json](results-91f2681.json) and
[results-51158d6.json](results-51158d6.json) are the same script with `--source` naming the
`src` directory of those commits.
