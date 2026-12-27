# Word for Mac check of which list marker a paragraph shows

Written on 2026-12-22, before the first file was opened.

**Question.** `FID019` reports a marker only when a paragraph shows it. Which
level does Word choose when an id is written `02`, a list comes from a style, a
default or an override, a definition appears twice, or `mc:AlternateContent`
offers several branches?

**Files.** [cases.py](cases.py) writes 12 synthetic documents with 50 paragraphs.
Each level's marker names the level, so the text Word shows says which level it
chose. The script prints the SHA-256 of each file and the marker expected for
each paragraph. The expectations come from ISO/IEC 29500-1 where it is clear and
are guesses for signed ids, duplicate definitions and `w:docDefaults`.

**Steps.** For each file, [read.applescript](read.applescript) opens the copy
read-only, reads the text and the list string of every paragraph, and closes it
without saving. The hashes are compared before and after. No other document is
opened.

**Use of the result.** Where Word shows one marker, the checker follows Word. If
Word refuses a file, or shows a marker that depends on the file in a way the
check cannot explain, the case is listed as not resolved and the checker must not
report a clean comparison because of it. Results that differ from the
expectations are reported.

## Second round

Written after the first round and before the first file of this round was opened.

Word left seven paragraphs of `ids-and-styles` without the expected marker. All
of them use a style that names a list, a level that names a style, or a list
style. That document holds ten such styles for one list, so they may influence
each other. The second round asks each question in a document of its own: 16
documents, 27 paragraphs, printed by `cases.py NEW_DIRECTORY second`. A `?` in
its expectations means that the first round leaves the answer open.

## Third round

Written after the second round and before the first file of this round was opened.

In `two-styles-one-level` two styles name the same level of the same list. Word
gave the marker to the first and none to the second. This round asks when that
happens: by list or by its definition, by the order of the styles or of their
use, when the first style is not used at all, with inherited levels, with
overrides, and beside `w:docDefaults`. 14 documents, 31 paragraphs, printed by
`cases.py NEW_DIRECTORY third`.

## Fourth round

Written after the third round and before the first file of this round was opened.

A level belongs to one style: the one the level names in `w:pStyle`, else the
first in `styles.xml`. This round asks what the other style and its children
still inherit, whether the default style and `w:docDefaults` take part, and three
open points about list styles, table styles and `mc:AlternateContent`. 13
documents, 20 paragraphs, printed by `cases.py NEW_DIRECTORY fourth`.

## Public documents

Written before either file was opened. In the public corpora the new reading
differs from the first version's in the main text of two documents, both from
LibreOffice's tests: `para-style-num-level.docx` and
`tdf141966_chapterNumberTortureTest.docx`. Copies of both are read in the same
way. For each paragraph the question is whether Word shows a marker, since the
markers are numbers there and the checker reads their format. The checker expects
one marker in the first document and seven in the second. The first version
expected one and ten.
