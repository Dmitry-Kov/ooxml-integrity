# Which DOCX operations kept both comments?

[Explore the results](https://dmitry-kov.github.io/ooxml-integrity/transfer/)
· [На русском](https://dmitry-kov.github.io/ooxml-integrity/transfer/?lang=ru)
· [Download the files](../../examples/docx-comment-transfer/)

A point comment can be written two ways. Microsoft Word for Mac showed
the same message immediately after **Room 12** in both sources. Pandoc
3.14 kept the point with adjacent range boundaries. When the source had
only the reference, the message was absent from both converted files.
Checking either output against its source exposed the loss.

We saved 40 outputs from ten operations on four versions of one fictional
workshop plan. These are paired examples of specific operations. The
observations apply to these inputs, versions and one build of Word.
The operations have different purposes and the rows share inputs.

## Reader results

Each source has a control comment by Reviewer A on **Friday** and a second
comment by Reviewer B asking “Is the room available?”. Only the second anchor
changes between sources.

| Source | Anchor for Reviewer B | Word selection |
| --- | --- | --- |
| [Range](../../examples/docx-comment-transfer/range/source.docx) | Start before Room 12, end and reference after it | Room 12 |
| [Point](../../examples/docx-comment-transfer/point/source.docx) | Adjacent start, end and reference immediately after Room 12 | Empty, after Room 12 |
| [Reference](../../examples/docx-comment-transfer/reference/source.docx) | Only a reference at the same position | Empty, after Room 12 |
| [Span](../../examples/docx-comment-transfer/span/source.docx) | Start before Room 12, end and reference in the next paragraph | Room 12 for the team. ↵ Check capacity |

| Tool and operation | Range | Point | Reference | Span |
| --- | --- | --- | --- | --- |
| Pandoc 3.14 · DOCX to DOCX | Kept | Kept | [Missing](../../examples/docx-comment-transfer/reference/pandoc-direct.docx) | Kept |
| Pandoc 3.14 · through Markdown | Kept | Kept | [Missing](../../examples/docx-comment-transfer/reference/pandoc-markdown.docx) | Kept |
| python-docx 1.2.0 · open and save | Kept | Kept | Kept | Kept |
| python-docx 1.2.0 · set `Run.text` | Kept | Kept | Kept | Kept |
| python-docx 1.2.0 · set `Paragraph.text` | [Missing](../../examples/docx-comment-transfer/range/python-paragraph.docx) | [Missing](../../examples/docx-comment-transfer/point/python-paragraph.docx) | [Missing](../../examples/docx-comment-transfer/reference/python-paragraph.docx) | [Collapsed](../../examples/docx-comment-transfer/span/python-paragraph.docx) |
| docx-editor 0.9.0 · open and save | Kept | Kept | Kept | Kept |
| docx-editor 0.9.0 · `replace()` | Kept | Kept | Kept | Kept |
| docx-editor 0.9.0 · `rewrite_paragraph()` | Kept | Kept | Kept | Kept |
| docxcompose 2.2.0 · plan first | Kept | Kept | Kept | Kept |
| docxcompose 2.2.0 · plan last | Recovery | Recovery | Recovery | Recovery |

- **Kept** means Word exposed both authors and messages on the expected
  words or point, allowing for the planned edit. This happened in 30 outputs.
- **Missing** means Word showed the first comment only. In the three
  paragraph rewrites the file still contained the second definition. Both
  Pandoc outputs lost it entirely. Compare the [point](../../examples/docx-comment-transfer/point/intermediate.md)
  and [reference](../../examples/docx-comment-transfer/reference/intermediate.md) Markdown intermediates in raw view.
- **Collapsed** means both messages remained, but the second selection
  became a point after **Check capacity**. Only the end marker and reference
  survived the paragraph rewrite.
- **Recovery** means Word offered to recover the file. We declined all four
  requests. There is no observation of the comments after recovery.
  Each file had two references and no comments part.

Layout, style fidelity, revision fidelity, replies, resolved state, threaded
discussions, other Office builds and recovery success were outside this test.

## What the checker caught

We ran the published **ooxml-integrity 0.15.0** with `--no-config` at the
default error threshold, once on each output alone and once with
`--against` its reviewed source. All four sources had no findings.

| Observation in Word | Outputs | Exit 1 alone | Exit 1 with source | Relevant findings |
| --- | ---: | ---: | ---: | --- |
| Both comments kept | 30 | 0 | 0 | Some conversions had style warnings |
| Second definition present but detached | 3 | 3 | 3 | `CMT005`, plus `FID001` with source |
| Second definition gone | 2 | 0 | 2 | `FID001` and `FID004` with source |
| Selection collapsed | 1 | 1 | 1 | `CMT002` |
| Recovery prompt | 4 | 4 | 4 | Two `CMT004` errors, plus `FID000` with source |
| **Total** | **40** | **8** | **10** | |

`FID000` means the fidelity comparison could not run because the output had
comment references without a comments relationship. In those four files
the standalone structural check already reported the unresolved references.
An exit code of 0 can include warnings. It cannot establish that an edit is
correct. [All codes, severities and exit statuses](results.json) are recorded
separately from the [Word observations](word.json).

## Try one pair

From this directory with the released checker installed, compare the same
output twice. The first command exits 0 with style warnings. The second exits
1. The two extra errors identify a lost reference and a missing message.

```sh
samples=../../examples/docx-comment-transfer
python -m ooxml_integrity check "$samples/reference/pandoc-markdown.docx" --no-config
python -m ooxml_integrity check "$samples/reference/pandoc-markdown.docx" --no-config --against "$samples/reference/source.docx"
```

For the control, replace each occurrence of `reference/` with `point/`.
The comparison exits 0. For a paragraph edit compare
[one run](../../examples/docx-comment-transfer/range/python-run.docx) with
[the whole paragraph](../../examples/docx-comment-transfer/range/python-paragraph.docx).

## Reproduce the measurements

Use a fresh Python 3.12 environment from this directory. The pinned
[requirements](requirements.txt) are for this experiment only.
The first replay uses the committed files and needs neither Word nor Pandoc.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/env"
. "$work/env/bin/activate"
python -m pip install -r requirements.txt
python evaluate.py
```

To regenerate the examples, install [Pandoc 3.14](https://github.com/jgm/pandoc/releases/tag/3.14)
on your PATH or supply the executable with `--pandoc`. Use a new directory.

```sh
python make_cases.py "$work/run"
python evaluate.py --replay "$work/run"
```

[The generator](make_cases.py) builds all inputs before importing Composer,
so the import cannot affect the source metadata. It runs each operation
from a fresh copy of the same source.

- Both Pandoc paths use `--track-changes=all` on DOCX input. The Markdown
  path also uses `--wrap=none` and the default Markdown reader on return.
- The text edits change **Book** to **Reserve** before the anchor. The
  docx-editor operations leave that change tracked. The text check reads
  the resulting paragraph text, including inserted words.
- Composer appends the unmarked [cover](../../examples/docx-comment-transfer/cover.docx) to the plan or
  appends the plan to the cover. In both cases the comparison source is
  the reviewed plan. Its paragraphs and the cover text must appear in
  the intended order.

[The evaluator](evaluate.py) verifies [the archived hashes](SHA256SUMS) relative to the repository root
and classifies Word observations independently of the CLI. On regeneration
it compares the paragraph text, marker positions and IDs, comment authors
and messages, Markdown intermediates, diagnostic codes and exit statuses.
ZIP timestamps, editing timestamps and revision session IDs can differ.
A replay does not infer a new Word observation from matching XML.

## Repeat the reader check

On 14 December 2026 we opened byte-identical copies of the four sources and
40 outputs in Microsoft Word for Mac 16.115.3 (16.115.26112915) on macOS
27.2.1 (26B131). The generator ran on Python 3.12.16 with lxml 6.2.1.
The Pandoc 3.14 arm64 executable had SHA-256
`42ee145b4b12d449c6aa13cb3d7f8be31d6f3cc1637ef45d06fc68fa86b7fd98`.

Open each copy without editing it. If Word offers recovery, decline it and
record the prompt separately. Otherwise inspect the Word comments collection.
For each comment record the author, message, scope start and end, scope text
and visible text from the beginning of the document to the start of the scope.
Close without saving.

The capture uses the Word object model. Equal offsets give an empty scope.
For nonempty scopes the text of the corresponding document range matched
the scope text. Paragraph breaks are stored as LF. Word offsets can count
revision content, so the evaluator compares the visible prefix and selected
words, allowing for the requested edit and the position of the cover.
Each observation is bound to the SHA-256 of the file Word opened.
