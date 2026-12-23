# Short labels that move on from item to item

A fifth independent review of
[how an item keeps its place when its name moves on](../docx-list-marker-names/README.md)
found that it worked for `Year 2025` and not for `2025`. All cases were reproduced
before anything was changed. Nothing was released with them. This record covers
`FID019` when the source already defines both a bullet and its spelled-out text.

| What went wrong | Now |
| --- | --- |
| Two items side by side keep their places and their unique ids. `2025, 2026` becomes `2026, 2027`, or `FY2025, FY2026` moves on the same way. The first item was taken for the second one, because one text occurs in both files. Its new `&#8226;` passed with exit 0. | ERROR, 1 item |
| The same edit without any damage was an ERROR. | No finding |

Both were there in the versions before as well, with and without `--introduced`.

## Why the ids lost

Where text and `w14:paraId` disagree,
[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) compares two
explanations by the changes they need. A label of one word shares no word with the
next one. So each of the two items counted as an old id under a text that has nothing
to do with it, and one equal text outweighed both ids.

An id on another paragraph is little to explain only if a tool gave out new ids while
saving. It gives the first ones to the first paragraphs, and that leaves traces:

- The ids count: 1, 2, 3.
- One file begins with all ids of the other, and at the place in question a paragraph
  has no partner by its id. After a paragraph that came or went, every id names the
  next one.

Without such a trace an id that names another paragraph now counts more than one equal
text. The texts still win when all of them are there in another order, because then
the paragraphs can have traded places. An id that occurs twice names nobody, as before.

A single word can also be reworded in part. `FY2025` and `FY2026`, or `Box` and
`Boxes`, begin and end alike for half of the longer one and for three characters or
more. The rule looks at characters and not at digits.

## Random documents

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`1d9e662` of the same pull request. In 10,000 synthetic documents two to four items
form a row, side by side or apart, and each takes the label of the next one: years,
single digits, names without a common letter, or sentences with a year. In half of
them other items also come, go, move or change their list. Definitions are escaped, so
the number of damaged items is known. Each document is compared with its ids kept,
without ids, counted from 1 again, and with the same random ids given out again in
order.

| Ids | Other edits | Documents | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| kept | no | 5,162 | 3,675 | 641 | 846 | 0 | 5,162 | 0 | 0 | 0 |
| kept | yes | 4,838 | 3,266 | 698 | 872 | 2 | 4,838 | 0 | 0 | 0 |
| none | no | 5,162 | 2,913 | 902 | 1,305 | 42 | 2,975 | 882 | 1,263 | 42 |
| none | yes | 4,838 | 2,603 | 998 | 1,203 | 34 | 2,638 | 975 | 1,192 | 33 |
| counted from 1 | no | 5,162 | 3,675 | 641 | 846 | 0 | 4,191 | 433 | 538 | 0 |
| counted from 1 | yes | 4,838 | 2,525 | 1,012 | 1,288 | 13 | 2,657 | 943 | 1,226 | 12 |
| given out again | no | 5,162 | 3,675 | 641 | 846 | 0 | 5,162 | 0 | 0 | 0 |
| given out again | yes | 4,838 | 2,392 | 1,050 | 1,380 | 16 | 2,591 | 922 | 1,316 | 9 |

With ids that were kept every document is right. The same holds for the review's own
generator, which writes only a year where [the last script](../docx-list-marker-names/measure.py)
writes a sentence: 7,155 of 7,155 documents with ids, 5,762 before. Without ids 5,758
of its documents are right.

The rest is ambiguous. Ids that were given out again after a paragraph came or went
look like ids that were kept while every text moved on, and without ids nothing but
the texts is left. The gain is not everywhere: of the 2,462 documents with sentences
whose random ids were given out again, 1,930 are right now and 1,989 were before.
Their ids stay in the same order, as if nothing had happened. These documents are made
to be difficult, so the numbers compare versions and say nothing about real documents.

## Earlier measurements

The scripts of the earlier records were run again.

- [Names](../docx-list-marker-names/README.md), 7,155 random documents
  ([output](results-names-script.json)), and
  [items](../docx-list-marker-items/README.md), 16,419 random documents
  ([output](results-items-script.json)): every number is the same.
- [Marker matching](../docx-list-marker-matching/README.md)
  ([output](results-matching-script.json)): every number is the same, among them 28
  `FID019` in the 636 review-history captures with the same decisions, and no finding
  on 1,811 public files compared with themselves or on 1,787 copies saved by
  python-docx. Only the digest differs. It covers the code of the checker.

## Word for Mac

Word 16.118 showed the markers of the 30 files of 15 pairs. [Its
answers](word-readings.json) are the review's observations, with a digest of the parts
of each file. Word was not opened again for this change. The number of items the
checker names is right for all 15 pairs, with and without `--introduced`.

## Limits

- Without ids, labels that move on side by side are read as items that came and went.
  The result can be a false ERROR or a miss.
- The same can happen with ids: when they count from 1, or when a tool gave the same
  ones out again after a paragraph came or went. Labels that share no letters are read
  by their text then.
- Two items that trade their texts and keep their ids count as moved when the texts
  have nothing in common, and as reworded when they are alike.
- The limits of [the last record](../docx-list-marker-names/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-labels/measure.py > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `1d9e662`.
