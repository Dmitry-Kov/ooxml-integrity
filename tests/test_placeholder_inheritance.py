"""An inherited rectangle, anchor and run style must come from the same placeholder."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.util import Pt
import pytest

from ooxml_integrity import Severity, check_pptx
from ooxml_integrity.coverage import CoverageStatus, pptx_coverage
from ooxml_integrity.fonts import Metrics, ResolvedFace
from ooxml_integrity.pptx_layout import A, layout_shape, read_deck


@pytest.fixture
def metrics(monkeypatch):
    face = ResolvedFace("Test", Path("unused.ttf"), "Test", "exact")
    measured = Metrics(face, 1000, 800, 200, 0,
                       {cp: 500 for cp in range(32, 127)}, 250, {})
    monkeypatch.setattr("ooxml_integrity.pptx_layout._metrics_for", lambda run: measured)
    monkeypatch.setattr("ooxml_integrity.fonts.resolve_face", lambda *args: face)
    monkeypatch.setattr("ooxml_integrity.coverage.resolve_face", lambda *args: face)
    monkeypatch.setattr("ooxml_integrity.pptx_checks.measurement_available",
                        lambda: (True, "test metrics"))


def save(prs):
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def text(shape, value, size=None):
    shape.text = value
    frame = shape.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = True
    run = frame.paragraphs[0].runs[0]
    run.font.name = "Test"
    if size is not None:
        run.font.size = Pt(size)


def rect(shape):
    return shape.left, shape.top, shape.width, shape.height


def style(placeholder, **attrs):
    lst = placeholder.element.xpath("p:txBody/a:lstStyle")[0]
    lst[:] = []
    level = etree.SubElement(lst, f"{{{A}}}lvl1pPr")
    etree.SubElement(level, f"{{{A}}}defRPr", **attrs)


@pytest.mark.parametrize("long", [False, True])
def test_title_and_content_match_explicit_master_rectangles(metrics, long):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    expected = {}
    for shape in slide.placeholders:
        text(shape, ("word " * 250).strip() if long else "Good", 24)
        assert not shape.element.xpath("p:spPr/a:xfrm")
        expected[shape.name] = rect(shape)
    inherited = save(prs)
    for shape in slide.placeholders:
        shape.left, shape.top, shape.width, shape.height = expected[shape.name]
    for data in (save(prs), inherited):
        deck = read_deck(data)
        assert {s.name: rect(s) for s in deck.shapes} == expected
        assert deck.features["unread_text_shapes"] == 0
        findings = check_pptx(data)
        assert [(f.code, f.severity) for f in findings] == (
            [("PPT001", Severity.ERROR)] * 2 if long else [])
        coverage = {i.id: i for i in pptx_coverage(data, findings).items}
        assert coverage["pptx.text-overflow"].status is CoverageStatus.CHECKED
        assert coverage["pptx.text-overflow"].count == 2


@pytest.mark.parametrize("right_first", [False, True])
def test_two_content_run_style_uses_one_layout_column_and_body_master(metrics, right_first):
    prs = Presentation()
    layout = prs.slide_layouts[3]
    slide = prs.slides.add_slide(layout)
    left, right = (layout.placeholders.get(idx=i) for i in (1, 2))
    style(left, sz="1200", b="1")
    style(right, sz="4800")
    # The master's idx=2 is a date, not the base of the second column.
    body, date = list(prs.slide_master.placeholders)[1:3]
    style(body, i="1")
    style(date, b="1", i="0")
    if right_first:
        right.element.addnext(left.element)
    text(slide.placeholders[2], "word " * 40)
    data = save(prs)
    [shape] = [s for s in read_deck(data).shapes if s.has_text]
    run = shape.paragraphs[0].runs[0]
    assert (run.size_pt, run.bold, run.italic) == (48, False, True)
    assert rect(shape) == rect(right)
    assert [(f.code, f.severity) for f in check_pptx(data)] == [("PPT001", Severity.ERROR)]


@pytest.mark.parametrize("slide_idx,layout_idx", [(None, "0"), ("0", None), ("00", "0")])
def test_default_zero_idx_is_a_numeric_layout_match(slide_idx, layout_idx):
    prs = Presentation()
    layout = prs.slide_layouts[3]
    slide = prs.slides.add_slide(layout)
    # Keep the second column, giving it index zero and removing the title.
    for owner, idx in ((layout, layout_idx), (slide, slide_idx)):
        title = next(s for s in owner.placeholders if s.placeholder_format.idx == 0)
        title.element.getparent().remove(title.element)
        right = next(s for s in owner.placeholders if s.placeholder_format.idx == 2)
        if owner is layout:
            expected = rect(right)
        else:
            text(right, "Right")
        ph = right.element.xpath("p:nvSpPr/p:nvPr/p:ph")[0]
        if idx is None:
            del ph.attrib["idx"]
        else:
            ph.set("idx", idx)
    [box] = [s for s in read_deck(save(prs)).shapes if s.has_text]
    assert rect(box) == expected


@pytest.mark.parametrize("value,confident", [("Text", True), ("TЖ", False), ("🚀", False)])
def test_missing_glyph_width_is_an_estimate_even_in_an_exact_face(metrics, value, confident):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    box = slide.shapes.add_textbox(Pt(10), Pt(10), Pt(200), Pt(60))
    text(box, value, 24)
    data = save(prs)
    result = layout_shape(read_deck(data).shapes[0])
    assert result.measured and result.confident is confident
    assert bool(result.notes) is not confident
    items = {i.id: i.status for i in pptx_coverage(data, check_pptx(data)).items}
    assert items["pptx.text-overflow"] is (
        CoverageStatus.CHECKED if confident else CoverageStatus.ESTIMATED)


def test_two_implicit_zero_indices_disambiguated_by_type():
    prs = Presentation()
    layout = prs.slide_layouts[0]
    slide = prs.slides.add_slide(layout)
    subtitle = layout.placeholders.get(idx=1)
    expected = rect(subtitle)
    text(slide.placeholders[1], "Subtitle")
    for shape in (slide.placeholders[1], subtitle):
        del shape.element.xpath("p:nvSpPr/p:nvPr/p:ph")[0].attrib["idx"]
    [shape] = [s for s in read_deck(save(prs)).shapes if s.has_text]
    assert rect(shape) == expected


def test_unmatched_slide_placeholder_does_not_guess_a_master_rectangle():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    title = slide.shapes.title
    text(title, "Title")
    title.element.xpath("p:nvSpPr/p:nvPr/p:ph")[0].set("idx", "4294967295")
    data = save(prs)
    assert read_deck(data).features["unread_text_shapes"] == 1
    items = {i.id: i.status for i in pptx_coverage(data, check_pptx(data)).items}
    assert items["pptx.text-overflow"] is CoverageStatus.SKIPPED
