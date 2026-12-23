# An item that takes over the name of another one

When the source already defines both a bullet and its spelled-out text, `FID019`
asks what each item showed before. A fourth independent review of
[how an item is found again](../docx-list-marker-items/README.md) found two kinds of
edits where it still asked the wrong item. All were reproduced before anything was
changed. Nothing was released with them.

| What went wrong | Now |
| --- | --- |
| Four items keep their places and their ids. `Year 2025` becomes `Year 2026`, and `Year 2026` at the end becomes `Year 2027`. The first item was taken for the last one, because one text occurs once in both files. A new `&#8226;` in front of it passed with exit 0. | ERROR, 1 item |
| The same edit without any damage was an ERROR. | No finding |
| Two levels of one list trade their numbers, with their definitions and all references. Nothing changes for the reader, and it was an ERROR. | No finding |

Both came with the version before.

## Text and id disagree

A text that occurs once in both files is a strong sign, and so is `w14:paraId`. Each
can mislead: a text can move on to a neighbour, and a tool can number all ids again.
Where the two disagree,
[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) now takes
all paragraphs that hang together in that disagreement and compares two explanations
by the changes they need: paragraphs that came, went or moved, texts that were
reworded or replaced, and ids that name another paragraph. The one with fewer
changes is taken for all of them.

Without ids there is a third explanation for a text that crossed others: it stayed,
and both places hold a rewording. It is taken when it needs fewer changes.

Levels are compared like lists. Which level is which follows from its items: each
kept its number, or it is where most of its items are. The explanation with the
fewest items moved and definitions changed is taken. When only the definitions or
only the references trade places, one item is damaged and one repaired, and `FID019`
names one.

## Random documents

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`e9eb61c` of the same pull request. In 7,155 synthetic documents the items keep their
places. In some, a few of them form a row of years and each takes the name of the
next. In some, lists number their two levels the other way round. Then definitions are
escaped, so the number of damaged items is known.

| Edit | Ids | Documents | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| neither | kept | 1,661 | 1,661 | 0 | 0 | 0 | 1,661 | 0 | 0 | 0 |
| neither | none | 1,661 | 1,661 | 0 | 0 | 0 | 1,661 | 0 | 0 | 0 |
| names move on | kept | 647 | 450 | 104 | 93 | 0 | 647 | 0 | 0 | 0 |
| names move on | none | 647 | 447 | 105 | 93 | 2 | 647 | 0 | 0 | 0 |
| names move on, side by side | kept | 1,606 | 837 | 334 | 429 | 6 | 1,606 | 0 | 0 | 0 |
| names move on, side by side | none | 1,606 | 826 | 331 | 429 | 20 | 836 | 324 | 427 | 19 |
| levels traded | kept | 1,365 | 648 | 334 | 383 | 0 | 1,365 | 0 | 0 | 0 |
| levels traded | none | 1,365 | 648 | 334 | 383 | 0 | 1,365 | 0 | 0 | 0 |
| both | kept | 547 | 186 | 185 | 176 | 0 | 547 | 0 | 0 | 0 |
| both | none | 547 | 185 | 186 | 176 | 0 | 547 | 0 | 0 | 0 |
| both, side by side | kept | 1,329 | 411 | 386 | 530 | 2 | 1,329 | 0 | 0 | 0 |
| both, side by side | none | 1,329 | 418 | 381 | 526 | 4 | 702 | 259 | 361 | 7 |

With ids every document is right. Without ids the only ones left are names that move
on side by side: `2025, 2026` that becomes `2026, 2027` can also be one item that
went and one that came. The text decides then, as before. These documents are made to
be difficult, so the numbers compare versions and say nothing about real documents.

## Earlier measurements

The scripts of the two earlier records were run again.

- [Marker matching](../docx-list-marker-matching/README.md): every number is the same
  ([output](results-matching-script.json)), among them 28 `FID019` in the 636
  review-history captures with the same decisions, no finding on 1,811 public files
  compared with themselves or on 1,787 copies saved by python-docx, all eight kinds
  of edits to the 327 public files with a symbol marker, and 127 of 128 paragraphs
  read as Word shows them.
- [Items](../docx-list-marker-items/README.md), 16,419 random documents: the same with
  ids. Without ids three more are right and one more is missed
  ([output](results-items-script.json)).

## Word for Mac

Word 16.118 showed the markers of the 28 files of 14 pairs. [Its
answers](word-readings.json) are the review's observations, with a digest of the
parts of each file. Word was not opened again for this change. The number of items
the checker names is right for all 14 pairs, also when their ids are left out, made
equal, replaced or counted from 1.

## Limits

- Without ids, names that move on side by side are read as items that came and went.
  The result can be a false ERROR or a miss.
- Two items with similar names that trade their texts and keep their ids count as
  reworded, not as moved.
- A new item that gets an old id, similar words and the place of the old one counts
  as that item.
- The limits of [the earlier record](../docx-list-marker-items/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-names/measure.py > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `e9eb61c`.
