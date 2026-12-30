"""
Checks for .pptx decks: text that does not fit, shapes that collide, shapes
that hang off the slide.

Thresholds here are not guesses. They come from `research/calibrate_pptx.py`,
which renders every shape of the reference deck one at a time with LibreOffice
and compares the prediction against the extracted glyph positions:

    line pitch   median 0.05%, worst 0.06%   (uniform-size paragraphs, n=12)
    line count   23/24 exact, 1 off by one

The single miss is instructive and sets `BORDERLINE`: that shape's first line
filled its box to within **0.6%**, and the renderer broke a word earlier than
the prediction did. Advance widths alone cannot resolve a margin that thin -
GPOS kerning and shaping, which are not applied here, move a line's width by a
fraction of a percent. So anything within a few percent of the boundary is
reported as borderline rather than as overflow, and the caller is told why.
"""
from __future__ import annotations

from dataclasses import dataclass

from .archive import DEFAULT_ARCHIVE_LIMITS, ArchiveLimits, PackageIssue, PackageSource
from .finding import ERROR, INFO, WARN, Finding, Severity, check_failed
from .fonts import EMU_PER_POINT, measurement_available
from .inspector import PresentationInspector, open_for_checks, refuse_macro_deck
from .package import LoadedPackage, check_route
from .pptx_layout import Deck, Shape, layout_shape, read_deck

#: Within this fraction of the box, a verdict is not resolvable from advance
#: widths - see the module docstring. Measured, not chosen.
BORDERLINE = 0.05

#: Ignore overlaps smaller than this fraction of the smaller shape's area.
#: Decks routinely have decorative shapes touching by a hair on purpose.
OVERLAP_TOLERANCE = 0.02

#: A shape may hang this far past the slide edge before it is worth reporting;
#: bleed of a few points is a design choice, half a shape is not.
OFFCANVAS_TOLERANCE_EMU = 12700 * 2   # 2pt


def _where(shape: Shape) -> str:
    return f"slide{shape.slide}/{shape.name}"


def _shape_finding(shape: Shape, code: str, severity: Severity, message: str,
                   other: Shape | None = None) -> Finding:
    """Keep the display location stable and disambiguate only the baseline."""
    # Two namesakes swapping their drawing order still form the same pair.
    if other is not None and shape.name == other.name and other.baseline_ref < shape.baseline_ref:
        shape, other = other, shape
    item: dict[str, str] = {}
    if shape.baseline_ref:
        item["shape_ref"] = shape.baseline_ref
    if other is not None:
        item["other_shape"] = other.name
        if other.baseline_ref:
            item["other_ref"] = other.baseline_ref
    return Finding(code, severity, message, _where(shape), extra={"item": item} if item else {})


def check_measurable(deck: Deck) -> list[Finding]:
    """Can this machine measure text at all?

    This check exists because of a real bug. The first version looked for fonts
    only through `fc-match`. On macOS, which ships no fontconfig, it found
    nothing, every measurement was skipped, and a deck with seven overflowing
    shapes was reported as having no text problems - a clean bill of health from
    a checker that had not checked anything.

    A tool that cannot run its own check has to say so. Reporting "nothing
    wrong" in that situation is the same silent-failure class this project
    exists to catch.
    """
    ok, detail = measurement_available()
    if ok:
        return []
    return [Finding(
        "PPT000", ERROR,
        "text measurement is unavailable on this machine, so overflow was NOT "
        f"checked - only geometry (overlap, off-canvas) was. {detail}",
    )]


def check_text_overflow(deck: Deck) -> list[Finding]:
    """Does each shape's text fit the box it was given?"""
    return _text_overflow(deck)[0]


def _text_overflow(deck: Deck) -> tuple[list[Finding], int]:
    out: list[Finding] = []
    approximate = 0
    # If measurement is unavailable machine-wide, check_measurable already said
    # so once. Repeating it per shape buries the geometry findings under noise.
    machine_wide, _ = measurement_available()
    for shape in deck.shapes:
        result = layout_shape(shape)
        if result is None:
            continue
        # Only shapes eligible for an overflow verdict affect its confidence.
        if shape.autofit != "spAutoFit" and not result.confident:
            approximate += 1
        if not result.measured:
            if machine_wide:
                # fonts work in general, so this shape specifically failed -
                # worth naming
                out.append(_shape_finding(
                    shape, "PPT000", ERROR,
                    "no font metrics were available for any run, so this shape's "
                    "text was not measured" + (
                        "; " + "; ".join(result.notes) if result.notes else "")))
            continue
        if result.unmeasured_fonts and machine_wide:
            # Some runs measured, some not: a fit verdict on the rest alone is
            # not a check of this shape, so say what was left out.
            out.append(_shape_finding(
                shape, "PPT000", ERROR,
                "no font metrics were available for "
                + ", ".join(repr(f) for f in result.unmeasured_fonts)
                + ", so part of this shape's text was not measured and its fit "
                  "was checked without it"))

        # Grow-to-fit behaviour is outside this model; this is no fit verdict.
        # Coverage reports the skip separately from stored-rectangle geometry.
        if shape.autofit == "spAutoFit":
            continue

        ratio = result.vertical_overflow_ratio
        confident = result.confident
        note = ("; " + "; ".join(result.notes)) if result.notes else ""

        if ratio > 1.0 + BORDERLINE:
            over_pt = result.vertical_overflow_pt
            # Insets at least as tall as the shape leave no room for text. OOXML
            # then moves both insets until they meet (LibreOffice's tdf#148321
            # import does the same), so text no taller than the shape may still
            # be drawn inside it, depending on the renderer.
            placed_by_renderer = (result.box_height_pt <= 0 and result.text_height_pt
                                  <= shape.height / EMU_PER_POINT * (1 + BORDERLINE))
            if result.box_height_pt > 0:
                msg = (f"text needs {result.text_height_pt:.0f}pt in a "
                       f"{result.box_height_pt:.0f}pt box - "
                       f"{over_pt:.0f}pt too tall ({(ratio - 1) * 100:.0f}% over), "
                       f"{result.lines} line(s)")
            else:
                _, top, _, bottom = shape.insets
                msg = (f"text needs {result.text_height_pt:.0f}pt in a box with no "
                       f"room for text: it is {shape.height / EMU_PER_POINT:.1f}pt tall "
                       f"and its top and bottom insets take "
                       f"{(top + bottom) / EMU_PER_POINT:.1f}pt - {result.lines} line(s)")
                if placed_by_renderer:
                    msg += ("; the text is no taller than the shape, so whether it is "
                            "drawn inside it depends on where the renderer puts text "
                            "when the insets leave no room")
            if shape.autofit == "normAutofit" and shape.font_scale >= 1.0:
                # PowerPoint stores the shrink it applied. No scale means either
                # it never opened the file, or the writer did not compute one -
                # so what a viewer sees depends on the renderer.
                out.append(_shape_finding(
                    shape, "PPT005", WARN,
                    f'{msg}; the shape asks for shrink-to-fit but carries no '
                    f'stored fontScale, so the result depends on the renderer'))
            elif placed_by_renderer:
                out.append(_shape_finding(shape, "PPT001", WARN, msg + note))
            elif confident:
                out.append(_shape_finding(shape, "PPT001", ERROR, msg + note))
            else:
                out.append(_shape_finding(
                    shape, "PPT001", WARN,
                    msg + " - an estimate because font metrics or line breaking "
                          "are approximate" + note))
        elif ratio > 1.0:
            out.append(_shape_finding(
                shape, "PPT002", WARN,
                f"text fills {ratio * 100:.0f}% of its box - within measurement "
                f"tolerance of overflowing, so it may or may not fit depending "
                f"on the renderer and the installed font" + note))

        # Wrapped words normally break by character. A single glyph can still
        # exceed the whole line; unsupported breaking stays an estimate.
        if result.horizontal_overflow_pt > 0:
            over = result.horizontal_overflow_pt
            if over > result.box_width_pt * BORDERLINE:
                prefix = ("word wrap is off and the longest line is " if not shape.wrap
                          else "word wrap is on but the measured line still occupies ")
                msg = (prefix + f"{result.widest_line_pt:.0f}pt in a "
                       f"{result.box_width_pt:.0f}pt box - {over:.0f}pt runs "
                       "outside the shape" + note)
                if shape.wrap and not confident:
                    msg += "; estimated wrapping/width - verify the actual result in PowerPoint"
                out.append(_shape_finding(
                    shape, "PPT003", ERROR if confident else WARN, msg))
    return out, approximate


def check_offcanvas(deck: Deck) -> list[Finding]:
    """Shapes extending past the slide edge."""
    out: list[Finding] = []
    tol = OFFCANVAS_TOLERANCE_EMU
    for shape in deck.shapes:
        sides = []
        if shape.left < -tol:
            sides.append(f"{-shape.left / EMU_PER_POINT:.0f}pt past the left edge")
        if shape.top < -tol:
            sides.append(f"{-shape.top / EMU_PER_POINT:.0f}pt past the top edge")
        if shape.right > deck.slide_width + tol:
            sides.append(f"{(shape.right - deck.slide_width) / EMU_PER_POINT:.0f}pt "
                         "past the right edge")
        if shape.bottom > deck.slide_height + tol:
            sides.append(f"{(shape.bottom - deck.slide_height) / EMU_PER_POINT:.0f}pt "
                         "past the bottom edge")
        if not sides:
            continue
        # A shape entirely outside the slide is usually deliberate scratch
        # content; one straddling the edge is usually a mistake.
        fully_outside = (
            shape.right <= 0 or shape.bottom <= 0
            or shape.left >= deck.slide_width or shape.top >= deck.slide_height
        )
        out.append(_shape_finding(
            shape, "PPT004", INFO if fully_outside else WARN,
            ("shape sits entirely outside the slide" if fully_outside
             else "shape extends " + ", ".join(sides))
            + (" - content will be cut off" if not fully_outside else
               " and will not be visible")))
    return out


def check_overlap(deck: Deck) -> list[Finding]:
    """Text-bearing shapes covering one another."""
    out: list[Finding] = []
    by_slide: dict[int, list[Shape]] = {}
    for s in deck.shapes:
        by_slide.setdefault(s.slide, []).append(s)

    for _, shapes in sorted(by_slide.items()):
        withtext = [s for s in shapes if s.has_text and s.rotation == 0]
        for i, a in enumerate(withtext):
            for b in withtext[i + 1:]:
                ox = min(a.right, b.right) - max(a.left, b.left)
                oy = min(a.bottom, b.bottom) - max(a.top, b.top)
                if ox <= 0 or oy <= 0:
                    continue
                area = ox * oy
                smaller = min(a.width * a.height, b.width * b.height)
                if smaller <= 0 or area / smaller < OVERLAP_TOLERANCE:
                    continue
                pct = area / smaller * 100
                out.append(_shape_finding(
                    a, "PPT006", WARN if pct < 50 else ERROR,
                    f"overlaps {b.name!r} over {pct:.0f}% of the smaller shape "
                    f"({ox / EMU_PER_POINT:.0f}x{oy / EMU_PER_POINT:.0f}pt) - "
                    "both carry text, so one will obscure the other",
                    other=b))
    return out


def check_font_availability(deck: Deck) -> list[Finding]:
    """Report once per missing family, not once per shape."""
    from .fonts import resolve_face

    seen: dict[str, set[tuple[str, str]]] = {}
    for shape in deck.shapes:
        for para in shape.paragraphs:
            for run in para.runs:
                if not run.text.strip():
                    continue
                try:
                    face = resolve_face(run.font, run.bold, run.italic)
                except Exception:
                    continue
                if not face.trustworthy:
                    seen.setdefault(run.font, set()).add((_where(shape), shape.baseline_ref))
    out: list[Finding] = []
    for family, shapes in sorted(seen.items()):
        face = resolve_face(family)
        item: dict[str, object] = {"font": family}
        if any(ref for _, ref in shapes):
            item["shapes"] = sorted(shapes)
        out.append(Finding(
            "PPT007", INFO,
            f"{face.note}. {len(shapes)} shape(s) affected; overflow verdicts "
            f"for them are estimates",
            next(iter(shapes))[0] if len(shapes) == 1 else f"{len(shapes)} shapes",
            extra={"item": item}))
    return out


CHECKS = (check_measurable, check_text_overflow, check_offcanvas,
          check_overlap, check_font_availability)


@dataclass(frozen=True)
class _DeckCheck:
    """The model or its read failure, valid only for this file's inventory."""
    deck: Deck | None
    approximate: int | None = None
    read_error: str = ""


def check_pptx(path: PackageSource | LoadedPackage, *,
               limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS) -> list[Finding]:
    """Inspect one .pptx: its package, then its layout. Returns every finding."""
    pkg = open_for_checks(path, limits)
    if not isinstance(pkg, LoadedPackage):
        return [pkg.finding]
    if check_route(pkg) == "macro-deck":
        return refuse_macro_deck(pkg)
    return _check_deck(pkg, limits)[0]


def _check_deck(pkg: LoadedPackage, limits: ArchiveLimits) -> tuple[list[Finding], _DeckCheck]:
    out = PresentationInspector(pkg, limits).run()
    try:
        deck = read_deck(pkg, limits=limits)
    except PackageIssue as e:
        out.append(Finding(e.code, ERROR, str(e), part=e.part))
        return out, _DeckCheck(None, read_error=str(e))
    except Exception as e:
        out.append(Finding("PKG002", ERROR, f"could not read as a .pptx package: {e}"))
        return out, _DeckCheck(None, read_error=str(e))

    approximate = None
    for fn in CHECKS:
        try:
            if fn is check_text_overflow:
                findings, approximate = _text_overflow(deck)
                out.extend(findings)
            else:
                out.extend(fn(deck))
        except Exception as e:
            out.append(check_failed(fn.__name__, e))
    return out, _DeckCheck(deck, approximate)
