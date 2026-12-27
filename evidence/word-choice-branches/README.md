# Which branch Word reads, asked directly

Of `mc:AlternateContent` Word reads the first `mc:Choice` whose required namespaces
it knows, all of them, else the `mc:Fallback`. An
[earlier record](../word-choice-namespaces/README.md) took a namespace for known when
Word had read such a choice, or when Word declares the namespace in files it saves.
A fourth independent review asked Word about each one with a choice that requires it.
Seven answers were different:

| Namespace | Word reads | The checker read |
| --- | --- | --- |
| `http://schemas.microsoft.com/office/drawing/2010/main` | choice | fallback |
| `http://schemas.openxmlformats.org/drawingml/2006/chart` | choice | fallback |
| `http://schemas.openxmlformats.org/drawingml/2006/chartDrawing` | choice | fallback |
| `http://schemas.openxmlformats.org/drawingml/2006/diagram` | choice | fallback |
| `http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing` | choice | fallback |
| `http://schemas.microsoft.com/office/drawing/2016/5/11/chartex` | fallback | choice |
| `http://schemas.microsoft.com/office/drawing/2016/5/14/chartex` | fallback | choice |

Word declares the last two in every file it saves and still skips a choice that
requires them. So a declaration proves nothing, and it no longer counts.

`KNOWN_TO_WORD` in [xmlutil.py](../../src/ooxml_integrity/xmlutil.py) now holds the 43
namespaces for which Word 16.118 for Mac read the choice, and a test compares it with
the record. For four more Word read the fallback. All answers of the earlier record
to this question still hold.

## How it was read

Two reviews wrote one synthetic document per namespace, 49 for 47 namespaces. Both
list items have a list with bullets in the choice and a list that does not exist in
the fallback. Word shows the bullets or, for the missing list, makes up `1.` and `2.`
[observed.json](observed.json) keeps the markers and a digest of the parts of each
file. [collect.py](collect.py) checks that every file is the one Word read and holds
what is described here. Word was not opened again for this change.

## How often public files require one

[public.json](public.json) counts both the choices and the files. The earlier record
gave one number under the name `public_documents_mc_choice`: it is the number of
choices, not of files. A file with many shapes has many. The most frequent
namespace, the word processing shapes of 2010, is required by 468 choices in 208
files, and the drawings of 2010 by 61 in 13. 1,882 of the 1,903 public Word files
could be read. None requires one of the seven namespaces above.

## Limits

- A namespace nobody asked Word about counts as unknown, so its fallback is checked.
- One build of Word for Mac was asked. Word for Windows and for the web were not.
- Each document requires one namespace. Several in one choice follow the rule of the
  format: all of them have to be known.
