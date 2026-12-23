# List definitions inside mc:AlternateContent

`NUM002`–`NUM004` report a paragraph whose list, definition or level is not there.
They looked for direct children only. When a producer puts one of these elements
into `mc:AlternateContent`, Word still finds it, and the checker reported it as
missing. An independent review found the case that turned this into a new false
error: two definitions of one list, `2` and `02`, the second with its
`w:abstractNumId` in two equal branches. Word shows the list, and `NUM003` said
`abstractNumId=None`.

The checker now reads the branch that Word reads, for the paragraph, every part of
the definition and the numbering style: the first `mc:Choice` whose namespaces Word
knows, else the `mc:Fallback`. The functions are in
[xmlutil.py](../../src/ooxml_integrity/xmlutil.py) (`word_branch`,
`word_children`, `word_find`, `word_reads`), so that every rule that resolves
lists can share them.

A paragraph's list that stands only in a branch Word skips is neither checked nor
counted in coverage.

## Public documents

Measured on 2026-12-22 with the development checkout after 0.15.0. "Before" is
commit `3ea80a9` of the same pull request.

The structural findings of the 1,903 public Word files are the same: 1,743 with an
equal digest over all of them. In three of these files a list item stands in a text
box, once in each branch. The second copy is no longer counted in coverage. No file
has one of the elements below directly in a branch.

To test the change, the script put each kind of element into both branches in every
public file that has a numbering part, one kind at a time. The `NUM` findings must
stay as they are.

| Element | Files | Other findings before | After |
| --- | ---: | ---: | ---: |
| `w:num` | 484 | 188 | 0 |
| `w:abstractNum` | 484 | 188 | 0 |
| `w:abstractNumId` | 484 | 188 | 0 |
| `w:lvl` | 483 | 187 | 0 |
| `w:lvlOverride` | 101 | 0 | 0 |
| `w:styleLink`, `w:numStyleLink` | 34 | 2 | 0 |
| `w:numPr` in the text | 201 | 2 | 0 |
| `w:numId`, `w:ilvl` in the text | 201 | 2 | 0 |
| `w:numPr` in styles | 228 | 0 | 0 |

## Word for Mac

Word 16.118 on macOS 27.3 read 17 synthetic files under a
[protocol](word/PROTOCOL.md) written beforehand. [Markers and hashes](word/observed.json)
include a digest of the unpacked parts, so the files can be written again and
compared.

- In all 12 files where the part can be found, Word shows the marker and the checker
  reports nothing.
- In the five files where it stands only in a skipped branch, Word does not show
  that marker, and the checker reports `NUM002`, `NUM003` or `NUM004`.
- **Three of these five differ from the protocol.** It expected no marker. For a
  missing list or definition Word makes up `1.` instead, as it does for
  [an undefined list](https://github.com/Dmitry-Kov/ooxml-integrity/blob/f427a123e190d99b9052b9abd2b6b839d4d252dd/evidence/docx-list-marker-resolution/word/observed.json). The
  findings are still right: the list's own marker is gone.

A test compares `NUM001`–`NUM004`, the list reading of `FID019` and Word's answers
for the 128 paragraphs of an earlier check. They agree except where no `NUM` rule
looks: a level without a marker text, an override for another level, and a list
style that Word cannot resolve.

## Limits

- One build of Word for Mac was asked.
- A namespace counts as known to Word when it starts with
  `http://schemas.microsoft.com/office/`, `http://schemas.openxmlformats.org/` or
  `urn:schemas-microsoft-com:`.
- `NUM002` says that numbering disappears. Word may show a made-up `1.` instead.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-numbering-branches/measure.py corpora/ > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with the checker of
`3ea80a9`.
