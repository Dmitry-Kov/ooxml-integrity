"""
Resolving what a .pptx run is actually formatted as, and laying out its text.

This is the part python-pptx has declined to implement for a decade (issues
#69, #715, #973, #982, #1021): text autofit and overflow need text measurement,
and text measurement needs the *effective* font size, which is almost never
written on the run itself.

The inheritance chain, longest to shortest precedence:

    a:rPr/@sz on the run
    a:pPr/a:defRPr/@sz on the paragraph
    a:lstStyle/a:lvl{N}pPr/a:defRPr on the shape's own txBody
    the layout placeholder's lstStyle, matched by idx
    the master placeholder's lstStyle, matched by type
    the master's p:txStyles - titleStyle / bodyStyle / otherStyle at level N
    p:defaultTextStyle on the presentation
    PowerPoint's built-in default (18pt)

Font family goes through the same chain but ends at the theme: `+mn-lt` means
"minor latin", `+mj-lt` "major latin", both defined in the theme's fontScheme.
Bold and italic are resolved independently through the same chain. Explicit
false overrides inherited true; only still-unset flags default to false.

Everything here is geometry and table lookups. No rendering.
"""
from __future__ import annotations

import math
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Context, Decimal, localcontext
from pathlib import Path
from typing import Iterator, NoReturn
from urllib.parse import unquote, urlsplit

from lxml import etree

from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageIssue,
    PackageSource,
    read_package,
)
from .fonts import EMU_PER_POINT, Metrics, load_metrics
from .package import LoadedPackage
from .review_ids import decimal_id
from .xmlutil import fromstring as parse_xml

#: split on whitespace but keep it, so word boundaries survive
_WORD_TOKENS = re.compile(r"(\n|[^\S\n]+)")

# Character wrapping is calibrated for basic Latin letters/digits, not Unicode
# line breaking or grapheme shaping. Do not split combining sequences or URLs
# with an invented punctuation/hyphenation policy.
_LATIN_TOKEN = re.compile(r"[A-Za-z0-9]+\Z")
EMERGENCY_WRAP_TOLERANCE = 0.05

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
STRICT_PRESENTATION = "{http://purl.oclc.org/ooxml/presentationml/main}presentation"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"

_a = lambda t: f"{{{A}}}{t}"
_p = lambda t: f"{{{P}}}{t}"

#: PowerPoint's defaults when nothing in the chain says otherwise.
DEFAULT_SIZE_PT = 18.0
DEFAULT_INSETS_EMU = (91440, 45720, 91440, 45720)   # l, t, r, b
DEFAULT_SLIDE_W, DEFAULT_SLIDE_H = 9144000, 6858000

#: Single line spacing in DrawingML is a flat multiple of the font size, NOT
#: the font's own vertical metrics.
#:
#: This was established by measurement, not read from the spec. Rendering the
#: same string in Calibri, Arial, Times New Roman, Courier New, Cambria and
#: Verdana at 12pt and 20pt gives a baseline-to-baseline pitch of exactly
#: 1.2000 x size in every case, while those faces' own metrics range from
#: 0.80 to 1.22. Deriving line height from ascender + descender + lineGap - the
#: right approach for Word body text - is wrong here, and was giving a
#: consistent +1.7% error on Carlito before this was measured.
#:
#: Font metrics are still used for advance widths, which is what line breaking
#: depends on.
DRAWINGML_LINE_SPACING = 1.2


# --------------------------------------------------------------------- models
@dataclass
class Run:
    text: str
    size_pt: float
    font: str
    bold: bool
    italic: bool


@dataclass
class Paragraph:
    runs: list[Run]
    level: int = 0
    line_spacing: float = 1.0        # multiple of single spacing
    line_spacing_pt: float = 0.0     # exact spacing, when spcPts is used
    space_before_pt: float = 0.0
    space_after_pt: float = 0.0
    bullet_indent_emu: int = 0
    latin_line_break: bool = False
    #: Size of the paragraph mark (a:endParaRPr, else inherited). An empty
    #: line takes its height from the mark that ends it: this one, or a break.
    end_size_pt: float = DEFAULT_SIZE_PT
    space_before_lines: float = 0.0  # multiples of the first line's single spacing
    space_after_lines: float = 0.0   # likewise for the last line
    right_margin_emu: int = 0
    first_line_indent_emu: int = 0   # relative to the left margin (bullet_indent_emu)

    @property
    def text(self) -> str:
        return "".join(r.text for r in self.runs)


@dataclass
class Shape:
    name: str
    slide: int
    left: int
    top: int
    width: int
    height: int
    rotation: float = 0.0
    paragraphs: list[Paragraph] = field(default_factory=list)
    insets: tuple[int, int, int, int] = DEFAULT_INSETS_EMU
    wrap: bool = True
    autofit: str = "none"            # effective fit policy: none | normAutofit | spAutoFit
    font_scale: float = 1.0          # normAutofit's stored shrink
    line_space_reduction: float = 0.0
    anchor: str = "t"
    is_placeholder: bool = False
    placeholder_type: str = ""
    vertical_text: bool = False
    #: Only needed when more than one shape has the same name on a slide.
    baseline_ref: str = ""

    @property
    def has_text(self) -> bool:
        return any(p.text.strip() for p in self.paragraphs)

    @property
    def usable_width_emu(self) -> int:
        return max(0, self.width - self.insets[0] - self.insets[2])

    @property
    def usable_height_emu(self) -> int:
        return max(0, self.height - self.insets[1] - self.insets[3])

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


@dataclass
class Deck:
    path: Path
    slide_width: int
    slide_height: int
    shapes: list[Shape]
    theme_fonts: dict[str, str]
    features: dict[str, int] = field(default_factory=dict)
    #: Themes actually used to resolve text, indexed by presentation position.
    slide_theme_fonts: dict[int, dict[str, str]] = field(default_factory=dict)


# ---------------------------------------------------------------- xml helpers
def _slide_shapes(tree: etree._Element) -> Iterator[tuple[etree._Element, str, str]]:
    """Resolve names before filtering shapes by geometry, text or findings."""
    rows = []
    for sp in tree.iter(_p("sp")):
        cnv = sp.find(f'{_p("nvSpPr")}/{_p("cNvPr")}')
        name = (cnv.get("name") if cnv is not None else "") or "unnamed"
        number = decimal_id(cnv.get("id")) if cnv is not None else None
        rows.append((sp, name, number))

    names = Counter(name for _, name, _ in rows)
    ids = Counter((name, number) for _, name, number in rows)
    positions: Counter[str] = Counter()
    for sp, name, number in rows:
        ref = ""
        if names[name] > 1:
            positions[name] += 1
            # A missing or reused ID cannot identify one of several namesakes.
            if (number is not None and not number.startswith("-") and len(number) <= 10
                    and int(number) <= 0xFFFFFFFF and ids[name, number] == 1):
                ref = f"id:{number}"
            else:
                ref = f"position:{positions[name]}"
        yield sp, name, ref


# ECMA-376 Part 4 §17.2.2 adds integer thousandths of a percent to the
# percentage string form. Use the same layout limits for both spellings.
# lnSpcReduction shares the spacing type, but subtracting more than 100%
# would give negative line heights and hide overflow.
_PERCENT_STRING = re.compile(r"-?[0-9]+(?:\.[0-9]+)?%")
_RATIO_LIMITS = {
    "val": (Decimal(0), Decimal(132)),
    "fontScale": (Decimal("0.01"), Decimal(1)),
    "lnSpcReduction": (Decimal(0), Decimal(1)),
}

# DrawingML ST_TextMargin and ST_TextIndent use integer EMU. Only the
# bodyPr insets also allow ST_UniversalMeasure. See evidence/pptx-inherited-layout.
_MEASURE = re.compile(r"(-?[0-9]+(?:\.[0-9]+)?)(mm|cm|in|pt|pc|pi)")
_EMU_PER_UNIT = {"mm": 36000, "cm": 360000, "in": 914400,
                 "pt": EMU_PER_POINT, "pc": 12 * EMU_PER_POINT, "pi": 12 * EMU_PER_POINT}


def _percentage_ratio(raw: str) -> Decimal | None:
    # Set the exponent before rounding. float("120.1") / 100 and
    # 120100 / 100000 differ by a bit, which can change a fit verdict.
    if _PERCENT_STRING.fullmatch(raw):
        return Decimal(raw[:-1] + "e-2")
    integer = decimal_id(raw)  # xsd:int allows a sign and surrounding XML whitespace
    return Decimal(integer + "e-5") if integer is not None else None


def _int(el, attr, default=None):
    if el is None:
        return default
    v = el.get(attr)
    if v is None:
        return default
    try:
        return int(v)
    except ValueError:
        return default


def _bool(el, attr, default=False):
    if el is None:
        return default
    v = el.get(attr)
    if v is None:
        return default
    return v in ("1", "true", "on")


class _Package:
    """Zip plus relationship resolution, so parts can be followed by rId."""

    def __init__(self, path: PackageSource | LoadedPackage,
                 limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS):
        if isinstance(path, LoadedPackage):
            path._check_limits(limits)
            self.path = path.path if path.path is not None else Path(path.label)
            self.names: set[str] = set(path.names)
            self.parts = path.parts
            self._trees: dict[str, etree._Element | None] = dict(path.trees)
        else:
            self.path = Path(path) if isinstance(path, (str, Path)) else Path("<memory>")
            self.parts = read_package(path, limits)
            self.names = set(self.parts)
            self._trees = {}

    def tree(self, name: str):
        if name not in self._trees:
            data = self.parts.get(name)
            try:
                self._trees[name] = parse_xml(data) if data else None
            except etree.XMLSyntaxError:
                self._trees[name] = None
        return self._trees[name]

    def part_for(self, element: etree._Element) -> str:
        """Locate a bad inherited property only when reporting a read failure."""
        root = element.getroottree().getroot()
        return next((name for name, tree in self._trees.items() if tree is root), "")

    def rels(self, part: str) -> dict[str, str]:
        d, _, base = part.rpartition("/")
        relname = f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels"
        t = self.tree(relname)
        out: dict[str, str] = {}
        if t is None:
            return out
        for rel in t.findall(f"{{{REL}}}Relationship"):
            if rel.get("TargetMode") == "External":
                continue
            target = rel.get("Target") or ""
            # Bounded normalization also handles package-absolute paths.
            # Repeated regex stripping could loop on targets above the root.
            uri = urlsplit(target)
            if uri.scheme or uri.netloc or "\\" in target:
                continue
            joined = uri.path.lstrip("/") if uri.path.startswith("/") else posixpath.join(d, uri.path)
            resolved = posixpath.normpath(joined)
            if resolved == ".." or resolved.startswith("../"):
                continue
            decoded = unquote(resolved)
            out[rel.get("Id")] = resolved if resolved in self.names else decoded
        return out

    def required_related(self, part: str, rel_suffix: str, root_tag: str) -> str:
        """Resolve one dependency without borrowing a different owner's part."""
        d, _, base = part.rpartition("/")
        relname = f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels"
        t = self.tree(relname)

        def invalid(reason) -> NoReturn:
            raise PackageIssue("PKG002", f"cannot resolve theme dependency {rel_suffix} "
                               f"from {part}: {reason}", part=relname)

        if t is None or t.tag != f"{{{REL}}}Relationships":
            invalid("missing or unreadable relationships")
        matches = [r for r in t.findall(f"{{{REL}}}Relationship")
                   if r.get("Type") == R + rel_suffix]
        if len(matches) != 1:
            invalid("expected one internal relationship")
        rel = matches[0]
        rid = rel.get("Id")
        if not rid or sum(r.get("Id") == rid for r in t) != 1:
            invalid("missing or ambiguous relationship id")
        target = rel.get("Target", "")
        uri = urlsplit(target)
        if (rel.get("TargetMode", "Internal") != "Internal" or not uri.path
                or uri.scheme or uri.netloc or uri.query or uri.fragment
                or "\\" in target or any(ord(c) < 32 for c in target)):
            invalid("invalid or external target")
        resolved = self.rels(part).get(rid)
        tree = self.tree(resolved) if resolved else None
        if resolved is None or tree is None or tree.tag != root_tag:
            invalid("missing, unreadable or unsupported target root")
        return resolved

    def has_relationship(self, part: str, rel_suffix: str) -> bool:
        d, _, base = part.rpartition("/")
        t = self.tree(f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels")
        return t is not None and any(r.get("Type") == R + rel_suffix
                                    for r in t.findall(f"{{{REL}}}Relationship"))

    def related(self, part: str, rel_suffix: str) -> str | None:
        d, _, base = part.rpartition("/")
        relname = f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels"
        t = self.tree(relname)
        if t is None:
            return None
        for rel in t.findall(f"{{{REL}}}Relationship"):
            if (rel.get("Type") or "").endswith(rel_suffix):
                return self.rels(part).get(rel.get("Id"))
        return None


# --------------------------------------------------------------- the resolver
class DeckReader:
    """Reads a deck into Shape objects with every property resolved."""

    def __init__(self, path: PackageSource | LoadedPackage,
                 limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS):
        self.pkg = _Package(path, limits)
        self.path = self.pkg.path
        pres = self.pkg.tree("ppt/presentation.xml")
        if pres is not None and pres.tag == STRICT_PRESENTATION:
            raise PackageIssue(
                "PKG009", "Strict Open XML (ISO/IEC 29500 Strict) is not "
                "supported, so the layout checks were NOT run",
                part="ppt/presentation.xml")
        if pres is None or pres.tag != _p("presentation"):
            raise PackageIssue(
                "PKG002", "missing, unreadable or unsupported presentation root; "
                "slide order could not be read", part="ppt/presentation.xml")
        self.presentation = pres
        sz = pres.find(_p("sldSz")) if pres is not None else None
        self.slide_w = _int(sz, "cx", DEFAULT_SLIDE_W)
        self.slide_h = _int(sz, "cy", DEFAULT_SLIDE_H)
        self.pres_default_style = (
            pres.find(_p("defaultTextStyle")) if pres is not None else None
        )
        self._slide_themes: dict[str, dict[str, str]] = {}
        self._theme_parts: dict[str, dict[str, str]] = {}

    # ------------------------------------------------------------------ theme
    def _theme_fonts(self, slide_part: str) -> dict[str, str]:
        """Resolve the owning master's Latin theme only when a run needs it."""
        if slide_part in self._slide_themes:
            return self._slide_themes[slide_part]
        layout = self.pkg.required_related(slide_part, "/slideLayout", _p("sldLayout"))
        master = self.pkg.required_related(layout, "/slideMaster", _p("sldMaster"))
        theme = self.pkg.required_related(master, "/theme", _a("theme"))
        for owner in (layout, slide_part):
            if self.pkg.has_relationship(owner, "/themeOverride"):
                override = self.pkg.required_related(owner, "/themeOverride", _a("themeOverride"))
                if self.pkg.tree(override).find(_a("fontScheme")) is not None:
                    raise PackageIssue(
                        "PKG002", "themeOverride font schemes are outside the supported "
                        "master-theme model; themed text was NOT measured", part=override)
        if theme not in self._theme_parts:
            out: dict[str, str] = {}
            scheme = self.pkg.tree(theme).find(f'{_a("themeElements")}/{_a("fontScheme")}')
            if scheme is not None:
                for key, tag in (("major", "majorFont"), ("minor", "minorFont")):
                    latin = scheme.find(f'{_a(tag)}/{_a("latin")}')
                    name = latin.get("typeface", "").strip() if latin is not None else ""
                    if name and not name.startswith("+"):
                        out[key] = name
            self._theme_parts[theme] = out
        self._slide_themes[slide_part] = self._theme_parts[theme]
        return self._slide_themes[slide_part]

    def _resolve_typeface(self, name: str | None, slide_part: str) -> str:
        if name and name not in ("+mn-lt", "+mn-ea", "+mn-cs", "+mj-lt", "+mj-ea", "+mj-cs"):
            return name  # an explicit font does not depend on a theme
        key = "major" if name and name.startswith("+mj-") else "minor"
        fonts = self._theme_fonts(slide_part)
        if key not in fonts:
            raise PackageIssue("PKG002", f"cannot resolve {key} Latin theme font for "
                               f"{slide_part}; text was NOT measured", part=slide_part)
        return fonts[key]

    # ------------------------------------------------------- style hierarchy
    @staticmethod
    def _lvl_props(lst_style, level: int):
        """a:lvl{N}pPr from an a:lstStyle, N being 1-based."""
        if lst_style is None:
            return None
        return lst_style.find(_a(f"lvl{level + 1}pPr"))

    @staticmethod
    def _placeholders(tree):
        if tree is None:
            return
        for sp in tree.findall(f'{_p("cSld")}/{_p("spTree")}/{_p("sp")}'):
            ph = sp.find(f'{_p("nvSpPr")}/{_p("nvPr")}/{_p("ph")}')
            if ph is not None:
                yield sp, ph

    def _placeholder_sources(self, slide_part: str, ph):
        """Resolve the same ancestors for geometry, text body and paragraph styles.

        A slide refers to one layout placeholder by numeric idx (default 0).
        The layout inherits from the master by type. Reusing idx there would
        let a second content column inherit from the master's date placeholder.
        """
        parents = []
        layout = self.pkg.related(slide_part, "/slideLayout")
        master = self.pkg.related(layout, "/slideMaster") if layout else None
        layout_tree = self.pkg.tree(layout) if layout else None
        master_tree = self.pkg.tree(master) if master else None
        idx = int(ph.get("idx", "0"))
        kind = ph.get("type", "obj")
        matches = [(sp, candidate) for sp, candidate in self._placeholders(layout_tree)
                   if int(candidate.get("idx", "0")) == idx]
        # Some layouts omit idx on both title and subtitle. Never break a tie
        # by document order or borrow missing properties from the other slot.
        if len(matches) > 1:
            matches = [(sp, c) for sp, c in matches if c.get("type", "obj") == kind]
        if len(matches) == 1:
            layout_sp, layout_ph = matches[0]
            parents.append(layout_sp)
            kind = layout_ph.get("type", "obj")

        if kind == "ctrTitle":
            kind = "title"
        elif kind in ("subTitle", "obj", "chart", "tbl", "clipArt", "dgm", "media", "pic"):
            kind = "body"
        master_matches = [sp for sp, c in self._placeholders(master_tree)
                          if c.get("type", "obj") == kind]
        if len(master_matches) == 1:
            parents.append(master_matches[0])

        chain = [sp.find(f'{_p("txBody")}/{_a("lstStyle")}') for sp in parents]
        if master_tree is not None:
            which = {"title": "titleStyle", "body": "bodyStyle"}.get(kind, "otherStyle")
            chain.append(master_tree.find(f'{_p("txStyles")}/{_p(which)}'))
        chain.append(self.pres_default_style)
        # An explicitly positioned shape can still use its master's text
        # defaults. Never guess a rectangle or bodyPr past a missing layout slot.
        return parents if len(matches) == 1 else [], [c for c in chain if c is not None]

    def _run_prop_sources(self, rpr, ppr, txbody_lst, style_chain, level: int):
        """Run properties in precedence order: the run's own, then defRPr up the chain."""
        candidates = []
        if rpr is not None:
            candidates.append(rpr)
        if ppr is not None:
            candidates.append(ppr.find(_a("defRPr")))
        for src in [txbody_lst, *style_chain]:
            lvl = self._lvl_props(src, level)
            if lvl is not None:
                candidates.append(lvl.find(_a("defRPr")))
        return [c for c in candidates if c is not None]

    def _effective_size(self, rpr, ppr, txbody_lst, style_chain, level: int) -> float:
        """Size alone: a paragraph mark is never measured, so its font is not resolved."""
        for c in self._run_prop_sources(rpr, ppr, txbody_lst, style_chain, level):
            if c.get("sz"):
                return int(c.get("sz")) / 100.0
        return DEFAULT_SIZE_PT

    def _effective_run_props(self, rpr, ppr, txbody_lst, style_chain, level: int,
                             slide_part: str):
        """Walk the chain for size, family, bold, italic - first hit per property wins."""
        candidates = self._run_prop_sources(rpr, ppr, txbody_lst, style_chain, level)

        size_pt = None
        typeface = None
        bold = italic = None
        for c in candidates:
            if size_pt is None and c.get("sz"):
                size_pt = int(c.get("sz")) / 100.0
            if bold is None and c.get("b") is not None:
                bold = c.get("b") in ("1", "true")
            if italic is None and c.get("i") is not None:
                italic = c.get("i") in ("1", "true")
            if typeface is None:
                latin = c.find(_a("latin"))
                if latin is not None and latin.get("typeface"):
                    typeface = latin.get("typeface")
            # Size and family can be explicit while style flags are inherited.
            # False is a resolved override, distinct from an unset flag.
            if (size_pt is not None and typeface is not None
                    and bold is not None and italic is not None):
                break
        return (
            size_pt if size_pt is not None else DEFAULT_SIZE_PT,
            self._resolve_typeface(typeface, slide_part),
            bool(bold), bool(italic),
        )

    def _pct(self, element: etree._Element, attr: str, default: float | None = None) -> float:
        raw = element.get(attr)
        if raw is None and default is not None:
            return default
        ratio = _percentage_ratio(raw) if raw is not None else None
        low, high = _RATIO_LIMITS[attr]
        if ratio is None:
            reason = "missing required value" if raw is None else "invalid percentage"
        elif not low <= ratio <= high:
            reason = f"percentage outside the supported range {low:.0%} to {high:.0%}"
        elif ratio.is_zero():
            return 0.0
        else:
            value = float(ratio)
            if value > 0:
                return value
            reason = "percentage too small to measure"
        field = f"a:{etree.QName(element).localname}/@{attr}"
        raise PackageIssue("PKG002", f"cannot resolve {field}: {reason}",
                           part=self.pkg.part_for(element))

    def _length(self, element, attr: str, low: int, high: int, *, inset: bool = False) -> int:
        """A declared but unreadable length must not expose a parent's value."""
        raw = element.get(attr)
        integer = decimal_id(raw)
        if integer is not None and len(integer) <= 11:
            value = int(integer)
            if low <= value <= high:
                return value
        if inset and raw is not None and (match := _MEASURE.fullmatch(raw)):
            # Every conversion increases the magnitude. Reject impossible
            # inputs before multiplication can overflow the decimal context.
            quantity = Decimal(match[1])
            if low <= quantity <= high:
                with localcontext(Context(prec=len(raw) + 6)):
                    emu = quantity * _EMU_PER_UNIT[match[2]]
                    if low <= emu <= high:
                        return round(emu)
        field = f"a:{etree.QName(element).localname}/@{attr}"
        raise PackageIssue("PKG002", f"cannot resolve {field}: missing, invalid or "
                           "unsupported length", part=self.pkg.part_for(element))

    def _inherited_emu(self, sources, attr: str, default: int = 0) -> int:
        for source in sources:
            if source.get(attr) is None:
                continue
            if attr in ("marL", "marR", "indent"):
                low = -51206400 if attr == "indent" else 0
                return self._length(source, attr, low, 51206400)
            return self._length(source, attr, -2147483648, 2147483647, inset=True)
        return default

    def _spacing(self, sources, tag: str, default: float = 0.0) -> tuple[float, float]:
        """Resolve one spacing choice (line multiple, fixed points), including zero."""
        for source in sources:
            spacing = source.find(_a(tag))
            if spacing is None:
                continue
            pct = spacing.find(_a("spcPct"))
            if pct is not None:
                return self._pct(pct, "val"), 0.0
            pts = spacing.find(_a("spcPts"))
            if pts is not None:
                return default, self._length(pts, "val", 0, 158400) / 100.0
            raise PackageIssue("PKG002", f"cannot resolve a:{tag}: missing spacing value",
                               part=self.pkg.part_for(spacing))
        return default, 0.0

    def _first_indent(self, sources, left: int) -> int:
        indent = self._inherited_emu(sources, "indent")
        if indent >= 0:
            return indent
        # A hanging bullet occupies the outdent. With buNone it is available
        # to the first line of text (evidence/pptx-inherited-layout).
        for source in sources:
            if source.find(_a("buNone")) is not None:
                break
            if any(source.find(_a(tag)) is not None for tag in ("buChar", "buAutoNum", "buBlip")):
                return max(0, -indent - left)
        return max(-left, indent)

    def _paragraph(self, runs, level, ppr, txbody_lst, style_chain, end_size) -> Paragraph:
        # A defPPr does not displace the active level's margins or spacing.
        # Keep the existing defPPr fallback for Latin line breaking.
        sources = [ppr] if ppr is not None else []
        break_sources = sources.copy()
        for style in [txbody_lst, *style_chain]:
            if style is None:
                continue
            lvl = self._lvl_props(style, level)
            if lvl is not None:
                sources.append(lvl)
                break_sources.append(lvl)
            break_sources.append(style.find(_a("defPPr")))
        latin_break = next((_bool(s, "latinLnBrk") for s in break_sources
                            if s is not None and s.get("latinLnBrk") is not None), False)
        mult, exact = self._spacing(sources, "lnSpc", 1.0)
        before_lines, before_pt = self._spacing(sources, "spcBef")
        after_lines, after_pt = self._spacing(sources, "spcAft")
        left = self._inherited_emu(sources, "marL")
        return Paragraph(
            runs, level, line_spacing=mult, line_spacing_pt=exact,
            space_before_pt=before_pt, space_after_pt=after_pt,
            space_before_lines=before_lines, space_after_lines=after_lines,
            bullet_indent_emu=left, right_margin_emu=self._inherited_emu(sources, "marR"),
            first_line_indent_emu=self._first_indent(sources, left),
            latin_line_break=latin_break, end_size_pt=end_size)

    # ------------------------------------------------------------------ shapes
    @staticmethod
    def _shape_geometry(sp, parents):
        """Use the first transform from the slide, its layout or its master."""
        xfrm_path = f'{_p("spPr")}/{_a("xfrm")}'
        for source in (sp, *parents):
            xfrm = source.find(xfrm_path)
            if xfrm is not None:
                break
        if xfrm is None:
            return None
        off, ext = xfrm.find(_a("off")), xfrm.find(_a("ext"))
        if off is None or ext is None:
            return None
        rot = _int(xfrm, "rot", 0) / 60000.0
        return (_int(off, "x", 0), _int(off, "y", 0),
                _int(ext, "cx", 0), _int(ext, "cy", 0), rot)

    def _body_properties(self, txbody, parents):
        bodypr = txbody.find(_a("bodyPr")) if txbody is not None else None
        sources = [bodypr] if bodypr is not None else []
        for sp in parents:
            parent = sp.find(f'{_p("txBody")}/{_a("bodyPr")}')
            if parent is not None:
                sources.append(parent)
        insets = tuple(
            self._inherited_emu(sources, k, d) for k, d in
            zip(("lIns", "tIns", "rIns", "bIns"), DEFAULT_INSETS_EMU)
        )
        wrap = next((s.get("wrap") for s in sources if s.get("wrap")), "square") != "none"
        anchor = next((s.get("anchor") for s in sources if s.get("anchor")), "t")
        vertical_text = False
        if bodypr is not None:
            text_rotation = _int(bodypr, "rot", 0) or 0
            vertical_text = (
                (bodypr.get("vert") or "horz") != "horz"
                or text_rotation % (180 * 60000) != 0
            )

        # The nearest choice replaces the whole parent choice. PowerPoint
        # applied a stored shrink from an ancestor, but a request alone did
        # not shrink the text or grow the box (evidence/pptx-inherited-layout).
        autofit, scale, reduction = "none", 1.0, 0.0
        for source in sources:
            if source.find(_a("noAutofit")) is not None:
                break
            na = source.find(_a("normAutofit"))
            if na is not None:
                stored_scale = self._pct(na, "fontScale", 1.0)
                stored_reduction = self._pct(na, "lnSpcReduction", 0.0)
                if source is bodypr or stored_scale < 1.0:
                    autofit = "normAutofit"
                    scale, reduction = stored_scale, stored_reduction
                break
            if source.find(_a("spAutoFit")) is not None:
                if source is bodypr:
                    autofit = "spAutoFit"
                break
        return insets, wrap, autofit, scale, reduction, anchor, vertical_text

    def _slide_parts(self) -> list[str]:
        """Follow the main slide list, never ZIP order or slide filenames.

        Validate every referenced slide before producing any geometry. A
        broken entry must not disappear and renumber all subsequent findings.
        Unlisted parts and custom-show sequences are not the main slide list.
        """
        pres_part = "ppt/presentation.xml"
        rel_part = "ppt/_rels/presentation.xml.rels"

        def invalid(message: str, part: str = pres_part) -> NoReturn:
            raise PackageIssue("PKG002", "cannot resolve presentation slide order: "
                               + message, part=part)

        lists = self.presentation.findall(_p("sldIdLst"))
        if len(lists) > 1:
            invalid("multiple slide lists")
        if not lists:
            return []  # the optional list is absent in a zero-slide deck
        entries = [child for child in lists[0] if isinstance(child.tag, str)]
        if not entries:
            return []
        rels = self.pkg.tree(rel_part)
        if rels is None or rels.tag != f"{{{REL}}}Relationships":
            invalid("missing or unreadable presentation relationships", rel_part)
        by_id: dict[str, list[etree._Element]] = {}
        for rel in rels.findall(f"{{{REL}}}Relationship"):
            by_id.setdefault(rel.get("Id", ""), []).append(rel)

        result: list[str] = []
        seen_ids: set[int] = set()
        seen_parts: set[str] = set()
        for number, entry in enumerate(entries, 1):
            if entry.tag != _p("sldId"):
                invalid(f"unrecognised slide-list entry at position {number}")
            raw_id = entry.get("id", "")
            if not raw_id.isdecimal():
                invalid(f"missing or invalid slide id at position {number}")
            slide_id = int(raw_id)
            if slide_id in seen_ids:
                invalid(f"duplicate slide id {slide_id}")
            seen_ids.add(slide_id)
            rid = entry.get(f"{{{R}}}id", "")
            matches = by_id.get(rid, []) if rid else []
            if len(matches) != 1:
                invalid(f"slide {number} relationship {rid!r} is missing or ambiguous", rel_part)
            rel = matches[0]
            if rel.get("Type") != R + "/slide":
                invalid(f"slide {number} relationship {rid!r} is not a slide", rel_part)
            if rel.get("TargetMode", "Internal") != "Internal":
                invalid(f"slide {number} relationship {rid!r} is not internal", rel_part)
            target = rel.get("Target", "")
            uri = urlsplit(target)
            if (not uri.path or uri.scheme or uri.netloc or uri.query or uri.fragment
                    or "\\" in target or any(ord(c) < 32 for c in target)):
                invalid(f"slide {number} has an invalid internal target {target!r}", rel_part)
            joined = uri.path.lstrip("/") if uri.path.startswith("/") else "ppt/" + uri.path
            resolved = posixpath.normpath(joined)
            if resolved == ".." or resolved.startswith("../"):
                invalid(f"slide {number} target escapes the package", rel_part)
            # A relationship URI may encode a space/non-ASCII character that
            # the ZIP member spells literally. Archive preflight disallows
            # ambiguous encoded/decoded member aliases and traversal names.
            decoded = unquote(resolved, errors="strict")
            part = next((p for p in (resolved, decoded) if p in self.pkg.names), None)
            if part is None:
                invalid(f"slide {number} target {target!r} is missing", rel_part)
            if part in seen_parts:
                invalid(f"slide part {part!r} is listed more than once")
            seen_parts.add(part)
            tree = self.pkg.tree(part)
            if tree is None or tree.tag != _p("sld"):
                invalid(f"slide {number} has an unreadable or unsupported slide root", part)
            result.append(part)
        return result

    def read(self) -> Deck:
        slide_parts = self._slide_parts()
        shapes: list[Shape] = []
        features = {
            "entries": len(self.pkg.names),
            "slides": len(slide_parts),
            "presentation_order_entries": len(slide_parts),
            "plain_text_shapes": 0,
            "unread_text_shapes": 0,
            "grouped_shapes": 0,
            "grouped_text_shapes": 0,
            "tables": 0,
            "smartart": 0,
            "charts": 0,
            "fields": 0,
            "vertical_text_shapes": 0,
            "rotated_shapes": 0,
            "master_layout_text_shapes": 0,
        }

        for name in self.pkg.parts:
            if not name.startswith(("ppt/slideLayouts/", "ppt/slideMasters/")):
                continue
            tree = self.pkg.tree(name)
            if tree is None:
                continue
            features["master_layout_text_shapes"] += sum(
                1 for sp in tree.iter(_p("sp"))
                if sp.find(f'{_p("nvSpPr")}/{_p("nvPr")}/{_p("ph")}') is None
                if any((node.text or "").strip() for node in sp.iter(_a("t")))
            )

        for slide_no, part in enumerate(slide_parts, 1):
            tree = self.pkg.tree(part)
            if tree is None:
                continue
            features["grouped_shapes"] += len(list(tree.iter(_p("grpSp"))))
            features["tables"] += len(list(tree.iter(_a("tbl"))))
            features["fields"] += len(list(tree.iter(_a("fld"))))
            for graphic in tree.iter(_a("graphicData")):
                uri = (graphic.get("uri") or "").lower()
                if "diagram" in uri:
                    features["smartart"] += 1
                if "chart" in uri:
                    features["charts"] += 1
            for sp, name, baseline_ref in _slide_shapes(tree):
                txbody = sp.find(_p("txBody"))
                has_text = txbody is not None and any(
                    (node.text or "").strip() for node in txbody.iter(_a("t"))
                )
                if any(parent.tag == _p("grpSp") for parent in sp.iterancestors()):
                    if has_text:
                        features["grouped_text_shapes"] += 1
                    continue
                if has_text:
                    features["plain_text_shapes"] += 1
                nv_ph = sp.find(f'{_p("nvSpPr")}/{_p("nvPr")}/{_p("ph")}')
                ph_type = (nv_ph.get("type") or "body") if nv_ph is not None else ""

                if nv_ph is not None:
                    parents, style_chain = self._placeholder_sources(part, nv_ph)
                else:
                    parents = []
                    style_chain = [self.pres_default_style] if self.pres_default_style is not None else []
                geom = self._shape_geometry(sp, parents)
                if geom is None:
                    if has_text:
                        features["unread_text_shapes"] += 1
                    continue
                left, top, width, height, rot = geom
                if rot:
                    features["rotated_shapes"] += 1

                insets, wrap, autofit, scale, reduction, anchor, vertical = \
                    self._body_properties(txbody, parents)
                if vertical and has_text:
                    features["vertical_text_shapes"] += 1
                txbody_lst = txbody.find(_a("lstStyle")) if txbody is not None else None

                paragraphs: list[Paragraph] = []
                if txbody is not None:
                    for ap in txbody.findall(_a("p")):
                        ppr = ap.find(_a("pPr"))
                        level = _int(ppr, "lvl", 0) or 0
                        runs: list[Run] = []
                        for ar in ap:
                            if ar.tag == _a("r"):
                                t_el = ar.find(_a("t"))
                                text = t_el.text or "" if t_el is not None else ""
                                size, face, bold, italic = self._effective_run_props(
                                    ar.find(_a("rPr")), ppr, txbody_lst,
                                    style_chain, level, part)
                                runs.append(Run(text, size, face, bold, italic))
                            elif ar.tag == _a("br"):
                                size, face, _, _ = self._effective_run_props(
                                    ar.find(_a("rPr")), ppr, txbody_lst,
                                    style_chain, level, part)
                                runs.append(Run("\n", size, face, False, False))
                        end_size = self._effective_size(
                            ap.find(_a("endParaRPr")), ppr, txbody_lst, style_chain, level)
                        paragraphs.append(self._paragraph(
                            runs, level, ppr, txbody_lst, style_chain, end_size))

                shapes.append(Shape(
                    name=name, slide=slide_no, left=left, top=top,
                    width=width, height=height, rotation=rot,
                    paragraphs=paragraphs, insets=insets, wrap=wrap,
                    autofit=autofit, font_scale=scale,
                    line_space_reduction=reduction, anchor=anchor,
                    is_placeholder=nv_ph is not None,
                    placeholder_type=ph_type if nv_ph is not None else "",
                    vertical_text=vertical, baseline_ref=baseline_ref,
                ))

        themes = {i: dict(self._slide_themes[part])
                  for i, part in enumerate(slide_parts, 1) if part in self._slide_themes}
        # Legacy single-theme summary: only fonts common to all resolved slides.
        # Measurements use the per-slide maps, never this diagnostic summary.
        common = dict(next(iter(themes.values()))) if themes else {}
        common = {k: v for k, v in common.items()
                  if all(fonts.get(k) == v for fonts in themes.values())}
        return Deck(self.path, self.slide_w, self.slide_h, shapes,
                    common, features, themes)


# ------------------------------------------------------------------- layout
@dataclass
class LayoutResult:
    """What the text actually needs, versus what the shape gives it."""

    lines: int
    text_height_pt: float
    box_height_pt: float
    widest_line_pt: float
    box_width_pt: float
    confident: bool
    #: False when no font metrics were available for any run, so the numbers
    #: above are meaningless. A caller must report "could not check" rather
    #: than "nothing wrong" - the distinction the first version got wrong.
    measured: bool = True
    notes: list[str] = field(default_factory=list)
    #: Fonts of text runs left out for want of metrics, while other runs were
    #: measured: the numbers above leave that text out.
    unmeasured_fonts: list[str] = field(default_factory=list)

    @property
    def vertical_overflow_pt(self) -> float:
        return max(0.0, self.text_height_pt - self.box_height_pt)

    @property
    def vertical_overflow_ratio(self) -> float:
        if self.box_height_pt <= 0:
            # A box no taller than its insets has no room: any text overflows.
            # 0 here once read as "fits".
            return math.inf if self.text_height_pt > 0 else 0.0
        return self.text_height_pt / self.box_height_pt

    @property
    def horizontal_overflow_pt(self) -> float:
        return max(0.0, self.widest_line_pt - self.box_width_pt)


def _metrics_for(run: Run) -> Metrics | None:
    try:
        return load_metrics(run.font, run.bold, run.italic)
    except Exception:
        return None


@dataclass
class _Piece:
    """One measurable fragment of text, carrying the run it came from."""

    text: str
    run: Run
    width_pt: float
    is_space: bool
    metrics: Metrics
    size_pt: float


def _split_runs(para: Paragraph, scale: float, notes: list[str],
                unmeasured: list[str] | None = None) -> tuple[list[_Piece], bool]:
    """Break a paragraph into word-sized pieces, each measured with its own face.

    The font of a run with text that has no metrics goes to `unmeasured`.
    """
    pieces: list[_Piece] = []
    confident = True
    for run in para.runs:
        if not run.text:
            continue
        m = _metrics_for(run)
        if m is None:
            notes.append(f"no font metrics for {run.font!r}")
            confident = False
            if unmeasured is not None and run.text.strip():
                unmeasured.append(run.font)
            continue
        if not m.face.trustworthy:
            confident = False
            if m.face.note and m.face.note not in notes:
                notes.append(m.face.note)
        # An exact face can still lack the requested glyph. Metrics.advance
        # uses a default width in that case, not an observed fallback face.
        if any(ord(ch) not in m.widths and ch.isprintable() and not ch.isspace()
               for ch in run.text):
            confident = False
            reason = "a glyph is missing from the font metrics; a default width was used"
            if reason not in notes:
                notes.append(reason)
        size = run.size_pt * scale
        for token in _WORD_TOKENS.split(run.text):
            if not token:
                continue
            pieces.append(_Piece(
                token, run, m.text_width_pt(token, size), token.isspace(), m, size
            ))
    return pieces, confident


def _build_lines(pieces: list[_Piece], max_width_pt: float,
                 wrap: bool, notes: list[str], *,
                 first_width_pt: float | None = None,
                 latin_line_break: bool = False) -> list[list[_Piece]]:
    """Greedy word wrap over pieces from mixed runs.

    Wrapping has to be run-aware: a paragraph whose first run is 32pt and whose
    second is 12pt wraps at different points than either size alone would, and
    each resulting line's height comes from the tallest run *on that line*.
    """
    # A formatting run boundary is not a word boundary. Keep adjacent fragments
    # together for normal wrap, then retain their individual metrics/heights
    # when an overlong word has to break by character.
    groups: list[list[_Piece]] = []
    for piece in pieces:
        if (groups and not piece.is_space and not groups[-1][-1].is_space):
            groups[-1].append(piece)
        else:
            groups.append([piece])

    lines: list[list[_Piece]] = []
    current: list[_Piece] = []
    width = 0.0
    limit = first_width_pt if first_width_pt is not None else max_width_pt

    def finish(mark: _Piece | None = None):
        nonlocal current, width, limit
        while current and current[-1].is_space:
            current.pop()
        if not current and mark is not None:
            # An empty line is as tall as the break that ends it; keep that
            # size on a zero-width piece. An empty last line has the
            # paragraph mark instead, which layout_shape supplies.
            current = [_Piece("", mark.run, 0.0, True, mark.metrics, mark.size_pt)]
        lines.append(current)
        current, width = [], 0.0
        limit = max_width_pt

    for group in groups:
        first = group[0]
        group_width = sum(p.width_pt for p in group)
        if first.text == "\n":
            finish(first)
            continue
        if not wrap or width + group_width <= limit + 1e-9:
            current.extend(group)
            width += group_width
            continue
        if first.is_space:
            # Discard a trailing space without eagerly emitting the line: a
            # following hard break must not manufacture a second blank line.
            continue

        # With latinLnBrk=false (Office's default), move the word to a fresh
        # line first. PowerPoint still breaks a word wider than that WHOLE line.
        if not latin_line_break and current:
            finish()
        if group_width <= limit + 1e-9 and not latin_line_break:
            current.extend(group)
            width = group_width
            continue
        token = "".join(p.text for p in group)
        if not _LATIN_TOKEN.fullmatch(token):
            reason = "character wrapping outside basic Latin letters/digits is not modelled"
            if reason not in notes:
                notes.append(reason)
            current.extend(group)
            width += group_width
            continue

        # Linear in the token length, including legacy pair kerning. Repeated
        # measurement of growing prefixes would make a long token quadratic.
        for piece in group:
            start, fragment_width, previous = 0, 0.0, None
            m = piece.metrics
            factor = piece.size_pt / m.upem
            for offset, ch in enumerate(piece.text):
                cp = ord(ch)
                advance = m.advance(cp) * factor
                kern = m.kerning.get((previous, cp), 0) * factor if previous is not None else 0.0
                candidate_width = width + advance + kern
                if (current or offset > start) and candidate_width > limit + 1e-9:
                    if candidate_width <= limit * (1 + EMERGENCY_WRAP_TOLERANCE):
                        reason = "character-wrap boundary is within 5% measurement tolerance"
                        if reason not in notes:
                            notes.append(reason)
                    if offset > start:
                        current.append(_Piece(piece.text[start:offset], piece.run,
                                              fragment_width, False, m, piece.size_pt))
                    finish()
                    start, fragment_width, kern = offset, 0.0, 0.0
                width += advance + kern
                fragment_width += advance + kern
                previous = cp
            if start < len(piece.text):
                current.append(_Piece(piece.text[start:], piece.run,
                                      fragment_width, False, m, piece.size_pt))

    if current or not lines or pieces[-1].text == "\n":
        while current and current[-1].is_space:
            current.pop()
        lines.append(current)
    return lines


def layout_shape(shape: Shape) -> LayoutResult | None:
    """Lay the shape's text out and report what it needs.

    Returns None when there is nothing to measure.
    """
    if not shape.has_text or shape.vertical_text:
        return None

    box_w_pt = shape.usable_width_emu / EMU_PER_POINT
    box_h_pt = shape.usable_height_emu / EMU_PER_POINT
    scale = shape.font_scale if shape.autofit == "normAutofit" else 1.0

    total_lines = 0
    widest = 0.0
    confident = True
    notes: list[str] = []
    paragraphs_with_text = 0
    paragraphs_measured = 0
    unmeasured: list[str] = []
    # The text top to bottom: (height, whether it draws glyphs). Spacing and
    # empty lines draw none.
    rows: list[tuple[float, bool]] = []

    for i, para in enumerate(shape.paragraphs):
        has_text = bool(para.text.strip())
        if has_text:
            paragraphs_with_text += 1
        pieces, ok = _split_runs(para, scale, notes, unmeasured)
        confident = confident and ok
        if pieces:
            paragraphs_measured += 1
        elif has_text:
            continue                         # not measured; `measured` says so

        margins = para.bullet_indent_emu + para.right_margin_emu
        avail_w = max(0.0, box_w_pt - margins / EMU_PER_POINT)
        first_w = max(0.0, box_w_pt - (margins + para.first_line_indent_emu) / EMU_PER_POINT)
        if pieces:
            notes_before = len(notes)
            lines = _build_lines(pieces, avail_w, shape.wrap, notes,
                                 first_width_pt=first_w,
                                 latin_line_break=para.latin_line_break)
            if len(notes) != notes_before:
                confident = False
        else:
            lines = [[]]                     # an empty paragraph is one empty line

        # No space above the first paragraph, and none below the last: PowerPoint
        # and LibreOffice move no text by either under any anchor
        # (docs/pptx-empty-lines.md).
        for j, line in enumerate(lines):
            sizes = [p.run.size_pt * scale for p in line if not p.is_space]
            if not sizes:
                # An empty line: as tall as the break that ends it, else the
                # paragraph mark.
                sizes = [p.run.size_pt * scale for p in line] or [para.end_size_pt * scale]
            # DrawingML: the tallest run on the line sets that line's height,
            # at a flat 1.2x - see DRAWINGML_LINE_SPACING.
            single = max(sizes) * DRAWINGML_LINE_SPACING
            # Paragraph percentages use the adjacent line at single spacing,
            # before a line multiplier, fixed pitch or line-space reduction.
            if i > 0 and j == 0:
                rows.append((para.space_before_pt + para.space_before_lines * single, False))
            line_h = single * para.line_spacing
            if para.line_spacing_pt:
                line_h = para.line_spacing_pt
            if shape.line_space_reduction:
                line_h *= (1.0 - shape.line_space_reduction)
            rows.append((line_h, any(not p.is_space for p in line)))
            if i < len(shape.paragraphs) - 1 and j == len(lines) - 1:
                rows.append((para.space_after_pt + para.space_after_lines * single, False))
            available = first_w if j == 0 else avail_w
            widest = max(widest, sum(p.width_pt for p in line) + box_w_pt - available)
        total_lines += len(lines)

    # Blank rows above the first line of text or below the last move glyphs
    # only by way of the anchor: top-anchored text starts at the top whatever
    # follows it, bottom-anchored text ends at the bottom whatever precedes
    # it, and centred text moves by half the difference.
    glyph_rows = [k for k, (_, glyphs) in enumerate(rows) if glyphs]
    lead = sum(h for h, _ in rows[:glyph_rows[0]]) if glyph_rows else 0.0
    trail = sum(h for h, _ in rows[glyph_rows[-1] + 1:]) if glyph_rows else 0.0
    extent = sum(h for h, _ in rows) - lead - trail
    if shape.anchor == "b":
        text_h = extent + trail
    elif shape.anchor == "ctr":
        text_h = extent + abs(lead - trail)
    else:
        text_h = extent + lead

    measured = paragraphs_measured > 0 or paragraphs_with_text == 0
    return LayoutResult(total_lines, text_h, box_h_pt, widest, box_w_pt,
                        confident, measured, notes,
                        list(dict.fromkeys(unmeasured)) if measured else [])


def read_deck(path: PackageSource | LoadedPackage, *,
              limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS) -> Deck:
    return DeckReader(path, limits).read()
