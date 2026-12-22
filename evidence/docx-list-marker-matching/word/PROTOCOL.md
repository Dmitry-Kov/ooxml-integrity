# Word for Mac check of markers a reader saw before and after an edit

Written on 2026-12-22, before the first file was opened.

**Question.** `FID019` reports a list marker that became the text of its own
character reference. When the source already defines both texts, the rule asks
which one the reader saw at the same paragraph before. Does Word show what the
rule assumes?

**Files.** [cases.py](cases.py) writes eight synthetic pairs from
`corpus/base.docx` into a new directory. It prints the marker expected at each
item, the SHA-256 of each file and a SHA-256 of its parts. The second does not
depend on the time in the ZIP entries.

**Steps.** For each of the 16 files, [read.applescript](read.applescript) opens the
copy read-only, reads the list string of every paragraph and closes it without
saving. The hashes are compared before and after. No other document is opened.

| Pair | What changes | Items `FID019` should count |
| --- | --- | ---: |
| inactive-only | a level no item uses | 0 |
| switched | the two levels trade their markers | 2 |
| repaired | the same the other way round | 0 |
| renumbered | the two lists trade their ids | 0 |
| renumbered-escaped | likewise, and one list is escaped | 1 |
| items-added | new items in the list that always read so | 0 |
| items-added-escaped | the bulleted list is escaped and gets an item | 2 |
| item-restyled | a bulleted item is put into the other list | 1 |

A result that differs is reported as it is, and the rule is reconsidered.
