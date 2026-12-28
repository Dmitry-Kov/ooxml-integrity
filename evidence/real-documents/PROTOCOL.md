# Does the gate behave on real documents?

Written on 2026-12-28, before any of the documents was downloaded or opened.

**Question.** The rules were developed on two synthetic contracts and on test files of
other projects. On long documents that organisations really publish, how often does
the default gate stop an ordinary requested edit, and which losses does it miss?

**Documents.** The ten of [sources.json](sources.json): plans, agreements, forms and
templates of public bodies in the United States and Canada, 45 KB to 725 KB. The list
comes from Adeu, which tests on them. They were chosen there for their content
controls, not for this checker. They are fetched from the publishers, compared with
the listed SHA-256, and not committed. A file a site does not hand to a script is
left out and named.

**Edits.** [measure.py](measure.py) makes each change at a place a fixed rule picks,
mostly a third of the way into the text. Every copy is compared with its original
with `--introduced`, so what is already wrong in a document does not count. A case
that a document has no place for is left out and counted.

| Requested edit | Expected at the default gate |
| --- | --- |
| one word changed, untracked and tracked; a paragraph added; a heading reworded; a text control filled in; opened and saved by python-docx | passes, and no warning |
| a header or footer reworded | passes with `FID005`–`FID007` as a warning |

| Loss nobody asked for | Expected at the default gate |
| --- | --- |
| a footnote reference, a content control, a picture, a table | `FID001` ERROR |
| a hyperlink turned into text | `FID001`: a warning, or an ERROR when it was the only one |
| a bookmark that a field points at | `FID015` ERROR |
| the header of a section | `FID007` ERROR, unless another section shows the same one |
| the definition of a used list | `NUM002` ERROR |
| a clause of 200 characters or more | passes with `FID014` INFO, a known gap, unless it is 5% of the text |

Each document is also checked by itself and anonymized once. The anonymized copy
should reproduce the findings. A report of a kept value is looked at by hand.

**What counts.** A requested edit that is stopped is a false alarm. A loss that passes
without a warning is a miss, the clause included. A result that differs from the
tables is reported as it is, with its cause. No rule is changed before the results
are written down.

**Limits, known beforehand.** These are templates and forms, most without tracked
changes or comments. The edits are made by a script, one at a time, not by an agent.
Ten documents give no rate for others.
