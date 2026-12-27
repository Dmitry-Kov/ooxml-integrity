# Which marker the reader saw before

`FID019` reports a list marker that became the text of its own character
reference, such as `&#8226;`. Some documents already define both: a level with the
bullet and another with its spelled-out text. A second independent review showed
that [the previous version](../docx-list-marker-resolution/README.md) could not
tell in such a document whether the edit changed what a reader sees. Nothing was
released with it.

| What went wrong | Now |
| --- | --- |
| The edit escaped only a level that no paragraph uses. The visible markers were the same, and `FID019` failed the file. | No finding. |
| The shown and an unused level traded their markers. The reader now sees `&#8226;`, and nothing was reported. | `FID019` ERROR. |

The rule compared how many levels define each text. It now asks what was shown.

## How a paragraph is found again

This applies only when the source defines the spelled-out text as well. Otherwise
every paragraph that shows it is counted, as before.

1. The paragraphs of the edited file are aligned with those of the source, story by
   story, as `FID014` does: equal texts in order, then a changed block that has as
   many paragraphs as before. Notes are taken in the order of their references.
2. For each level in use, the paragraphs with the same text decide. If none is
   left, those in the same place do. They had the character, or they already had
   the spelled-out text.
3. If they had the character, the level was escaped. New items of that list count
   too, because Word prints the text in front of them.
4. If the level holds both kinds, an item moved to a list that always read so. Only
   the items that had the character count.
5. If all paragraphs of the level are new, its definition decides: by list id and
   level when no list was renumbered. Otherwise one more level than those already
   found must read so, and one less must have the character.

If the source's styles cannot be read and it has to be asked, the comparison is
incomplete: `FID000` ERROR, and coverage is `skipped`.

## Measurements

Measured on 2026-12-22 with the development checkout after 0.15.0. "Before" is
commit `f427a12` of the same pull request.

**Public documents.** 327 public files define a marker with a non-ASCII character,
and 89 of them show one. The script writes three more versions of each: with the
shown, the unused or all levels escaped.

| Source → edited file | Should report | Before | After |
| --- | ---: | ---: | ---: |
| original → all escaped | 89 | 89 | 89 |
| original → shown escaped | 89 | 89 | 89 |
| original → unused escaped | 0 | 0 | 0 |
| unused escaped → all escaped | 89 | 89 | 89 |
| **shown escaped → all escaped** | 0 | **73** | 0 |
| **unused escaped → shown escaped** | 89 | **22** | 89 |
| shown escaped → unused escaped | 0 | 0 | 0 |
| all escaped → the same | 0 | 0 | 0 |

**Random documents.** In 5,000 synthetic files some levels already read so. The
edit escapes others, renumbers the lists, and adds, removes and changes items. The
number of damaged items is known.

| Documents | Files | Right count before | Right count after |
| --- | ---: | ---: | ---: |
| Every list shown keeps an item | 4,471 | 3,575 | 4,471 |
| A list shown keeps no item | 529 | 356 | 513 |

**Earlier measurements** are the same as before: 28 `FID019` in the 636
review-history captures, 57 of 69 damaged and 56 of 477 completed ones blocked by
default, 67 and 12 with declared edits, no finding on 1,811 public files compared
with themselves or on 1,787 copies saved by python-docx, and 127 of 128 paragraphs
read as Word shows them.

## Word for Mac

Word 16.118 on macOS 27.3 read the 16 files of eight synthetic pairs under a
[protocol](word/PROTOCOL.md) written beforehand. It showed every marker the
protocol expected, and the checker counts the damaged items of all eight pairs as
expected. [Markers and hashes](word/observed.json) include a digest of the
unpacked parts, so the files can be written again and compared.

## Limits

- When no item of a list is left and its definition says nothing, the count can be
  wrong: in 16 of the 5,000 random files. All 16 hold another escaped level that
  could explain it.
- Only the marker is compared. An item that lost its list, or got another bullet, is
  not reported.
- Past 5 million pairs of equal paragraphs in one story, the paragraphs are not
  aligned and the definition decides.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-list-marker-matching/measure.py --corpora corpora/ > NEW_PATH.json
```

This needs the development dependencies, `python-docx` and the Git history.
[results.json](results.json) is the run described here. The "before" columns come
from the same functions run with the checker of `f427a12`:
[results-before.json](results-before.json).
