"""Saved engine outputs from the DOCX walkthrough. No editor is needed."""
from __future__ import annotations

import hashlib
from collections import Counter

import pytest

from conftest import ROOT, needs_evidence
from ooxml_integrity import ERROR, INFO, check, verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.comments import W
from ooxml_integrity.fix import fix
from ooxml_integrity.xmlutil import fromstring

pytestmark = needs_evidence
FILES = ROOT / "examples" / "docx-review"
SOURCE = FILES / "source.docx"
WORDCRAFT = FILES / "wordcraft"
IBIS = FILES / "ibisoffice"
JUBARTE = FILES / "jubarte"
REDLINE = JUBARTE / "thread-redline.docx"
REJECT_ONE = "FID001:tag=ins,before=2,after=1"


def test_captured_bytes_match_the_record():
    sums = ROOT / "evidence" / "docx-review-examples" / "SHA256SUMS"
    for line in sums.read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((FILES / name).read_bytes()).hexdigest() == digest, name
    assert not check(SOURCE)


def _body(path):
    return fromstring(read_package(path)["word/document.xml"]).find(W + "body")


def _text(node):
    return "".join(t.text or "" for t in node.iter(W + "t"))


def _reply_links(path):
    parts = read_package(path)
    comments = fromstring(parts["word/comments.xml"])
    links = fromstring(parts["word/commentsExtended.xml"])
    w14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
    w15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"
    ids = {c.find(W + "p").get(w14 + "paraId"): c.get(W + "id") for c in comments}
    return {ids[e.get(w15 + "paraId")]: ids[e.get(w15 + "paraIdParent")]
            for e in links if e.get(w15 + "paraIdParent")}


def _markers(body, cid):
    """Positions in visible text, including newlines between these simple paragraphs."""
    offset = 0
    marks = []
    for p in body.iter(W + "p"):
        for node in p.iter():
            if node.tag == W + "t":
                offset += len(node.text or "")
            if node.get(W + "id") == cid and node.tag in (
                W + "commentRangeStart", W + "commentRangeEnd", W + "commentReference"
            ):
                marks.append((node.tag[len(W):], offset))
        offset += 1
    return marks


def _assert_anchor(body, cid, target, *, empty=False):
    text = "\n".join(_text(p) for p in body.iter(W + "p"))
    start = text.index(target)
    end = start if empty else start + len(target)
    assert _markers(body, cid) == [
        ("commentRangeStart", start), ("commentRangeEnd", end), ("commentReference", end),
    ]


def _errors(report, *codes):
    active = [f for f in report.findings if f.severity != INFO]
    assert Counter((f.code, f.severity) for f in active) == Counter((c, ERROR) for c in codes)
    assert report.exit_code == int(bool(codes))
    return active


def test_wordcraft_direct_reply_and_repair(tmp_path):
    before = WORDCRAFT / "before-reply.docx"
    after = WORDCRAFT / "after-reply.docx"
    orphan, = _errors(verify(before, against=SOURCE), "CMT005")
    assert orphan.extra["item"]["id"] == "1"
    assert not _markers(_body(before), "1")
    repaired = tmp_path / "repaired.docx"
    assert fix(before, repaired).status == "repaired"
    original, copy = read_package(before), read_package(repaired)
    assert original.keys() == copy.keys()
    assert {part for part in original if original[part] != copy[part]} == {"word/document.xml"}
    for path in (after, repaired):
        _errors(verify(path, against=SOURCE))
        assert _reply_links(path) == {"1": "0"}
        body = _body(path)
        for cid in ("0", "1"):
            _assert_anchor(body, cid, "final schedule")


@pytest.mark.parametrize("target, loses_reply", [("old-child", True), ("old-root", False)])
def test_wordcraft_reply_on_an_already_broken_input(target, loses_reply):
    path = WORDCRAFT / (target + ".docx")
    assert _reply_links(path) == {"1": "0", "2": "1" if loses_reply else "0"}
    report = verify(path, against=WORDCRAFT / "before-reply.docx", introduced=True)
    inherited, = report.suppressed
    assert inherited.finding.code == "CMT005"
    assert inherited.finding.extra["item"]["id"] == "1"
    body = _body(path)
    assert not _markers(body, "1")
    if loses_reply:
        new, = _errors(report, "CMT005")
        assert new.extra["item"]["id"] == "2"
        assert not _markers(body, "2")
    else:
        _errors(report)
        _assert_anchor(body, "2", "final schedule")


def test_ibisoffice_split_inside_a_comment_range():
    broken = IBIS / "split.docx"
    patched = IBIS / "split-patched.docx"
    left, right = read_package(broken), read_package(patched)
    assert left["word/comments.xml"] == right["word/comments.xml"]
    assert [_text(p) for p in _body(broken).iter(W + "p")] == [
        _text(p) for p in _body(patched).iter(W + "p")
    ]
    _assert_anchor(_body(patched), "0", "final \nschedule")
    assert _markers(_body(broken), "0") == _markers(_body(patched), "0")[:1]
    errors = _errors(verify(broken, against=SOURCE), "CMT001", "CMT003", "CMT005", "FID001")
    loss, = [f for f in errors if f.code == "FID001"]
    assert loss.extra == {"tag": "commentReference", "before": 1, "after": 0}
    _errors(verify(patched, against=SOURCE))


def test_jubarte_declaring_a_rejection_requires_a_change():
    _errors(verify(REDLINE, against=REDLINE, expect=[REJECT_ONE]), "EXP001")
    assert _reply_links(REDLINE) == {"2": "1"}
    for cid in ("1", "2"):
        _assert_anchor(_body(REDLINE), cid, "updated ")


@pytest.mark.parametrize("keep", [True, False])
def test_jubarte_rejection_can_keep_or_remove_a_thread(keep):
    path = JUBARTE / ("thread-kept.docx" if keep else "thread-rejected.docx")
    assert not check(path)
    body = _body(path)
    pending, = body.iter(W + "ins")
    assert (pending.get(W + "author"), _text(pending)) == ("Reviewer A", "short ")
    _assert_anchor(body, "0", "final schedule")
    report = verify(path, against=REDLINE, expect=[REJECT_ONE])
    allowed, = report.expected
    assert allowed.finding.extra == {"tag": "ins", "before": 2, "after": 1}
    if keep:
        _errors(report)
        assert _reply_links(path) == {"2": "1"}
        for cid in ("1", "2"):
            _assert_anchor(body, cid, "slides", empty=True)
    else:
        _errors(verify(path, against=SOURCE))
        errors = _errors(report, "FID001", "FID004", "FID004")
        anchors, = [f for f in errors if f.code == "FID001"]
        assert anchors.extra == {"tag": "commentReference", "before": 3, "after": 1}
        assert {(f.extra["author"], f.extra["body"]) for f in errors if f.code == "FID004"} == {
            ("Reviewer B", "Use the latest version."),
            ("Reviewer A", "I will check the date."),
        }
