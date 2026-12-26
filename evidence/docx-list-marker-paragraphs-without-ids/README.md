# Paragraphs without ids, and forms

[Two readings of a list](../docx-list-marker-two-readings/README.md) took one paragraph
without an id as a sign that nobody had given out the ids of the others again. A review found
that an empty paragraph at the end of a document reversed the answer about a list before it.
Two searches of the correction for more wrong answers, before anybody else read it, brought up
answers in forms. Nothing was released with any of this. This record covers `FID019` when the
source already defines both a bullet and its spelled-out text.

| Edit | `e9eb61c` | `7a91327` | `3ff1f18` | Now |
| --- | --- | --- | --- | --- |
| Every paragraph has a number for its id. "Deliver the signed forms to London." always read `&#8226;`. It trades places with "Deliver the signed forms to Paris.", each with its marker, and the ids count from 1 again. | right | right | right | right |
| Then an empty paragraph without an id came at the end. | right | right | false ERROR | right |
| Then a line of text without an id came in front of the list. | right | right | false ERROR | right |
| Or the heading lost its id. | right | false ERROR | false ERROR | right |
| London got a proper bullet, Paris reads `&#8226;` now, and an empty paragraph came at the end. | right | right | miss | right |
| All ids were kept. The dates from the second item on became the next one, and an empty paragraph came. | false ERROR | right | right | right |
| A form with one answer under each question. All ids were kept, and "No", "Yes" and "Yes" were corrected to "Yes", "No" and "Yes", each marker as before. | right | right | false ERROR | right |
| The second question went with its answer, and the answer above it now says what that one said. The ids were kept. | right | right | wrong | right |
| The second question went with its answer, a new question came without ids, and the ids of the others count again. All answers read the same. | right | right | false ERROR | right |
| The third of three sentences stands first now, the first one went, and a new one came. The ids count again. | right | right | wrong | right |

`e9eb61c` is the published state of the pull request, and the others are earlier commits of
it. "Wrong" is a miss or a false ERROR, depending on which item is damaged.

## What is compared

Ids that are small and go up with the text only count: they tell nothing about an item. In
[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) two questions
depended on one answer, whether the whole story had been counted again. They are apart now.

- **Which reading of a group of paragraphs has fewer changes.** Only the ids that are there
  matter. A paragraph without one can have come after the others were numbered, or have lost
  its own. So sentences that occur once are the same ones when the ids that are there still
  count. So are labels of up to three words when all of them are there in another order. New
  labels are typed under the ids they have, and for them a paragraph without an id still
  tells that the ids were kept.
- **Whether equal texts of a stretch are paired in order.** There a paragraph without an id
  tells the same as before. A question that python-docx put among the others with its answers
  has none, and the other answers keep their ids.

Two rules are new:

- **An answer goes with its question.** It is the only item below an ordinary paragraph that is
  found by its text, and at least two paragraphs of the source have one item each. That decides
  for a text that occurs several times, and for a label that kept its text or its id. Two things
  weigh more: the text and the id of the item when both name another one, unless the ids only
  count and the text occurs again. And a heading of up to three words decides only under the
  id it had: "Year 2022" can be the heading of 2021 that moved on.
- **Whole sentences win a tie.** When both readings of a group need as many changes, its ids
  only count and all of its texts are sentences that occur once, the texts tell who they are.

The search for equal texts looked for each paragraph among all the others with its text. It
looks them up now, so its work grows with their number and not with the square of it.

## Every order of a list, and forms

Measured on 2026-12-26 with the development checkout after 0.15.0. A list has a heading, three or
four items and two sentences behind it, and its ids count from 1. The items are put in every
other order. The ids are given out again or stay with their paragraphs. Then one more paragraph
without an id comes at every place, or the heading loses its id. A form has three questions
with one answer each, of two or three kinds. Two answers are typed again in every way, or a
question goes with its answer. One item always read `&#8226;`, and afterwards another one does,
too, or none.

| Edit | Answers | `e9eb61c` | `7a91327` | `3ff1f18` | Now |
| --- | ---: | ---: | ---: | ---: | ---: |
| A list in another order, the ids count again: sentences and names | 31,809 | 31,809 right | 31,413 right | 27,057 right | 31,809 right |
| The same: dates | 10,603 | 10,603 right | 7,399 right | 7,111 right | 8,455 right |
| A list in another order, the ids were kept | 42,412 | 42,412 right | 42,412 right | 42,412 right | 42,412 right |
| Dates that moved on under their ids | 623 | 349 right | 623 right | 623 right | 623 right |
| A form, two answers typed again under their ids | 63,018 | 55,650 right | 59,778 right | 61,746 right | 63,018 right |
| A form, a question went, the ids count again | 1,116 | 1,072 right | 1,072 right | 1,072 right | 1,116 right |
| Then another question came without ids | 9,612 | 8,558 right | 8,752 right | 8,823 right | 9,612 right |

Two dates that traded places are read as typed over, so not every answer about dates in another
order is right. A person who did that under the old ids leaves the same file. With a paragraph
without an id and without one about the same share of them is right.

These are kinds of change, not rates.

## Earlier measurements

The scripts of the earlier records were run again: [names](../docx-list-marker-names/README.md),
[items](../docx-list-marker-items/README.md), [long rows](../docx-list-marker-rows/README.md),
[lost ids](../docx-list-marker-partial-ids/README.md),
[new paragraphs](../docx-list-marker-new-paragraphs/README.md),
[similar sentences](../docx-list-marker-similar-sentences/README.md) and
[two readings](../docx-list-marker-two-readings/README.md). Every answer is the same as with
`3ff1f18`. The same holds for
[short labels](../docx-list-marker-labels/README.md) but for its random stories of sentences: 473
answers instead of 468 are right where the items stand side by side, and 283 instead of 284 where
they are apart.
[Rules](../docx-list-marker-matching/README.md) ([output](results-matching-script.json)):
every answer is the same. That covers 1,811 public files compared with themselves, 1,787 copies
saved by python-docx and 327 copies with escaped markers.

## Correction to the last record

It says that nobody counted again when every paragraph of the source has an id of a single
count and not every one of the edited file has. That is so for the second question above and
for new labels, and not for the rest.

## Word for Mac

Word was not opened for this change. The review read lists of the first, second and fifth kind
in Word for Mac 16.118. The markers it showed are those named here. The forms were not read.

## Limits

- Two dates or other short labels that are alike and traded places are read as typed again, as
  before, with a paragraph without an id and without one.
- Labels when the ids were given out again after a paragraph came or went, as before.
- A question with several items under it, or with a line of text between it and its answer, is
  no question with one answer. Without ids, answers that were moved to another question read as
  typed again.
- The limits of [the last record](../docx-list-marker-two-readings/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-paragraphs-without-ids/measure.py > NEW_PATH.json
```

It takes about two minutes. [results.json](results.json) is the run described here.
[results-e9eb61c.json](results-e9eb61c.json), [results-7a91327.json](results-7a91327.json) and
[results-3ff1f18.json](results-3ff1f18.json) are the same script with `--source` naming the
`src` directory of those commits.
