"""A known partial loss must not suppress a later total loss."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace

import pytest
from docx import Document
from lxml import etree

from conftest import repack, run_cli
from ooxml_integrity import ERROR, WARN, Finding, Policy
from ooxml_integrity.archive import read_package
from ooxml_integrity.comments import W
from ooxml_integrity.fidelity import (
    TRACKED, _BodyCounts, _StoryView, _construct_changes, _fallback_warning, _story_losses, _text_loss,
)
from ooxml_integrity.policy import apply_baseline, fingerprint, make_baseline
from ooxml_integrity.xmlutil import fromstring


def hidden(old, new):
    path = "edited.docx"
    allowance = make_baseline({path: [old]})["findings"]
    kept, _ = apply_baseline(path, [new], allowance)
    return not kept


@pytest.mark.parametrize("tag", [name for name, _, _ in TRACKED])
@pytest.mark.parametrize("story", ["document", "header", "footer"])
@pytest.mark.parametrize("fallback", [False, True])
def test_baseline_loss_scope_and_severity(tag, story, fallback):
    def loss(before, after):
        if story == "document":
            def body(count):
                return _BodyCounts({tag: count}, 0, 0, {})
            finding, = _construct_changes(body(before), body(after))
        else:
            def slot(count):
                return _StoryView([], Counter({(story, "default", tag): count}), {})
            finding, = _story_losses(slot(before), slot(after))
        return _fallback_warning(finding) if fallback else finding

    partial, total = loss(2, 1), loss(2, 0)
    assert not hidden(partial, total)
    assert not hidden(total, partial)
    assert hidden(partial, loss(200, 199))
    assert hidden(total, loss(10, 0))
    # A genuine rule change matters. A project override must match the raw key.
    if partial.severity == WARN:
        assert not hidden(partial, replace(partial, severity=ERROR))
    adjusted, _ = Policy(severity={partial.code: "info"}).apply("edited.docx", [partial])
    assert hidden(partial, adjusted[0])
    missing = {k: v for k, v in partial.extra.items() if k != "after"}
    assert not hidden(partial, replace(partial, extra=missing))


@pytest.mark.parametrize("code,part", [
    ("FID004", "word/comments.xml"),
    ("FID005", "word/footnotes.xml"),
    ("FID006", "word/endnotes.xml"),
])
@pytest.mark.parametrize("fallback", [False, True])
def test_body_loss_scope_and_severity(code, part, fallback):
    def loss(lost, count):
        finding = Finding(code, ERROR, "lost body", part=part,
                          extra={"body": "Shared text", "lost": lost, "in_source": count})
        return _fallback_warning(finding) if fallback else finding

    partial, total = loss(1, 2), loss(2, 2)
    assert not hidden(partial, total)
    assert not hidden(total, partial)
    assert hidden(partial, loss(7, 20))
    assert hidden(total, loss(1, 1))
    assert not hidden(total, loss(True, 1))
    assert not hidden(partial, loss(3, 2))
    adjusted, _ = Policy(severity={code: "info"}).apply("edited.docx", [partial])
    assert hidden(partial, adjusted[0])


@pytest.mark.parametrize("code,part", [
    ("FID005", "word/footnotes.xml"), ("FID006", "word/endnotes.xml"), ("FID007", "word/header1.xml")])
def test_an_entry_0_15_0_recorded_for_a_rewording_does_not_hide_a_loss(code, part):
    extra = {"body": "Client Alpha", "lost": 1, "in_source": 1}
    if code == "FID007":
        extra.update(story_kind="header", variant="default")
    # 0.15.0 gave a rewording and a loss the same ERROR and did not tell them apart
    recorded = Finding(code, ERROR, "changed or gone", part=part, extra=extra)
    reworded = replace(recorded, severity=WARN, extra={**extra, "change": "changed"})
    missing = replace(recorded, extra={**extra, "change": "missing"})
    assert not hidden(recorded, missing)
    # Entries this version records: each accepts its own kind of change only.
    assert hidden(missing, missing) and hidden(reworded, reworded)
    assert not hidden(reworded, missing) and not hidden(missing, reworded)


def test_a_comment_loss_keeps_the_entry_0_15_0_recorded():
    comment = Finding("FID004", ERROR, "gone", part="word/comments.xml",
                      extra={"body": "Check fee", "author": "Ann", "lost": 1, "in_source": 1})
    assert fingerprint("a.docx", comment).endswith("::loss=total::level=error")


def _volume(before, after, tracked=0):
    finding, = _text_loss(_BodyCounts({}, before, 0, {}), _BodyCounts({}, after, tracked, {}))
    return finding


@pytest.mark.parametrize("fallback", [False, True])
def test_an_accepted_text_loss_does_not_hide_a_larger_one(fallback):
    wrap = _fallback_warning if fallback else (lambda f: f)
    small, large, all_gone = (wrap(_volume(1000, n)) for n in (920, 100, 0))
    assert not hidden(small, large) and not hidden(large, all_gone) and not hidden(small, all_gone)
    # The same loss, a little more or less, is the same finding.
    assert hidden(small, wrap(_volume(1000, 915))) and hidden(large, wrap(_volume(1010, 95)))
    # Text kept as a tracked deletion is not lost: 1000 to 700 with 220 kept is 8%.
    assert hidden(small, wrap(_volume(1000, 700, 220)))


def test_a_small_text_loss_keeps_the_entry_0_15_0_recorded():
    assert fingerprint("a.docx", _volume(1000, 920)) == "a.docx::FID003::"


def test_cli_a_baselined_text_loss_reopens_when_most_of_the_text_goes(tmp_path):
    def write(path, paragraphs):
        doc = Document()
        for n in range(paragraphs):
            doc.add_paragraph(f"Clause {n:02} binds both parties until the term ends.")
        doc.save(path)
    source, edited, known = (tmp_path / n for n in ("source.docx", "edited.docx", "known.json"))
    write(source, 50)
    write(edited, 46)
    gate = ("check", str(edited), "--against", str(source), "--no-config")
    assert run_cli(*gate).returncode == 1
    assert run_cli(*gate, "--write-baseline", str(known)).returncode == 0
    assert run_cli(*gate, "--baseline", str(known)).returncode == 0
    write(edited, 5)
    assert run_cli(*gate, "--baseline", str(known)).returncode == 1


@pytest.mark.parametrize("kind,body", [("header", ""), ("footer", "Shared footer")])
def test_loss_of_last_story_slot_reopens_a_known_loss(kind, body):
    # An explicitly empty header can suppress a header inherited from another section.
    identity = (kind, "default", body)

    def slots(n):
        return _StoryView([(identity, identity, None)] * n, Counter(),
                          {identity: f"word/{kind}1.xml"})

    partial, = _story_losses(slots(2), slots(1))
    total, = _story_losses(slots(2), slots(0))
    assert partial.code == total.code == "FID007"
    assert hidden(partial, partial)
    assert not hidden(partial, total)
    assert not hidden(_fallback_warning(partial), _fallback_warning(total))


def test_cli_losing_the_last_copy_of_comment_text_reopens_a_known_loss(base_docx, tmp_path):
    part = "word/comments.xml"
    comments = fromstring(read_package(base_docx, members=[part])[part])
    first, second = comments.iter(W + "t")

    def write(path, first_text, second_text):
        first.text, second.text = first_text, second_text
        repack(base_docx, path, {part: etree.tostring(comments)})

    source, edited = tmp_path / "source.docx", tmp_path / "edited.docx"
    baseline = tmp_path / "known.json"
    write(source, "Check fee", "Check fee")
    write(edited, "Edited", "Check fee")
    args = ("check", str(edited), "--against", str(source), "--no-config")
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    assert "Check fee" not in baseline.read_text(encoding="utf-8")
    check = (*args, "--baseline", str(baseline), "--json")
    previous = run_cli(*check)
    assert previous.returncode == 0
    accepted, = json.loads(previous.stdout)["files"][0]["suppressed"]
    assert (accepted["code"], accepted["extra"]["lost"]) == ("FID004", 1)

    write(edited, "Edited", "Edited")
    regression = run_cli(*check)
    assert regression.returncode == 1
    finding, = json.loads(regression.stdout)["files"][0]["findings"]
    assert (finding["code"], finding["severity"]) == ("FID004", "error")
    assert finding["extra"]["lost"] == finding["extra"]["in_source"] == 2


def test_cli_losing_the_last_heading_reopens_a_baselined_warning(tmp_path):
    def write(path, headings):
        doc = Document()
        for index in range(2):
            doc.add_paragraph(f"Section {index}", style="Heading 1" if index < headings else None)
        doc.save(path)

    source, edited = tmp_path / "source.docx", tmp_path / "edited.docx"
    baseline = tmp_path / "known.json"
    write(source, 2)
    write(edited, 1)
    args = ("check", str(edited), "--against", str(source), "--no-config")
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    saved = json.loads(baseline.read_text(encoding="utf-8"))
    key, = saved["findings"]
    assert "FID001" in key and "loss=partial" in key and "level=warn" in key
    check = (*args, "--baseline", str(baseline), "--json")
    previous = run_cli(*check)
    assert previous.returncode == 0 and json.loads(previous.stdout)["files"][0]["findings"] == []
    write(edited, 0)
    regression = run_cli(*check)
    assert regression.returncode == 1
    finding, = json.loads(regression.stdout)["files"][0]["findings"]
    assert (finding["code"], finding["severity"]) == ("FID001", "error")
    assert finding["extra"] == {"tag": "pStyle", "before": 2, "after": 0}


@pytest.mark.parametrize("refresh", [False, True])
def test_cli_rejects_ambiguous_v3_without_overwriting_it(tmp_path, base_docx, refresh):
    path = tmp_path / "known.json"
    data = json.dumps({"version": 3, "findings": {"edited.docx::FID001::::tag=pStyle": 1}})
    path.write_text(data, encoding="utf-8")
    options = ["--write-baseline", str(path)] if refresh else []
    result = run_cli("check", str(base_docx), "--no-config", "--baseline", str(path), *options)
    assert result.returncode == 2
    assert "version 3" in result.stderr and "total loss" in result.stderr
    assert "--write-baseline" in result.stderr
    assert path.read_text(encoding="utf-8") == data
