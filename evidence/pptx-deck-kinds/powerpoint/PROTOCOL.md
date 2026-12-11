# PowerPoint for Mac saves of the reference decks — declared before opening

Written 2026-12-11 before the first file was opened. Seven inputs: byte copies of
the seven decks under `corpus/` ([`inputs.json`](inputs.json) has each label and
SHA-256). Each input is saved three times by PowerPoint: as a presentation
(`.pptx`), as a template (`.potx`) and as a show (`.ppsx`), 21 files.

Route: PowerPoint is not running before the check and has no other presentation
open during it. For each of the 21 saves the input copy is opened afresh with
`open -a "Microsoft PowerPoint"`, saved through AppleScript with
`save active presentation in FILE as save as Open XML presentation`, `… template`
or `… show`, and closed without saving. The copies and the saved files are in a
folder inside PowerPoint's own container, so that it asks for no file access;
that folder is removed afterwards. No preference is changed. The files under
`corpus/` are not opened and not changed.

The exact spelling of the save command for this build was not known when this
was written. It is settled on the first input; attempts that fail are recorded.
A prompt is recorded with its text and the choice made. A prompt this protocol
does not foresee stops the check.

What is recorded per save: whether it completed; prompts; the SHA-256 and size of
the saved file; the content type of its main part. Afterwards, without
PowerPoint: the findings of `check_pptx()` of the current checker on each saved
file, with every field of `Finding.as_dict()`.

## Declared expectations

1. Every save completes without a prompt and gives a package the checker reads,
   whose main part has the content type of its kind:
   `…presentationml.presentation.main+xml`, `…presentationml.template.main+xml`
   or `…presentationml.slideshow.main+xml`.
2. For each input, the findings on the saved `.potx` and on the saved `.ppsx`
   equal the findings on the saved `.pptx` of the same input: the same codes,
   severities, messages and locations, in the same order.

No expectation is declared for how the saved `.pptx` compares with the input it
was saved from. PowerPoint rewrites the package, and what that changes in the
findings is recorded as observed.

## Limits declared in advance

One build of PowerPoint for Mac on one machine. The inputs are this project's
own reference decks, not templates or shows that other people made. Nothing is
rendered or compared on screen: the check is of the saved packages, not of what
PowerPoint displays. The operator is not blind to the expectations.
