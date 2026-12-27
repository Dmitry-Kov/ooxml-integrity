# Which list marker Word shows

`FID019` fails an edit that turned a bullet into the text `&#8226;`, but only when
a paragraph shows that marker. [Its first version](../docx-list-markers/README.md)
looked the marker up by comparing ids as text and by what the standard suggests.
An independent review found cases where Word disagrees, and one where an
unreadable source passed as clean. Nothing was released with it. This record
covers the correction.

| What went wrong | Now |
| --- | --- |
| A source whose `numbering.xml` could not be read gave no finding and exit 0. | `FID000` ERROR, with and without `--introduced` and coverage. The other findings of the comparison are kept. |
| `w:numId` `02` did not match a list `2`. The same held for `w:abstractNumId` and `w:ilvl`. | They are compared as numbers. |
| `w:numId` 0 used a list 0 if one was defined. | It is no list. |
| `mc:AlternateContent` around `w:lvlText` or `w:numPr` hid them. | The branch Word reads is read. |
| A list in a footnote that nothing refers to counted. | Only notes the text refers to count. |
| Coverage said `checked` when the styles that name a list could not be read. | `skipped` with the reason, and `FID000`. |

## What Word shows

Word for Mac 16.118 on macOS 27.3 read the list string of 128 paragraphs in 55
synthetic documents on 2026-12-22. Each level's marker names the level, so the
answer says which one Word chose. The [protocol](word/PROTOCOL.md) was written
before each of its four rounds, because every round raised a new question.
[All answers](word/observed.json).

- Ids are numbers. Of two definitions with the same number the last one counts.
- The list and the level come, each on its own, from the paragraph, its style and
  that style's parents, then the default style and `w:docDefaults`. A table style
  can give its paragraphs a list too. Without a level it is 0.
- **A level's `w:pStyle` does not choose the level.** The first version assumed so.
- **A level belongs to one paragraph style.** Among several that name it, Word gives
  it to the one the level's `w:pStyle` names, else to the first in `styles.xml`,
  even if no paragraph uses that style. The others have no list at all. Repeating
  the parent style's own list and level is no second claim.
- `w:lvlOverride` replaces a level only when its `w:lvl` is for the same level.
- `w:numStyleLink` leads to the abstract list with that `w:styleLink`. Through the
  style's own list alone Word shows nothing.
- Of `mc:AlternateContent` Word reads the first `mc:Choice` whose namespaces it
  knows, else the `mc:Fallback`.

The checker now reads 127 of the 128 paragraphs as Word does. The first version
read 62. The one left is a list that is not defined, for which Word makes up `1.`.
A made-up marker cannot be escaped.

The first reading of round one, and of the table in round four, failed on the
line breaks in the script's output. The script was fixed and the same files were
read again.

## Measurements

Measured on 2026-12-22 with the development checkout after 0.15.0.

| Files | Before | After |
| --- | --- | --- |
| 636 review-history captures | 28 `FID019`, 57 of 69 damaged and 56 of 477 completed blocked by default, 67 and 12 with declared edits | the same, output by output |
| 1,811 public files compared with themselves | 0 `FID019` | 0 `FID019`, 0 `FID000` |
| 1,787 copies saved by python-docx | 0 `FID019` | 0 `FID019` |
| 327 public files with escaped markers | 89 `FID019` | 89 `FID019` |

In the main text of the public files the new reading differs in two documents,
both from LibreOffice's tests. Word was asked about copies of both. In
`tdf141966_chapterNumberTortureTest.docx` it shows or omits a marker as the
checker expects in 13 of 14 paragraphs, against 10 before. The one left has
`w:numId` directly in `w:pPr`, which the schema does not allow. In
`para-style-num-level.docx` both versions expect a marker, and the new one also
finds the level Word uses.

## Decisions

- **`FID000` as a finding, not an exception.** For an unreadable notes part
  `compare()` raises, and all other findings are lost. A document whose numbering
  is broken could be compared for lost comments before, and still is.
- **Always, not only when a marker looks escaped.** A result that depends on what
  else is in the file would be hard to explain. No public file is affected.
- **A relationship to a numbering part that is not there** counts as no numbering.
  Word shows no markers then. One public file, `tdf129659.docx`, is like that.
- **The source's styles are not needed.** Only the markers it defines are compared.

## Limits

- One build of Word for Mac was asked. Other versions, and LibreOffice, may choose
  differently, above all when several styles name one level.
- A namespace counts as known to Word when it starts with
  `http://schemas.microsoft.com/office/`, `http://schemas.openxmlformats.org/` or
  `urn:schemas-microsoft-com:`.
- Lists in comments, in conditional formats of table styles and in headers that
  are switched off are not told apart: the first two are not read, the last counts.
- When the edited file cannot be read, `check` reports that part as well, so one
  broken part gives two errors.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-list-marker-resolution/measure.py --corpora corpora/ > NEW_PATH.json
```

This needs `python-docx` and the Git history, from which the first version of the
rule is taken. [results.json](results.json) is the run described here. The Word
documents come from [word/cases.py](word/cases.py), and a test compares the
checker with every answer.
