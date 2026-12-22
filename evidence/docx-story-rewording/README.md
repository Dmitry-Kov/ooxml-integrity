# A reworded header is not a missing header

Through 0.15.0, changing "Draft 7" to "Draft 8" in a header raised the same
`FID007` ERROR as deleting the header. Notes behaved the same way (`FID005`,
`FID006`). An untracked edit in the body is `FID014` INFO. The checker now
separates the two cases.

| Text of the header, footer or note | Finding |
| --- | --- |
| At least half of its words are still there, with others changed or added, and every pending revision survived | WARN, `change = "changed"` |
| Fewer words are left, words were only taken out, a pending revision is gone, or the text is gone | ERROR, `change = "missing"` |

A tracked edit still draws neither. A comment is someone else's words, so an
untracked change to one stays a `FID004` ERROR.

## Effect on the review-history captures

Measured on 2026-12-22 with the development checkout after 0.15.0 (Python
3.12.16, lxml 6.2.1) on the same 636 outputs as the
[earlier threshold replay](../docx-ci-thresholds/README.md). Cells give blocked
attempts before and after the change.

| Original classification | Outputs | Default, error | Default, warn | Planned, error | Planned, warn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Review history damaged | 69 | 39 → **33** | 61 → 61 | 41 → 41 | 69 → 69 |
| History preserved, task incomplete | 30 | 4 → 4 | 8 → 8 | 22 → 22 | 26 → 26 |
| History preserved, task completed by external tool or agent | 477 | 116 → **56** | 116 → 116 | 12 → 12 | 12 → 12 |
| History preserved, task completed by reference implementation | 60 | 14 → **6** | 14 → 14 | 0 → 0 | 0 → 0 |

The 60 completed attempts that no longer fail are 32 requested header edits and
28 requested footnote edits. Of the 56 that still do, 32 accepted or rejected a
named revision as asked (`FID001`), 12 edited inside another author's insertion
(`FID009`), and 12 are the blocks [reviewed earlier](../docx-ci-thresholds/README.md#why-ci-blocked-12-completed-edits).

**What it costs.** Six damaged outputs, all from docx-cli, now pass the default
threshold. In each, list bullets became the literal text `&#8226;`, which
`TXT002` reports as a warning. The error that used to block them was for the
header or footnote edit. Two of the six were also asked for a tracked header
edit and made it untracked. Declaring the requested edit blocks those two.
`--fail-on warn` blocks all six.

## Labelled corpus

The [beta corpus](../docx-beta/README.md) labels 16 pairs `FID007` ERROR where a
mutation appended words to a header or footer. The checker now reports them as
WARN. The labels are unchanged and count as misses at error level: 95 true
positives, 0 false positives and 16 false negatives, against 111, 0 and 0 in the
[recorded result](../docx-beta/RESULTS.md). The evaluator lists these pairs under
`severity_changes` and still fails on any other difference.

## Public documents

In the [public DOCX corpora](../../docs/real-world-corpora.md) (1,887 files, 36
duplicates and 40 files that cannot be compared left out), the script edited the
first header or footer that has text, and the first such footnote and endnote,
in two ways.

| Edited text | Edits | One word replaced | All text removed |
| --- | ---: | --- | --- |
| Header or footer, two or more words | 186 | 186 WARN | 186 ERROR |
| Header or footer, one word | 91 | 91 ERROR | 91 ERROR |
| Note, two or more words | 44 | 44 WARN | 44 ERROR |
| Note, one word | 20 | 20 ERROR | 20 ERROR |

None of the 1,811 files compared with itself raised one of these findings.

## Limits

- The checker cannot tell a requested rewording from an unwanted one. Declare the
  edit, or use `--fail-on warn`, where headers and notes must not change.
- A one-word text such as a page label or a year has nothing left after its word
  is replaced, so it stays an ERROR.
- Words are compared without their order or place. A note deleted while a similar
  one is added elsewhere can read as reworded.
- Past 10,000 pairs of lost and new texts in one part, every loss stays an ERROR.
- The public edits are synthetic: one word at a time, by this script. No file
  was opened in Word for this measurement.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-story-rewording/measure.py --corpora corpora/ > NEW_PATH.json
```

Without `--corpora` the script replays only the files in this repository.
[results.json](results.json) is the run described here.
