# 0.16.0 validation

The [publication record](publication.json) links the tag, release jobs,
distribution hashes and demo files to this version. The candidate checks
below were performed before publication.

The [upgrade notes](../../../docs/releases/0.16.0.md) describe the changes
since 0.15.0. These local checks reuse stored documents and labels. They
include no new editor runs.

| Check | Result and scope |
| --- | --- |
| [Labelled DOCX corpus](docx-beta.json) | 50 sources and 220 pairs. No label mismatches. At ERROR level there were 95 true positives, no false positives and 16 misses. All 16 are [reworded headers and footers](../../docx-story-rewording/README.md#labelled-corpus), which are warnings now. |
| [Revision checks](revisions.json) | 30 revision pairs and 168 saved output pairs met the [declared expectations](../../docx-first-addition/PROTOCOL.md). Another 45 attempts had no output to evaluate. |
| [Public regression corpora](public-corpora.json) | The 0.15.0 and candidate wheels gave the same ordered single-file findings on all but one of 1,887 DOCX paths and on all 610 presentation paths. `tdf165059_broken.docx`, which holds moved text without range markers, now has two `REV007` errors. Neither scan crashed. |
| [Review-history captures](../../docx-quiet-passes/results.json) | On 636 saved outputs the default gate blocks 57 of 69 damaged ones and 56 of 477 good ones; [0.15.0](../../docx-quiet-passes/results-0.15.0.json) blocks 39 and 116. With the intended edits declared it blocks 67 and 12. |
| [Anonymized copies](../../anonymize-attributes/README.md) | The findings came back on 1,062 pairs and on 1,845 of 1,846 public documents. Word for Mac [opened 16 copies](../../anonymize-attributes/word-check/README.md). |

The last two are records made while the changes were developed. Both measurements
were repeated on the release sources on 28 December 2026 and gave the same results;
the Word check was not repeated.

The [local validation record](validation.json) identifies the candidate
archives and test environment. The browser suite was not run locally; the pull
request runs it on its own wheel. These checks establish neither publication
nor performance on independent customer documents.
