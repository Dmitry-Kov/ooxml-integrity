# Word for Mac check of list definitions inside mc:AlternateContent

Written on 2026-12-22, before the first file was opened.

**Question.** `NUM002`–`NUM004` say that a paragraph names a list, a definition or
a level that is not there. Does Word find each of these when it stands in a branch
of `mc:AlternateContent`? And does it miss it when it stands only in a branch that
Word skips?

**Files.** [cases.py](cases.py) writes 17 synthetic files from `corpus/base.docx`
into a new directory. Each has one list item with the marker `-`. It prints the
marker expected, the SHA-256 of each file and a SHA-256 of its parts. The second
does not depend on the time in the ZIP entries.

- `plain` and `twice` have no branches. They are controls.
- In ten files one element stands in both branches: the target of a list, a level,
  a list, an abstract list, an override, the level of an override, both ends of a
  list style link, the list of a list style, and the target of the second of two
  definitions with one number. Expected: `-`, and no `NUM` finding.
- In the five `-skipped` files the element stands only in `mc:Fallback` beside an
  `mc:Choice` that Word knows. Expected: no marker, and a `NUM` finding.

**Steps.** For each file, [read.applescript](read.applescript) opens the copy
read-only, reads the list string of every paragraph and closes it without saving.
The hashes are compared before and after. No other document is opened.

A result that differs is reported as it is, and the rule is reconsidered.
