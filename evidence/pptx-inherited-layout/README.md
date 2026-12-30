# Placeholder formatting in PowerPoint for Mac

On 2026-12-29, PowerPoint for Mac 16.118.1 (16.118.26121929) on macOS
27.3.1 arm64 exported a synthetic 102-slide presentation locally to PDF
with **Best for printing**. Each slide has one outlined content placeholder
with Calibri text. The [generator and reader](probe.py) and
[measurements](powerpoint.tsv) retain the cases in slide order. These
observations cover this export on this Mac. Slide Show, Windows, other
renderers and recomputation after editing were not measured.

## Does autofit prevent overflow?

The pair of paragraphs `Abc` and `Xyz` used a 20 pt font. The black frame
remained 30 pt high in the following cases. Values are points measured
from the export. The baseline separation is independent of the PDF
reader's estimate of the bottom of a character.

| Slides | Autofit choice | Font | Separation | Bottom from frame top |
| --- | --- | ---: | ---: | ---: |
| 6–7, 14–15 | 60% scale, 10% line-space reduction, on slide or inherited from master or layout | 12 | 12.96 | 26.27 |
| 8–9, 16–17 | Slide replaces that choice with `noAutofit` or bare `normAutofit` | 20 | 24 | 48.34 |
| 20–22 | Slide or layout `spAutoFit`, and slide override disabling it | 20 | 24 | 48.34 |
| 23–25 | Slide or layout bare `normAutofit`, and slide override disabling it | 20 | 24 | 48.34 |

The second baseline itself was 42.96 pt below the frame top without
shrink. In the 35 pt boxes on slides 97–102, 70% scale alone yielded
14 pt text. A 10% line-space reduction alone reduced the pitch to
21.84 pt, left the font at 20 pt and still overflowed.

**Checker policy.** The nearest autofit choice replaces the entire
choice farther up the chain. An inherited `fontScale` below 100% applies
together with its stored line-space reduction. An inherited request
without a smaller font leaves ordinary overflow checks and their levels
in place. This deliberately ignores a reduction alone on an ancestor and
can overestimate height. The existing slide-local `PPT005` warning and
explicit grow-shape coverage gap remain. These are policy decisions.
Neither request alone kept text inside the frame in this export.

## Insets, margins and wrapping

- Slides 4–5 and 12–13 paired slide and inherited insets. The first
  letter started at x = 18 and baseline 30.96 for the master pair, and
  x = 30 and baseline 47.04 for the layout pair. Partial overrides with
  explicit zeros matched the direct equivalent (18–19). Slides 72–75
  test bottom alignment and right insets.
- Layout `wrap="none"` and the slide setting put the long text on one
  line. A local `square` restored three lines (26–28). A right margin
  and an equal right inset produced the same breaks (69, 71).
- With a 40 pt left margin and a −40 pt hanging indent, text began at
  40 pt on all lines with a character bullet. With `buNone` the first
  line started at 0 and the rest at 40. A positive 16 pt indent moved
  only the first line to 56 (65–70, 88–96). The checker models space for
  a hanging label. It does not measure the label. Numbered and picture
  bullets use the same approximation and were not exported here.
- The active level on the master gave x = 36 and pitch 42 (2–3).
  Layout and local list levels gave x = 52 and pitch 53.04 (10–11, 30).
  A local or layout `defPPr` did not displace the master level (29, 31).
  The probes used the first level of a content placeholder.

## Paragraph intervals

- On slides 32–34 a 0% override cancelled inherited 18 and 9 pt gaps,
  reducing the baseline separation from 51.12 to 24. A point override
  also replaced inherited percentages.
- Slides 35–52 compare equal and unequal sizes. At 20 pt, 50% before or
  after added 12 pt. The adjacent paragraph's own font sets its gap.
  Before and after add together. The percentage uses single spacing at
  the scaled font size, even with multiple or fixed line spacing. With
  150% line spacing the pitch went from 36 to 48, with 30 pt fixed
  spacing from 30 to 42 (59–64).
- A middle paragraph with 10 and 30 pt lines had an outer baseline
  distance of 72 pt. A 50% gap before it added 6 pt, after it 18 pt.
  Reversing the lines exchanged these increments. A mixed line with a
  tallest run of 30 pt and an empty paragraph with a 30 pt mark each
  added 18 pt for either gap (76–87).

## Reading distances

These are parser checks on synthetic XML, separate from the PDF measurements.
The Transitional schemas in [ECMA-376, Part 4](https://ecma-international.org/publications-and-standards/standards/ecma-376/)
define the [DrawingML lengths](https://github.com/QtExcel/ecma-376-5th/blob/master/ECMA-376/OfficeOpenXML-XMLSchema-Transitional/dml-main.xsd)
and the [shared measure syntax](https://github.com/QtExcel/ecma-376-5th/blob/master/ECMA-376/OfficeOpenXML-XMLSchema-Transitional/shared-commonSimpleTypes.xsd).

| Property | Supported values |
| --- | --- |
| `lIns`, `tIns`, `rIns`, `bIns` | Signed 32-bit EMU or a measure in `mm`, `cm`, `in`, `pt`, `pc` or `pi`. The model applies the same range to converted distances and rounds to the nearest EMU, ties to even. |
| `marL`, `marR` | Integer EMU from 0 to 51206400 |
| `indent` | Integer EMU from −51206400 to 51206400 |
| `spcPts/@val` | Integer hundredths of a point from 0 to 158400 |

The [tests](../../tests/test_pptx_inherited_layout.py) compare the same
insets on the slide, layout and master. For example, `2.54mm`, `0.254cm`
and `0.1in` all give 91440 EMU. In a 48 pt frame with a zero top inset
on the layout, `tIns="abc"` on the slide gives `PKG002`. An absent
attribute inherits zero and `tIns="0pt"` supplies zero explicitly.
The checker reads only the selected value of each property.

## Limits and checks

The model uses 1.2 times the largest applicable size for single spacing.
The export differs near boundaries. With 60% scale and 10% reduction,
50% before added 6.96 pt versus the model's 7.2, while a fixed 12 pt
added 12 (53–55). With 20% reduction alone, pitch was 20.16 versus
19.2 in the slide-local model (56). See also the [fixed spacing
limitation](../pptx-percentages/README.md).

The checker estimated `Abc quick brown fox` at 164.19 pt using the
installed Calibri face at 20 pt. On slide 66 the PDF span was 165.41 pt.
On slide 65, with 165 pt available, the model kept `fox` on the first
line and PowerPoint moved it to the second. Both had three lines.
The [regression tests](../../tests/test_pptx_inherited_layout.py) use
fixed advances to isolate the effect of the formatting.

On this Mac the checker returned the same findings, baseline fingerprints,
CLI records and exit codes as `f58bfd3` for the 52 PPTX, 14 POTX and
14 PPSX files tracked at that commit. The comparison used `verify(path)`,
`to_cli_file()` and `fingerprint(path, finding)` on the same working
directory paths with each source tree. There were 69 exits with code 1
and 11 with code 0. These include intentional defects. This comparison
does not establish rendering accuracy.

## Reproduce

Use the project dev environment. The run used Python 3.12.16, python-pptx
1.0.2, lxml 6.2.1 and pdfplumber 0.11.11. From this directory, create a
new deck, open it in PowerPoint and export all slides locally in order.

```sh
python probe.py /path/to/layout.pptx
# In PowerPoint, export as layout.pdf with Best for printing.
python probe.py /path/to/layout.pdf > /path/to/observed.tsv
```

In the TSV, dimensions and coordinates are in points relative to the
stroked rectangle. `x` and `right` give the first and last alphabetic
character edges on each line. `baseline` and `size` refer to the initial
A. `A-X` is the vertical distance between the A and X baselines where
both occur. `bottom` is the lowest alphabetic character box edge, not
an ink measurement. Slashes in `letters` separate baselines rounded to
a tenth of a point. Spaces, bullets and blank lines have no letters.
