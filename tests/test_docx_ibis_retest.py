"""Independent checks for the ibisOffice #419 retest on synthetic documents."""

from __future__ import annotations

import json
from pathlib import Path
import runpy

import pytest

from conftest import ROOT, needs_evidence

pytestmark = needs_evidence
KIT = ROOT / "evidence" / "docx-ibis-0813"


@pytest.fixture(scope="module")
def probe():
    return runpy.run_path(str(KIT / "evaluate.py"))


def test_recorded_cases_and_reader_checks(probe):
    probe["replay"]()
    results = json.loads((KIT / "results.json").read_text(encoding="utf-8"))
    lost = {
        Path(k).stem for k, r in results.items() if r.get("markers_preserved") is False
    }
    assert lost == {
        "before",
        "inside",
        "second",
        "boundary",
        "twice",
        "point",
        "reference",
        "span",
        "two",
    }
    assert all(results[f"v0.8.13/{case}.docx"]["exit"] == 0 for case in probe["CASES"])
    assert results["3eb7355f/inside.docx"]["FID001_tags"] == ["commentReference"]
    assert results["v0.8.13/reimport/inside.docx"]["FID001_tags"] == ["rStyle"]


def test_marker_count_cannot_stand_in_for_position(probe):
    records = json.loads((KIT / "v0.8.13/model.json").read_text(encoding="utf-8"))
    row = records["inside"]["reloaded"]
    assert row["markers"] == [[2, 52, "start", 0], [3, 8, "end", 0], [3, 8, "ref", 0]]
    row["markers"][0][1] += 1
    with pytest.raises(ValueError, match="Unexpected editor"):
        probe["check_model"](row, probe["expected"]("inside"), "shifted start")


def test_reloaded_markdown_requires_the_correct_messages(probe):
    records = json.loads((KIT / "v0.8.13/model.json").read_text(encoding="utf-8"))
    row = records["two"]["reloaded"]
    row["markdown"] = row["markdown"].replace("Reviewer B", "Reviewer A")
    with pytest.raises(ValueError, match="Unexpected Markdown"):
        probe["check_model"](row, probe["expected"]("two"), "wrong author")


def test_additional_markdown_import_changes_the_point_in_word(probe):
    samples = json.loads((KIT / "word.json").read_text(encoding="utf-8"))["samples"]
    original = samples["v0.8.13/point.docx"]
    imported = samples["v0.8.13/reimport/point.docx"]
    assert original["messages"] == imported["messages"]
    assert original["visible_words"] == ["Friday", ""]
    assert imported["visible_words"] == ["Please confirm Friday", "Room 12"]
    with pytest.raises(ValueError, match="Unexpected point location"):
        probe["check_highlights"](
            probe["FILES"] / "v0.8.13/point.docx", dict(original, point_after="Friday")
        )
