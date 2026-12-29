"""FID014 is a WARN for a paragraph that is gone from the main text with its
content, and INFO for every other change of a paragraph."""
from __future__ import annotations

import json
import re
from xml.sax.saxutils import escape

import pytest
from conftest import read_part, repack, run_cli

from ooxml_integrity.expect import Expectation, expect
from ooxml_integrity.fidelity import compare
from ooxml_integrity.finding import Severity

HEADING = "Limits and term"
LIABILITY = ("The Supplier's total liability under this Agreement is limited to the fees paid "
             "in the twelve months before the claim arose.")
TERM = "This Agreement runs for three years and renews unless a party gives ninety days' notice."
LAW = "The courts of Ireland decide every dispute that the parties cannot settle by mediation."
#: Enough other text that one clause stays far below the 5% of FID003.
FILLER = [f"Schedule item {n}: the crew inspects pump station {n * 7} and files report R-{n}00 "
          f"with the harbour office before {n % 12 + 1}:30 on working day {n}." for n in range(1, 41)]
SOURCE = [*FILLER[:20], HEADING, LIABILITY, TERM, LAW, *FILLER[20:]]


def run(text, tag="t"):
    return f'<w:r><w:{tag} xml:space="preserve">{escape(text)}</w:{tag}></w:r>'


def tracked(tag, text, number=901):
    kind = "delText" if tag == "del" else "t"
    return (f'<w:{tag} w:id="{number}" w:author="Editor" w:date="2026-01-05T10:00:00Z">'
            f"{run(text, kind)}</w:{tag}>")


@pytest.fixture
def make(base_docx, tmp_path):
    document = read_part(base_docx, "word/document.xml")
    section = re.findall(r"<w:sectPr\b.*?</w:sectPr>", document, re.S)[-1]
    head = document[:document.index("<w:body>")]

    def build(name, paragraphs):
        body = "".join(f"<w:p>{p if p.startswith('<w:') else run(p)}</w:p>" for p in paragraphs)
        return repack(base_docx, tmp_path / f"{name}.docx", {
            "word/document.xml": f"{head}<w:body>{body}{section}</w:body></w:document>".encode()})

    return build


def with_clauses(*clauses):
    return [*FILLER[:20], HEADING, *clauses, *FILLER[20:]]


def changes(source, edited):
    return [f for f in compare(source, edited) if f.code == "FID014"]


def warned(source, edited):
    return [f.extra["before"] for f in changes(source, edited) if f.severity is Severity.WARN]


def test_a_dropped_clause_of_a_long_document_is_a_warning(make):
    source, edited = make("source", SOURCE), make("edited", with_clauses(TERM, LAW))
    findings = compare(source, edited)
    [lost] = [f for f in findings if f.severity is not Severity.INFO]
    assert (lost.code, lost.severity) == ("FID014", Severity.WARN)
    assert (lost.extra["change"], lost.extra["lost"], lost.extra["before"]) == ("removed", True, LIABILITY)
    assert lost.where == "document/p22 (source)"


def test_the_default_gate_passes_and_fail_on_warn_stops(make):
    source, edited = make("source", SOURCE), make("edited", with_clauses(TERM, LAW))
    args = ("check", str(edited), "--against", str(source), "--no-config", "--introduced")
    assert run_cli(*args).returncode == 0
    strict = run_cli(*args, "--fail-on", "warn")
    assert strict.returncode == 1 and "FID014" in strict.stdout


def test_a_requested_removal_can_be_expected(make):
    source, edited = make("source", SOURCE), make("edited", with_clauses(TERM, LAW))
    asked = Expectation("FID014", {"change": "removed", "before": LIABILITY}, reason="asked for")
    kept, matched = expect(compare(source, edited), [asked])
    assert [f.code for f, _ in matched] == ["FID014"]
    assert {f.severity for f in kept} <= {Severity.INFO}


def test_two_dropped_clauses_are_two_warnings(make):
    assert warned(make("source", SOURCE), make("edited", with_clauses(LAW))) == [LIABILITY, TERM]


def test_a_clause_dropped_beside_a_rewritten_one_is_still_a_warning(make):
    rewritten = ("The contract lasts three years. It renews by itself, except where one party "
                 "tells the other ninety days ahead.")
    assert warned(make("source", SOURCE), make("edited", with_clauses(rewritten, LAW))) == [LIABILITY]


@pytest.mark.parametrize("clauses", [
    pytest.param([LAW, LIABILITY, TERM], id="moved"),
    pytest.param([LIABILITY + " " + TERM, LAW], id="joined"),
    pytest.param(["The Supplier's total liability under this Agreement is limited.",
                  "The limit is the fees paid in the twelve months before the claim arose.",
                  TERM, LAW], id="split"),
    pytest.param(["We will never owe you more than what you gave us over the past year.", TERM, LAW],
                 id="rewritten in place"),
    pytest.param(["Liability of the Supplier is capped at twelve months of fees, and the Agreement "
                  "runs for three years with renewal unless ninety days' notice is given.", LAW],
                 id="two merged in other words"),
])
def test_a_clause_that_is_still_there_is_not_a_warning(make, clauses):
    source, edited = make("source", SOURCE), make("edited", with_clauses(*clauses))
    assert warned(source, edited) == []
    assert changes(source, edited), "the change itself stays reported"


def test_a_tracked_deletion_is_not_a_loss(make):
    source = make("source", SOURCE)
    edited = make("edited", with_clauses(tracked("del", LIABILITY), TERM, LAW))
    assert warned(source, edited) == []


def test_a_rejected_insertion_is_left_to_the_revision_rules(make):
    # The text was only proposed. A caller who was asked to reject it declares that once.
    source = make("source", with_clauses(LIABILITY, tracked("ins", TERM), LAW))
    edited = make("edited", with_clauses(LIABILITY, LAW))
    assert "FID001" in {f.code for f in compare(source, edited) if f.severity is Severity.ERROR}
    assert warned(source, edited) == []


def test_a_baseline_entry_for_the_removed_paragraph_accepts_the_warning(make, tmp_path):
    source, edited = make("source", SOURCE), make("edited", with_clauses(TERM, LAW))
    baseline = tmp_path / "baseline.json"
    args = ("check", str(edited), "--against", str(source), "--no-config", "--fail-on", "warn")
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    assert run_cli(*args, "--baseline", str(baseline)).returncode == 0
    more = make("edited", with_clauses(LAW))
    again = run_cli("check", str(more), *args[2:], "--baseline", str(baseline))
    assert again.returncode == 1 and "ninety days" in again.stdout


def test_a_baselined_move_does_not_accept_the_loss_of_the_same_clause(make, tmp_path):
    source = make("source", SOURCE)
    edited = make("edited", [*with_clauses(TERM, LAW), LIABILITY])
    [moved] = [f for f in changes(source, edited) if f.extra["change"] == "removed"]
    assert (moved.severity, moved.extra["before"]) == (Severity.INFO, LIABILITY)
    baseline = tmp_path / "baseline.json"
    args = ("check", str(edited), "--against", str(source), "--no-config")
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    assert LIABILITY not in baseline.read_text(encoding="utf-8")
    control = run_cli(*args, "--baseline", str(baseline), "--fail-on", "info")
    assert control.returncode == 0

    make("edited", with_clauses(TERM, LAW))
    result = run_cli(*args, "--baseline", str(baseline), "--fail-on", "warn", "--json")
    assert result.returncode == 1
    [lost] = json.loads(result.stdout)["files"][0]["findings"]
    assert (lost["code"], lost["severity"], lost["where"]) == ("FID014", "warn", moved.where)
    assert lost["extra"]["lost"] is True and lost["extra"]["before"] == LIABILITY


def test_a_short_paragraph_stays_information(make):
    source = make("source", SOURCE)
    edited = make("edited", [p for p in SOURCE if p != HEADING])
    [removed] = changes(source, edited)
    assert (removed.severity, removed.extra["before"]) == (Severity.INFO, HEADING)
    assert "lost" not in removed.extra


def test_a_repeated_paragraph_that_still_stands_elsewhere_is_not_lost(make):
    source = make("source", [*SOURCE, LIABILITY])
    assert warned(source, make("edited", [*with_clauses(TERM, LAW), LIABILITY])) == []


def test_a_loss_that_fid003_reports_is_not_counted_twice(make):
    source, edited = make("source", SOURCE), make("edited", SOURCE[:25])
    findings = compare(source, edited)
    assert "FID003" in {f.code for f in findings if f.severity is Severity.ERROR}
    assert warned(source, edited) == []


def test_an_unchanged_document_and_one_with_an_added_clause_are_quiet(make):
    source = make("source", SOURCE)
    assert changes(source, make("same", SOURCE)) == []
    added = with_clauses(LIABILITY, TERM, LAW, "Neither party may assign this Agreement to a third party.")
    assert warned(source, make("added", added)) == []
