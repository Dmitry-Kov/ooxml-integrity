"""Recheck the #41 examples. All native operations were performed before CI."""

from __future__ import annotations

from collections import Counter
import runpy
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from conftest import ROOT, needs_evidence
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

pytestmark = needs_evidence
KIT = ROOT / "evidence/docx-redlines-320"
FILES = ROOT / "examples/docx-redlines-320"
OLD = FILES / "cli-17.2.0"
NEW = FILES / "api-3.2.0"
WORD = FILES / "word"
MAIN = "word/document.xml"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@pytest.fixture(scope="module")
def probe():
    return runpy.run_path(str(KIT / "evaluate.py"))


def paragraphs(sample, name=MAIN):
    """Read text after a real Word operation, including any remaining deletions."""
    xml = read_package(WORD / (sample + ".docx"))[name]
    return [
        "".join(t.text or "" for t in p.iter() if t.tag in (W + "t", W + "delText"))
        for p in fromstring(xml).iter(W + "p")
    ]


def test_offline_archive_and_line_break_matrix(probe):
    # The frozen evaluator expects the published 0.15.0 findings. Check the
    # same archive and all fields plus the deltas predicted by its XML records.
    checkout = runpy.run_path(str(KIT.parent / "docx-revision-integrity/replay.py"))
    stats = checkout["replay"]()["archived"]
    assert sum(group["outputs"] for group in stats.values()) == 21
    rows = probe["read_csv"]("observations.csv")
    assert Counter(r["engine"] for r in rows) == {
        "api-3.0.0": 9,
        "api-3.1.1": 9,
        "api-3.2.0": 54,
        "cli-17.2.0": 54,
        "cli-17.3.0": 54,
    }
    tiny = [r for r in rows if r["case"].startswith(("ins-", "del-"))]
    assert len(tiny) == 3 * 16
    for r in tiny:
        _, left, right, *_ = r["case"].split("-")
        lost = r["engine"] == "cli-17.2.0" and left != right
        assert int(r["kept"]) == (0 if lost else 1)


def test_raw_text_and_utc_metadata_are_separate(probe):
    result = probe["measure"](probe["WORD"], NEW / "word-body.docx")
    assert (result["body"], result["header"], result["endnotes"]) == (4, 2, 2)
    assert result["same_position"] == result["same_id"] == 8
    assert result["same_utc"] == 4
    revisions = probe["inspect"](NEW / "word-body.docx")["revisions"]
    old = [r for r in revisions if r["author"] != "Benchmark Editor"]
    assert all(bool(r["utc"]) == (r["part"] != MAIN) for r in old)
    (nested,) = [r for r in old if r["parents"]]
    assert nested["parents"] == [["ins", "Reviewer A"]]
    assert (nested["kind"], nested["text"], nested["author"]) == (
        "del",
        "any ",
        "Reviewer B",
    )


def test_both_ends_and_the_covered_clause_survive_a_word_save(probe):
    inspect = probe["inspect"]
    original = inspect(probe["WORD"])["ranges"]
    assert [(r["kind"], r["p"], r["id"]) for r in original] == [
        ("moveTo", 8, "5"),
        ("moveFrom", 11, "8"),
    ]
    assert {r["name"] for r in original} == {"move241584387"}
    assert {r["text"] for r in original} == {
        "Comply with the Client's information security policy."
    }
    assert all(
        r["end"] == "after" and r["wrappers"] == [["Reviewer A", r["text"]]]
        for r in original
    )
    assert [r["end"] for r in inspect(OLD / "word-body.docx")["ranges"]] == [
        "missing",
        "missing",
    ]
    assert inspect(FILES / "controls/word-ends.docx")["ranges"] == original
    assert inspect(NEW / "word-body.docx")["ranges"] == original
    assert inspect(WORD / "word-172-resave.docx")["ranges"] == []
    assert inspect(WORD / "word-320-resave.docx")["ranges"] == [
        dict(original[0], id="7"),
        dict(original[1], id="10"),
    ]


@pytest.mark.parametrize(
    "old,new,reason",
    [
        (b'moveToRangeEnd w:id="5"', b'moveToRangeEnd w:id="8"', "Invalid moveTo"),
        (
            b'w:id="4" w:author="Reviewer A"',
            b'w:id="4" w:author="Reviewer C"',
            "authorship",
        ),
        (
            b'w:id="15" w:author="Reviewer B"',
            b'w:id="15" w:author="Reviewer C"',
            "authorship",
        ),
        (b">any </w:delText>", b">any</w:delText>", "authorship"),
    ],
)
def test_counts_alone_cannot_validate_the_old_revisions(
    probe, tmp_path, old, new, reason
):
    parts = read_package(NEW / "word-body.docx")
    assert parts[MAIN].count(old) == 1
    parts[MAIN] = parts[MAIN].replace(old, new)
    path = tmp_path / "changed.docx"
    with ZipFile(path, "w", ZIP_DEFLATED) as package:
        for name, data in parts.items():
            package.writestr(name, data)
    with pytest.raises(ValueError, match=reason):
        probe["measure"](probe["WORD"], path)


def test_accept_and_reject_against_word_controls(probe):
    def stories(sample):
        names = read_package(WORD / (sample + ".docx"))
        return {
            n: paragraphs(sample, n) for n in names if probe["STORIES"].fullmatch(n)
        }

    assert stories("word-320-accept") == stories("word-modified-accept")
    assert stories("word-320-reject") == stories("word-source-reject")
    assert stories("word-default-reject") == stories("word-source-accept")
    assert stories("base-320-accept") == stories("base-modified-accept")
    assert stories("base-space-reject") == stories("base-source-reject")
    assert any(
        "Fees are payable within forty-five" in p
        for p in paragraphs("word-local-reject")
    )
    assert any(
        "Fees are payable within thirty" in p for p in paragraphs("word-320-reject")
    )
    for name, draft, day in (("word-320", 3, 1), ("header", 4, 1), ("endnote", 3, 15)):
        assert f"Draft {draft}" in "".join(
            paragraphs(name + "-reject", "word/header1.xml")
        )
        assert f"on {day} September" in "".join(
            paragraphs(name + "-reject", "word/endnotes.xml")
        )


def test_space_survives_in_xml_but_can_disappear_in_word(probe):
    record = probe["inspect"](NEW / "pay-comment.docx")
    assert record["unprotected"] == [[MAIN, 1, 4, "old "]]
    assert not probe["inspect"](FILES / "controls/pay-space.docx")["unprotected"]
    for sample in ("pay-source", "pay-modified", "pay-space"):
        assert paragraphs(sample + "-reject") == ["Pay old fees."]
    for sample in ("pay-172", "pay-320"):
        assert paragraphs(sample + "-reject") == ["Pay oldfees."]
    assert paragraphs("pay-320-accept") == ["Pay fees."]
    assert any("40,000per annum" in p for p in paragraphs("base-320-reject"))
    assert any("40,000 per annum" in p for p in paragraphs("base-space-reject"))
    for operation in ("resave", "reject-any"):
        assert any("anydisputed" in p for p in paragraphs("word-320-" + operation))
        assert any("any disputed" in p for p in paragraphs("word-space-" + operation))


def test_rejecting_a_partial_move_can_change_order_or_duplicate_text():
    assert paragraphs("move-source-reject") == [
        "Middle",
        "Keep this clause.",
        "Send reports.",
    ]
    assert paragraphs("move-reject") == ["Keep this clause.", "Middle", "Send reports."]
    assert paragraphs("spacer-reject") == [
        "Middle",
        "Keep this clause.",
        "Spacer.",
        "Send reports.",
    ]

    def order(name):
        return [
            p.split()[0]
            for p in paragraphs(name + "-reject")
            if p.startswith(("Attend ", "Comply ", "Maintain "))
        ]

    assert (
        order("word-source")
        == order("heading-modified")
        == ["Attend", "Maintain", "Comply"]
    )
    assert order("heading") == ["Comply", "Attend", "Maintain"]
    assert order("target-modified") == ["Attend", "Maintain", "Comply"]
    assert order("target") == ["Comply", "Attend", "Maintain", "Comply"]
    assert (
        paragraphs("target-reject").count(
            "Comply with the Client's information security policy."
        )
        == 2
    )
