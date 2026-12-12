# Did the review survive the edit?

Start with the same [workshop plan](source.docx). Reviewer A asked about the
**final schedule** and inserted **short** with tracking on. The files below
show what happened when three editing engines changed that document.

[Run the checks in the browser](https://dmitry-kov.github.io/ooxml-integrity/review/)
or [open the Russian walkthrough](https://dmitry-kov.github.io/ooxml-integrity/review/?lang=ru).
The first example also lets you repair a copy and download the checked DOCX.

| Your question | Run this example |
| --- | --- |
| Did this edit break a reply, or was it already broken? | [WordCraft and `--introduced`](#wordcraft) |
| Can the comment text survive while its highlight disappears? | [ibisOffice and `--against`](#ibisoffice) |
| Can I allow one rejection and still catch missing messages? | [Jubarte and `--expect`](#jubarte) |

Run these commands from a repository checkout in a Python environment.
The DOCX files come with the checkout. No editor or document upload is
needed. Run each check separately. Some deliberately exit **1** to show
what would stop a CI job. Exit **0** means no unexpected finding reached
the error threshold.

```sh
python -m pip install ooxml-integrity
cd examples/docx-review
ooxml-integrity check source.docx --no-config
```

## WordCraft

B replied to A. In [the earlier output](wordcraft/before-reply.docx) B's
answer is in the file, but Word only shows A. In [the PR output](wordcraft/after-reply.docx)
Word shows both messages. Try the two direct replies first.

```sh
ooxml-integrity check wordcraft/before-reply.docx --no-config
ooxml-integrity check wordcraft/after-reply.docx --no-config
```

The first exits **1** with `CMT005` for B (ID 1). The second exits **0**.
Now start from the **earlier output**. C sends the same words in two
different places. Use that file as the immediate input so the checker can
separate inherited damage from a new problem.

```sh
ooxml-integrity check wordcraft/old-child.docx --against wordcraft/before-reply.docx --introduced --show-suppressed --no-config
ooxml-integrity check wordcraft/old-root.docx --against wordcraft/before-reply.docx --introduced --show-suppressed --no-config
```

| C replies to | What Word displayed | Result |
| --- | --- | --- |
| [B's hidden reply](wordcraft/old-child.docx) | A only | **1**. New `CMT005` for C (ID 2) |
| [A's original question](wordcraft/old-root.docx) | A and C | **0**. No new error |

Both commands set aside B's existing error. A passing result here still
leaves B invisible. To recover B, work from a file that still contains
the answer. Write a new copy before adding the next reply.

```sh
ooxml-integrity fix wordcraft/before-reply.docx -o repaired.docx
ooxml-integrity check repaired.docx --against source.docx --no-config
```

Both commands exit **0** with a fresh destination. The [repair](../../docs/fix.md)
uses A's range for B. It cannot recreate a message that a later save removed.

## ibisOffice

Split the paragraph between “final” and “schedule”. Both saved files have
the same body text and identical `word/comments.xml`. Only one displays the
question in Word.

```sh
ooxml-integrity check ibisoffice/split.docx --against source.docx --no-config
ooxml-integrity check ibisoffice/split-patched.docx --against source.docx --no-config
```

In [the first file](ibisoffice/split.docx) only the range start survived.
The check exits **1**. `CMT001` reports the missing end, `CMT003` the missing
reference for that range and `CMT005` the detached comment. Comparing with
the source adds `FID001` because the last comment reference disappeared.

In [the local build with the proposed change](ibisoffice/split-patched.docx),
the range starts in one paragraph and ends in the next. Word showed one
question spanning both words. The check exits **0**. The paragraph split
itself produces informational findings in both files.

## Jubarte

B inserted “updated” before “slides” and commented on that insertion.
A replied. You want to reject the insertion **and keep the discussion**.
Start from [the file with both edits pending](jubarte/thread-redline.docx).
Checking either output alone exits **0** because its remaining references
are consistent.

```sh
ooxml-integrity check jubarte/thread-rejected.docx jubarte/thread-kept.docx --no-config
```

Declare just the expected change in the number of tracked insertions.
Use the same requirement for both outputs and for an unchanged control.

```sh
ooxml-integrity check jubarte/thread-rejected.docx --against jubarte/thread-redline.docx --expect FID001:tag=ins,before=2,after=1 --no-config
ooxml-integrity check jubarte/thread-kept.docx --against jubarte/thread-redline.docx --expect FID001:tag=ins,before=2,after=1 --no-config
ooxml-integrity check jubarte/thread-redline.docx --against jubarte/thread-redline.docx --expect FID001:tag=ins,before=2,after=1 --no-config
```

| Output | Result for this request |
| --- | --- |
| [Default rejection](jubarte/thread-rejected.docx) | **1**. Two anchors disappeared (`FID001`) along with B's message and A's reply (two `FID004` errors). |
| [Rejection with Jubarte's `--keep-nested-comment`](jubarte/thread-kept.docx) | **0**. Word displayed the thread at the empty position before “slides”. |
| Unchanged input | **1**. `EXP001` reports that the requested count change never happened. |

Default rejection matched Word's **Reject Change** in this example. It
would be appropriate if the discussion should go too. Comparing that output
with the original workshop plan would miss the two messages added later.
The [expectation](../../docs/configuration.md) checks a count. It cannot
identify which author's insertion was removed. The [regression tests](../../tests/test_docx_review_examples.py)
also check that A's “short” is still pending.

See the [capture record](../../evidence/docx-review-examples/README.md)
for the exact builds, Word observations, hashes and limits of these examples.
