# Do the copies open in Word?

Yes. Word for Mac 16.118.1 opened all 16 anonymized copies without an error or an
offer to repair. The check also found one rule that made Word show changes the
original does not have. That rule is corrected.

The [protocol](PROTOCOL.md) was written before the first file was opened, on
28 December 2026. [inputs.json](inputs.json) lists the files, and
[observed.json](observed.json) has what Word counted in each.

| Pairs | What the copy no longer has | In Word |
| --- | --- | --- |
| 01–04 | the encoded second copy of a shape | Same shapes in the same places. The charts of 01 and 02 are there: Word draws them from the document's own chart part. |
| 05, 06 | the password of a protected document | Still protected against editing. The protection comes off without a password; Word refuses that for the originals. |
| 07, 08 | a signature line's data, an SVG picture | Both are pictures, and empty ones now. The picture of the signature line had shown the name too. |
| 09–14 | names in settings, lists, linked text boxes, chart formats, a web add-in and a mail merge | Same counts and layout, except for 09. Original and copy of 14 both ask for the missing data source. |
| 15, 16 | a reaction to a comment, a keyboard shortcut (both synthetic) | Same comments and changes. The shortcut applies the renamed style. |

As a control, an output Word refused on 7 December was refused again, with the
offer to recover it.

## The changes in pair 09

Word listed 4 changes in the copy of `tdf89731.docx` and none in the original.

| File | Changes in Word |
| --- | ---: |
| original | 0 |
| its copy | 4 |
| copy by the code before this change (`1a864ef`) | 4 |
| original with only the former list numbers changed | 4 |

There are two causes. The older one: digits in the arguments of a `LISTNUM` field are
replaced, so the list shows another number. The new one: the former number
(`w:original`) was replaced as text. Word compares it with the number it shows and
reports a change where they differ. A former number is no content, so it is kept now.

A second pass checked the correction on a synthetic document with a `LISTNUM` field
without arguments: 3 changes in the original, 5 in the copy by the first version of
the rule (`835b258`) and 3 in the copy by the corrected one. The older cause remains
and is [listed with the command](../../../docs/anonymize.md#limits).

## Limits

- One build of Word for Mac. Nothing was opened in Word for Windows or saved.
- A page was looked at, not compared point by point. Pair 09 has six pages, and only
  the first one was seen.
- Word did not show the reaction in the original either. Whether the synthetic
  reaction has the form Word writes is still open.
- Pairs 01 and 02 have their chart in the document as well. A shape whose chart
  exists only in its second copy was not found and not checked.
- The first run stopped before it opened a file, because of an error in
  `read.applescript`. It was corrected before the first file was opened.
