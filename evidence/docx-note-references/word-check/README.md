# Word for Mac check of the note-reference pairs

Word for Mac 16.115.3 opened the source and the 28 outputs of the
[note-reference pairs](../README.md) on 2026-12-10. It refused 18 of the 22
files the labels call defective, and in the other four it lists no note of the
mutated kind. It opened the source and the six controls without a prompt, each
with its one footnote and one endnote. The [protocol](PROTOCOL.md) and its
expectations were written before the first file was opened;
[`meta.json`](meta.json) has its hash at that time.

## Result

Both kinds of note gave the same result for every mutation, so one row stands
for the footnote file and the endnote file. "Refused" means Word showed "Word
found unreadable content in … Do you want to recover the contents of this
document?", which was answered No, and then an open error.

| mutation | Word, both kinds | declared expectation |
| --- | --- | --- |
| source (one file) | opened, no prompt; one footnote, one endnote | met |
| `control` | opened, no prompt; one note of each kind, source text | met |
| `renamed-part-control` | opened, no prompt; one note of each kind, source text | met |
| `padded-id-control` (`w:id="+01"`) | opened, no prompt; one note of each kind, source text | met |
| `lost-reference` | opened, no prompt; no note of the mutated kind | met |
| `duplicate-unreferenced` | opened, no prompt; no note of the mutated kind | met |
| `lost-definition` | refused | none declared |
| `missing-id` | refused | none declared |
| `non-decimal-id` | refused | none declared |
| `nbsp-id` | refused | none declared |
| `relationship-duplicate` | refused | none declared |
| `relationship-external` | refused | none declared |
| `relationship-missing-target` | refused | none declared |
| `wrong-root` | refused | none declared |
| `relationship-removed` | refused | none declared |

Counts: 29 files; 11 opened and 18 were refused. All 11 declared expectations
were met. Of the 22 files labelled as defects, Word refused 18 and lists no note
of the mutated kind in 4; there is no labelled defect that this route does not
show. In every file that opened, the kind that was not mutated kept its one note
with the source's text.

## Against the two checkers

From [`baseline.json`](../baseline.json) and [`candidate.json`](../candidate.json):

- Of the 18 files Word refused, the v0.13.1 checker reported no actionable
  finding at all, from `check()` or from the comparison, for seven:
  `footnote-nbsp-id`, `endnote-missing-id`, `endnote-non-decimal-id`,
  `endnote-nbsp-id`, `endnote-relationship-duplicate`,
  `endnote-relationship-external` and `endnote-relationship-removed`. The
  candidate reports each of the 18.
- For the four files where the note is gone, v0.13.1 reported the footnote ones
  (`FTN002`) and, for the endnote ones, only the lost reference of the
  comparison (`FID001`), which needs the source. The candidate also reports
  `END002` from the file alone.
- Word opened all six controls, and the candidate reports nothing on them.
  v0.13.1 reported `FID006` on `endnote-renamed-part-control`, a file Word opens
  with its endnote.

## A prompt recorded under the next file

The open error of `05-footnote-lost-definition.docx` appeared after that file's
run had ended and was dismissed during the run of
`06-footnote-duplicate-unreferenced.docx`; its text names file 05.
[`observations.json`](observations.json) keeps both records as they were
written. The two files were opened once more after the 29:
[`reruns.json`](reruns.json) records both prompts for file 05 and no prompt for
file 06, with the same notes as the first time.

## Files

- [`PROTOCOL.md`](PROTOCOL.md): the route, the prompt policy and the expectations.
- [`inputs.json`](inputs.json): label, pair and SHA-256 of each file opened.
- [`observations.json`](observations.json): per file, whether it opened, each
  prompt's text and the choice made, and the footnotes and endnotes Word lists.
- [`verdicts.json`](verdicts.json): the expectation, whether it was met, and
  whether a labelled defect is visible.
- [`meta.json`](meta.json): Word and macOS builds, the route and the operator.
- [`wcheck.py`](wcheck.py), [`wread.applescript`](wread.applescript): the harness,
  adapted from the [`fix` Word check](../../fix-repairs/word-check/README.md).

To repeat it, copy the 29 files to a folder under their `inputs.json` names and
run `python3 wcheck.py FILE LABEL OBS_DIR` for each, with no document open in
Word. It needs Word for Mac and permission for the terminal to control Word and
System Events.

## Limits

One build of Word for Mac on one machine, one source document, and one run per
file apart from the two reruns. The operator was not blind to the expectations.
The check reads Word's object model: it does not look at the page, the note
numbers or the reference marks. A refusal says Word did not open the file as it
is. The prompt offers recovery, which was not tried, so what Word would recover
is not recorded. Word for Windows, Word Online and LibreOffice were not checked.
