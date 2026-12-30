# ZIP limits and peak process memory

The limits admitted the packages at their exact sizes and rejected them
when a single budget was lowered. The same expanded byte count could
still give very different memory peaks. The largest difference in the
XML examples appeared when the reader built the trees.

## Results

The table shows **whole-process peak resident set size (RSS) in MiB** on
macOS arm64 with CPython 3.12.16. Each value is the median of three fresh
processes, including interpreter startup and imports. `read` calls
`archive.read_package()` and keeps the bytes of every member. `open` calls
`LoadedPackage.open()` with its defaults, including XML parsing, a package
digest and streaming verification of binary media.

| Added to the control | DOCX read | DOCX open | PPTX read | PPTX open |
| --- | ---: | ---: | ---: | ---: |
| Nothing | 29.1 | 29.9 | 29.2 | 31.0 |
| 4 MiB XML, 1,024 long paragraphs | 37.1 | 46.2 | 37.2 | 47.3 |
| 4 MiB XML, 65,536 short paragraphs | 37.1 | 72.0 | 37.2 | 73.0 |
| 8 MiB binary, DEFLATE | 49.3 | 31.9 | 49.3 | 32.9 |
| 8 MiB binary, stored | 37.2 | 31.9 | 37.2 | 32.9 |

- **XML.** Both 4 MiB additions gave exactly the same expanded size within
  each format. For DOCX, opening the two variants retained identical byte
  counts in `parts`. Python allocation peaks were 9.47 and 9.61 MiB. The
  reader also holds native libxml2 trees, which Python tracing misses.
  Subtracting the traced peak from RSS would not isolate their cost.
- **Media.** Doubling the DEFLATE payload from 4 to 8 MiB left the default
  open peaks at 31.9 MiB for DOCX and 32.9 MiB for PPTX, rounded. Retaining
  the 8 MiB payload with `include_media=True` raised them to 50.7 and
  51.7 MiB. With either ZIP method, `read` returned the same number of
  bytes for each format. Its peak also includes temporary buffers during
  decompression. For the DOCX, Python tracing peaked at 25.51 MiB with
  DEFLATE and 8.08 MiB with the same binary part stored uncompressed.
- **Comparison.** With 1 MiB of added long paragraphs, `verify(path)`
  peaked at 34.0 MiB and `verify(path, against=path)` at 42.8 MiB. The
  latter opens both inputs and compares them. The control peaks were
  29.9 and 30.2 MiB.

## Admission checks

For each of the 16 inputs, the writer supplied the exact archive size,
directory size, entry count, largest and total expanded sizes and maximum
compression ratio. All six limits set together at those values allowed
the load. Lowering each in isolation by one byte, one entry or one
representable step in the ratio gave `PKG007` in all 96 trials per Python
version. A guard on `ZipFile.open` failed the experiment if any member
opened during these rejections. The guard ran only during preparation.

The separate `reject` rows measure an ordinary open with just the largest
entry limit set one byte too low. Those RSS medians were 29.1–29.2 MiB
on Python 3.12, including the controls. The admission checks establish the
order of operations more directly than the small differences in RSS.

## Reproduce

Run from the repository root with the project dependencies installed.
Redirect output to a new file to preserve the recorded runs.

```sh
python evidence/zip-memory/measure.py > /tmp/zip-memory.csv
```

[measure.py](measure.py) uses the checker at the repository root. It
builds temporary packages in a separate process from
[base.docx](../../corpus/base.docx) and [deck.pptx](../../corpus/deck.pptx).
The controls repackage the original parts. `text` and `dense` add paragraphs
of 4,096 and 64 serialized bytes respectively to the Word body or the first
text body on slide one. `deflated` and `stored` add a deterministic,
unreferenced binary part with a content type under the media directory.
The input suffix after the hyphen gives the added MiB before compression.

The script runs one child at a time. Each input and mode has three untraced
RSS runs and a separate [Python allocation trace](https://docs.python.org/3.12/library/tracemalloc.html#tracemalloc.get_traced_memory)
starting immediately before the call. `ru_maxrss` is read just after the call
with its result still live. The CSV records bytes for both metrics.
`retained_bytes` counts returned part bytes, with zero on rejection
and a blank for the two verification modes. `retain` opens with media,
`pair` compares the file to itself. Samples use default limits apart
from the explicit rejections.

Measured on 2026-12-30 at checker revision `0ffa71b`, macOS 27.3.1 arm64,
lxml 6.2.1, libxml2 2.14.6 and zlib 1.2.12. The raw records for
[CPython 3.12.16](results-3.12.csv) and [CPython 3.9.6](results-3.9.csv)
agree on input sizes, outcomes and retained bytes across all 40 cases.

These synthetic packages exercise the reader. No Office application,
rendering, customer documents, damaged archives, other compression methods,
full-size default limits, concurrent jobs or other operating systems were
tested. The results do not establish a worst-case RSS or a conversion
factor from expanded bytes to process memory.
