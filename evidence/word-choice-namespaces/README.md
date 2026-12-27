# Namespaces that decide which branch Word reads

Of `mc:AlternateContent` Word reads the first `mc:Choice` whose required namespaces
it knows, all of them, else the `mc:Fallback`. Rules that look for a list have to
take the same branch. The checker used to call a namespace known when it started
like one of Microsoft's. A third independent review tried the 11 namespaces that
`mc:Choice` requires in the public corpora: Word skips two of them, both of 2008.
The checker then read a branch that nobody sees. It reported a list that was fine,
and passed one that was broken.

`KNOWN_TO_WORD` in [xmlutil.py](../../src/ooxml_integrity/xmlutil.py) now lists 40
namespaces in full. Each has a record here, and a test compares the two.

| Record | Namespaces |
| --- | ---: |
| Word 16.118 for Mac read a choice that requires it | 9 |
| Word 16.118 declares it in every one of 26 documents it saved | 39 |
| Either | 40 |
| Word 16.118 skipped a choice that requires it | 2 |

The two it skips are
`http://schemas.microsoft.com/office/word/2008/6/28/wordprocessingShape` and
`http://schemas.microsoft.com/office/mac/drawingml/2008/main`.

## How it was read

The review wrote one synthetic document per namespace. Both list items have a list
with bullets in the choice and a list that does not exist in the fallback. Word
shows the bullets or, for the missing list, makes up `1.` and `2.`
[observed.json](observed.json) keeps the markers, how many public documents require
the namespace, and a digest of the parts of each file. [collect.py](collect.py)
checks that every file is the one Word read and holds what is described here. Word
was not opened again for this change.

## Limits

- A namespace without a record counts as unknown, so its fallback is checked. Among
  them are some that newer drawings use, such as
  `http://schemas.microsoft.com/office/drawing/2010/main`. No Word document of the
  public corpora requires one of those.
- That Word declares a namespace itself was taken as knowing it. Eight of the 39 were
  also read in a choice, and none of the 39 was skipped.
- One build of Word for Mac was asked. Word for Windows and for the web were not.
