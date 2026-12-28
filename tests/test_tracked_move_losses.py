"""A pending tracked move is a review mark, and its text stands in one place.

Word keeps the text of a tracked move twice: struck out where it was
(w:moveFrom) and inserted where it goes (w:moveTo). Through 0.15.0 the text
volume counted both, so a new move could make up for a lost clause, and
accepting a move looked like a loss. In a long document accepting or rejecting
someone's move was no more than FID014 INFO.
"""
from __future__ import annotations

import json

import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import ERROR, INFO, Expectation, compare, expect

DOC, HEADER = "word/document.xml", "word/header1.xml"
REV = 'w:author="Reviewer" w:date="2026-01-05T10:00:00Z"'
CLAUSE = "This clause moves to the end of the agreement."
LONG = [f"Clause {i} binds the parties to duty number {i * 7} until the term ends." for i in range(60)]
SHORT = ["The term starts on signature.", "The term ends after a year."]
LIABILITY = "The liability of the supplier is limited to the fees paid."


def p(*texts):
    return "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in texts)


def moved(side, *texts, n=1, tag="t"):
    """One side of a tracked move; each text is a wrapper of its own."""
    wrappers = "".join(f'<w:{side} w:id="{n * 100 + i}" {REV}><w:r><w:{tag}>{text}</w:{tag}></w:r></w:{side}>'
                       for i, text in enumerate(texts, 60 if side == "moveTo" else 10))
    ident = n * 100 + (1 if side == "moveTo" else 0)
    return (f'<w:p><w:{side}RangeStart w:id="{ident}" w:name="move{n}" {REV}/>{wrappers}'
            f'<w:{side}RangeEnd w:id="{ident}"/></w:p>')


def away(*texts, **kw):
    return moved("moveFrom", *texts, **kw)


def here(*texts, **kw):
    return moved("moveTo", *texts, **kw)


@pytest.fixture
def docx(base_docx, tmp_path):
    xml = read_part(base_docx, DOC)
    head, tail = xml[:xml.index("<w:body>") + 8], "<w:sectPr/></w:body></w:document>"

    def make(name, body):
        return repack(base_docx, tmp_path / f"{name}.docx", {DOC: (head + body + tail).encode()})
    return make


def losses(source, edited):
    return [(f.code, f.severity, f.extra.get("tag")) for f in compare(source, edited)
            if f.severity is not INFO]


MOVE_LOST = [("FID001", ERROR, "moveFromRangeStart")]


@pytest.mark.parametrize("text", [LONG, SHORT], ids=["long", "short"])
def test_a_pending_move_that_was_accepted_or_rejected_is_an_error(docx, text):
    source = docx("source", away(CLAUSE) + p(*text) + here(CLAUSE))
    # and nothing says that text was lost: it all stands there
    assert losses(source, docx("accepted", p(*text, CLAUSE))) == MOVE_LOST
    assert losses(source, docx("rejected", p(CLAUSE, *text))) == MOVE_LOST


def test_a_pending_move_that_stays_is_no_finding(docx):
    source = docx("source", away(CLAUSE) + p(*LONG) + here(CLAUSE))
    assert compare(source, docx("same", away(CLAUSE) + p(*LONG) + here(CLAUSE))) == []
    # Word can split the text of a move into more runs, or join them
    split = (CLAUSE[:12], CLAUSE[12:])
    assert losses(source, docx("split", away(*split) + p(*LONG) + here(*split))) == []
    assert losses(docx("source2", away(*split) + p(*LONG) + here(*split)), source) == []


def test_one_of_two_pending_moves_is_counted(docx):
    second = "This one goes there as well."
    source = docx("source", away(CLAUSE) + away(second, n=2) + p(*LONG) + here(CLAUSE) + here(second, n=2))
    edited = docx("edited", away(second, n=2) + p(*LONG, CLAUSE) + here(second, n=2))
    finding, = [f for f in compare(source, edited) if f.code == "FID001"]
    assert (finding.severity, finding.extra) == (
        ERROR, {"tag": "moveFromRangeStart", "before": 2, "after": 1})
    assert finding.message == "tracked moves: 2 -> 1 (1 lost)"


@pytest.mark.parametrize("tag", ["t", "delText"])
def test_a_new_tracked_move_does_not_make_up_for_a_lost_clause(docx, tag):
    # some tools write the struck-out side as deleted text
    long_clause = f"{CLAUSE} {CLAUSE}"  # longer than the clause that goes
    source = docx("source", p(long_clause, *SHORT, LIABILITY))
    move_only = docx("move", away(long_clause, tag=tag) + p(*SHORT, LIABILITY) + here(long_clause))
    move_and_loss = docx("both", away(long_clause, tag=tag) + p(*SHORT) + here(long_clause))
    loss_only = docx("loss", p(long_clause, *SHORT))
    assert losses(source, move_only) == []
    assert losses(source, move_and_loss) == losses(source, loss_only) == [("FID003", ERROR, None)]


def test_a_tracked_deletion_still_counts_as_kept(docx):
    source = docx("source", p(CLAUSE, *SHORT, LIABILITY))
    deleted = f'<w:p><w:del w:id="5" {REV}><w:r><w:delText>{LIABILITY}</w:delText></w:r></w:del></w:p>'
    assert losses(source, docx("edited", p(CLAUSE, *SHORT) + deleted)) == []


def test_a_requested_accept_can_be_declared(docx):
    source = docx("source", away(CLAUSE) + p(*LONG) + here(CLAUSE))
    edited = docx("edited", p(*LONG, CLAUSE))
    # The body no longer has the comments and notes of the base file in either copy.
    gate = ("check", str(edited), "--against", str(source), "--introduced", "--no-config", "--json")
    refused = run_cli(*gate)
    assert refused.returncode == 1
    assert {f["code"] for f in json.loads(refused.stdout)["files"][0]["findings"]
            if f["severity"] == "error"} == {"FID001"}
    assert run_cli(*gate, "--expect", "FID001:tag=moveFromRangeStart,before=1,after=0").returncode == 0
    kept, _ = expect(compare(source, edited), [
        Expectation("FID001", {"tag": "ins"}, reason="another request")])
    assert [f.code for f in kept if f.severity is ERROR] == ["FID001", "EXP001"]


def test_a_move_accepted_in_a_header_is_counted_there(base_docx, tmp_path):
    xml = read_part(base_docx, HEADER)
    start, end = xml.index("<w:p"), xml.index("</w:hdr>")

    def make(name, body):
        return repack(base_docx, tmp_path / name, {HEADER: (xml[:start] + body + xml[end:]).encode()})
    source = make("source.docx", away(CLAUSE) + p("Draft 7") + here(CLAUSE))
    found = {f.code: f for f in compare(source, make("edited.docx", p("Draft 7", CLAUSE)))}
    assert found["FID008"].severity is ERROR
    assert found["FID008"].extra["tag"] == "moveFromRangeStart"
    assert not [f for f in compare(source, source)]
