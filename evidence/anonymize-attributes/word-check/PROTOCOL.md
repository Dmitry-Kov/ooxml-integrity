# Word for Mac check of copies without second shape copies and passwords

Written on 2026-12-28, before the first file was opened. The maintainer allowed
this check.

**Question.** Does Word open a copy made by `anonymize` as it opens the original,
after the change that takes some attributes out and replaces others? Is anything
missing on the page?

**Files.** [prepare.py](prepare.py) makes 16 pairs of an original and its copy: 14
public test documents, chosen so that each new rule that occurs in them is there
at least once, and two synthetic ones for rules no public document has. It also
copies one output that Word refused on 7 December, as a control that a broken
file is noticed. [inputs.json](inputs.json) lists them with their SHA-256. No other
document is opened. All are public or synthetic.

**Steps.** With no other document open, one file at a time, the original first:

1. [read.applescript](read.applescript) opens it read-only, adds nothing to the recent
   files and reads what Word counts: pages, paragraphs, tables, sections, shapes,
   inline shapes, fields, comments, revisions, kind of protection.
2. The window is looked at, and a page with the shape, chart or picture in question.
3. The file is closed without saving.

A prompt is read and recorded. An offer to repair is answered with No. A question
of a mail merge for its data source is declined. The hashes are compared after the
last file.

**What counts.**

| Result | Meaning |
| --- | --- |
| passed | Word opens the copy without an error or an offer to repair that the original does not get too, and all counts are the same |
| different | it opens, but a count or something visible on the page differs, other than words, picture content and text in a chart |
| failed | it does not open, or Word offers to repair it and not the original |

**Expected.** All copies pass. In cases 01 and 02 a chart may be missing from the
copy, because its data was in the part that is taken out: then the result is
"different", and the guide has to say so. The protected copies ask for no password.
The control is refused or gets an offer to repair. If the synthetic reaction shows
in the original, its form is one Word reads.

A result that differs from this is recorded as it is. If a copy fails, the rule
behind it is changed before the release.

## Addition after the first pass

Written on 2026-12-28 after all 16 pairs and the control, before any file below was
opened. In pair 09 Word listed 4 changes in the copy and none in the original. A copy
made by the code before the change (`1a864ef`) has the 4 as well, because the
arguments of its `LISTNUM` fields are replaced and the numbers differ. But the
original with nothing changed except the former numbers (`w:original`) also has 4. So
the new rule for them makes changes appear by itself. The rule now keeps numbers.

**Second pass.** One synthetic document with a `LISTNUM` field without arguments and
the same number as former number (`prepare.py --second-pass`), its copy by the code of
the first pass (`835b258`) and its copy by the corrected rule. Expected number of
changes, besides those of the base document: 0, more than 0, 0.

The first originals of pairs 05, 06, 10 and 13 were read but not looked at. They are
opened again and looked at.
