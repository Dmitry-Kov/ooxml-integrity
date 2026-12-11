# PowerPoint template and slide-show checks

All 14 synthetic `.potx` and `.ppsx` files produced the same findings,
coverage and CLI exit code as their respective `.pptx` sources with
ooxml-integrity 0.14.0 at commit `fb865062`. [Results](results.json).
PowerPoint for Mac then saved each of the seven corpus presentations as a
template and as a show; the checker reports the same findings on them as on
the presentation PowerPoint saved from the same input
([PowerPoint check](powerpoint/README.md)).

## Construction and expectation

The builder takes each of the seven presentations in [the corpus](../../corpus/)
and creates one template (`.potx`) and one slide show (`.ppsx`). It follows
the package relationship to the main presentation part and changes that
part's `ContentType` in the `[Content_Types].xml` override. The MIME type
ending changes from `presentationml.presentation.main+xml` to
`presentationml.template.main+xml` or `presentationml.slideshow.main+xml`.
The ZIP compression methods and member order are preserved. For a deflated
content-types member, the builder emits one uncompressed DEFLATE block so
the output bytes are reproducible across compressors. Every other ZIP member
keeps its original local header and stored bytes. The [manifest](manifest.json)
records the mutation, the path to each source in the corpus and the source
and output SHA-256 hashes.

The construction leaves the slides, relationships, text and layout intact.
The full ordered list from `check_pptx()`, including every field of every
`Finding.as_dict()`, must therefore equal the source list for each variant.
The complete `coverage_for()` report and the
exit code of `check --no-config` at the default threshold must also match.

## Results

The counts and exit code in each row apply separately to the source, its
template and its slide show. The counts include all severities.

| Source | Findings per file | By code | CLI exit |
| --- | ---: | --- | ---: |
| `deck.pptx` | 11 | `PPT001` ×5, `PPT003` ×1, `PPT004` ×2, `PPT005` ×1, `PPT006` ×1, `PPT007` ×1 | 1 |
| `pptx-empty-lines.pptx` | 6 | `PPT001` ×6 | 1 |
| `pptx-font-collections.pptx` | 2 | `PPT003` ×2 | 1 |
| `pptx-long-tokens.pptx` | 4 | `PPT001` ×2, `PPT003` ×2 | 1 |
| `pptx-master-themes.pptx` | 3 | `PPT003` ×3 | 1 |
| `pptx-slide-order.pptx` | 1 | `PPT003` ×1 | 1 |
| `pptx-thin-boxes.pptx` | 7 | `PPT001` ×7 | 1 |

**Public files.** The five files with these extensions in the pinned
public corpora were checked in place. Apache POI's `bug59273.potx` and
`testPPT.ppsx` and the Open XML SDK's `Presentation.potx` were readable
and produced zero findings (CLI exit `0`). Two LibreOffice regression fixtures,
`CVE-2014-4114.ppsx` and `CVE-2014-6352-1.ppsx`, were not ZIP packages.
Each produced one `PKG002` ERROR (CLI exit `1`). The receipt includes the upstream path,
corpus commit and SHA-256 for each file. [Results](results.json) and
[pinned public checkouts](../releases/0.14.0/public-corpora.json).

## Scope and limits

These findings were measured with the fonts installed on the recorded host.
The synthetic set contains conversions of the corpus presentations, and
PowerPoint did not open the synthetic or the public files. The
[PowerPoint check](powerpoint/README.md) adds 21 files that PowerPoint for
Mac saved from the corpus presentations; they are this project's own decks,
not templates or shows other people made. Nothing was rendered: slide-show
playback and applying a template to a new presentation are outside the
scope, and so are the macro-enabled formats. The checker does not compare
the content type of the main part with the file's extension, so a template
named `.pptx` is checked like any other deck.

## Reproduce

From the repository root in the development environment, build into an empty
temporary directory. Supply the pinned public checkouts to include the five
upstream files in the receipt. Omit `--corpora` to evaluate the synthetic
pairs alone.

```sh
work=$(mktemp -d)
python research/deck_kind_evidence.py build --directory "$work"
python research/deck_kind_evidence.py evaluate --manifest "$work/manifest.json" \
  --corpora ../corpora --output "$work/results.json"
```
