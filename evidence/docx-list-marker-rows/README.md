# Rows of labels of any length

A sixth independent review of
[short labels that move on](../docx-list-marker-labels/README.md) found that the
answer still depended on how long the row is, and on what stands below it. All cases
were reproduced before anything was changed. Nothing was released with them. This
record covers `FID019` when the source already defines both a bullet and its
spelled-out text.

| What went wrong | Now |
| --- | --- |
| Nine items keep their places and their unique ids. `Jan … Sep` becomes `Feb … Oct`, and the last item but one is moved to the damaged list. It passed with exit 0. With eight items it was an ERROR. | ERROR, 1 item |
| The same edit without any damage was an ERROR. | No finding |
| `Year 2025` and `Year 2026` trade their texts and keep their ids. That was an ERROR when the unchanged paragraph below them has no id, and no finding when it has one. | No finding in both |

The first two were there in the versions before as well. The third came with the last
one.

## One step of a row is one thing

Where text and `w14:paraId` disagree,
[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) compares two
explanations by the changes they need. Every text that is the same by chance counted
a quarter of a change against the ids. When all labels move on by one, each of them
takes the text of the next one. With nine items the two explanations cost the same, and
with ten the texts won.

- The equal texts of one disagreement hang together, so they count once, whatever
  their number. Without ids the same sum was wrong from five items on, for items that
  stand apart.
- An id that cannot have been given out again counts a little more than other words
  under the old id. The longer the row, the clearer the ids win. That holds as well
  when the labels go round and the first one gets the last place.
- What follows two paragraphs that traded their texts does not matter any more. No
  paragraph came or went there, so everything below them is in its place either way.
- A paragraph without an id, or with one that occurs twice, goes with its neighbours:
  it stands between the same two ids, and as many stand there as before.

Some rules stay as they were. Ids that count from 1 are places. Ids that were given
out again after a paragraph came or went are not believed. Two paragraphs that trade
texts with nothing in common count as moved.

## Every place in a row

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`f755acb` of the same pull request. A row has 2 to 14 items, and one of them always
read `&#8226;`. After the edit another one does as well, or none. Every place of both
is tried, with four kinds of labels: names without a common letter, numbers, years, and
sentences with a year. That gives 4,056 pairs for each line.

| Ids | Labels | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| kept | move on | 2,800 | 1,118 | 126 | 12 | 4,056 | 0 | 0 | 0 |
| kept | go round | 416 | 3,224 | 416 | 0 | 4,052 | 0 | 4 | 0 |
| kept | two trade | 3,688 | 312 | 56 | 0 | 3,692 | 312 | 52 | 0 |
| one without | move on | 1,088 | 2,556 | 362 | 50 | 4,056 | 0 | 0 | 0 |
| one without | go round | 416 | 3,224 | 416 | 0 | 4,052 | 0 | 4 | 0 |
| one without | two trade | 3,636 | 338 | 82 | 0 | 3,692 | 312 | 52 | 0 |
| counted from 1 | move on | 1,292 | 2,418 | 308 | 38 | 1,920 | 1,859 | 245 | 32 |
| counted from 1 | go round | 416 | 3,224 | 416 | 0 | 420 | 3,224 | 412 | 0 |
| counted from 1 | two trade | 3,688 | 312 | 56 | 0 | 3,692 | 312 | 52 | 0 |
| none, apart | move on | 1,068 | 2,590 | 352 | 46 | 1,920 | 1,859 | 245 | 32 |
| none, apart | go round | 416 | 3,224 | 416 | 0 | 416 | 3,224 | 416 | 0 |
| none, apart | two trade | 3,328 | 624 | 104 | 0 | 3,328 | 624 | 104 | 0 |

In "one without" another item lacks its id in each pair. "None, apart" has no ids and
a paragraph of text behind every item. The two lines with "two trade" and ids that are
not all right are names and numbers: they have nothing in common, so they count as
moved. A row of two that goes round is one in which two trade, and that is all that is
wrong there. These rows are made to be difficult, so the numbers compare versions and say
nothing about real documents.

The review's own sweep, 505 pairs with `Jan`, `Feb` and so on in 2 to 11 items and 505
with `Plan for Jan`, is right in all 1,010. Before, 281 of the first 505 were right.

## Earlier measurements

The scripts of the earlier records were run again.

- [Short labels](../docx-list-marker-labels/README.md), 10,000 random documents
  ([output](results-labels-script.json)): with ids that were kept all are right, as
  before, and without ids nothing changed. When other items also came, went or moved
  and the same random ids were then given out again in order, 2,459 of 4,838 are right
  and 2,591 were before. With ids that count from 1 it is 2,651 and 2,657. See Limits.
- [Names](../docx-list-marker-names/README.md), 7,155 random documents, and
  [items](../docx-list-marker-items/README.md), 16,419: every number is the same as in
  [the last record](../docx-list-marker-labels/README.md).
- [Marker matching](../docx-list-marker-matching/README.md)
  ([output](results-matching-script.json)): every number is the same, among them 28
  `FID019` in the 636 review-history captures with the same decisions, and no finding
  on 1,811 public files compared with themselves or on 1,787 copies saved by
  python-docx. Only the digest differs. It covers the code of the checker.

## Word for Mac

Word 16.118 showed the markers of the 56 files of 28 pairs. [Its
answers](word-readings.json) are the review's observations, with a digest of the parts
of each file. Word was not opened again for this change. The number of items the
checker names is the number of markers Word newly shows as text in all 28 pairs, with
and without `--introduced`.

## Limits

- Two items that trade texts with nothing in common and keep their ids count as moved.
  When only the texts were typed again, the result can be a false ERROR or a wrong
  count. Three or more that go round count as reworded.
- When an item was moved and a tool then gave the same random ids out again in the old
  order, the file is the same as one whose texts were typed again. The ids are believed.
- Ids that count from 1 say where a paragraph stands. Labels that share no letters are
  read by their text then, and so are years that move on into another decade.
- Without ids, labels that move on side by side are read as items that came and went,
  and so are labels that share no letters.
- The limits of [the last record](../docx-list-marker-labels/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-rows/measure.py > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `f755acb`.
