# Templates and shows saved by PowerPoint for Mac

PowerPoint for Mac 16.115.3 saved each of the seven corpus presentations as a
presentation (`.pptx`), a template (`.potx`) and a show (`.ppsx`) on 2026-12-11.
The checker reports the same findings on the template and on the show as on
the presentation PowerPoint saved from the same input, for all seven. The
[protocol](PROTOCOL.md) and its two expectations were written before the first
file was opened; [`meta.json`](meta.json) has its hash at that time.

## Result

| Declared expectation | Result |
| --- | --- |
| Every save completes without a prompt and gives a package the checker reads, with the main content type of its kind | 21 of 21 saves |
| The findings on the saved `.potx` and on the saved `.ppsx` equal the findings on the saved `.pptx` of the same input | 7 of 7 inputs, for both kinds |

Findings are compared by every field of `Finding.as_dict()`, in order, with
ooxml-integrity 0.14.0. The saved files of each kind carry 34 findings in all.

No expectation was declared for how a saved `.pptx` compares with the input it
was saved from. As observed, the findings are the same for all seven inputs:
PowerPoint rewrote the packages, and that changed none of them.

| Input | Findings on the input, and on each of its three saved files |
| --- | ---: |
| `corpus/deck.pptx` | 11 |
| `corpus/pptx-empty-lines.pptx` | 6 |
| `corpus/pptx-font-collections.pptx` | 2 |
| `corpus/pptx-long-tokens.pptx` | 4 |
| `corpus/pptx-master-themes.pptx` | 3 |
| `corpus/pptx-slide-order.pptx` | 1 |
| `corpus/pptx-thin-boxes.pptx` | 7 |

[`results.json`](results.json) has every finding of every file.

## The committed files

[`saved/`](saved/) holds the 21 files with one part edited. PowerPoint writes
the name of the local user and the save time into `docProps/core.xml`; as
[the builder of the Word sources](../../../research/build_docx_evidence.py) does,
`cp:lastModifiedBy` and the two `dcterms` dates are replaced. No other part
differs, and the findings are the same before and after the edit.
`results.json` gives both hashes of each file, as PowerPoint saved it and as
committed.

## What did not go as the protocol said

The protocol is kept as written. Three things happened that it did not foresee,
all before the run of 21 saves. [`observations.json`](observations.json) has
the harness records of the two prompts under `before_the_run`. The denied
access to the container left no record of its own, because the harness
failed while reading the file; it is described here and in `meta.json`.

- At the first launch PowerPoint showed a sign-in window. The harness stopped
  and nothing was clicked. The window was gone when the windows were listed
  again; the input it had opened was closed without saving.
- The protocol put the files in a folder inside PowerPoint's container. Once
  PowerPoint had started, macOS denied the operating process access to that
  folder, so the one file saved there could not be read. The working folder was
  moved to the project directory, outside the checkout.
- For that folder PowerPoint asked for file access. The harness stopped, and
  the maintainer granted access to the output folder by hand. The save that was
  pending completed; that file was discarded, and the 21 saves were then made
  in one run with no prompt.

The save command writes the file when the destination is given as
`(POSIX file "…")`. Given a quoted path it returns no error and writes no file
at that path; each record has both attempts.

## Files

- [`PROTOCOL.md`](PROTOCOL.md): the route and the expectations.
- [`inputs.json`](inputs.json): the seven inputs and their SHA-256.
- [`observations.json`](observations.json): per save, the attempts, prompts,
  hash, size and main content type; and the records from before the run.
- [`results.json`](results.json): the checker, the two expectations, and the
  findings of each saved file.
- [`meta.json`](meta.json): PowerPoint and macOS builds, the route as run, the
  deviations and the operator.
- [`psave.py`](psave.py): the harness. It needs PowerPoint for Mac, permission
  for the terminal to control PowerPoint and System Events, and a destination
  folder PowerPoint may write to.

## Limits

One build of PowerPoint for Mac on one machine, and one save of each kind per
input. The inputs are this project's own reference decks, not templates or
shows that other people made. The check is of the saved packages: nothing was
rendered, no slide show was played, and no template was applied to a new
presentation. The operator was not blind to the expectations. PowerPoint for
Windows, PowerPoint for the web and other producers were not used.
