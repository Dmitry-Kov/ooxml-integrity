# What Word saved when a content control lacked a child element

On 2026-12-29, Word for Mac 16.118.1 (16.118.26121929) on macOS 27.3.1
arm64 opened a synthetic DOCX. I saved a copy in Word's DOCX format
without editing its text. [Input](input.txt) and [saved copy](saved.txt)
record the main document XML and the checker's findings. The experiment
did not track dialogs throughout the save.

The [generator](probe.py) puts each variant in four places, in order,
around a run, a body paragraph, a table cell and a table row. Only the
first two groups have payload text. The others start without a payload.
The indexes below denote document order.

| Controls | Input | After saving |
| --- | --- | --- |
| 1–4 | Both children and content | All four wrappers retained their content |
| 5–8 | No `w:sdtPr` | Properties added, same payloads and wrapper locations |
| 9–12 | No `w:sdtContent` | Content child added, three controls now inside cells |
| 13–16 | Empty `w:sdtContent` | Three controls now inside cells |
| 17–20 | Neither child | Both children added, three controls now inside cells |

All 20 controls remained. Both child counts went from 12 to 20. All 46
`w:t` values were identical in document order, including the eight
`Text` markers inside the first two groups. The receipts include the
SHA-256 of that ordered list serialized with Python's `json.dumps`.

**The same text can belong to a different control.** The saved
`block-no-content` control enclosed `Cell2Start`, and
`row-no-content` enclosed `Row2End`. Neither enclosed any text on input.
The run control in each of the last three groups ended with an empty
content element. The main document went from 10 tables to 5, with 17 rows
in both files and 31 cells before versus 34 after. The fixture combines
adjacent tables, missing nodes and empty controls. It cannot isolate the
cause of the table changes.

On input the checker reported eight `SDT001` errors, eight `SDT002`
errors and three `TBL002` warnings. On the saved copy it reported none.
Both SDT rules remain structural errors. An empty content element counts
as present. Missing content alone does not establish that a field
disappears. The experiment did not test bindings, other Word builds or
the correctness of the resulting form.

## Reproduce

Use the project dev environment. The run used Python 3.12.16, python-docx
1.2.0 and lxml 6.2.1. Run from this directory with new output paths.

```sh
python probe.py build /path/to/controls.docx
python probe.py inspect /path/to/controls.docx
# Open in Word and save a copy as controls-saved.docx.
python probe.py inspect /path/to/controls-saved.docx
```

The receipts omit Office document metadata. The [regression tests](../../tests/test_inspector.py)
check the distinction between missing and empty content, locations and severity.
