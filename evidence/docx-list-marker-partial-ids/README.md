# Rows in which one paragraph did not keep its id

A seventh independent review of
[rows of labels of any length](../docx-list-marker-rows/README.md) found that one id
that is lost or replaced changed the answer for the items beside it. All cases were
reproduced before anything was changed. Nothing was released with them. This record
covers `FID019` when the source already defines both a bullet and its spelled-out
text.

| What went wrong | Now |
| --- | --- |
| `Jan, Feb, Mar` becomes `Feb, Mar, Apr`. The first two items keep their ids, the third one lost its id, and the second one now reads `&#8226;`. It passed with exit 0. | ERROR, 1 item |
| The same edit without any damage was an ERROR, and two damaged items were counted for one. So were rows in which the id in the middle was lost or replaced. | No finding, and 1 item |
| The first item always read `&#8226;`, the third one lost its id and now reads so as well. The pair was right, but it was known by its place only, and that did not count beside the first item. It passed with exit 0. | ERROR, 1 item |

The first two were there in the versions before as well. The third came with the last
one, which paired the items right and lost the damage.

## What an id that is not there tells

[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) took an id that
is gone for a sign that a tool had given out new ids. But such a tool gives one to
every paragraph.

- When more paragraphs are without an id than before, nobody numbered them again. The
  ids that are left are the old ones, also when they count from 1.
- A paragraph whose id is missing, lost, new or not the only one goes with its
  neighbours: it stands between the same two that kept theirs, and as many stand there
  as before. It is part of their row then, and its pair is as sure as theirs.
- When another paragraph came or went beside it, the row itself tells: the one next to
  a paragraph whose label moved on is the next one of the row.

This holds inside a row whose labels moved on. An item that alone got other words and
another id, or none, is a new one, as before.

## Every place in a row

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`e13c499` of the same pull request. A row has 2 to 8 items and a paragraph behind it.
One item always read `&#8226;`. After the edit another one does as well, or none. Every
place of both is tried with every place of the id that changed, with two kinds of
labels, and with five surroundings: the paragraph behind the row has an id, has none,
or goes, or another one comes behind the row or before it. That gives 12,950 pairs for
each line.

| Ids | Labels | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| one lost | move on | 11,398 | 569 | 178 | 805 | 12,950 | 0 | 0 | 0 |
| one lost | go round | 10,188 | 1,732 | 566 | 464 | 12,930 | 0 | 20 | 0 |
| one lost | stay | 12,950 | 0 | 0 | 0 | 12,950 | 0 | 0 | 0 |
| one new | move on | 11,840 | 205 | 70 | 835 | 12,950 | 0 | 0 | 0 |
| one new | go round | 10,690 | 1,300 | 470 | 490 | 12,930 | 0 | 20 | 0 |
| one new | stay | 12,950 | 0 | 0 | 0 | 12,950 | 0 | 0 | 0 |
| one gained | move on | 11,840 | 205 | 70 | 835 | 12,950 | 0 | 0 | 0 |
| one gained | go round | 10,439 | 1,516 | 518 | 477 | 12,930 | 0 | 20 | 0 |
| one gained | stay | 12,950 | 0 | 0 | 0 | 12,950 | 0 | 0 | 0 |
| two lost | move on | 9,390 | 2,325 | 710 | 525 | 12,902 | 2 | 24 | 22 |
| two lost | go round | 6,890 | 4,775 | 1,210 | 75 | 12,900 | 4 | 42 | 4 |
| two lost | stay | 12,950 | 0 | 0 | 0 | 12,950 | 0 | 0 | 0 |

All together 155,242 of 155,400 are right, and 134,475 were before. From
four items on every pair is right. What is left are rows of two that trade their texts,
and rows of two or three of which two items lost their ids.
These rows are made to be difficult, so the numbers compare versions and say nothing
about real documents.

The review's own sweep has eight series of 505 pairs with 2 to 11 months. All are right
now. Before, the series in which the last id was lost had 155 right, 55 false errors, 10
misses and 285 wrong counts. In the three others with one lost id 55, 55 and 54 were
missed.

## Earlier measurements

The scripts of the earlier records were run again.

- [Rows of any length](../docx-list-marker-rows/README.md), 48,672 pairs,
  [short labels](../docx-list-marker-labels/README.md), 10,000 random documents,
  [names](../docx-list-marker-names/README.md), 7,155, and
  [items](../docx-list-marker-items/README.md), 16,419: every number is the same as in
  [the last record](../docx-list-marker-rows/README.md).
- [Marker matching](../docx-list-marker-matching/README.md)
  ([output](results-matching-script.json)): every number is the same, among them 28
  `FID019` in the 636 review-history captures with the same decisions, and no finding
  on 1,811 public files compared with themselves or on 1,787 copies saved by
  python-docx. Only the digest differs. It covers the code of the checker.

## Word for Mac

Word 16.118 showed the markers of the 36 files of 11 groups. [Its
answers](word-readings.json) are the review's observations, with a digest of the parts
of each file. Word was not opened again for this change. The number of items the
checker names is the number of markers Word newly shows as text in all 25 comparisons,
with and without `--introduced`.

## Limits

- One item alone gets other words, loses its id or gets another one, and is moved to a
  list that always read so. That is the same file as one in which the item was removed
  and a new one added to that list. It counts as new, and nothing is reported when
  another item of that list was there before.
- The other way round, a paragraph that was removed from the end of a row, and another
  one that was put in its place while all labels moved on, counts as that item.
- The limits of [the last record](../docx-list-marker-rows/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-partial-ids/measure.py > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `e13c499`.
