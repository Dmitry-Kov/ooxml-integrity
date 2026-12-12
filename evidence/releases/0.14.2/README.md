# 0.14.2 validation

The [publication record](publication.json) links the tagged commit to the
release jobs, archive hashes and browser demo files. The candidate results
below were collected before publication.

The [release notes](../../../docs/releases/0.14.2.md) describe the changes
since 0.14.1. These measurements reuse local fixtures and existing captures.
No new editor, rendering or agent runs were used to generate the inputs.

| Check | Result and scope |
| --- | --- |
| [Labelled DOCX corpus](docx-beta.json) | 50 sources, 220 pairs, no label mismatches. At ERROR level, 111 true positives, no false positives and no false negatives on these pairs. |
| [Revision and saved-output checks](revisions.json) | 30 revision pairs and 168 stored output pairs evaluated against the [current declaration](../../docx-paragraph-revision-ids/PROTOCOL.md). Another 45 attempts had no output to evaluate. |
| [Public regression corpora](public-corpora.json) | Compared 2,497 paths using the published 0.14.1 checker sources and the source tree after PR 173. No crashes. Single-file findings matched on all 1,887 DOCX paths. Of 610 presentation paths, 32 changed findings and two newly failed. No comparison against an original document ran in this scan. |
| [PPTX placeholder geometry](deck-geometry.json) | After deduplication, 579 readable PPTX files had 1,769 text shapes outside groups. The number with unresolved geometry fell from 585 to 191. No native rendering or independent layout labels verified the estimates. |

The scans used the source commits and font environment identified in the
receipts. The release candidate changes the package version without changing
the checker logic from the audited tree. Counts from saved examples do not
estimate performance on independent customer files.

The [local validation record](validation.json) includes archive checksums,
test results, skipped cases and the limits of local verification. The release
workflow independently builds and checks the archives it publishes.
