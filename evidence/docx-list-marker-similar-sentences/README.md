# Sentences that share their wording

A ninth independent review of
[new paragraphs beside a list](../docx-list-marker-new-paragraphs/README.md) found that
whole sentences were followed by their text only when they had little in common. All cases
were reproduced before anything was changed. Nothing was released with them. This record
covers `FID019` when the source already defines both a bullet and its spelled-out text.

| What went wrong | Now |
| --- | --- |
| "Deliver the signed forms to Lisbon." is put before the same sentence with London, Paris and Zurich, and a tool counts the `w14:paraId` of the list again from 1. Paris now reads `&#8226;`. The paragraph behind the list keeps its own id. It passed with exit 0. | ERROR, 1 item |
| The same edit without any damage was an ERROR. With London, which always read so, one damaged item counted as two. | No finding, and 1 item |
| London and Paris trade places, each with its marker, and the ids count from 1. It was an ERROR. | No finding |

Without an id on the paragraph behind the list all but the last one were right.

## What was wrong

[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) had two reasons
to believe the ids.

- **One paragraph with an id of its own hid that the others count.** Now the ids that
  disagree with the texts have to count, at the places they have in the story. A
  paragraph whose text and id are both the same says nothing against that. This holds for
  names and years as well.
- **Five of six words are the same, so each item looked reworded.** Now a sentence of more
  than three words that is there word for word is the same item when the texts need no
  more items that came or went than the ids do. Nothing was reworded then.

Ids that were kept still decide in two cases, because the texts alone cannot. When the
sentences for 2025 to 2027 become those for 2026 to 2028, one is gone and one is new.
When two similar sentences trade their words and the ids do not count, it is more likely
that somebody typed there than that a tool gave out the same ids once more.

Three more things follow.

- Where the ids beside a whole sentence name other paragraphs, they do so for the next
  item as well. So one item can come while another one is reworded.
- An item that is there word for word did not become an empty or ordinary paragraph,
  whatever its id says.
- Counted ids are right up to the first item that came or went. An item with other words
  before it is still found by its id.

## Every place in a list

Measured on 2026-12-24 with the development checkout after 0.15.0. "Before" is commit
`a8522ee` of the same pull request. A list has 1 to 6 items and a paragraph behind it that
stays as it is, with an id or without. One item always read `&#8226;`. After the edit
another one does as well, or none. Every place of both is tried with every place of the
edit. An item takes its marker along when it moves.

| Texts | Ids | After the edit | Lists | Right before | Wrong count | False | Missed | Right now | Wrong count | False | Missed |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| one word differs | counted | one came | 1,064 | 894 | 85 | 35 | 50 | 1,064 | 0 | 0 | 0 |
| one word differs | given out again | one came | 1,064 | 879 | 85 | 35 | 65 | 1,064 | 0 | 0 | 0 |
| one word differs | counted | one went | 882 | 709 | 85 | 72 | 16 | 882 | 0 | 0 | 0 |
| one word differs | given out again | one went | 882 | 687 | 95 | 80 | 20 | 882 | 0 | 0 | 0 |
| one word differs | counted | two traded places | 1,834 | 1,274 | 420 | 140 | 0 | 1,834 | 0 | 0 | 0 |
| one word differs | given out again | two traded places | 1,834 | 1,274 | 420 | 140 | 0 | 1,274 | 420 | 140 | 0 |
| one word differs | counted | one came, one reworded | 3,668 | 3,076 | 322 | 120 | 150 | 3,668 | 0 | 0 | 0 |
| one word differs | given out again | one came, one reworded | 3,668 | 2,652 | 531 | 200 | 285 | 3,358 | 170 | 70 | 70 |
| other sentences | counted | one came, one reworded | 3,668 | 3,248 | 0 | 0 | 420 | 3,388 | 0 | 0 | 280 |
| other sentences | given out again | one came, one reworded | 3,668 | 3,388 | 0 | 0 | 280 | 3,388 | 0 | 0 | 280 |
| names | counted | one came | 1,064 | 909 | 85 | 35 | 35 | 1,064 | 0 | 0 | 0 |
| names | given out again | one came | 1,064 | 909 | 85 | 35 | 35 | 909 | 85 | 35 | 35 |
| names | counted | one went | 882 | 737 | 75 | 60 | 10 | 882 | 0 | 0 | 0 |
| names | given out again | one went | 882 | 737 | 75 | 60 | 10 | 737 | 75 | 60 | 10 |
| names | counted | two traded places | 1,834 | 1,786 | 36 | 12 | 0 | 1,786 | 36 | 12 | 0 |
| names | given out again | two traded places | 1,834 | 1,786 | 36 | 12 | 0 | 1,786 | 36 | 12 | 0 |
| names | counted | one came, one reworded | 3,668 | 2,869 | 314 | 114 | 371 | 3,438 | 0 | 0 | 230 |
| names | given out again | one came, one reworded | 3,668 | 2,748 | 515 | 188 | 217 | 2,748 | 515 | 188 | 217 |

The other 37,842 lists are right in both versions, among them all 24,990 with kept ids. All
together 71,994 of 74,970 are right, and 68,404 were before. No line of
[results.json](results.json) has fewer right than before. What is left:

- **Two similar ones traded places and the ids do not count.** That is the same file as one
  in which the two were reworded and their markers changed.
- **Names and years** are labels that can move on, as before.
- **An item with entirely other words** counts as a new one behind the first item that came
  or went, so damage in it is missed.

These lists are made to be difficult, so the numbers compare versions and say nothing about
real documents. The review's own sweep has twelve series of 280 lists. All 3,360 are right
now. Two series had 98 right before.

## Earlier measurements

The scripts of the earlier records were run again.

- [New paragraphs](../docx-list-marker-new-paragraphs/README.md), 45,948 lists: 45,838 are
  right and 45,170 were before. No line has fewer.
- [Short labels](../docx-list-marker-labels/README.md), 10,000 random documents
  ([output](results-labels-script.json)): with ids that were kept all are right, as
  before, and without ids nothing changed. When other items also came, went or moved and
  the ids were given out again, 2,871 of 4,838 are right and 2,541 were before. With ids
  that count from 1 it is 2,770 and 2,716. Two of its lines, sentences that move on while
  their ids are counted again, have 8 fewer. Fewer losses are missed, 93 and not 98.
- [Rows of any length](../docx-list-marker-rows/README.md), 48,672 pairs
  ([output](results-rows-script.json)): one kind of row changed. Two similar sentences
  trade their texts and the ids count from 1. That script leaves each marker in its place
  and takes the two for reworded, so 832 of its 1,014 pairs are right and 1,014 were
  before. The review takes them for moved. The file does not tell, and counted ids tell
  nothing, so the texts decide as they do for other sentences.
- [Lost ids](../docx-list-marker-partial-ids/README.md), 155,400 rows,
  [names](../docx-list-marker-names/README.md), 7,155, and
  [items](../docx-list-marker-items/README.md), 16,419: every number is the same as with
  `a8522ee`.
- [Marker matching](../docx-list-marker-matching/README.md)
  ([output](results-matching-script.json)): every number is the same, among them 28
  `FID019` in the 636 review-history captures with the same decisions, and no finding
  on 1,811 public files compared with themselves or on 1,787 copies saved by
  python-docx. Only the digest differs. It covers the code of the checker.

20,000 similar sentences whose ids were kept or given out again take less than a second to
pair, as before.

## Word for Mac

Word was not opened for this change. The review read 16 of its files with Word 16.118.
[Its answers](word-readings.json) have a digest of the parts of each file. The number of
items the checker names is the number of markers Word newly shows as text in all 9
comparisons they allow.

## Limits

- Sentences that differ in a word or two, one of which is gone and another one new, look
  like labels that moved on. The ids are believed then, also when they were given out
  again.
- Two new sentences beside each other in the place of one: nobody can tell which of them is
  the reworded one.
- The limits of [the last record](../docx-list-marker-new-paragraphs/README.md) stay.

## Reproduce

```sh
python evidence/docx-list-marker-similar-sentences/measure.py > NEW_PATH.json
```

It uses one process and takes about half a minute. [results.json](results.json) is the run
described here, and [results-before.json](results-before.json) is the same script with
`--source` naming the `src` directory of `a8522ee`.
