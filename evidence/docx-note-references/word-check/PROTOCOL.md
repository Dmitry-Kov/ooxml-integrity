# Word for Mac check of the note-reference pairs — declared before opening

Written 2026-12-10 before the first file was opened. 29 files: the source and the
28 outputs of [the manifest](../manifest.json), as byte copies in a local `in/`
folder outside the checkout (not published; [`inputs.json`](inputs.json) has each
file's label and SHA-256). One file open at a time, the source first, then the
outputs in manifest order; opened with `open -a "Microsoft Word"`, no repair mode
chosen in advance, no preference changed, nothing saved; each document closed with
`close active document saving no`. Word was not running before the check and has
no other document open during it.

Prompts are recorded with their text and the choice made. An "unreadable content"
prompt is answered No, and an error that follows is dismissed with OK, so a file
Word will not open as it is counts as not opened. The Adobe PDFMaker VBA error
that an earlier check met on this Mac, if it appears, is dismissed with Return and
is not attributed to the file.

What is recorded per file: whether Word opened it; Word's prompts; the footnotes
and the endnotes Word's object model lists for the document (count and text of
each). No screenshot is taken. Rendering, numbering and page position are not
read.

## Declared expectations

The source has one footnote and one endnote. "The mutated kind" is the kind in the
pair's name; the other kind is not touched by the mutation.

For every file that opens, the kind that was not mutated: one note, with the
source's text.

| pairs | expectation for the mutated kind |
| --- | --- |
| source; `*-control` | opens without a prompt; one note with the source's text |
| `*-renamed-part-control` | opens without a prompt; one note with the source's text |
| `*-padded-id-control` (`w:id="+01"`) | opens without a prompt; one note with the source's text |
| `*-lost-reference` | opens without a prompt; no note |
| `*-duplicate-unreferenced` | no note; whether Word prompts is recorded as observed |
| `*-lost-definition`, `*-missing-id`, `*-non-decimal-id`, `*-nbsp-id` | no expectation: recorded as observed |
| `*-relationship-duplicate`, `*-relationship-external`, `*-relationship-missing-target`, `*-wrong-root`, `*-relationship-removed` | no expectation: recorded as observed |

The checker labels every pair of the last three rows as a defect. What the check
can show for them is whether Word refuses the file or lists something other than
one note of the mutated kind with the source's text. A pair where Word opens the
file without a prompt and lists that one note is reported as such: there the
defect the checker reports is not visible through this route.

## Limits declared in advance

One build of Word for Mac on one machine; the object model, not the page; one
source document; the operator is not blind to the expectations. A prompt answered
No says Word did not open the file as it is, not what a repair would recover.
