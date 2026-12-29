"""Compare slide-local settings with the same values in a placeholder's ancestors."""
from __future__ import annotations

from copy import deepcopy
from decimal import localcontext

import pytest
from conftest import repack
from lxml import etree
from pptx import Presentation
from pptx.util import Pt
from test_pptx_autofit_coverage import metrics as metrics
from test_pptx_percentages import LAYOUT, MASTER, NS, PRES, SLIDE

from ooxml_integrity import ERROR, WARN, LoadedPackage, verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.pptx_layout import A, DEFAULT_INSETS_EMU, layout_shape, read_deck
from ooxml_integrity.xmlutil import fromstring

pytestmark = pytest.mark.usefixtures("metrics")
PARENTS = (LAYOUT, MASTER)
STYLES = ("paragraph", "list", LAYOUT, MASTER, "bodyStyle", PRES)
ZERO = {k: "0" for k in ("lIns", "rIns", "tIns", "bIns")}
FIXED = "<a:noAutofit/>"
SHRINK = '<a:normAutofit fontScale="60%" lnSpcReduction="10%"/>'


def element(xml):
    return fromstring(f'<root xmlns:a="{A}">{xml}</root>'.encode())[0]


@pytest.fixture(scope="module")
def seed(tmp_path_factory):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slot = slide.placeholders[1]
    slot.left = slot.top = Pt(12)
    slot.width, slot.height = Pt(100), Pt(50)
    slot.name = "Test slot"
    slot.text = "Abc\nXyz"
    path = tmp_path_factory.mktemp("layout") / "seed.pptx"
    deck.save(path)
    parts = read_package(path)
    return path, {name: parts[name] for name in (SLIDE, LAYOUT, MASTER, PRES)}


@pytest.fixture
def write(seed, tmp_path):
    """Keep a real relationship graph. Remove the template's unrelated list defaults."""
    path, parts = seed

    def variant(*, bodies=None, styles=None, texts=("Abc", "Xyz"), sizes=(20, 20),
                height=50, level=0, slot="matched", default=None, middle=None):
        trees = {name: fromstring(raw) for name, raw in parts.items()}
        shapes = {name: trees[name].xpath('.//p:sp[p:nvSpPr/p:nvPr/p:ph[@idx="1"]]',
                                           namespaces=NS)[0] for name in (SLIDE, *PARENTS)}
        tree = trees[SLIDE].find("p:cSld/p:spTree", NS)
        tree.remove(tree.find("p:sp", NS))  # empty title
        slide = shapes[SLIDE]
        slide.find("p:spPr/a:xfrm/a:ext", NS).set("cy", str(Pt(height)))
        if slot == "plain":
            slide.find("p:nvSpPr/p:nvPr", NS).clear()
        elif slot == "missing":
            slide.find("p:nvSpPr/p:nvPr/p:ph", NS).set("idx", "99")
        elif slot == "ambiguous":
            parent = shapes[LAYOUT]
            parent.getparent().append(deepcopy(parent))
        tx = {key: sp.find("p:txBody", NS) for key, sp in shapes.items()}
        for key, obj in tx.items():
            body = obj.find("a:bodyPr", NS)
            body.clear()
            attrs, mode = (bodies or {}).get(key, ({}, ""))
            body.attrib.update(attrs)
            if mode:
                body.append(element(mode))
        lists = {"list": tx[SLIDE].find("a:lstStyle", NS),
                 LAYOUT: tx[LAYOUT].find("a:lstStyle", NS),
                 MASTER: tx[MASTER].find("a:lstStyle", NS),
                 "bodyStyle": trees[MASTER].find("p:txStyles/p:bodyStyle", NS),
                 PRES: trees[PRES].find("p:defaultTextStyle", NS)}
        styles = styles or {}
        for key, obj in lists.items():
            obj.clear()
            if key in styles:
                prop = element(styles[key])
                prop.tag = f"{{{A}}}defPPr" if default == key else f"{{{A}}}lvl{level+1}pPr"
                obj.append(prop)
        for p in tx[SLIDE].findall("a:p", NS):
            tx[SLIDE].remove(p)
        for i, text in enumerate(texts):
            p = etree.SubElement(tx[SLIDE], f"{{{A}}}p")
            properties = middle if i == 1 and middle else styles.get("paragraph", "<a:pPr/>")
            p.append(element(properties))
            p[0].set("lvl", str(level))
            # A tuple keeps adjacent runs in one paragraph without hard breaks.
            for j, line in enumerate(text if isinstance(text, tuple) else text.split("\n")):
                if j and isinstance(text, str):
                    etree.SubElement(p, f"{{{A}}}br")
                sz = sizes[i] if isinstance(sizes[i], int) else sizes[i][j]
                if line:
                    p.append(element(f'<a:r><a:rPr sz="{sz*100}"><a:latin typeface="Test"/>'
                                     f'</a:rPr><a:t>{line}</a:t></a:r>'))
                else:
                    p.append(element(f'<a:endParaRPr sz="{sz*100}"/>'))
        return repack(path, tmp_path / "example.pptx",
                      {part: etree.tostring(root) for part, root in trees.items()})

    return variant


def result(path, findings):
    shape, = read_deck(path).shapes
    report = verify(path)
    assert [(f.code, f.severity) for f in report.findings] == findings
    assert report.exit_code == int(any(severity == ERROR for _, severity in findings))
    return shape, layout_shape(shape)


@pytest.mark.parametrize("source", (SLIDE, *PARENTS))
def test_insets_inherited_independently_and_zero_overrides(write, source):
    attrs = dict(lIns="127000", rIns="254000", tIns="76200", bIns="127000")
    path = write(bodies={source: (attrs, FIXED)}, height=56)
    shape, layout = result(path, [("PPT001", ERROR)])
    assert shape.insets == tuple(map(Pt, (10, 6, 20, 10)))
    assert (layout.box_height_pt, layout.box_width_pt) == (40, 70)
    path = write(bodies={MASTER: (attrs, FIXED), LAYOUT: ({"bIns": "0"}, ""),
                         SLIDE: ({"tIns": "0"}, "")})
    shape, layout = result(path, [])
    assert shape.insets == (Pt(10), 0, Pt(20), 0)
    assert (layout.box_height_pt, layout.box_width_pt) == (50, 70)


@pytest.mark.parametrize("source", (SLIDE, *PARENTS))
@pytest.mark.parametrize("value, emu", [
    ("0pt", 0), ("6pt", 76200), ("-0.5pc", -76200), ("0.5pi", 76200),
    ("0.1in", 91440), ("2.54mm", 91440), ("0.254cm", 91440), (" +0091440 ", 91440),
])
def test_inset_units_select_the_same_distance_as_integer_emu(write, source, value, emu):
    attrs = dict(ZERO, tIns=value)
    expected = [("PPT001", ERROR)] if emu > 0 else []
    shape, layout = result(write(bodies={source: (attrs, FIXED)}, height=48), expected)
    assert shape.insets[1] == emu
    assert layout.box_height_pt == pytest.approx(48 - emu / 12700)


def test_inset_conversion_is_independent_of_the_callers_decimal_context(write):
    path = write(bodies={LAYOUT: (dict(ZERO, tIns="0.254cm", lIns="0.005pt"), FIXED)})
    with localcontext() as context:
        context.prec = 2
        shape, = read_deck(path).shapes
        assert shape.insets == (64, 91440, 0, 0)
        assert context.prec == 2


def test_extreme_measure_keeps_the_offending_xml_part(write):
    # The decimal exponent alone exceeds the default arithmetic context.
    path = write(bodies={LAYOUT: ({"lIns": "1" + "0" * 1_000_000 + "pt"}, FIXED)})
    finding, = verify(path).findings
    assert (finding.code, finding.severity, finding.part) == ("PKG002", ERROR, LAYOUT)
    assert "lIns" in finding.message


@pytest.mark.parametrize("source", [SLIDE, LAYOUT])
@pytest.mark.parametrize("bad", [
    "abc", "", "0px", "1e-4pt", "0_0", "2147483648", "99999in",
    pytest.param("9" * 5000, id="overlong-integer"),
])
def test_bad_inset_cannot_silently_select_the_parents_zero(write, source, bad):
    bodies = {MASTER: (ZERO, FIXED), source: ({"tIns": bad}, "")}
    path = write(bodies=bodies, height=48)
    finding, = verify(path).findings
    assert (finding.code, finding.severity, finding.part) == ("PKG002", ERROR, source)
    assert "tIns" in finding.message
    bodies[SLIDE] = ({"tIns": "0"}, "")
    result(write(bodies=bodies, height=48), [])


@pytest.mark.parametrize("slot", ["plain", "missing", "ambiguous"])
def test_body_properties_require_a_unique_layout_match(write, slot):
    body = (dict(ZERO, wrap="none", anchor="b"), SHRINK)
    path = write(bodies={LAYOUT: body, MASTER: body}, slot=slot)
    shape, _ = result(path, [("PPT001", ERROR)])
    assert (shape.insets, shape.wrap, shape.anchor, shape.font_scale) == (
        DEFAULT_INSETS_EMU, True, "t", 1)


@pytest.mark.parametrize("source", (SLIDE, *PARENTS))
def test_inherited_wrap_and_square_override(write, source):
    bodies = {source: (dict(ZERO, wrap="none"), FIXED)}
    shape, layout = result(write(bodies=bodies, texts=("Abc Def Ghi",)), [("PPT003", ERROR)])
    assert not shape.wrap and layout.lines == 1
    bodies[SLIDE] = (dict(bodies.get(SLIDE, ({}, ""))[0], wrap="square"), "")
    shape, layout = result(write(bodies=bodies, texts=("Abc Def Ghi",)), [])
    assert shape.wrap and layout.lines == 2


@pytest.mark.parametrize("source", (SLIDE, *PARENTS))
def test_stored_shrink_is_measured_in_all_interfaces(write, source):
    path = write(bodies={source: (ZERO, SHRINK)}, height=30)
    for item in (path, path.read_bytes(), LoadedPackage.open(path)):
        shape, layout = result(item, [])
        assert (shape.font_scale, shape.line_space_reduction) == (0.6, 0.1)
        assert layout.text_height_pt == pytest.approx(25.92)


@pytest.mark.parametrize("source", PARENTS)
@pytest.mark.parametrize("mode", ["<a:normAutofit/>", '<a:normAutofit fontScale="100%"/>',
                                  "<a:spAutoFit/>", FIXED])
def test_inherited_request_without_stored_shrink_keeps_the_error(write, source, mode):
    path = write(bodies={source: (ZERO, mode)}, height=30)
    result(path, [("PPT001", ERROR)])
    coverage = {c.id: c for c in verify(path).coverage.items}
    assert coverage["pptx.text-overflow"].count == 1
    assert coverage["pptx.autofit-grow-shape"].status.value == "not-present"


@pytest.mark.parametrize("mode", [
    FIXED, "<a:normAutofit/>", "<a:spAutoFit/>",
    '<a:normAutofit lnSpcReduction="10000"/>',
])
def test_nearer_layout_choice_blocks_master_shrink_and_keeps_overflow(write, mode):
    bodies = {MASTER: (dict(ZERO, wrap="none"), SHRINK), LAYOUT: ({}, mode)}
    path = write(bodies=bodies, texts=("Abc Def Ghi", "Xyz"), height=30)
    shape, layout = result(path, [("PPT001", ERROR), ("PPT003", ERROR)])
    assert shape.font_scale == 1 and layout.text_height_pt == 48


def test_smaller_inherited_font_can_still_overflow(write):
    bodies = {MASTER: (ZERO, SHRINK), LAYOUT: ({}, '<a:normAutofit fontScale="70000"/>')}
    shape, layout = result(write(bodies=bodies, height=25), [("PPT001", ERROR)])
    assert (shape.font_scale, shape.line_space_reduction) == (0.7, 0)
    assert layout.text_height_pt == pytest.approx(33.6)


@pytest.mark.parametrize("mode,expected", [
    (FIXED, [("PPT001", ERROR)]), ("<a:normAutofit/>", [("PPT005", WARN)]),
    ("<a:spAutoFit/>", []),
])
def test_local_autofit_replaces_the_whole_parent_choice(write, mode, expected):
    path = write(bodies={MASTER: (ZERO, SHRINK), SLIDE: ({}, mode)}, height=30)
    shape, layout = result(path, expected)
    assert (shape.font_scale, shape.line_space_reduction) == (1, 0)
    assert layout.text_height_pt == 48 and layout.box_height_pt == 30


@pytest.mark.parametrize("source", PARENTS)
def test_malformed_effective_shrink_reports_its_part_but_masked_value_is_unused(write, source):
    bodies = {source: (ZERO, '<a:normAutofit fontScale="broken"/>')}
    finding, = verify(write(bodies=bodies)).findings
    assert (finding.code, finding.severity, finding.part) == ("PKG002", ERROR, source)
    bodies[SLIDE] = ({}, FIXED)
    result(write(bodies=bodies), [])


def gap(name, amount):
    tag = "spcPct" if amount.endswith("%") else "spcPts"
    return f'<a:{name}><a:{tag} val="{amount}"/></a:{name}>'


def props(before="0", after="0", line="100%", attrs=""):
    return (f'<a:pPr {attrs}>' + gap("lnSpc", line) + gap("spcBef", before)
            + gap("spcAft", after) + '</a:pPr>')


@pytest.mark.parametrize("source", STYLES)
@pytest.mark.parametrize("level", [0, 1])
def test_paragraph_margins_and_spacing_at_the_active_level(write, source, level):
    attrs = f'marL="{Pt(20)}" marR="{Pt(10)}"'
    style = props("50%", "25%", attrs=attrs)
    path = write(bodies={SLIDE: (ZERO, FIXED)}, styles={source: style},
                 texts=("Abc Defg", "Xyz"), level=level, height=80)
    shape, layout = result(path, [("PPT001", ERROR)])
    assert shape.paragraphs[0].bullet_indent_emu == Pt(20)
    assert (layout.lines, layout.text_height_pt) == (3, 90)


def test_zero_percentage_beats_points_and_zero_margin_beats_list(write):
    master = props("1800", "900", attrs=f'marL="{Pt(40)}"')
    override = props("0%", "0%", attrs='marL="0"')
    path = write(bodies={SLIDE: (ZERO, FIXED)}, texts=("Abc Defg", "Xyz"),
                 styles={"bodyStyle": master, "paragraph": override})
    _, layout = result(path, [])
    assert (layout.lines, layout.text_height_pt) == (2, 48)


@pytest.mark.parametrize("bullet", ['<a:buChar char="•"/>', '<a:buAutoNum type="arabicPeriod"/>',
                                    '<a:buBlip><a:blip/></a:buBlip>'])
def test_hanging_bullet_and_explicit_bullet_removal(write, bullet):
    hanging = f'<a:pPr marL="{Pt(40)}" indent="{Pt(-40)}">{bullet}</a:pPr>'
    styles = {MASTER: hanging}
    spec = dict(bodies={SLIDE: (ZERO, FIXED)}, styles=styles, texts=("One two",), height=35)
    _, layout = result(write(**spec), [("PPT001", ERROR)])
    assert (layout.lines, layout.widest_line_pt) == (2, 70)
    styles["paragraph"] = "<a:pPr><a:buNone/></a:pPr>"
    _, layout = result(write(**spec), [])
    assert (layout.lines, layout.widest_line_pt) == (1, 70)


@pytest.mark.parametrize("left,indent,text,lines,widest", [
    (0, 40, "One two", 2, 70),
    (0, 40, "Abc defghij", 2, 70),  # word fits on a fresh line
    (0, 40, "ABCDEFGHIJKLMNOP", 2, 100),  # character wrap
    (40, -40, "Abc defghij", 3, 100),  # fresh line is narrower
    (40, -40, "Ab\n1234567890", 3, 100),  # hard break
    (40, -40, "Abc Def", 1, 70),
])
def test_first_line_width_changes_only_once(write, left, indent, text, lines, widest):
    styles = {LAYOUT: f'<a:pPr marL="{Pt(left)}"/>',
              "list": f'<a:pPr indent="{Pt(indent)}"><a:buNone/></a:pPr>'}
    path = write(bodies={SLIDE: (ZERO, FIXED)}, styles=styles, texts=(text,), height=80)
    _, layout = result(path, [])
    assert (layout.lines, layout.widest_line_pt) == (lines, widest)


def test_bullet_margin_and_indent_are_overridden_separately(write):
    styles = {LAYOUT: f'<a:pPr marL="{Pt(40)}" indent="{Pt(-40)}"><a:buChar char="•"/></a:pPr>',
              "paragraph": '<a:pPr marL="0"/>'}
    spec = dict(bodies={SLIDE: (ZERO, FIXED)}, styles=styles, texts=("One two",))
    _, layout = result(write(**spec), [])
    assert (layout.lines, layout.widest_line_pt) == (2, 70)
    styles["paragraph"] = f'<a:pPr indent="{Pt(16)}"/>'
    _, layout = result(write(**spec), [])
    assert (layout.lines, layout.widest_line_pt) == (2, 86)
    styles["paragraph"] = '<a:pPr indent="0" marL="0"/>'
    _, layout = result(write(**spec), [])
    assert (layout.lines, layout.widest_line_pt) == (1, 70)


@pytest.mark.parametrize("source", ["list", LAYOUT])
def test_default_paragraph_does_not_displace_an_active_master_level(write, source):
    path = write(bodies={SLIDE: (ZERO, FIXED)}, default=source,
                 styles={source: props("100%", "50%"), "bodyStyle": props("50%", "25%")})
    _, layout = result(path, [("PPT001", ERROR)])
    assert layout.text_height_pt == 66


@pytest.mark.parametrize("line,before,expected", [
    ("100%", "50%", 60), ("150%", "50%", 84), ("3000", "50%", 72),
    ("100%", "1200", 60), ("100%", "0%", 48),
])
def test_percentage_uses_single_spacing_even_with_exact_or_multiple_lines(write, line, before, expected):
    path = write(bodies={SLIDE: (ZERO, FIXED)}, height=90,
                 styles={LAYOUT: props("100%", "20%"), "paragraph": props(before, line=line)})
    _, layout = result(path, [])
    assert layout.text_height_pt == expected


def test_percentage_scales_with_font_but_points_stay_fixed(write):
    styles = {MASTER: '<a:pPr><a:spcBef><a:spcPct val="50000"/></a:spcBef></a:pPr>',
              LAYOUT: '<a:pPr>' + gap("spcAft", "1200") + '</a:pPr>'}
    _, layout = result(write(bodies={MASTER: (ZERO, SHRINK)}, styles=styles), [])
    assert layout.text_height_pt == pytest.approx(25.92 + 7.2 + 12)


@pytest.mark.parametrize("text,size,before,after,height", [
    ("Red\nBlue", (10, 30), "50%", "0", 102),
    ("Red\nBlue", (10, 30), "0", "50%", 114),
    ("Red\nBlue", (30, 10), "50%", "0", 114),
    ("Red\nBlue", (30, 10), "0", "50%", 102),
    (("Red", "Blue", "Grey"), (10, 30, 10), "50%", "0", 102),
    (("Red", "Blue", "Grey"), (10, 30, 10), "0", "50%", 102),
    ("", 30, "50%", "0", 102),
    ("", 30, "0", "50%", 102),
])
def test_percentage_uses_adjacent_line_or_paragraph_mark(write, text, size, before, after, height):
    path = write(bodies={SLIDE: (ZERO, FIXED)}, height=120, texts=("Abc", text, "Xyz"),
                 sizes=(20, size, 20), middle=props(before, after))
    _, layout = result(path, [])
    assert layout.text_height_pt == height


@pytest.mark.parametrize("field", ["spcBef", "spcAft"])
@pytest.mark.parametrize("bad", [None, "not-a-number", "-5%", "13200.1%"])
def test_bad_inherited_percentage_reports_part_and_only_if_selected(write, field, bad):
    attr = f'val="{bad}"' if bad is not None else ""
    broken = f'<a:pPr><a:{field}><a:spcPct {attr}/></a:{field}></a:pPr>'
    styles = {LAYOUT: broken}
    finding, = verify(write(styles=styles, bodies={SLIDE: (ZERO, FIXED)})).findings
    assert (finding.code, finding.severity, finding.part) == ("PKG002", ERROR, LAYOUT)
    styles["paragraph"] = props()
    result(write(styles=styles, bodies={SLIDE: (ZERO, FIXED)}), [])


@pytest.mark.parametrize("bad", [
    '<a:pPr marL="-1"/>', '<a:pPr marR="10pt"/>', '<a:pPr indent="51206401"/>',
    '<a:pPr indent="-51206401"/>', '<a:pPr marL="broken"/>',
    '<a:pPr><a:spcBef/></a:pPr>',
    '<a:pPr><a:spcBef><a:spcPts/></a:spcBef></a:pPr>',
    '<a:pPr><a:spcAft><a:spcPts val="158401"/></a:spcAft></a:pPr>',
    '<a:pPr><a:lnSpc><a:spcPts val="-1"/></a:lnSpc></a:pPr>',
])
def test_invalid_selected_paragraph_length_cannot_reveal_an_ancestor(write, bad):
    styles = {MASTER: props(), LAYOUT: bad}
    spec = dict(bodies={SLIDE: (ZERO, FIXED)}, styles=styles)
    finding, = verify(write(**spec)).findings
    assert (finding.code, finding.severity, finding.part) == ("PKG002", ERROR, LAYOUT)
    styles["paragraph"] = props(attrs='marL="0" marR="0" indent="0"')
    result(write(**spec), [])
