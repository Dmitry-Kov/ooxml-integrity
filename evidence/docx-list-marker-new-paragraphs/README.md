# A new paragraph is not one that lost its id

An eighth independent review of
[rows in which one paragraph lost its id](../docx-list-marker-partial-ids/README.md)
found that the correction went too far. All cases were reproduced before anything was
changed. Nothing was released with them. This record covers `FID019` when the source
already defines both a bullet and its spelled-out text.

| What went wrong | Now |
| --- | --- |
| A clause is put before three others, which stay word for word, and a tool counts all `w14:paraId` again from 1. "Pay invoices…" now reads `&#8226;`. With an empty paragraph behind the list, `<w:p/>`, it passed with exit 0. | ERROR, 1 item |
| The same edit without any damage was an ERROR. With another item that always read so, one damaged item counted as two. | No finding, and 1 item |

The version before the last one had these right. Without the empty paragraph, or with an
id on it, the last one had them right too. A line with text and no id did the same.

One more case was not in the review: ids given out again, one item more, and ordinary
paragraphs without ids behind the list. There the last version was wrong without any new
paragraph besides.

## What tells the two apart

[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) took more
paragraphs without an id than before for a sign that nobody had given out new ones.

- **An id was lost only when one is gone.** A paragraph without an id has to stand where
  that id stood, and to be able to be that paragraph: an item of a list or not, as
  before, and not emptied. When the others of the row became similar labels, it is
  similar as well. Anywhere else it is a new one and says nothing.
- **A sentence is the item that had it.** Labels such as `2025` or `March` move on in a
  row. Nobody types whole sentences again, each in the place of the one before. More
  than three words that another paragraph had, word for word, weigh more than an id.
- **A sentence that never had an id stays where it is.** What stands before it and
  behind it is compared apart, as beside a paragraph that kept its id.

An empty paragraph is not left out. It counts as one that came.

## Every place in a list

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`c427009` of the same pull request. A list has 3 to 6 items and two sentences behind it.
One item always read `&#8226;`. After the edit another one does as well, or none. Every
place of both is tried with every place where an item came, went or lost its id, with
sentences, names and years, with ids counted from 1 or given out again in their old
order, and with another paragraph behind the list or at the end: none, an empty one, one
with a word, or one with an id.

| After the edit | Another paragraph | Lists | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One item came | none | 3,108 | 2,649 | 255 | 102 | 102 | 3,108 | 0 | 0 | 0 |
| One item came | an empty one, no id | 6,216 | 4,380 | 1,020 | 408 | 408 | 6,216 | 0 | 0 | 0 |
| One item came | one with a word, no id | 6,216 | 4,380 | 1,020 | 408 | 408 | 6,216 | 0 | 0 | 0 |
| One item came | one with an id | 6,216 | 5,298 | 510 | 204 | 204 | 6,216 | 0 | 0 | 0 |
| One item went | none | 2,592 | 2,135 | 235 | 188 | 34 | 2,570 | 10 | 8 | 4 |
| One item went | an empty one, no id | 5,184 | 3,180 | 1,020 | 816 | 168 | 5,140 | 20 | 16 | 8 |
| One item went | one with a word, no id | 5,184 | 3,180 | 1,020 | 816 | 168 | 5,140 | 20 | 16 | 8 |
| One item went | one with an id | 5,184 | 4,182 | 510 | 408 | 84 | 4,516 | 340 | 272 | 56 |
| Labels moved on, one id lost | none | 864 | 864 | 0 | 0 | 0 | 864 | 0 | 0 | 0 |
| Labels moved on, one id lost | an empty one, no id | 1,728 | 1,728 | 0 | 0 | 0 | 1,728 | 0 | 0 | 0 |
| Labels moved on, one id lost | one with a word, no id | 1,728 | 1,728 | 0 | 0 | 0 | 1,728 | 0 | 0 | 0 |
| Labels moved on, one id lost | one with an id | 1,728 | 1,728 | 0 | 0 | 0 | 1,728 | 0 | 0 | 0 |

All together 45,170 of 45,948 are right, and 35,432 were before. What is left are names
and years, never sentences, of which one went while the ids were given out again in
their old order. When a paragraph with an id came behind them as well, the file is the
same as one in which every label moved on, and the answer is the one of the version
before. No line of [results.json](results.json) has fewer right than before.

These lists are made to be difficult, so the numbers compare versions and say nothing
about real documents. The review's own sweep has twelve series of 280 lists of 3 to 9
clauses. All 3,360 are right now. Four series had 98 right before.

## Earlier measurements

The scripts of the earlier records were run again.

- [Short labels](../docx-list-marker-labels/README.md), 10,000 random documents
  ([output](results-labels-script.json)): with ids that were kept all are right, as
  before, and without ids nothing changed. When other items also came, went or moved and
  the ids were given out again, 2,541 of 4,838 are right and 2,459 were before. With ids
  that count from 1 it is 2,716 and 2,651. Two more losses are missed than before, 98 of
  40,000 answers.
- [Lost ids](../docx-list-marker-partial-ids/README.md), 155,400 rows,
  [rows of any length](../docx-list-marker-rows/README.md), 48,672 pairs,
  [names](../docx-list-marker-names/README.md), 7,155, and
  [items](../docx-list-marker-items/README.md), 16,419: every number is the same as with
  `c427009`.
- [Marker matching](../docx-list-marker-matching/README.md)
  ([output](results-matching-script.json)): every number is the same, among them 28
  `FID019` in the 636 review-history captures with the same decisions, and no finding
  on 1,811 public files compared with themselves or on 1,787 copies saved by
  python-docx. Only the digest differs. It covers the code of the checker.

20,000 paragraphs whose ids were counted again take a third of a second to pair, as
before.

## Word for Mac

Word was not opened for this change. The review read 9 of its files with Word 16.118.
[Its answers](word-readings.json) have a digest of the parts of each file. The number of
items the checker names is the number of markers Word newly shows as text in all 6
comparisons they allow.

## Limits

- Names and years of up to three words can be taken for labels that moved on when the
  ids were given out again and one of them went. The limits of
  [short labels](../docx-list-marker-labels/README.md) stay.
- A tool that writes the text of the next clause into each paragraph and keeps the ids
  leaves the same file as one that gave out new ids. Whole sentences are followed by
  their text then.
- The limits of [the last record](../docx-list-marker-partial-ids/README.md) stay, except
  that more paragraphs without an id no longer prove anything alone.

## Reproduce

```sh
python evidence/docx-list-marker-new-paragraphs/measure.py > NEW_PATH.json
```

It uses one process and takes about 20 seconds. [results.json](results.json) is
the run described here, and [results-before.json](results-before.json) is the same script
with `--source` naming the `src` directory of `c427009`.
