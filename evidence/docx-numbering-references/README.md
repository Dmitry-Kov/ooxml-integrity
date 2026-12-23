# Which list references are checked

A fourth independent review of
[the branch in which a list is looked for](../docx-numbering-namespaces/README.md)
found two things. Both were reproduced before anything was changed. Nothing was
released with them.

- **Seven namespaces.** Word was asked directly about each namespace the checker
  knew, and about some more. For five Word reads a choice that the checker skipped,
  and for two it is the other way round. `NUM002` then passed a broken list that Word
  uses and reported one that nobody sees. The list now holds only
  [namespaces for which Word read the choice](../word-choice-branches/README.md).
- **Coverage.** `docx.numbering` counted a `w:numId` of 0. That takes a list away and
  refers to none, and `NUM001`–`NUM004` skip it. A document with nothing else was
  `checked`. Both now ask one function, `numbering_references` in
  [inspector.py](../../src/ooxml_integrity/inspector.py), so they cannot differ.

## Public documents

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`7f4c3be` of the same pull request.

In 188 public Word files a paragraph of the text names a list. The script puts each
of these references into both branches and breaks it in one, for the seven
namespaces and two controls. `NUM002` has to name the broken list when Word reads that
branch, and otherwise the findings have to stay as they were.

| The choice requires | Word reads | Right before | Right now |
| --- | --- | ---: | ---: |
| `office/drawing/2010/main` | choice | 0 of 376 | 376 |
| `drawingml/2006/chart` | choice | 0 of 376 | 376 |
| `drawingml/2006/chartDrawing` | choice | 0 of 376 | 376 |
| `drawingml/2006/diagram` | choice | 0 of 376 | 376 |
| `drawingml/2006/spreadsheetDrawing` | choice | 0 of 376 | 376 |
| `office/drawing/2016/5/11/chartex` | fallback | 0 of 376 | 376 |
| `office/drawing/2016/5/14/chartex` | fallback | 0 of 376 | 376 |
| `office/drawing/2016/5/10/chartex`, control | choice | 376 of 376 | 376 |
| `office/mac/drawingml/2008/main`, control | fallback | 376 of 376 | 376 |

376 is each of the 188 files twice, with the broken list in either branch. The files
were changed in memory, and Word did not open them: which branch it reads is taken
from the synthetic documents of the other record.

The 1,743 structural findings of the 1,903 public Word files are the same, with an
equal digest over all of them. None of these files requires one of the seven
namespaces.

| Coverage of the same files | Before | Now |
| --- | ---: | ---: |
| List references | 2,219 | 2,172 |
| Files with one | 202 | 188 |

The 47 references that are gone are all a `w:numId` of 0. In 14 files there was
nothing else, and their status is now `not-present`. No exit code depends on it.

## Limits

- One build of Word for Mac was asked, and a namespace nobody asked about counts as
  unknown.
- `NUM002` says that numbering disappears. Word may show a made-up `1.` instead.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-numbering-references/measure.py corpora/ > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `7f4c3be`.
