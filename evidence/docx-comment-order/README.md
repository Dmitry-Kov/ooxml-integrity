# A comment can keep its message and lose its selection

The [source](../../examples/docx-review/source.docx) has a single comment on
**final schedule**. Swapping its two range boundaries leaves the words, the
message and all three marker counts unchanged. In Word for Mac the comment
then had a zero-length scope. Saving the document restored the usual marker
order, but reopening the copy still gave an empty scope.

## What Word read

[Observations and file hashes](word.json) from Microsoft Word for Mac
16.115.3 (16.115.26112915), macOS 27.2.1, 2026-12-14. Each row is a separate
synthetic input. `S` means `commentRangeStart`, `E` means `commentRangeEnd`,
`R` means the run with `commentReference`, and **words** means **final schedule**.
Positions are Word range offsets. The scope was the same on first open
and after saving as a new DOCX and reopening it.

| Case | Order in the input | Word scope | Development checker |
| --- | --- | --- | --- |
| range | S **words** E R | 75–89, “final schedule” | No finding |
| point | **words** S E R | 89–89, empty | No finding |
| end-start-ref | **words** E S R | 89–89, empty | CMT010 WARN |
| end-ref-start | **words** E R S | 89–89, empty | CMT010 WARN |
| swap | E **words** S R | 89–89, empty | CMT010 WARN |
| early-reference | R S **words** E | 75–75, empty | No finding |

Each open returned one comment by Reviewer A with the original message.
Every Word-saved copy had the order S E R. The checker gave no findings
on those copies. Inspect the producer output **before** a Word save.

The point control shows why an empty scope alone does not imply damage.
The early reference shows a separate limit. Even ordered boundaries do
not guarantee a selection. `CMT010` tests only the order of a unique pair
with one matching reference and definition. It cannot infer the intended
selection or safely repair it. These observations cover this Word build
and these examples. No other reader or rendering was tested here.

## Reproduce

Use a [development installation](../../CONTRIBUTING.md#development-setup)
in the repository root and an unused output directory.

```sh
python evidence/docx-comment-order/generate.py order-samples
python -m ooxml_integrity check order-samples/oi-lab-range.docx --no-config --fail-on warn
python -m ooxml_integrity check order-samples/oi-lab-swap.docx --no-config
python -m ooxml_integrity check order-samples/oi-lab-swap.docx --no-config --fail-on warn --against examples/docx-review/source.docx
```

The control exits 0. The swap reports `CMT010` and exits 0 at the default
error threshold. The last command exits 1. The warning comes from checking
the edited document itself and also appears without `--against`. The released
0.15.0 returned no findings on all six inputs with and without the source
comparison, even at the warning threshold.

[The generator](generate.py) edits only `word/document.xml`, checks that its
text nodes remain identical and verifies the untouched parts. ZIP compression
can change file hashes across environments.

To repeat the reader check, open each generated file in Word. For each
comment read the author, message, and start and end of its scope through
the Word object model. For a nonempty scope read the document range between
those offsets and compare it with the scope text. Record an empty string
for equal offsets. Save As a separate DOCX, close, reopen and repeat.
Inspect the order of the three elements in each copy's `word/document.xml`.
The record contains the measured values and hashes. Native saves can carry
local Office metadata and are excluded from the repository.
