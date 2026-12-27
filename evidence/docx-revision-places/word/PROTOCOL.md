# Word for Mac check of where pending revisions stand

Written on 2026-12-22, before the first file was opened.

**Questions.** `FID018` now compares not only which characters a pending revision
holds but also where they stand and whether a space separates them. Does each of
these changes give another text when the revisions are accepted or rejected? And
does Word itself move anything when it writes such a file?

**Files.** [cases.py](cases.py) writes nine synthetic pairs from
`corpus/base.docx` into a new directory and prints the expected text, the SHA-256
of each file and a SHA-256 of its parts. The second does not depend on the time
in the ZIP entries, so the files can be written again and compared.

**Reading.** [read.applescript](read.applescript) opens each of the 18 files
read-only, accepts or rejects all revisions in memory, reads the header or both
footnotes and closes it without saving.

| Pair | Action | Expected before → after | Expected of the checker |
| --- | --- | --- | --- |
| shifted | reject | `From 12 to 3 days` → `From 1 to 23 days` | `FID018` |
| swapped | reject | → `From 3 to 12 days` | `FID018` for both reviewers |
| moved | reject | → `From to 12 3 days` | `FID018` |
| space | reject | `now here` → `nowhere` | `FID018` |
| whole-insertions | accept | `Net service fee due` → `Net fee is due` | `FID007` WARN |
| touching-insertions | reject | the same text | no `FID018` |
| replacement-order | reject | the same text | no finding |
| text-box | accept | `March` → `April`, the box apart from it | `FID007` WARN |
| mixed-notes | accept | the texts of both notes | one `FID005` WARN |

**Writing.** The same script then opens each of the 18 files once more and lets
Word save it under a new name with its revisions pending. The checker compares
every file with the copy Word wrote. Expected: no `FID018` and no
`FID005`–`FID007`. Only the new copies are written. No other document is opened.

A result that differs from this protocol is reported as it is, and the rule is
reconsidered.

## Second round

Written after the first round and before the first file of this round was opened.

A comparison of random texts with what accepting and rejecting gives showed two
more changes that `FID018` missed: two neighbouring deletions of different
reviewers in another order, and a space at the edge of a deletion that is gone.
Four more pairs, read and saved in the same way.

| Pair | Action | Expected before → after | Expected of the checker |
| --- | --- | --- | --- |
| neighbours | reject | `A good very offer` → `A very good offer` | `FID018` |
| space-before | reject | `old fees` → `oldfees` | `FID018` |
| space-after | reject | `fees are` → `feesare` | `FID018` |
| space-outside | reject | the same text, the space is now outside the deletion | no `FID018`; the visible text only changed in whitespace |
