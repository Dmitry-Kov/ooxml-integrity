"""DrawingML percentage spellings must give the same layout and verdict."""
from __future__ import annotations

import json

import pytest
from conftest import repack
from lxml import etree
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Pt
from test_pptx_autofit_coverage import metrics as metrics

from ooxml_integrity import ERROR, WARN, check_pptx, cli, verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.pptx_layout import A, P, layout_shape, read_deck
from ooxml_integrity.xmlutil import fromstring

SLIDE = "ppt/slides/slide1.xml"
LAYOUT = "ppt/slideLayouts/slideLayout2.xml"
MASTER = "ppt/slideMasters/slideMaster1.xml"
PRES = "ppt/presentation.xml"
NS = {"a": A, "p": P}


@pytest.fixture(scope="module")
def seed(tmp_path_factory):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(12), Pt(12), Pt(160), Pt(25))
    box.name = "Clause"
    frame = box.text_frame
    frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = Pt(0)
    paragraph = frame.paragraphs[0]
    paragraph.line_spacing = 1.2
    run = paragraph.add_run()
    run.text = "Text"
    run.font.size = Pt(20)
    run.font.name = "Test"
    path = tmp_path_factory.mktemp("percentage") / "seed.pptx"
    deck.save(path)
    return path, read_package(path)[SLIDE]


@pytest.fixture
def write(seed, tmp_path):
    path, slide = seed

    def variant(spacing="120000", autofit=None, name="test.pptx"):
        tree = fromstring(slide)
        pct = tree.find(".//a:spcPct", NS)
        if spacing is None:
            del pct.attrib["val"]
        else:
            pct.set("val", spacing)
        auto = tree.find(".//a:normAutofit", NS)
        if autofit is None:
            auto.tag = f"{{{A}}}noAutofit"
        else:
            auto.attrib.update(autofit)
        return repack(path, tmp_path / name, {SLIDE: etree.tostring(tree)})

    return variant


@pytest.mark.usefixtures("metrics")
@pytest.mark.parametrize("integer, percent, ratio, expected", [
    ("120000", "120%", 1.2, [("PPT001", ERROR)]),
    ("120100", "120.1%", 1.201, [("PPT001", ERROR)]),
    ("120500", "120.5%", 1.205, [("PPT001", ERROR)]),
    ("107500", "107.5%", 1.075, [("PPT002", WARN)]),
    ("100000", "100.000%", 1.0, []),
    (" +0090000 ", "090%", 0.9, []),
    ("7", "0.007%", 0.00007, []),
    ("0", "0%", 0.0, []),
    ("13200000", "13200%", 132.0, [("PPT001", ERROR)]),
])
def test_equivalent_line_spacing(write, integer, percent, ratio, expected):
    def measure(spacing):
        path = write(spacing)
        shape, = read_deck(path).shapes
        result = layout_shape(shape)
        assert shape.paragraphs[0].line_spacing == ratio
        assert result.text_height_pt == pytest.approx(24 * ratio)
        report = verify(path)
        assert [(f.code, f.severity) for f in report.findings] == expected
        assert report.exit_code == int(any(level == ERROR for _, level in expected))
        return result, report.to_cli_file()

    assert measure(integer) == measure(percent)


@pytest.mark.usefixtures("metrics")
@pytest.mark.parametrize("integer, percent, scale, reduction, expected", [
    ({}, {"fontScale": "100%", "lnSpcReduction": "0%"}, 1, 0, [("PPT005", WARN)]),
    ({"fontScale": "100000", "lnSpcReduction": "0"}, {}, 1, 0, [("PPT005", WARN)]),
    ({"fontScale": "1000"}, {"fontScale": "1%"}, 0.01, 0, []),
    ({"fontScale": "95000"}, {"fontScale": "95%"}, 0.95, 0, [("PPT001", ERROR)]),
    ({"lnSpcReduction": "100000"}, {"lnSpcReduction": "100%"}, 1, 1, []),
    ({"lnSpcReduction": "20000"}, {"lnSpcReduction": "20%"}, 1, 0.2, []),
    ({"fontScale": "83500", "lnSpcReduction": "12500"},
     {"fontScale": "83.5%", "lnSpcReduction": "12.5%"}, 0.835, 0.125, []),
])
def test_equivalent_stored_autofit(write, integer, percent, scale, reduction, expected):
    def measure(attrs):
        path = write(autofit=attrs)
        shape, = read_deck(path).shapes
        assert (shape.font_scale, shape.line_space_reduction) == (scale, reduction)
        result = layout_shape(shape)
        assert result.text_height_pt == pytest.approx(28.8 * scale * (1 - reduction))
        assert result.widest_line_pt == pytest.approx(40 * scale)
        report = verify(path)
        assert [(f.code, f.severity) for f in report.findings] == expected
        return result, report.to_cli_file()

    assert measure(integer) == measure(percent)


def test_percentage_strings_can_be_more_precise_than_thousandths(write):
    deck = read_deck(write("120.12345%", {"fontScale": "79.87654%", "lnSpcReduction": "0.0001%"}))
    shape, = deck.shapes
    assert shape.paragraphs[0].line_spacing == 1.2012345
    assert shape.font_scale == 0.7987654
    assert shape.line_space_reduction == 0.000001


def test_long_percentages_keep_significant_digits_and_do_not_overflow(write):
    zeros = "0" * 5000
    shape, = read_deck(write(zeros + "120000", {"fontScale": "90." + zeros + "%"})).shapes
    assert (shape.paragraphs[0].line_spacing, shape.font_scale) == (1.2, 0.9)
    for value in ("1" + zeros, "1" + zeros + "%", "0." + zeros + "1%"):
        failure, = check_pptx(write(value))
        assert (failure.code, failure.severity, failure.part) == ("PKG002", ERROR, SLIDE)


@pytest.mark.parametrize("value", [
    None, "", "n/a", "NaN", "inf%", "120%%", "1e2%", ".5%", "10.%", "+120%",
    " 120% ", "120 %", "120.5", "120000.0", "1_200_00", "١٢٠٠٠٠", "１２０%", "-1",
    "-0.1%", "13200001", "13200.001%", "13200.00000000000001%",
])
def test_bad_line_spacing_stops_layout(write, value):
    report = verify(write(value))
    failure, = report.findings
    assert (failure.code, failure.severity, failure.part) == ("PKG002", ERROR, SLIDE)
    assert "spcPct" in failure.message and report.exit_code == 1
    assert [(i.id, i.status.value) for i in report.coverage.items] == [("package.read", "skipped")]


@pytest.mark.parametrize("attr, value", [
    ("fontScale", "0"), ("fontScale", "0%"), ("fontScale", "999"), ("fontScale", "0.999%"),
    ("fontScale", "100001"), ("fontScale", "100.001%"), ("fontScale", "n/a"),
    ("fontScale", "0.99999999999999995%"), ("fontScale", "100.000000000000001%"),
    ("lnSpcReduction", "-1"), ("lnSpcReduction", "-1%"), ("lnSpcReduction", "n/a"),
    ("lnSpcReduction", "100001"), ("lnSpcReduction", "100.001%"),
    ("lnSpcReduction", "100.000000000000001%"),
])
def test_bad_autofit_values_cannot_hide_overflow(write, attr, value):
    failure, = check_pptx(write(autofit={attr: value}))
    assert (failure.code, failure.severity, failure.part) == ("PKG002", ERROR, SLIDE)
    assert attr in failure.message


@pytest.mark.usefixtures("metrics")
@pytest.mark.parametrize("part", [SLIDE, LAYOUT, MASTER, PRES])
def test_inherited_spacing_reports_its_source_only_when_used(tmp_path, part):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.placeholders[1].text = "Text"
    path = tmp_path / "placeholder.pptx"
    deck.save(path)
    parts = read_package(path)
    trees = {name: fromstring(parts[name]) for name in {SLIDE, part}}

    def body(name):
        return trees[name].xpath(
            ".//p:sp[p:nvSpPr/p:nvPr/p:ph[@idx='1']]/p:txBody", namespaces=NS)[0]

    # The empty title would also inherit the presentation default.
    title = trees[SLIDE].xpath(".//p:sp[p:nvSpPr/p:nvPr/p:ph[@type='title']]", namespaces=NS)[0]
    title.getparent().remove(title)
    if part == PRES:
        props = trees[part].find("p:defaultTextStyle/a:lvl1pPr", NS)
    elif part == MASTER:
        props = trees[part].find("p:txStyles/p:bodyStyle/a:lvl1pPr", NS)
    else:
        props = etree.SubElement(body(part).find("a:lstStyle", NS), f"{{{A}}}lvl1pPr")
    spacing = etree.Element(f"{{{A}}}lnSpc")
    props.insert(0, spacing)
    pct = etree.SubElement(spacing, f"{{{A}}}spcPct")

    def save(value):
        pct.set("val", value)
        return repack(path, tmp_path / "inherited.pptx",
                      {name: etree.tostring(tree) for name, tree in trees.items()})

    def measured(value):
        edited = save(value)
        shape, = read_deck(edited).shapes
        return shape.paragraphs[0].line_spacing, layout_shape(shape), verify(edited).to_cli_file()

    integer = measured("120500")
    assert integer[0] == 1.205
    assert measured("120.5%") == integer
    failure, = check_pptx(save("n/a"))
    assert (failure.code, failure.severity, failure.part) == ("PKG002", ERROR, part)

    # An explicit point value takes precedence over the broken inherited value.
    direct = etree.Element(f"{{{A}}}pPr")
    body(SLIDE).find("a:p", NS).insert(0, direct)
    line = etree.SubElement(direct, f"{{{A}}}lnSpc")
    etree.SubElement(line, f"{{{A}}}spcPts", val="1800")
    shape, = read_deck(save("n/a")).shapes
    assert shape.paragraphs[0].line_spacing_pt == 18


@pytest.mark.usefixtures("metrics")
def test_cli_reports_a_real_overflow_and_a_bad_value_separately(write, capsys):
    paths = [write(value, name=f"case{i}.pptx")
             for i, value in enumerate(("120000", "120%", "n/a", "100%"))]
    assert cli.main(["check", "--no-config", "--json", "--coverage", *map(str, paths)]) == 1
    first, second, bad, clean = json.loads(capsys.readouterr().out)["files"]
    assert first["findings"] == second["findings"]
    assert first["coverage"] == second["coverage"]
    assert [[(f["code"], f["severity"]) for f in item["findings"]]
            for item in (first, bad, clean)] == [[("PPT001", "error")], [("PKG002", "error")], []]
