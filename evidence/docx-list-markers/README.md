# When a bullet becomes the text `&#8226;`

A tool that reads `numbering.xml` and escapes it once more on the way out turns
the marker `&#8226;` into `&amp;#8226;`. The file opens, no text or comment is
lost, and every bulleted item starts with the seven characters `&#8226;`. In the
[Word for Mac check](../review-history-benchmark/word-check/README.md) of
2026-10-01, file 1 showed exactly that for both bullets of a list.

`TXT002` warns about such text in one file, where a document that teaches XML
looks the same. A comparison can settle it. `FID019` is an ERROR when

- a paragraph of the edited file shows a marker that spells out a character
  reference,
- the text it decodes to is a marker the source defines, and
- the source does not define the undecoded text itself.

## Review-history captures

Measured on 2026-12-22 with the development checkout after 0.15.0 (Python
3.12.16, lxml 6.2.1) on the 636 outputs of the
[earlier threshold replay](../docx-ci-thresholds/README.md). "Before" is the
checkout after [reworded headers and notes became warnings](../docx-story-rewording/README.md).
Cells give blocked attempts.

| Original classification | Outputs | Default, error | Default, warn | Planned, error | Planned, warn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Review history damaged | 69 | 33 → **57** | 61 → 61 | 41 → **67** | 69 → 69 |
| History preserved, task incomplete | 30 | 4 → 4 | 8 → 8 | 22 → 22 | 26 → 26 |
| History preserved, task completed by external tool or agent | 477 | 56 → 56 | 116 → 116 | 12 → 12 | 12 → 12 |
| History preserved, task completed by reference implementation | 60 | 6 → 6 | 14 → 14 | 0 → 0 | 0 → 0 |

`FID019` fires on 28 outputs and is the only error on 24 of them. All 28 come
from one tool, docx-cli 0.26.0, on one of the two source contracts, and all are
labelled damaged. docx-cli [fixed this in 0.27.0](../review-history-recheck/README.md).
The gain on this benchmark therefore says little about other tools.

## Public documents

In the [public DOCX corpora](../../docs/real-world-corpora.md), 1,811 distinct
files can be compared.

| Compared with the original | Files | `FID019` |
| --- | ---: | ---: |
| The same file | 1,811 | 0 |
| A copy opened and saved by python-docx 1.2.0 | 1,787 | 0 |
| A copy with every non-ASCII marker character escaped again | 327 | 89 |

In the other 238 escaped copies no paragraph shows such a marker, by the
checker's reading. As a cross-check, the script finds body paragraphs that name
a symbol level themselves without using the rule's code: 61 files, all reported.
On 69 of the 89 files `TXT002` reports nothing in `numbering.xml`, because the
marker is a private-use character such as Word's own bullet, U+F0B7.

## Limits

- Only markers in `w:lvlText`. The same damage in document text stays with
  `TXT002`.
- A marker replaced by another character, a lost list or a changed number format
  is not reported.
- The reference must be decimal, hexadecimal or one of the five XML names, and is
  decoded once. A marker escaped two extra times is not recognised.
- If numbering cannot be read in either file, the comparison is not made and
  `docx.fidelity.list-markers` coverage is `skipped` with the reason.
- The escaped public copies are made by this script and were not opened in Word.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-list-markers/measure.py --corpora corpora/ > NEW_PATH.json
```

The public part needs `python-docx`. Without `--corpora` the script replays only
the files in this repository. [results.json](results.json) is the run described
here.
