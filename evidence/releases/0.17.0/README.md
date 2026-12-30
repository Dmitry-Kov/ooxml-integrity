# 0.17.0 validation

The [publication record](publication.json) links the release tag and CI
runs to the PyPI and GitHub files. Both archives match the local candidate.
A fresh PyPI install passed the installed-package checks. The
[browser checks](../../../demo/VALIDATION.md) cover the published wheel
and the updated examples.

## Candidate checks

The [upgrade notes](../../../docs/releases/0.17.0.md) cover the changes since
0.16.0. These checks use stored inputs and labels. No editor or model ran
again. The groups overlap, so their counts cannot be added together.

| Check | Result and scope |
| --- | --- |
| [Labelled DOCX corpus](docx-beta.json) | All 220 pairs from 50 sources matched their labels. At the ERROR threshold there were 95 true positives, no false positives and 16 misses. All 16 are [header or footer rewordings](../../docx-story-rewording/README.md#labelled-corpus) reported as `FID007` WARN. |
| [Revisions](revisions.json) | All 30 revision cases and 168 saved output pairs met the [declared expectations](../../docx-first-addition/PROTOCOL.md). Another 45 attempts produced no output to check. |
| [Review history](review-history.json) | Across 636 captures, the default ERROR threshold blocked 57 of 69 damaged outputs and 56 of 477 completed external edits that preserved review history. Declaring the intended edits changed those counts to 67 and 12. The file also lists controls and incomplete edits. |
| [Style-based lists](style-replay.json) | Of 1,062 pairs, 11 could not be compared. The replay found no new style-based `NUM001`–`NUM003` findings or `FID020` warnings in the remaining pairs. The record lists each failed comparison. |

The corpus and revision results match the [0.16.0 checks](../0.16.0/README.md).
The group counts for [review history](../../docx-quiet-passes/measure.py)
and the [list replay](../../docx-style-lists/measure.py) match the stored
results for those studies. Run both scripts without arguments to repeat
the saved-input checks.

The [local validation record](validation.json) identifies both archives,
the test environments and the wheel loaded in Chromium. The installed CLI
accepted the requested loss of numbering for the `Clause` style and still
blocked a moved comment in the same edit.

The candidate checks do not include a fresh scan of the full public corpora,
independent customer files or the remote Action at the release tag.
