"""A recorded off-slide box must not excuse its namesake on the same slide."""
from __future__ import annotations

import json

import pytest
from conftest import run_cli
from pptx import Presentation
from pptx.util import Inches

from ooxml_integrity import ERROR, INFO, WARN, Finding, Policy
from ooxml_integrity.fonts import ResolvedFace
from ooxml_integrity.policy import apply_baseline, fingerprint, make_baseline
from ooxml_integrity.pptx_checks import (
    check_font_availability,
    check_offcanvas,
    check_overlap,
    check_text_overflow,
)
from ooxml_integrity.pptx_layout import read_deck


def _write_deck(path, ids, off_slide, sibling="text"):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts.get_by_name("Blank"))
    for shape_id in ids:
        outside = shape_id == off_slide
        box = slide.shapes.add_textbox(
            Inches(-0.5 if outside else 1), Inches(1 if outside else 3), Inches(3), Inches(1)
        )
        box.name = "DuplicateBox"
        box.element.xpath("p:nvSpPr/p:cNvPr")[0].set("id", str(shape_id))
        if outside or sibling != "empty":
            box.text = "Caption"
            box.text_frame.paragraphs[0].runs[0].font.name = "Calibri"
        if not outside and sibling == "no-geometry":
            transform = box.element.xpath("p:spPr/a:xfrm")[0]
            transform.getparent().remove(transform)
    prs.save(path)


def _check(deck, baseline, *, accepted):
    result = run_cli("check", str(deck), "--no-config", "--fail-on", "warn",
                     "--baseline", str(baseline), "--json")
    assert result.returncode == (0 if accepted else 1), result.stdout + result.stderr
    report, = json.loads(result.stdout)["files"]
    visible = [f for f in report["findings"] if f["code"] == "PPT004"]
    hidden = [f for f in report["suppressed"] if f["code"] == "PPT004"]
    assert (len(visible), len(hidden)) == ((0, 1) if accepted else (1, 0))
    finding, = visible + hidden
    assert (finding["severity"], finding["where"]) == ("warn", "slide1/DuplicateBox")


@pytest.mark.parametrize("sibling", ["text", "empty", "no-geometry"])
def test_off_slide_finding_belongs_to_one_of_two_namesakes(tmp_path, sibling):
    deck, baseline = tmp_path / "deck.pptx", tmp_path / "accepted.json"
    _write_deck(deck, (2, 3), 2, sibling)
    assert run_cli("check", str(deck), "--no-config", "--write-baseline", str(baseline)).returncode == 0

    # A change in drawing order alone must keep the original allowance.
    _write_deck(deck, (3, 2), 2, sibling)
    _check(deck, baseline, accepted=True)

    # Same path, location, geometry and warning count, but a different box.
    _write_deck(deck, (2, 3), 3, sibling)
    _check(deck, baseline, accepted=False)


def test_renumbering_a_uniquely_named_box_keeps_its_allowance(tmp_path):
    deck, baseline = tmp_path / "deck.pptx", tmp_path / "accepted.json"
    _write_deck(deck, (2,), 2)
    assert run_cli("check", str(deck), "--no-config", "--write-baseline", str(baseline)).returncode == 0
    _write_deck(deck, (42,), 42)
    _check(deck, baseline, accepted=True)


@pytest.mark.parametrize("ids", [(None, "1"), ("+02", "2"), ("-1", "bad"), ("4294967296", None)])
def test_unusable_ids_keep_namesakes_separate(tmp_path, ids):
    path = tmp_path / "boxes.pptx"
    _write_deck(path, (2, 3), 2)
    prs = Presentation(path)
    for shape, value in zip(prs.slides[0].shapes, ids):
        props = shape.element.xpath("p:nvSpPr/p:cNvPr")[0]
        if value is None:
            del props.attrib["id"]
        else:
            props.set("id", value)
        shape.left = Inches(-0.5)
    prs.save(path)

    first, second = check_offcanvas(read_deck(path))
    assert first.as_dict() == second.as_dict()
    assert first.code == "PPT004" and first.severity.value == "warn"
    assert "extra" not in first.as_dict()
    allowance = make_baseline({path.name: [first]})["findings"]
    assert apply_baseline(path.name, [second], allowance) == ([second], [])


def test_decimal_shape_id_survives_a_change_of_spelling(tmp_path):
    path = tmp_path / "boxes.pptx"
    _write_deck(path, (2, 3), 2)
    first, = check_offcanvas(read_deck(path))
    _write_deck(path, (3, "+002"), "+002")
    second, = check_offcanvas(read_deck(path))
    assert fingerprint(path.name, first) == fingerprint(path.name, second)


@pytest.mark.parametrize("unique_first", [True, False])
def test_overlap_identifies_both_boxes(tmp_path, unique_first):
    path = tmp_path / "overlap.pptx"
    _write_deck(path, (2, 3, 4), None)
    if unique_first:
        prs = Presentation(path)
        prs.slides[0].shapes[0].name = "Title"
        prs.save(path)
    deck = read_deck(path)
    a, b, c = deck.shapes

    def overlap(left, right):
        deck.shapes = [left, right]
        finding, = check_overlap(deck)
        assert (finding.code, finding.severity.value) == ("PPT006", "error")
        return fingerprint(path.name, finding)

    assert overlap(a, b) != overlap(a, c)
    assert overlap(b, a) != overlap(c, a)
    if not unique_first:
        assert overlap(a, b) == overlap(b, a)


def test_baselined_overlap_warning_cannot_hide_a_later_error(tmp_path):
    path, baseline = tmp_path / "overlap.pptx", tmp_path / "known.json"
    _write_deck(path, (2, 3), None)
    prs = Presentation(path)
    second = prs.slides[0].shapes[1]
    args = ("check", str(path), "--no-config")

    # The first box spans 1–4 inches. Record a one-third overlap.
    second.left = Inches(3)
    prs.save(path)
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    for left, expected, bucket, level in (
        (2.75, 0, "suppressed", "warn"),
        (1, 1, "findings", "error"),
    ):
        second.left = Inches(left)
        prs.save(path)
        result = run_cli(*args, "--baseline", str(baseline), "--json")
        report, = json.loads(result.stdout)["files"]
        assert result.returncode == expected, report
        overlap, = [f for f in report[bucket] if f["code"] == "PPT006"]
        assert overlap["severity"] == level


@pytest.mark.parametrize("code,low,high", [
    ("PPT001", WARN, ERROR), ("PPT003", WARN, ERROR),
    ("PPT004", INFO, WARN), ("PPT006", WARN, ERROR),
])
def test_layout_baseline_uses_severity_before_overrides(code, low, high):
    path = "slides.pptx"
    old = Finding(code, low, "known", where="slide1/Caption")
    worse = Finding(code, high, "changed", where=old.where)
    policy = Policy(severity={code: "warn"})
    (adjusted, raised), _ = policy.apply(path, [old, worse])
    assert adjusted.severity == raised.severity == WARN
    allowance = make_baseline({path: [old]})["findings"]
    kept, suppressed = apply_baseline(path, [raised, adjusted], allowance)
    assert kept == [raised]
    assert suppressed == [(adjusted, "in baseline")]


def test_missing_font_counts_shapes_and_tracks_which_ones(tmp_path, monkeypatch):
    path = tmp_path / "fonts.pptx"
    _write_deck(path, (2, 3, 4), None)
    deck = read_deck(path)
    a, b, c = deck.shapes
    a.paragraphs[0].runs *= 2
    face = ResolvedFace("Calibri", path, "Substitute", "fallback")
    monkeypatch.setattr("ooxml_integrity.fonts.resolve_face", lambda *args: face)

    def missing(*shapes):
        deck.shapes = list(shapes)
        finding, = check_font_availability(deck)
        assert (finding.code, finding.severity.value) == ("PPT007", "info")
        assert finding.where == ("slide1/DuplicateBox" if len(shapes) == 1 else "2 shapes")
        return fingerprint(path.name, finding)

    assert missing(a) != missing(b)
    assert missing(a, b) == missing(b, a)
    assert missing(a, b) != missing(a, c)


def test_unmeasurable_namesakes_cannot_be_suppressed(tmp_path, monkeypatch):
    path = tmp_path / "fonts.pptx"
    _write_deck(path, (2, 3), None)
    monkeypatch.setattr("ooxml_integrity.pptx_checks.measurement_available", lambda: (True, ""))
    monkeypatch.setattr("ooxml_integrity.pptx_layout._metrics_for", lambda run: None)
    findings = check_text_overflow(read_deck(path))
    assert [(f.code, f.severity.value) for f in findings] == [("PPT000", "error")] * 2
    assert make_baseline({path.name: findings})["findings"] == {}
    forged = {fingerprint(path.name, f): 1 for f in findings}
    assert len(forged) == 2
    assert apply_baseline(path.name, findings, forged) == (findings, [])
