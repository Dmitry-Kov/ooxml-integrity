# Lists that only a paragraph style numbers

A numbered heading or clause often names no list itself: its style does. The checker
looked at the paragraph only, so an edit could take the numbers away from a whole
document and pass, also with `--fail-on warn`. Now `NUM001`-`NUM003` follow the list a style
names, and the new `FID020` warns about items that lost the number or bullet of their
style.

Measured on 28 December 2026 with Python 3.12.16 and lxml 6.2.1, on the unreleased code
after 0.16.0. The [protocol](PROTOCOL.md) with the limits was written after a survey of
the documents and before the rules. [results.json](results.json) has the counts,
[results-before.json](results-before.json) those of the code before (`3c1f810`).

## How common it is

Of 1,844 readable public Word files 61 show such items, 447 in all. 187 files, the real
ones included, have items that name their list themselves. Of
[seven real documents](../real-documents/README.md) one has two such items.

The public files are test files, 50 of the 61 from LibreOffice, so this is not a share
of everyday documents. **No recorded editor output shows the damage.** No captured source of the
review-history benchmark has such a list, so no tool there could cause it. The breaks
below were made by a script.

## Results against the protocol

| No new finding where no list is lost | Limit | Findings |
| --- | ---: | ---: |
| `check` on 1,851 public and real documents | 0 | 0 |
| 1,813 of them saved by python-docx | 0 | 0 |
| 1,062 saved outputs of earlier records | 0 | 0 |
| nine harmless edits, 532 edited files | 0 | 0 |

| A finding where a list is lost | Limit | Reported |
| --- | ---: | ---: |
| the definition is gone: `NUM002` | all | 62 of 62 |
| the abstract list behind it is gone: `NUM003` | all | 62 of 62 |
| the numbering part is not related: `NUM001` | all | 62 of 62 |
| the styles forget their lists: `FID020` counts every item | all | 62 of 62 |
| one item has another style: `FID020` names it alone | all | 57 of 57 |
| one item has the list number 0: `FID020` names it alone | all | 61 of 61 |
| one item has another style and one new word | 90% | 56 of 57 |
| a style names another list of the document | none | **18 of 42** |

11 of the 1,062 saved outputs cannot be compared (`FID000`), as before. The item missed
after a new word consists of a full stop.

Beyond the protocol, every finding of the old and the new code was compared, with its
message, place and details: `check` and a comparison with itself for 1,909 files, and
the 1,062 pairs with their exit codes. Nothing differs.

**One line failed first, and the rule was corrected once.** The comparison of the largest
real document took 2.82 seconds instead of 1.91, because every paragraph was read a second
time. Now the text is taken from the earlier reading, and the edited file is asked only if
the source has such items: 1.85 to 1.89 seconds against 1.91 to 1.94, best of five in two
alternating runs. The counts did not change. A document that has such lists can take longer:
of the four tried, three took 6% to 10% and one, with 47 such items, 29% (0.17 instead of
0.13 seconds).

The measuring script was corrected too: it read the text of a nested text box as part of the
item, and named one right finding wrong.

## The rules

- `NUM001`-`NUM003`, ERROR: one finding for each style and list, in the styles part, if a
  paragraph with text uses the style. `--introduced` sets it aside when the source has the
  same mistake, however many paragraphs were added.
- `FID020`, WARN: one finding for each style, with the paragraph numbers. The item is found
  again as `FID019` does it, by its text, its `w14:paraId` and its neighbours.
- Which list a paragraph shows is [what Word for Mac showed](../docx-list-marker-resolution/README.md)
  for 127 of 128 synthetic paragraphs.
- If the source's styles cannot be read, nobody knows which paragraphs were items. The
  comparison then ends in `FID000`, where it used to pass.

## What it does not do

- **It sees that a marker is gone, not that it changed.** A list that starts again at 1, a
  number that became a bullet or a style that names another list is not reported. In the 18
  files above the other list gives the item no marker at all.
- **FID020 stays a WARN when every item loses its number.** The loss of every `w:numPr` in a
  document is an ERROR of `FID001`.
- An item that names its list itself is left to `FID001`, which counts them. A loss beside a
  new item cancels out there, as before.
- `NUM004`, a level that is not defined, does not follow styles. In a comparison `FID020`
  reports the item that lost its marker this way.
- Items without text, and lists in headers, footers and notes, are not looked at.
- Nothing was opened in Word for this record. That a list only a style names, and that is not
  defined, shows no number there is assumed from the same reference on a paragraph, for which
  Word can also make up `1.`.

The files of `--real` and `--corpora` are not committed.
