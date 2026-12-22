"""A rewording may change what a reader sees, never what a reviewer proposed.

FID005-FID007 warn about an untracked rewording and fail on a loss. Three
things decide which it is, and each once let a loss through as a warning:

- the text a reader sees. Words of an old deletion are not in it, so they
  cannot stand in for visible words that are gone;
- the pending revisions beside it. Their characters are compared, not counted;
- which edited note stands for which source note. That must not depend on the
  order of the notes in the part.
"""
from __future__ import annotations

import itertools
import random
from collections import Counter

import pytest

from conftest import ROOT, needs_evidence, read_part, repack
from ooxml_integrity import ERROR, INFO, WARN, Expectation, compare, expect, verify
from ooxml_integrity import fidelity
from ooxml_integrity.fidelity import W, _count_reworded, _text_fact, _unmatched
from ooxml_integrity.policy import apply_baseline, fingerprint, make_baseline
from ooxml_integrity.xmlutil import fromstring

RELATIONSHIPS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
HEADER_RUN = "<w:r><w:t>Reference Agreement - Draft 7</w:t></w:r>"
#: story -> (part, code)
STORIES = {"header": ("word/header1.xml", "FID007"),
           "footnote": ("word/footnotes.xml", "FID005"),
           "endnote": ("word/endnotes.xml", "FID006")}
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def run(text, tag="t"):
    return f'<w:r><w:{tag} xml:space="preserve">{text}</w:{tag}></w:r>'


def revision(kind, text, number=901, author="Reviewer", date="2026-09-30T10:00:00Z"):
    body = run(text, "delText" if kind == "del" else "t") if text is not None else ""
    return f'<w:{kind} w:id="{number}" w:author="{author}" w:date="{date}">{body}</w:{kind}>'


def ins(text, **kwargs):
    return revision("ins", text, **kwargs)


def deleted(text, **kwargs):
    return revision("del", text, **kwargs)


def package(base, path, story, *items):
    """The sample contract with one header, or with exactly these notes."""
    part, _ = STORIES[story]
    if story == "header":
        header, = items
        xml = read_part(base, part)
        assert xml.count(HEADER_RUN) == 1
        return repack(base, path, {part: xml.replace(HEADER_RUN, header).encode()})
    notes = "".join(f'<w:{story} w:id="{n}"><w:p><w:r><w:{story}Ref/></w:r>{item}</w:p></w:{story}>'
                    for n, item in enumerate(items, 1))
    edits = {part: f'<w:{story}s xmlns:w="{W[1:-1]}">{notes}</w:{story}s>'.encode()}
    if story == "endnote":
        edits[RELATIONSHIPS] = read_part(base, RELATIONSHIPS).replace(
            "</Relationships>",
            '<Relationship Id="rIdEnd" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/endnotes" Target="endnotes.xml"/></Relationships>').encode()
        edits[TYPES] = read_part(base, TYPES).replace(
            "</Types>", '<Override PartName="/word/endnotes.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.wordprocessingml.endnotes+xml"/></Types>').encode()
    return repack(base, path, edits)


@pytest.fixture
def compared(base_docx, tmp_path):
    def outcome(story, before, after):
        """The story's own findings as (severity, change)."""
        source = package(base_docx, tmp_path / "source.docx", story, before)
        edited = package(base_docx, tmp_path / "edited.docx", story, after)
        return [(f.severity.value, f.extra["change"]) for f in compare(source, edited)
                if f.code == STORIES[story][1]]
    return outcome


MISSING, CHANGED = [("error", "missing")], [("warn", "changed")]
every_story = pytest.mark.parametrize("story", sorted(STORIES))


# --- what a reader sees -------------------------------------------------------------

@every_story
@pytest.mark.parametrize("kind", ["del", "moveFrom"])
def test_old_deleted_words_do_not_stand_in_for_visible_ones(compared, story, kind):
    hidden = revision(kind, "ity agreement")
    # Glued together, both sides hold the word "agreement". A reader sees
    # "Confidential" before and nothing after.
    assert compared(story, run("Confidential") + hidden, hidden) == MISSING
    many = revision(kind, "one two three four five six")
    assert compared(story, run("Fee EUR 12,000") + many, run("Void") + many) == MISSING


@every_story
def test_a_rewording_beside_an_old_deletion_warns(compared, story):
    old = deleted("under the previous agreement")
    assert compared(story, run("Fee payable in March ") + old,
                    run("Fee payable in April ") + old) == CHANGED


@every_story
def test_a_tracked_deletion_of_all_the_text_can_be_rejected(compared, story):
    old = deleted("ity agreement")
    new = deleted("Confidential", number=950, author="Editor", date="2026-12-01T00:00:00Z")
    assert compared(story, run("Confidential") + old, new + old) == []
    # One word was also changed untracked. Rejecting the deletion restores the rest.
    reworded = deleted("Fee payable in April", number=950, author="Editor", date="2026-12-01T00:00:00Z")
    assert compared(story, run("Fee payable in March") + old, reworded + old) == CHANGED


@every_story
def test_text_an_edit_added_as_tracked_does_not_hide_an_untracked_loss(compared, story):
    new = dict(number=950, author="Editor", date="2026-12-01T00:00:00Z")
    assert compared(story, run("Fee payable in March"),
                    run("Fee ") + ins("payable in April", **new)) == MISSING


# --- what a reviewer proposed -------------------------------------------------------

BEFORE = run("Payment of the ") + ins("milestone fee 40", number=11) + run(" is due in ") + (
    deleted("March 31", number=12)) + run("April")


def edited(insertion=None, deletion=None, start="Payment of a "):
    """BEFORE with "the" reworded untracked, and perhaps a revision replaced."""
    return run(start) + (insertion if insertion is not None else ins("milestone fee 40", number=11)) + (
        run(" is due in ")) + (deletion if deletion is not None else deleted("March 31", number=12)) + run("April")


@every_story
@pytest.mark.parametrize("change", [
    # The same characters under the same author and date, cut differently.
    edited(),
    edited(ins("milestone fee 40", number=77), deleted("March 31", number=78)),
    edited(ins("milestone", number=11) + ins(" fee 40", number=12)),
    edited(revision("ins", None).replace("></w:ins>", f">{run('mile')}{run('stone fee ')}{run('40')}</w:ins>")),
    edited(deletion=deleted("March ", number=12) + deleted("31", number=13)),
    # A run of whitespace is one space, as in every text rule.
    edited(ins("milestone  fee 40", number=11)),
    # New text in the middle of the insertion, with every proposed character kept.
    edited(ins("milestone ", number=11) + run("or final ") + ins("fee 40", number=12)),
    # Another reviewer's tracked change on top can be rejected.
    edited(ins("milestone fee 40", number=11) + ins(" gross", number=90, author="Editor")),
    edited(deletion=deleted("March 31", number=12) + deleted("April", number=90, author="Editor")).replace(
        run("April"), "", 1),
], ids=["same", "renumbered", "two-insertions", "three-runs", "two-deletions", "reflowed",
        "text-inside", "new-insertion", "new-deletion"])
def test_a_rewording_beside_kept_revisions_warns(compared, story, change):
    assert compared(story, BEFORE, change) == CHANGED


@every_story
@pytest.mark.parametrize("change", [
    edited(ins("milestone fee 90", number=11)),
    edited(ins("milestone fee 04", number=11)),
    edited(ins("milestonefee 40", number=11)),
    edited(ins("milestone fee 400", number=11)),
    edited(ins("milestone fee", number=11)),
    edited(ins("milestone fee 40", number=11, author="Editor")),
    edited(ins("milestone fee 40", number=11, date="2026-10-01T00:00:00Z")),
    edited(run("milestone fee 40")),
    edited(""),
    edited(deletion=deleted("March 13", number=12)),
    edited(deletion=deleted("March31", number=12)),
    edited(deletion=ins("March 31", number=12)),
    edited(deletion=run("March 31")),
    edited(deletion=""),
], ids=["digit", "order", "space", "longer", "shorter", "author", "date", "accepted", "removed",
        "deleted-digits", "deleted-space", "kind", "restored", "history-dropped"])
def test_a_rewording_that_changes_a_pending_revision_is_an_error(compared, story, change):
    assert compared(story, BEFORE, change) == MISSING


@every_story
def test_characters_cannot_move_between_two_revisions_of_one_author(compared, story):
    before = run("From ") + ins("12", number=1) + run(" to ") + ins("3", number=2) + run(" days of notice")
    moved = run("From ") + ins("1", number=1) + run(" to ") + ins("23", number=2) + run(" days of warning")
    kept = run("From ") + ins("12", number=1) + run(" to ") + ins("3", number=2) + run(" days of warning")
    joined = run("From ") + ins("12", number=1) + ins("3", number=2) + run(" full days of notice")
    assert compared(story, before, moved) == MISSING
    assert compared(story, before, kept) == CHANGED
    assert compared(story, before, joined) == CHANGED  # only the text between them went


@every_story
def test_a_changed_revision_fails_even_when_the_rewording_was_expected(base_docx, tmp_path, story):
    code = STORIES[story][1]
    source = package(base_docx, tmp_path / "source.docx", story, BEFORE)
    output = package(base_docx, tmp_path / "edited.docx", story, edited(ins("milestone fee 90")))
    allowed = Expectation(code, {"change": "changed"}, reason="the wording may change")
    kept, _ = expect(compare(source, output), [allowed])
    assert [f.severity for f in kept if f.code == code] == [ERROR]
    assert [f.code for f in kept if f.code == "EXP001"] == ["EXP001"]


@pytest.mark.parametrize(("before", "after", "covered"), [
    # The visible text is the same. Rejecting the deletion restores another date.
    ("March 31", "March 13", "5 of 7"), ("3", "8", "0 of 1"), ("March 31", "March", "5 of 7"),
])
@every_story
def test_a_deletion_that_now_holds_other_text_is_a_lost_revision(base_docx, tmp_path, story, before, after,
                                                                 covered):
    source, output = (package(base_docx, tmp_path / f"{n}.docx", story, run("Due in April") + deleted(text))
                      for n, text in enumerate((before, after)))
    found, = [f for f in compare(source, output) if f.severity is not INFO]
    assert (found.code, found.severity, found.extra["tag"]) == ("FID018", ERROR, "del")
    assert f"now covers {covered} original" in found.message


@every_story
@pytest.mark.parametrize("after", ["March  31", "March 31, 2026"])
def test_reflowed_or_longer_deletions_keep_the_pending_text(base_docx, tmp_path, story, after):
    source, output = (package(base_docx, tmp_path / f"{n}.docx", story, run("Due in April") + deleted(text))
                      for n, text in enumerate(("March 31", after)))
    assert [f.code for f in compare(source, output) if f.severity is not INFO] == []


@needs_evidence
@pytest.mark.parametrize(("old", "new", "expected"), [
    ("Consulting", "Consultancy", "warn"), ("<w:t>4</w:t>", "<w:t>9</w:t>", "error"),
])
def test_word_authored_review_history(tmp_path, old, new, expected):
    source = ROOT / "evidence/review-history-benchmark/sources/word-review.docx"
    xml = read_part(source, "word/header1.xml")
    assert xml.count(old) == 1
    output = repack(source, tmp_path / "edited.docx", {"word/header1.xml": xml.replace(old, new).encode()})
    assert [f.severity.value for f in compare(source, output) if f.code == "FID007"] == [expected]


# --- which note stands for which ----------------------------------------------------

def note(text):
    return _text_fact(fromstring(f'<w:footnote xmlns:w="{W[1:-1]}"><w:p>{text}</w:p></w:footnote>'.encode()))


def reworded(source, output):
    counts = Counter()
    lost = _unmatched([note(run(t)) for t in source], [note(run(t)) for t in output], reworded=counts)
    return lost, counts


SMITH = ["See Smith 2019 appendix", "See Smith 2019 chapter"]


@pytest.mark.parametrize("source", list(itertools.permutations(SMITH)))
@pytest.mark.parametrize("output", list(itertools.permutations(
    ["See Jones 2024 appendix", "See Smith 2019 revised"])))
def test_both_notes_find_their_edit_in_any_order(source, output):
    lost, counts = reworded(source, output)
    assert counts == lost == Counter(SMITH)


def test_the_gate_does_not_depend_on_the_order_of_the_notes(base_docx, tmp_path):
    output = package(base_docx, tmp_path / "edited.docx", "footnote",
                     run("See Jones 2024 appendix"), run("See Smith 2019 revised"))
    for index, order in enumerate(itertools.permutations(SMITH)):
        source = package(base_docx, tmp_path / f"{index}.docx", "footnote", *map(run, order))
        report = verify(output, against=source)
        assert [f.severity for f in report.findings if f.code == "FID005"] == [WARN, WARN]
        assert report.exit_code == 0


def test_the_note_that_kept_more_of_its_text_gets_the_only_edit():
    source = ["See Smith 2019 page 4", "See Smith 2019 page 5 note 2", "See Smith 2019"]
    for order in itertools.permutations(source):
        lost, counts = reworded(order, ["See Smith 2019 page 6 note 2"])
        assert lost == Counter(source)
        assert counts == Counter(["See Smith 2019 page 5 note 2"])


def test_random_notes_reach_the_largest_assignment_in_any_order():
    rng = random.Random(192)
    words = ["fee", "due", "tax", "net", "day"]
    for _ in range(150):
        source, output = ([note(run(" ".join(rng.choices(words, k=rng.randint(2, 4)))))
                           for _ in range(rng.randint(1, 5))] for _ in range(2))
        pairs = [[fidelity._reworded(fidelity._wording(a), fidelity._wording(b)) is not None
                  for b in output] for a in source]
        short, long = sorted((len(source), len(output)))
        best = max(sum(pairs[i][j] if len(source) <= len(output) else pairs[j][i]
                       for i, j in enumerate(chosen))
                   for chosen in itertools.permutations(range(long), short))
        counts = _count_reworded(source, output)
        assert sum(counts.values()) == best
        for _ in range(3):
            rng.shuffle(source)
            rng.shuffle(output)
            assert _count_reworded(source, output) == counts


def test_an_unclaimed_note_with_the_same_text_is_chosen_by_content():
    """Two edited notes read "Fee due", one of them over other deleted text."""
    source = [note(run("Fee due")), note(run("Old fee is due"))]
    first, second = note(run("Fee due") + deleted("A")), note(run("Fee due") + deleted("B"))
    results = [_unmatched(source, list(order), reworded=Counter())
               for order in itertools.permutations([first, second])]
    assert results[0] == results[1]


def test_the_work_is_bounded_and_past_the_bound_every_note_is_a_loss(monkeypatch):
    source = [note(run("Fee due in March ") + deleted("x" * 50, number=n)) for n in range(3)]
    output = [note(run("Fee due in April ") + deleted("x" * 50, number=n)) for n in range(3)]
    assert sum(_count_reworded(source, output).values()) == 3
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_CHARACTERS", 100)
    assert _count_reworded(source, output) == Counter()
    monkeypatch.undo()
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_PAIRS", 8)
    assert _count_reworded(source, output) == Counter()


# --- expectations, baselines and the backup copy of a text box ----------------------

def box(primary, backup):
    def copy_of(text):
        return f"<w:txbxContent><w:p>{run(text) if text else ''}</w:p></w:txbxContent>"
    return (f'<w:r><mc:AlternateContent {MC}><mc:Choice Requires="w">{copy_of(primary)}</mc:Choice>'
            f"<mc:Fallback>{copy_of(backup)}</mc:Fallback></mc:AlternateContent></w:r>")


def outcomes(base, directory, story, *variants):
    """The findings of the story's own rule for each edited variant of the first."""
    source, *outputs = (package(base, directory / f"{n}.docx", story, v) for n, v in enumerate(variants))
    return [[f for f in compare(source, o) if f.code == STORIES[story][1]] for o in outputs]


@every_story
@pytest.mark.parametrize("backup", [False, True], ids=["shown", "backup"])
def test_an_accepted_rewording_never_hides_a_later_loss(base_docx, tmp_path, story, backup):
    code = STORIES[story][1]
    draft = (lambda text: box("Kept", text)) if backup else run
    (change,), (loss,) = outcomes(base_docx, tmp_path, story, draft("Fee due in March"),
                                  draft("Fee due in April"), draft(""))
    assert (change.extra["change"], loss.extra["change"]) == ("changed", "missing")
    assert (change.severity, loss.severity) == (WARN, WARN if backup else ERROR)
    allowed = Expectation(code, {"change": "changed"}, reason="the date may change")
    assert expect([change], [allowed])[0] == []
    assert loss in expect([loss], [allowed])[0]
    for known, new, hidden in ((change, change, True), (change, loss, False),
                               (loss, loss, True), (loss, change, False)):
        allowance = make_baseline({"doc.docx": [known]})["findings"]
        assert (apply_baseline("doc.docx", [new], allowance)[0] == []) is hidden


@every_story
def test_only_a_lost_backup_copy_has_a_new_baseline_key(base_docx, tmp_path, story):
    """An entry 0.15.0 wrote for a reworded backup still matches it, not a loss."""
    (change,), (loss,) = outcomes(base_docx, tmp_path, story, box("Kept", "Fee due in March"),
                                  box("Kept", "Fee due in April"), box("Kept", ""))
    old = fingerprint("doc.docx", change)
    assert old.endswith("::loss=total::level=warn")
    assert fingerprint("doc.docx", loss) == old + "::change=missing"


def test_a_lost_backup_comment_keeps_its_key(base_docx, tmp_path):
    part, old = "word/comments.xml", "<w:r><w:t>Defined term must match the definitions schedule.</w:t></w:r>"
    xml = read_part(base_docx, part)
    source, output = (repack(base_docx, tmp_path / f"{n}.docx", {part: xml.replace(old, box("Kept", t)).encode()})
                      for n, t in enumerate(("Check the fee", "")))
    found, = [f for f in compare(source, output) if f.code == "FID004"]
    assert "change" not in found.extra
    assert fingerprint("doc.docx", found).endswith("::loss=total::level=warn")


@every_story
def test_a_moved_revision_warns_and_a_reused_stamp_does_not(compared, story):
    """The two limits evidence/docx-rewording-history/README.md names."""
    before = run("Fee due in March ") + ins("net", number=5)
    assert compared(story, before, ins("net", number=5) + run(" Fee due in April")) == CHANGED
    # A second tracked edit under the first one's author and date.
    assert compared(story, before, before + run(" ") + ins("of tax", number=6)) == MISSING
