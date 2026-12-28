"""A reworded header, footer or note warns; one that is gone is an error.

Through 0.15.0 FID005-FID007 gave both the same ERROR, so changing "Draft 7"
to "Draft 8" in a header failed CI like deleting the header did, while the
same edit in the body was information (FID014). An untracked rewording is now
a warning when at least half of the source's words are still there, words were
not merely taken out, and every pending revision survived. A comment is
someone else's words: rewording one stays an error.
"""
from __future__ import annotations

import json
from collections import Counter

import pytest

from conftest import ROOT, needs_evidence, read_part, repack, run_cli
from ooxml_integrity import ERROR, Expectation, Policy, compare, expect
from ooxml_integrity import fidelity
from ooxml_integrity.fidelity import W, _StoryView, _story_losses, _text_fact, _unmatched
from ooxml_integrity.policy import apply_baseline, make_baseline
from ooxml_integrity.xmlutil import fromstring
from test_header_footer_fidelity import _make, _story as story

FOOTNOTES = "word/footnotes.xml"
HEADER = "word/header1.xml"
HEADER_RUN = "<w:r><w:t>Reference Agreement - Draft 7</w:t></w:r>"
NOTE_RUN = ('<w:r><w:t xml:space="preserve"> Measured across the reference corpus, '
            'Q2 2026.</w:t></w:r>')
REV = 'w:author="Benchmark Editor" w:date="2026-09-30T10:00:00Z"'
S2 = ROOT / "evidence" / "review-history-benchmark" / "sources" / "word-review.docx"
RULES = {HEADER: ("FID007", HEADER_RUN), FOOTNOTES: ("FID005", NOTE_RUN)}


def _run(text: str, tag: str = "t") -> str:
    return f'<w:r><w:{tag} xml:space="preserve">{text}</w:{tag}></w:r>'


def _ins(text: str) -> str:
    return f'<w:ins w:id="902" {REV}>{_run(text)}</w:ins>'


def _del(text: str) -> str:
    return f'<w:del w:id="901" {REV}>{_run(text, "delText")}</w:del>'


def _edit(base, path, part, new, old=None):
    old = old or RULES[part][1]
    xml = read_part(base, part)
    assert xml.count(old) == 1, old
    return repack(base, path, {part: xml.replace(old, new).encode()})


def _story(findings, code):
    return [(f.severity.value, f.extra["change"]) for f in findings if f.code == code]


@pytest.mark.parametrize(("part", "new", "expected"), [
    (HEADER, _run("Reference Agreement - Draft 8"), ("warn", "changed")),
    (HEADER, _run("Reference Agreement - Draft 7 (final)"), ("warn", "changed")),
    (HEADER, _run("Reference Agreement: Draft 7"), ("warn", "changed")),
    # Two of the four words are left, and two new ones stand in for the rest.
    (HEADER, _run("Reference Agreement, final version"), ("warn", "changed")),
    (HEADER, _run("Reference copy"), ("error", "missing")),
    (HEADER, _run("Template header"), ("error", "missing")),
    # Words taken out untracked are lost, however many are left.
    (HEADER, _run("Reference Agreement - Draft"), ("error", "missing")),
    (HEADER, "", ("error", "missing")),
    # The insertion is tracked, the removal of "7" is not: rejecting the
    # revision does not bring it back.
    (HEADER, _run("Reference Agreement - Draft ") + _ins("8"), ("error", "missing")),
    # A tracked deletion keeps its words; only "Agreement" changed untracked.
    (HEADER, _run("Reference Contract - ") + _del("Draft 7"), ("warn", "changed")),
    (FOOTNOTES, _run(" Measured across the reference corpus, Q3 2026."), ("warn", "changed")),
    (FOOTNOTES, _run(" See the pricing schedule."), ("error", "missing")),
    (FOOTNOTES, _run(" Measured across the reference corpus."), ("error", "missing")),
    (FOOTNOTES, "", ("error", "missing")),
])
def test_severity_follows_what_is_left_of_the_text(base_docx, tmp_path, part, new, expected):
    findings = compare(base_docx, _edit(base_docx, tmp_path / "edited.docx", part, new))
    assert _story(findings, RULES[part][0]) == [expected]


def test_a_story_no_section_shows_any_more_is_an_error(base_docx, tmp_path):
    """The header part stays in the package; the section stops using it."""
    document = read_part(base_docx, "word/document.xml")
    start = document.index("<w:headerReference")
    end = document.index("/>", start) + 2
    edited = repack(base_docx, tmp_path / "edited.docx",
                    {"word/document.xml": (document[:start] + document[end:]).encode()})
    assert _story(compare(base_docx, edited), "FID007") == [("error", "missing")]


@pytest.mark.parametrize("new", [
    # A word was reworded, and the reviewer's pending words lost the space at their end.
    _run(" Measured across the reference corpora, ") + _ins("not the pilot,") + _run("Q2 2026."),
    # Words were only taken out.
    _run(" Measured across the reference corpus, ") + _ins("not the pilot, "),
    # The note is there and says something else.
    _run(" See the pricing schedule."),
    "",
], ids=["space", "words", "other text", "empty"])
def test_a_note_that_lost_something_is_not_called_gone(base_docx, tmp_path, new):
    pending = _run(" Measured across the reference corpus, ") + _ins("not the pilot, ") + _run("Q2 2026.")
    source = _edit(base_docx, tmp_path / "source.docx", FOOTNOTES, pending)
    found, = [f for f in compare(source, _edit(base_docx, tmp_path / "edited.docx", FOOTNOTES, new))
              if f.code == "FID005"]
    assert (found.severity, found.extra["change"]) == (ERROR, "missing")
    assert found.message.startswith(
        "a source footnote is missing from the edited file or lost text or a pending revision. "
        'Its text in the source was: "Measured across the reference corpus, not the pilot, Q2 2..."')


def test_a_lost_comment_is_still_called_gone(base_docx, tmp_path):
    old = "Confirm this figure against the source table before circulation."
    found, = [f for f in compare(base_docx, _edit(
        base_docx, tmp_path / "edited.docx", "word/comments.xml", "Checked.", old)) if f.code == "FID004"]
    assert found.message.startswith("a comment present in the source is gone from the edited file")


def test_a_reworded_comment_stays_an_error(base_docx, tmp_path):
    old = "Confirm this figure against the source table before circulation."
    edited = _edit(base_docx, tmp_path / "edited.docx", "word/comments.xml",
                   old.replace("source", "target"), old)
    found, = [f for f in compare(base_docx, edited) if f.code == "FID004"]
    assert found.severity is ERROR
    assert "change" not in found.extra


@needs_evidence
def test_a_rewording_beside_a_kept_pending_revision_warns(tmp_path):
    """Dropping or re-dating that revision is an error (test_tracked_story_edits.py)."""
    old = "Consulting Services Agreement - Draft "
    edited = _edit(S2, tmp_path / "edited.docx", HEADER,
                   old.replace("Consulting", "Consultancy"), old)
    assert _story(compare(S2, edited), "FID007") == [("warn", "changed")]


def _slots(*texts):
    texts = [("header", "default", text) for text in texts]
    return _StoryView([(t, t, None) for t in texts], Counter(), {t: HEADER for t in texts})


@pytest.mark.parametrize(("edited", "expected"), [
    (("Draft 8", "Draft 8"), [("warn", 2)]),
    # One slot is reworded and the other shows nothing: the loss decides.
    (("Draft 8", ""), [("error", 2)]),
    (("Draft 7", "Draft 8"), [("warn", 1)]),
])
def test_every_lost_occurrence_must_be_reworded_to_warn(edited, expected):
    found = _story_losses(_slots("Draft 7", "Draft 7"), _slots(*edited))
    assert [(f.severity.value, f.extra["lost"]) for f in found] == expected


ALPHA, BETA, GAMMA = (f"Client {name} confidential offer" for name in ("Alpha", "Beta", "Gamma"))


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # The section of one client shows the header of another one.
    ((ALPHA, BETA), (BETA, BETA), [(ALPHA, "error")]),
    ((ALPHA, BETA, GAMMA), (BETA, BETA, BETA), [(ALPHA, "error"), (GAMMA, "error")]),
    ((ALPHA, ALPHA, BETA), (ALPHA, BETA, BETA), [(ALPHA, "error")]),
    # A header with new words is a rewording, also beside one that was swapped.
    ((ALPHA, BETA), (ALPHA.replace("offer", "draft"), BETA), [(ALPHA, "warn")]),
    ((ALPHA, BETA), (ALPHA.replace("offer", "draft"), BETA.replace("offer", "draft")),
     [(ALPHA, "warn"), (BETA, "warn")]),
    ((ALPHA, BETA), ("Client Delta confidential offer",) * 2, [(ALPHA, "warn"), (BETA, "warn")]),
    ((ALPHA, BETA, GAMMA), (ALPHA.replace("offer", "draft Alpha"), GAMMA, GAMMA),
     [(ALPHA, "warn"), (BETA, "error")]),
])
def test_another_sections_header_is_no_rewording(source, edited, expected):
    found = _story_losses(_slots(*source), _slots(*edited))
    assert sorted((f.extra["body"], f.severity.value) for f in found) == expected
    assert all(f.extra["change"] == {"warn": "changed", "error": "missing"}[f.severity.value] for f in found)


def test_a_section_with_another_sections_header_fails_the_default_gate(base_docx, tmp_path):
    def two_sections(name, first, second, texts=(ALPHA, BETA)):
        return _make(base_docx, tmp_path / name,
                     [[("header", "default", first)], [("header", "default", second)]],
                     {f"rIdH{n}": ("header", f"headerH{n}.xml", story("header", text))
                      for n, text in enumerate(texts, 1)})
    source = two_sections("source.docx", "rIdH1", "rIdH2")
    gate = ("--against", str(source), "--introduced", "--no-config")
    swapped = two_sections("swapped.docx", "rIdH2", "rIdH2")
    assert run_cli("check", str(swapped), *gate).returncode == 1
    reworded = two_sections("reworded.docx", "rIdH1", "rIdH2", (ALPHA.replace("offer", "draft"), BETA))
    assert run_cli("check", str(reworded), *gate).returncode == 0


def test_a_note_can_be_reworded_to_what_another_one_says():
    # one note is not shown in place of another one, as a header is
    assert _reworded(["See Smith 2019, page 4", "See Smith 2019, page 5"],
                     ["See Smith 2019, page 5", "See Smith 2019, page 5"])[1] == {"See Smith 2019, page 4": 1}


def _notes(*texts):
    return [_text_fact(fromstring(
        f'<w:footnote xmlns:w="{W[1:-1]}"><w:p>{_run(t)}</w:p></w:footnote>'.encode()))
        for t in texts]


def _reworded(source, edited):
    out = Counter()
    lost = _unmatched(_notes(*source), _notes(*edited), reworded=out)
    return dict(lost), dict(out)


def test_one_edited_note_accounts_for_one_source_note():
    # Both source notes resemble the edited one. The closer takes it.
    assert _reworded(["See Smith 2019, page 4", "See Smith 2019, page 5, note 2"],
                     ["See Smith 2019, page 6, note 2"]) == (
        {"See Smith 2019, page 4": 1, "See Smith 2019, page 5, note 2": 1},
        {"See Smith 2019, page 5, note 2": 1})


def test_a_kept_note_cannot_stand_in_for_a_removed_one():
    assert _reworded(["See Smith 2019, page 4", "See Smith 2019, page 5"],
                     ["See Smith 2019, page 5"]) == ({"See Smith 2019, page 4": 1}, {})


def test_scripts_without_spaces_are_compared_by_character():
    assert _reworded(["業務委託契約書 第7版"], ["業務委託契約書 第8版"])[1] == {
        "業務委託契約書 第7版": 1}
    assert _reworded(["業務委託契約書 第7版"], ["請求書"])[1] == {}


def test_a_wholesale_rewrite_past_the_limit_stays_a_loss(monkeypatch):
    source, edited = ["alpha beta 1", "gamma delta 1"], ["alpha beta 2", "gamma delta 2"]
    assert len(_reworded(source, edited)[1]) == 2
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_PAIRS", 3)
    lost, reworded = _reworded(source, edited)
    assert (len(lost), reworded) == (2, {})


def test_the_default_gate_passes_a_rewording_and_warn_blocks_it(base_docx, tmp_path):
    edited = _edit(base_docx, tmp_path / "edited.docx", HEADER,
                   _run("Reference Agreement - Draft 8"))
    args = ("check", str(edited), "--against", str(base_docx), "--no-config", "--json")
    result = run_cli(*args)
    assert result.returncode == 0
    findings = json.loads(result.stdout)["files"][0]["findings"]
    # The new text is in FID014, next to the warning.
    assert {(f["code"], f["severity"]) for f in findings} == {("FID007", "warn"), ("FID014", "info")}
    assert run_cli(*args, "--fail-on", "warn").returncode == 1


def test_an_expectation_accepts_either_severity_and_can_name_the_change(base_docx, tmp_path):
    slot = {"story_kind": "header", "variant": "default"}
    reworded = compare(base_docx, _edit(base_docx, tmp_path / "reworded.docx", HEADER,
                                        _run("Reference Agreement - Draft 8")))
    emptied = compare(base_docx, _edit(base_docx, tmp_path / "emptied.docx", HEADER, ""))

    def codes(findings, match):
        kept, _ = expect(findings, [Expectation("FID007", match, reason="new draft number")])
        return {f.code for f in kept} & {"FID007", "EXP001"}

    assert codes(reworded, slot) == codes(emptied, slot) == set()
    assert codes(reworded, {**slot, "change": "changed"}) == set()
    assert codes(emptied, {**slot, "change": "changed"}) == {"FID007", "EXP001"}


def test_an_accepted_rewording_does_not_hide_a_later_loss(base_docx, tmp_path):
    def found(name, new):
        return [f for f in compare(base_docx, _edit(base_docx, tmp_path / name, HEADER, new))
                if f.code == "FID007"]

    reworded = found("reworded.docx", _run("Reference Agreement - Draft 8"))
    emptied = found("emptied.docx", "")
    allowance = make_baseline({"edited.docx": reworded})["findings"]
    assert apply_baseline("edited.docx", reworded, allowance)[0] == []
    assert apply_baseline("edited.docx", emptied, allowance)[0] == emptied
    assert Policy(severity={"FID007": "error"}).apply("edited.docx", reworded)[0][0].severity is ERROR
