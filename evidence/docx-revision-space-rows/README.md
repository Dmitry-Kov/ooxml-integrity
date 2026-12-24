# Whole rows of pending spaces

After [the order of pending spaces](../docx-revision-space-order/README.md) was settled,
that change was searched three times for wrong answers before anybody else read it. These
kinds were found and reproduced, and most of them are older than that change. Nothing was
released with them. This record covers `FID005`–`FID007`. `[…]` is an insertion, `<…>` a
deletion, and all of them are pending.

| Edit | Before | `ebdecde` | Now |
| --- | --- | --- | --- |
| `the [final ]offer[ today] expires` → `the [final]price[ today] expires`. The insertion lost its space, and accepting gives "finalprice". | WARN | ERROR | ERROR |
| `any[ ]one at the desk. Confirm[  ]your choice` → `anitem at the desk. Confirm[ ]also[ ]your choice`. A space is gone, and behind words that stayed another one was divided. | WARN | WARN | ERROR |
| `any[   ]one[ listed]` → `anyitem[  listed]`. A space three characters wide is gone, and the one of the next word grew by one. | WARN | ERROR | ERROR |
| `the amount[ due],[ ] payable[ now]` → `the amount[ due ]owed[ now]`. The ordinary space is gone, and rejecting gives "amountowed". | WARN | WARN | ERROR |
| `the offer< today>.` → `the offers< today>.` Nothing pending changed. | ERROR | WARN | WARN |
| `Sign here.[  ]Please [ ]return` → `Sign here.[ ]Then[ ]kindly [ ]return`. All spaces are there. | ERROR | ERROR | WARN |
| `payment[  ]garden[ ]orchid[ ]window` → `bridge[  ]shipment[  ]colour`. All spaces are there. | ERROR | ERROR | WARN |
| `The[ final] offer stands.` → `The price is fixed. The[final] offer stands.` The insertion lost its space beside the old "The", and accepting gives "Thefinal". | WARN | ERROR | ERROR |
| `within 30[ ]days of receipt` → `within 30 days of the order or 30[ ]days of receipt`. The space is there. | ERROR | WARN | WARN |
| `pays <always >on the first day` → `pays <always>€ 20 on the first day`. Rejecting gives "always€ 20". | WARN | ERROR | ERROR |
| `The rent is paid< in cash> on the first day.` → `The rent is paid monthly<in cash>, on the first day.` The deletion lost its space, and rejecting gives "monthlyin cash". | WARN | ERROR | ERROR |
| `The fee is[ not] refundable.` → `The fee is still[not] refundable.` The insertion lost its space, and accepting gives "stillnot". | WARN | ERROR | ERROR |
| `within 30[ ]days or weeks` → `within 30[ ]weeks or days`. The space stayed, and other words stand there. | ERROR | WARN | WARN |
| `within 30[ ]days of receipt` → `within 60[ ]days instead of 30 days of receipt`. The space stayed there. | ERROR | WARN | WARN |
| 8,000 words, each deleted by one author, with the spaces between them inserted by another: processor time at the lowest priority | 6.0 s | 0.1 s | 0.8 s |
| 70 notes of 900 characters that hold the same pending word, all reworded: the same | 17.7 s | 0.5 s | 9.0 s |

"Before" is commit `91f2681` and `ebdecde` the published state of the same pull request.
Each example stands in a longer note of which more than half of the words stay: a note that
keeps fewer is an ERROR for that reason alone. The time of the long text grew with the
square of its length before, and grows with the length now. Notes are still compared with
each other. Past 20,000,000 characters in all of these comparisons together none is paired,
and every changed note is an ERROR.

## What is compared

[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) cuts both texts into
rows, between two characters that both surely have: those of the revisions, and those of
words that stayed.

- **A row that has all the whitespace of a revision has it in the same order.** Its
  characters are paired one by one, those beside a pending word and those that stand
  alone. So a word typed into a wide space, or between a pending word and its last space,
  moves nothing else.
- **What a row has more is the only room for a space from elsewhere.** A space that was
  divided, or a pending phrase that was opened, has as much whitespace as before.
- **A space met a pending word only when that has so much more whitespace now.**
- **A space is on the other side of a new word only while it is there.** The revision has
  to hold as many spaces, or as much whitespace, up to the next character that stayed.
  Another pending space that stood there before is not this one.
- **Two ordinary characters with nothing pending between them are joined for every reader.**
  That is no loss which only a reader who rejects would find.
- **Letters that two words share never outweigh the place of a space.** Words that were
  closed up, `any one` and `anyone`, are the same ones only in a row that has less
  whitespace than before.
- **The words beside a revision are found first**, from both of its ends in turn. When the
  same word was typed once more, the one beside the revision is the old one. A pending space
  that stands alone tells which of two equal words is meant in the same way.
- **Signs belong to the words.** A sum, a bracket or a sentence typed onto a character that
  had a space there runs together with it, as a word does. No space is missed before `.` or
  `)`, behind `(`, beside a dash, a slash or an apostrophe that was typed there, or in
  Chinese and Japanese text. So a reader who accepts "monthly," sees no two words run
  together, and that excuses nothing which a reader who rejects misses in the same place.
- **A pending space that stands alone stays where it is.** When it was the only one between
  two words, these touched for one of the readers before as well. Other words that stand
  around it now, because two traded places or one was taken out, lost nothing. When only new
  words stand around it, they were typed there, and the old ones that occur again behind them
  are not the same ones.
- **A revision keeps its own space beside a new word**, also where every reader who accepts
  can see that it is gone.

One test of the project asked for an ERROR where a word got another ending before a
deletion. Its own reading of the rule had the same gap, and it was corrected with the code. So
was what it says about ordinary words around a pending space that stays.

## Every short text

Measured on 2026-12-24 with the development checkout after 0.15.0. A text has one to five
parts between two words that stay: words, ordinary spaces, pending spaces one or two
characters wide, and pending words of the same author. The other words are kept or all
replaced. A space that stands alone is taken out or none is, and one more thing is done: a
word is typed or taken out, or a wide space is divided. Every letter occurs once, so the
script knows what each reader sees without the code it checks.

| Text | Pending spaces | Edits | `20bcac9` | `91f2681` | Now |
| --- | --- | ---: | ---: | ---: | ---: |
| inserted | no pending space is gone | 11,737 | 11,720 right | 11,737 right | 11,737 right |
| inserted | one is gone | 10,718 | 10,177 right | 10,198 right | 10,718 right |
| inserted | one is gone, and the others could hold it | 868 | 120 ERROR | 120 ERROR | 278 ERROR |
| deleted | no pending space is gone | 11,737 | 11,737 right | 11,737 right | 11,737 right |
| deleted | one is gone | 10,718 | 10,717 right | 10,718 right | 10,718 right |
| deleted | one is gone, and the others could hold it | 868 | 452 ERROR | 452 ERROR | 240 ERROR |
| contract sentences | every pending space is there | 250 | 245 right | 245 right | 250 right |
| contract sentences | one pending space is gone | 690 | 648 right | 648 right | 690 right |

An edit that takes no pending space has to be a WARN when no reader finds two old words
joined or parted and no new word touches an old one. A space that is gone has to be an ERROR
when two words touch there. Other edits are left out: 16,628 of each kind in which an
ordinary space came or went or a new word was typed onto an old one, and 14,134 in which no
two words touch where the space was.

For 1,736 more edits the spaces that are left could hold the missing one as well, if a wide
one only became narrower, which is no loss. No answer is counted as right or wrong there. 518
of them are an ERROR now and 572 were at both commits before.

The contract sentences have pending pieces as a reviewer would leave them. Each ordinary
word of four letters or more gets an ending, loses a letter, gets a prefix or is replaced.
A sum, a bracket or a sentence is typed beside a deletion, or the word before an insertion
is typed once more. These are kinds of change, not rates.

## Earlier measurements

The scripts of the earlier records were run again. No loss that was an ERROR passes now, and
fewer random texts are an error although every space is there:

| Record | Random texts | Every space is there and an ERROR, before | Now |
| --- | ---: | ---: | ---: |
| [Pending spaces](../docx-revision-spaces/README.md) | 160,000 | 3,218 | 1,130 |
| [Beside another space](../docx-revision-shared-spaces/README.md) | 80,000 | 945 | 375 |
| [Widths](../docx-revision-space-widths/README.md) | 24,000 | 965 | 912 |
| [Order](../docx-revision-space-order/README.md) | 16,000 | 134 | 116 |

- In six more texts of the widths record in which every word occurs once, a word had an
  ordinary space before it and stands directly behind a stop now, for a reader who rejects.
  Those are errors by the rule about signs.
- Of 47,336 texts with [new words beside a revision](../docx-revision-neighbours/README.md)
  133 are a WARN now, and every answer is that of the script, whose reading of the rule is
  the one that was corrected above.
- [Every joint](../docx-revision-joints/README.md), 37,861 texts: every answer is the same.
- [Spaces at the edges](../docx-revision-borders/README.md)
  ([output](results-borders-script.json)): every answer is the same. That covers the
  636 review-history captures at both thresholds, with and without declared edits, 220
  labelled pairs (95 true positives, 0 false positives, 16 false negatives at error
  level), 1,811 public files and 26 synthetic files saved by Word. The times in it were
  measured at the lowest priority.

`FID018` does not use the changed code, so its findings and their keys are the same.

## Corrections to the last record

- Of its 134 errors among edits that keep every space, 116 have two spaces that met in a
  place narrower than both were together, 12 of them new. The other 18 came from words that
  share letters. The record named that reason for all but 12.
- Its first limit says that a row in which another place grew is a WARN "if no words run
  together". It is a WARN also when a reader who accepts sees a new word typed onto an old
  one, as in "anyitem". The file is the same as one in which "anyitem" was typed for "any".
- One of 24,000 earlier random texts got another answer with that change, as the record
  says. The message of its commit says none.

## Word for Mac

Word was not opened for this change, and no new file was read with it. What a reader sees
after accepting or rejecting is worked out from the text.

## Limits

- A place that is narrower than before is no loss. So a space that is gone passes where
  another one in the same row was divided by a typed word: that is also how the row looks
  when only the wide one became narrower. Words that stayed decide it, unless they are left
  only as part of a new word.
- The own space of a pending word that is gone beside a space of another author is not
  reported while the words stay apart for a reader who accepts all and for one who rejects
  all. A space that stands alone is.
- Words that occur several times in the text can hide which one stayed.
- The limits of [the last record](../docx-revision-space-order/README.md) stay, with the
  correction above.

## Reproduce

```sh
python evidence/docx-revision-space-rows/measure.py > NEW_PATH.json
```

It uses three processes and takes about ten seconds. [results.json](results.json) is the
run described here. [results-20bcac9.json](results-20bcac9.json) and
[results-91f2681.json](results-91f2681.json) are the same script with `--source` naming the
`src` directory of those commits.
