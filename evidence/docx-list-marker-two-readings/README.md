# Two readings of a list

After [sentences that share their wording](../docx-list-marker-similar-sentences/README.md)
were told apart, that change was searched three times for wrong answers before anybody else
read it. It had brought some of its own. Each kind was reproduced with the earlier versions,
and nothing was released with them. This record covers `FID019` when the source already
defines both a bullet and its spelled-out text, and it replaces the rule of the last record.

| Edit | `7a91327` | `a8522ee` | `e9eb61c` |
| --- | --- | --- | --- |
| All ids were kept, "Fees and expenses for the year 2021" and the two behind it became the next year, and the second item went. | wrong | right | right |
| The years of one list moved on under their ids. In a list of other sentences before it an item came first, and its ids were given out again. | wrong | right | wrong |
| The first item had other words and went. A sentence like the others came last, and the old ids were given out again in their order. | wrong | wrong | right |
| The ids count, and two sentences traded places, each with its marker. An empty paragraph with its own id stands behind the list. | wrong | wrong | right |
| Two items trade places around an empty paragraph. There are no ids. | wrong | wrong | right |
| A sentence came first and the ids were given out again. One item behind it, not the last one, has none. | wrong | wrong | right |
| A tool had numbered all paragraphs of the source and Word kept its ids. One of two items that read the same went. | wrong | right | right |
| Sentences that share half of their words, the first one went and a new one came last. | wrong | wrong | right |
| Labels such as `1,234,567.89`, `1 234 567,89` or `+44 20 7946 0958` moved on under their ids. | wrong | wrong | wrong |
| A question of a form was cut and pasted in Word with its answers, which occur under every question. The pasted paragraphs have new ids. | wrong | wrong | wrong |
| Two chapters traded places in a file without ids. One is a form with the same answers under every question. The other one got a new clause, and an old clause of it is damaged. | wrong | wrong | right |

"Wrong" is a missed loss, a false ERROR or a wrong number, depending on where the damaged
item stands. `7a91327` and `a8522ee` are earlier commits of the same pull request, and
`e9eb61c` is its published state. All of them are right now.

## What is compared

One text can name one paragraph and one id another. The last versions settled that with
rules for each case, and every new rule broke an older one.
[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) weighs two
readings instead.

- **The ids were kept.** Then texts changed under them. When each year becomes the next
  one, the row moved on, and that is one change however long the row is.
- **The ids were given out again.** Then each text is the paragraph that had it before.

Each reading leaves something to explain. An item that came, went, moved or got other words
is one change. Under an id that was kept it is two when the words are those of another item
and not the next step of a row. The paragraphs that hang together by their texts and ids are
read as one, and between two paragraphs on which both signs agree the way with the fewest
changes is taken. Changing from one reading to the other on that way costs a little, and the
ids are taken where both need as many. A few things count more:

- Nobody types a whole sentence again in another place. So a text of more than three words
  that is there word for word is the same item, unless the texts of the row differ in at
  most two words and moved on. A sentence that several items share is typed again as a
  label is.
- A tool that gives out ids gives the first ones to the first paragraphs. An id that is
  missing before others, an item without one among others, or a new item above the first id
  tells that they were kept. An id that is missing exactly where an item has none was lost
  there, whichever reading is right.
- Ids that are small and go up with the text only count. They tell nothing about an item.
  But when every paragraph of the source has one of a single count and not every one of the
  edited file has, nobody counted again.
- Equal texts are followed by their ids. Where these were given out again, or were pasted
  and are new, they go with the paragraph beside them, as an answer goes with its question.
- A list that was pasted once more is one change, and its items are not the old ones.
- An id alone does not tell which item got entirely other words when the ids beside it were
  given out again.

Words are counted as a reader does. What stands between two spaces is one, whatever signs
are in it, and so are the groups of a number, as in `1 234 567,89`. Two Chinese or Japanese
characters are one word. Up to three words are a label.

## Lists with a known history

Measured on 2026-12-24 with the development checkout after 0.15.0. A list has one to six
items with a paragraph before and behind it. An edit is made at every place: an item comes,
goes, moves or trades its place, gets other words, loses its id or becomes an ordinary
paragraph. The texts are sentences that differ in one word, other sentences, names or years,
and in some lists several items read the same. An answer is right when every item is paired
with the one it was, or with none if it is new.

| Ids | Texts | Stories | `e9eb61c` | `a8522ee` | `7a91327` | Now |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| any: one item got another word, and an item or a line above came or went | other sentences | 376 | 376 | 376 | 376 | 376 |
| any: one item or all were translated, and an item or a line above came or went | other sentences | 472 | 132 | 132 | 146 | 146 |
| given out again after one came first, and another one has none | all | 60 | 56 | 16 | 16 | 60 |
| given out again in one list, kept in the next, whose years move on | all | 480 | 0 | 336 | 248 | 480 |
| given out again, and nothing else happened | all | 64 | 64 | 40 | 40 | 64 |
| given out again, count, another order | names | 160 | 160 | 100 | 140 | 160 |
| given out again, count, another order | other sentences | 160 | 160 | 160 | 160 | 160 |
| given out again, count, another order | sentences alike | 320 | 320 | 40 | 240 | 320 |
| given out again, count, another order | years | 160 | 160 | 20 | 60 | 80 |
| given out again, count, one came or went | names | 136 | 136 | 104 | 120 | 136 |
| given out again, count, one came or went | other sentences | 136 | 136 | 136 | 136 | 136 |
| given out again, count, one came or went | sentences alike | 272 | 218 | 154 | 272 | 272 |
| given out again, count, one came or went | years | 136 | 136 | 89 | 115 | 136 |
| given out again, one came or went, and something changed behind the list | all | 336 | 304 | 208 | 284 | 336 |
| given out again, the old ones in order, one came or went | names | 127 | 127 | 102 | 102 | 127 |
| given out again, the old ones in order, one came or went | other sentences | 136 | 136 | 136 | 136 | 136 |
| given out again, the old ones in order, one came or went | sentences alike | 254 | 204 | 154 | 254 | 254 |
| given out again, the old ones in order, one came or went | years | 127 | 127 | 88 | 88 | 102 |
| kept, and those of the source are one count | all | 72 | 48 | 69 | 63 | 72 |
| kept, the row moves on | all | 2,268 | 200 | 2,222 | 1,968 | 2,242 |
| kept, the texts stay or change one by one | all | 1,420 | 1,212 | 1,370 | 1,328 | 1,420 |
| none, or all new | all | 2,160 | 2,160 | 2,064 | 2,064 | 2,160 |
| some items read the same: given out again | all | 240 | 204 | 208 | 217 | 240 |
| some items read the same: kept | all | 345 | 327 | 339 | 315 | 329 |
| some items read the same: none, or all new | all | 240 | 204 | 222 | 222 | 240 |
| **all** | | 10,657 | 7,307 | 8,885 | 9,110 | 10,184 |

"Count" stands for ids that go up from 1, and "the old ones in order" for the random ids of
the source, given to the paragraphs of the edited file from the top down. Of the 473 that
are not right now 326 have a translated item: its new text has no word of the old one, so it
is taken for new.

1,680 more stories lead to a file that another history of the list leads to as well, so no
answer is right for both. 800 of them are answered for the history they were made with now,
801 at the two commits before and 940 in the published state.

Seven lines of [results.json](results.json) have fewer right than one of the two commits
before, 27 answers in all. In four of them a row of sentences moved on and an item with a
text of that row came, or an item went at the same time. In two an item was copied and one
of the two copies was reworded. The texts tell there that a sentence is still in the list
word for word. In the last one a year went from a row that moved on.

These lists are made to be difficult, so the numbers compare versions and say nothing about
real documents.

## Earlier measurements

The scripts of the earlier records were run again. Right answers:

| Record | Answers | `a8522ee` | `7a91327` | Now |
| --- | ---: | ---: | ---: | ---: |
| [New paragraphs](../docx-list-marker-new-paragraphs/README.md) | 45,948 | 45,170 | 45,838 | 45,838 |
| [Similar sentences](../docx-list-marker-similar-sentences/README.md) | 74,970 | 68,404 | 71,994 | 72,462 |
| [Names](../docx-list-marker-names/README.md) | 14,310 | 12,913 | 12,913 | 12,913 |
| [Items](../docx-list-marker-items/README.md) | 49,257 | 46,312 | 46,312 | 46,306 |
| [Labels](../docx-list-marker-labels/README.md) | 40,000 | 30,223 | 30,607 | 31,460 |
| [Rows](../docx-list-marker-rows/README.md) | 48,672 | 35,296 | 35,112 | 37,046 |
| [Lost ids](../docx-list-marker-partial-ids/README.md) | 155,400 | 155,242 | 155,242 | 155,264 |

Thirteen of their lines have fewer right than one of the two commits before:

- in four, three texts without ids or with new ones: an item went and an equal one came in
  another place, and they are taken for one that moved;
- in four, seven lists of labels with several edits at once;
- in three, 184 rows in which two similar sentences traded places and the ids count from 1.
  They are taken for moved since the last record;
- in two, six rows that lost two ids and their last item.

[Marker matching](../docx-list-marker-matching/README.md) and
[resolution](../docx-list-marker-resolution/README.md) were run again as well
([output](results-matching-script.json)). Every number is the same, among them 28 `FID019`
in the 636 review-history captures with the same decisions, and no finding on 1,811 public
files compared with themselves or on 1,787 copies saved by python-docx. Only the digest
differs. It covers the code of the checker.

40,000 paragraphs whose texts moved on, traded places or were typed again take less than a
second to pair, and the time grows with their number.

## Corrections to the last record

- Its table left out one kind of list: a new item directly beside a reworded one. Nobody can
  tell there which of the two is which.
- "Two similar ones traded places" holds for any other order of similar sentences, when the
  old ids were given out again in their old order.
- A paragraph whose id was given out again did not have to disagree with its text to count
  as one, and an empty paragraph with an id hid the count again. Both are settled now.

## Word for Mac

Word was not opened for this change, and no new file was read with it.

## Limits

- The files with two histories above. Similar sentences and years in another order are taken
  for texts that were typed again when the old ids were given out in their old order. Other
  sentences are taken for moved.
- A row of similar sentences moved on and its last item went. It reads as if the first item
  went and the ids were given out again. A list whose first item went, while one came at the
  start of the next list, reads as a row that moved on when the old ids were given out in
  their old order.
- Labels of up to three words, when the ids were given out again: a year that came or went at
  the start of a row looks like a row that moved on. Two years that traded places look
  reworded, also with ids that count.
- An item that alone got other words and another id or none counts as a new one, also when it
  was translated. So does the reworded one of two copies of a sentence, when the other copy
  has the new id.
- A sentence came first, the old ids were given out again, and the last item has none. It
  looks like a row that moved on and a new last item.
- Two headings of up to three words that traded places with the same list under each, when
  the ids count again. They look like labels that were typed again.
- An item with a number typed by hand that moved while the numbers were typed again, when the
  ids count again. No text is the same any more, and each item is taken for the one that had
  its number.
- The limits of [new paragraphs](../docx-list-marker-new-paragraphs/README.md) about
  repeated texts without ids stay. A paragraph that moved past such items does not change
  their order any more.

## Reproduce

```sh
python evidence/docx-list-marker-two-readings/measure.py > NEW_PATH.json
```

It uses three processes and takes a few seconds. [results.json](results.json) is the run
described here. [results-7a91327.json](results-7a91327.json),
[results-a8522ee.json](results-a8522ee.json) and [results-e9eb61c.json](results-e9eb61c.json)
are the same script with `--source` naming the `src` directory of those commits.
