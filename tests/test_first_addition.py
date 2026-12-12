"""A counted construct can increase even when the source had none."""
from __future__ import annotations

import json

import pytest
from lxml import etree

from conftest import read_part, repack, run_cli
from ooxml_integrity import ERROR, INFO, check, compare
from ooxml_integrity.comments import W
from ooxml_integrity.xmlutil import fromstring

DOC = "word/document.xml"
STYLE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rStyle"


def _styled_copy(base_docx, tmp_path, count):
    root = fromstring(read_part(base_docx, DOC).encode())
    styles = list(root.iter(STYLE))
    assert len(styles) >= count
    for style in styles[count:]:
        style.getparent().remove(style)
    return repack(base_docx, tmp_path / f"styles-{count}.docx", {DOC: etree.tostring(root)})


@pytest.mark.parametrize("before,after,code,severity", [
    (0, 1, "FID002", INFO),
    (0, 2, "FID002", INFO),
    (1, 2, "FID002", INFO),
    (1, 0, "FID001", ERROR),
])
def test_character_style_counts(base_docx, tmp_path, before, after, code, severity):
    source = _styled_copy(base_docx, tmp_path, before)
    edited = _styled_copy(base_docx, tmp_path, after)
    finding, = compare(source, edited)
    assert (finding.code, finding.severity) == (code, severity)
    assert finding.extra == {"tag": "rStyle", "before": before, "after": after}


def test_absent_in_both_is_silent(base_docx, tmp_path):
    source = _styled_copy(base_docx, tmp_path, 0)
    assert compare(source, source) == []


def test_first_anchored_comment_is_a_count_increase(base_docx, tmp_path):
    def with_comments(name, keep):
        changed = {}
        for part in (DOC, "word/comments.xml"):
            root = fromstring(read_part(base_docx, part).encode())
            for tag in ("comment", "commentRangeStart", "commentRangeEnd", "commentReference"):
                for entry in list(root.iter(W + tag)):
                    if entry.get(W + "id") not in keep:
                        entry.getparent().remove(entry)
            changed[part] = etree.tostring(root)
        return repack(base_docx, tmp_path / name, changed)

    source = with_comments("before.docx", set())
    edited = with_comments("after.docx", {"1"})
    assert check(source) == check(edited) == []
    finding, = compare(source, edited)
    assert (finding.code, finding.severity) == ("FID002", INFO)
    assert finding.extra == {"tag": "commentReference", "before": 0, "after": 1}


def test_first_addition_can_be_required_in_ci(base_docx, tmp_path):
    source = _styled_copy(base_docx, tmp_path, 0)
    edited = _styled_copy(base_docx, tmp_path, 1)
    args = ("check", str(edited), "--against", str(source), "--no-config", "--json")
    assert run_cli(*args).returncode == 0
    strict = run_cli(*args, "--fail-on", "info")
    assert strict.returncode == 1
    finding, = json.loads(strict.stdout)["files"][0]["findings"]
    assert finding["code"] == "FID002"
    assert finding["severity"] == "info"

    accepted = run_cli(*args, "--fail-on", "info", "--expect", "FID002:tag=rStyle,before=0,after=1")
    assert accepted.returncode == 0, accepted.stdout
    report = json.loads(accepted.stdout)["files"][0]
    assert report["findings"] == []
    expected, = report["expected"]
    assert expected["code"] == "FID002"
    assert expected["extra"] == {"tag": "rStyle", "before": 0, "after": 1}

    mismatch = run_cli(*args, "--expect", "FID002:tag=rStyle,before=0,after=2")
    assert mismatch.returncode == 1
    assert {f["code"] for f in json.loads(mismatch.stdout)["files"][0]["findings"]} == {
        "FID002", "EXP001",
    }
