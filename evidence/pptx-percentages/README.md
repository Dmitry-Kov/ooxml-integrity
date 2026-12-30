# DrawingML percentages in PPTX layout

The [regression tests](../../tests/test_pptx_percentages.py) vary the XML
of a synthetic slide. A single line of 20 pt text has a model height of
24 pt at single spacing. The box is 25 pt high, with zero insets. The tests
use fixed font metrics. No PowerPoint or LibreOffice rendering was measured.

The slide XML was checked against `pml.xsd` from the Transitional schemas in
[ECMA-376 Part 4, fifth edition](https://ecma-international.org/publications-and-standards/standards/ecma-376/).
The checks used Python 3.12.16, python-pptx 1.0.2, lxml 6.2.1 and libxml2
2.14.6 on macOS arm64. The table gives the model height in points and
the finding from `verify()`. Line-spacing cases disable autofit. Autofit
cases keep `a:lnSpc/a:spcPct/@val="120000"` and set only the named attribute.

| Field | XML value | Schema accepts | Height (pt) | Finding |
| --- | --- | --- | ---: | --- |
| `spcPct/@val` | `120000` or `120%` | yes | 28.8 | `PPT001` ERROR |
| `spcPct/@val` | `120500` or `120.5%` | yes | 28.92 | `PPT001` ERROR |
| `spcPct/@val` | `107.5%` | yes | 25.8 | `PPT002` WARN |
| `spcPct/@val` | `100%` | yes | 24 | none |
| `spcPct/@val` | `n/a` or missing | no | — | `PKG002` ERROR |
| `fontScale` | `83.5%` | yes | 24.048 | none |
| `fontScale` | `100000` or `100%` | yes | 28.8 | `PPT005` WARN |
| `fontScale` | `0` | no | — | `PKG002` ERROR |
| `fontScale` | `0%` | yes | — | `PKG002` ERROR |
| `lnSpcReduction` | `20000` or `20%` | yes | 23.04 | none |
| `lnSpcReduction` | `120000` or `120%` | yes | — | `PKG002` ERROR |

In `dml-main.xsd` (Part 4 §§17.2.2.10–12), the integer bounds are
1000 to 100000 for font scale and 0 to 13200000 for both spacing attributes.
The alternative `ST_Percentage` in `shared-commonSimpleTypes.xsd` accepts
`-?[0-9]+(\.[0-9]+)?%` without those bounds. The model applies the same
limits to both spellings and caps the supported reduction at 100% because
a larger reduction gives a negative line height. Omitted autofit attributes
default to 100% scale and 0% reduction. The value on `a:spcPct` is required.

Two further mutations of the same fixture show the limits of this check.
Removing the text run still gave `PKG002` for `fontScale="0"` and
`fontScale="0%"`. Replacing percentage spacing with `a:spcPts val="1800"`
gave 18 pt at zero reduction and 14.4 pt for both `lnSpcReduction="20000"`
and `lnSpcReduction="20%"`. The existing model applies the reduction to
fixed spacing too. [ECMA-376 Part 1, §21.1.2.1.3](https://ecma-international.org/publications-and-standards/standards/ecma-376/)
limits the reduction to percentage line spacing.
