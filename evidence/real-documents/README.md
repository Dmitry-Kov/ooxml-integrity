# The gate on seven real documents

No ordinary edit was stopped. Every loss was reported except one kind: a clause
that an edit drops from a long document passes, also with `--fail-on warn`.

Measured on 28 December 2026 with 0.16.0, Python 3.12.16 and lxml 6.2.1. The
[protocol](PROTOCOL.md) with the expected results was written before any document was
downloaded. [results.json](results.json) has every comparison.

## Documents

Seven of the ten listed in [sources.json](sources.json): two security plans and an
assessment report of FedRAMP, a model agreement of a US district court, a manual
template of the Oregon Department of Transportation, a court form of Ontario and a
guidance document of Health Canada. They have 2,600 to 417,000 characters, up to 651
tables and up to 3,805 content controls. Three were left out: one is no longer
published and two sites refuse a script. The three FedRAMP files have moved, and what
the site offers now differs from the listed version.

None holds a tracked change or a comment.

## Results

| Requested edit | Compared | Stopped | Warning |
| --- | ---: | ---: | ---: |
| one word changed | 6 | 0 | 0 |
| one word changed with tracking | 6 | 0 | 0 |
| a paragraph added | 6 | 0 | 0 |
| a heading reworded | 5 | 0 | 0 |
| a text control filled in | 2 | 0 | 0 |
| a header or footer reworded | 5 | 0 | 5, as expected |
| opened and saved by python-docx | 6 | 0 | 0 |

| Loss nobody asked for | Compared | ERROR | Warning only | Passed |
| --- | ---: | ---: | ---: | ---: |
| footnote reference | 2 | 2 | 0 | 0 |
| content control | 5 | 5 | 0 | 0 |
| picture | 5 | 5 | 0 | 0 |
| table | 6 | 6 | 0 | 0 |
| hyperlink turned into text | 5 | 1 | 4 | 0 |
| header of a section | 5 | 5 | 0 | 0 |
| definition of a used list | 5 | 5 | 0 | 0 |
| clause of 200 characters or more | 6 | 0 | 0 | **6** |

All of this is what the protocol expected. No document had a bookmark that a `REF`
field points at, so that case did not run.

**The dropped clause.** The six clauses have 208 to 625 characters, which is 0.1% to
4.7% of the text. `FID003` starts at 5%. The report lists the removed paragraph as
`FID014` INFO, so a person who reads it can see the loss, but no threshold of the gate
stops it. The setting `FID014 = "error"` under `[severity]` does.

**One document by itself.** The Oregon template gets three `PKG005` errors for entries
named `[trash]/0000.dat`, which have no content type. Word for Mac
[did not open](../../docs/real-world-corpora.md#checked-in-word-and-powerpoint) a file with such an
entry. This template was not opened in Word, and Word for Windows was never asked.
With `--introduced` the errors do not count against an edit.

**Anonymized copies.** All seven reproduce their findings. Two runs exit 1 because part
names hold a word of the text: fonts such as `Montserrat-bold.ttf`, and `[trash]`.
Neither gives away content. No other value was reported.

**Time.** A comparison took up to 2.7 seconds, for the document with 417,000 characters,
and at most 0.2 seconds for the others.

## Limits

- Templates and forms without review history. They say nothing about comments and
  tracked changes in real use.
- The edits are made by a script, one at a time and at a place a fixed rule picks.
- Seven documents give no rate for others.
- Nothing was opened in Word.
- The first run let paragraphs with fields through, against the protocol, because of
  an error in the script. It was corrected and run again. All results were the same.

```sh
python evidence/real-documents/measure.py DIRECTORY > results.json
```
