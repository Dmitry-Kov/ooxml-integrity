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
import re
from collections import Counter
from typing import NamedTuple

import pytest

from conftest import ROOT, needs_evidence, read_part, repack
from ooxml_integrity import ERROR, INFO, WARN, Expectation, compare, expect, verify
from ooxml_integrity import fidelity, revision_borders
from ooxml_integrity.fidelity import W, _text_fact, _unmatched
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


BOX = ('<w:r><w:pict><v:shape xmlns:v="urn:schemas-microsoft-com:vml" style="width:200pt;height:40pt"><v:textbox>'
       "<w:txbxContent><w:p>{}</w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>")


def three(between, after, authors="ABC", words=("Net ", "fee ", "due ")):
    a, b, c = (ins(word, number=n, author=author) for n, (word, author) in enumerate(zip(words, authors), 11))
    return a + between + b + after + c + run("in May")


@every_story
@pytest.mark.parametrize("authors", ["ABC", "AAA", "ABA", "AAB"])
def test_text_may_move_between_whole_revisions(compared, story, authors):
    """Every insertion is the same. Only the words beside them changed."""
    before = three(run("service "), "", authors)
    assert compared(story, before, three("", run("is "), authors)) == CHANGED
    assert compared(story, before, three(run("consulting "), "", authors)) == CHANGED
    assert compared(story, before, three("", run("is "), authors, ("Net ", "pay ", "due "))) == MISSING
    # One character of "fee " is now in the first insertion. Between two insertions
    # of one reviewer that touch, the border says nothing: accepting or rejecting
    # them gives the same text.
    assert compared(story, before, three("", run("is "), authors, ("Net f", "ee ", "due "))) == (
        CHANGED if authors[0] == authors[1] else MISSING)


@every_story
@pytest.mark.parametrize("gap", ["", " "])
def test_words_in_a_text_box_are_not_glued_to_the_text_around_it(compared, story, gap):
    old = deleted("previous version")
    for history in ("", old):
        before = run("March" + gap) + BOX.format(run("Invoice")) + history
        assert compared(story, before, before.replace("March", "April")) == CHANGED
        assert compared(story, before, before.replace("Invoice", "Receipt")) == CHANGED
        assert compared(story, before, before.replace("March", "April").replace("Invoice", "Receipt")) == MISSING
    # The revision may stand in the box, too.
    inside = run("March") + BOX.format(run("Invoice ") + old)
    assert compared(story, inside, inside.replace("March", "April")) == CHANGED
    assert compared(story, inside, inside.replace("March", "April").replace("previous", "earlier")) == MISSING


# Pieces of a text with pending revisions: deletions of A and B, an insertion of A.
NOW, HERE, ON = deleted("now ", number=1, author="A"), run("here"), deleted(" on", number=2, author="B")
RIGHT = ins("right ", number=3, author="A")
SPACE = ins(" ", number=3, author="A")


def of(author, revision_xml):
    return revision_xml.replace('w:author="B"', f'w:author="{author}"')


#: name -> (before, after without a space or with it elsewhere, whether a reviewer gets the same words back)
SPACES = {
    "of-one-deletion": (NOW + HERE + ON, NOW.replace("now ", "now") + HERE + ON, False),
    "of-the-other-deletion": (NOW + HERE + ON, NOW + HERE + ON.replace(" on", "on"), False),
    "of-one-deletion-one-author": (NOW + HERE + of("A", ON), NOW.replace("now ", "now") + HERE + of("A", ON), False),
    "from-one-deletion-to-the-other": (NOW + HERE + deleted("on", number=2, author="A"),
                                       NOW.replace("now ", "now") + HERE + of("A", ON), False),
    "beside-a-deletion": (deleted("now", number=1) + run(" here"), deleted("now", number=1) + run("here"), False),
    "out-of-a-deletion": (NOW + HERE, NOW.replace("now ", "now") + run(" here"), True),
    "into-a-deletion": (deleted("now", number=1) + run(" here"), deleted("now ", number=1) + run("here"), True),
    "doubled-in-a-deletion": (NOW + HERE, NOW.replace("now ", "now  ") + HERE, True),
    "before-an-insertion": (run("now ") + RIGHT + HERE, run("now") + RIGHT.replace("right ", " right ") + HERE, False),
    "after-an-insertion": (run("now ") + RIGHT + HERE, run("now ") + RIGHT.replace("right ", "right") + run(" here"), True),
    # The insertion stays as it is, and the ordinary space beside it goes.
    "beside-an-inserted-space": (run("now ") + SPACE + HERE, run("now") + SPACE + HERE, False),
    "after-an-inserted-space": (run("now") + SPACE + run(" here"), run("now") + SPACE + HERE, False),
    "beside-an-insertion-with-its-own": (run("now ") + RIGHT.replace("right ", " right ") + HERE,
                                         run("now") + RIGHT.replace("right ", " right ") + HERE, False),
    "one-of-two-beside-an-inserted-space": (run("now ") + SPACE + run(" here"), run("now ") + SPACE + HERE, True),
}


@every_story
@pytest.mark.parametrize("name", SPACES)
def test_a_reworded_day_does_not_excuse_a_lost_space(base_docx, tmp_path, compared, story, name):
    """The same change is an error (FID018) when nothing was reworded."""
    before, after, same = SPACES[name]
    start, tuesday, friday = run("Report "), run(" as agreed on Tuesday"), run(" as agreed on Friday")
    assert compared(story, start + before + tuesday, start + before + friday) == CHANGED
    assert compared(story, start + before + tuesday, start + after + friday) == (CHANGED if same else MISSING)
    found, = histories(base_docx, tmp_path, story, start + before + tuesday, start + after + tuesday)
    assert {(f.code, f.severity, f.extra["revision"]) for f in found} == (
        set() if same else {("FID018", ERROR, "altered")})


@every_story
def test_a_lost_space_is_an_error_beside_a_reworded_word(compared, story):
    end = run(" as agreed on Tuesday")
    assert compared(story, run("Report ") + NOW + HERE + ON + end,
                    run("Report ") + NOW.replace("now ", "now") + run("there") + ON + end) == MISSING
    # Rejecting the insertion gave "now here" and gives "thenhere".
    assert compared(story, run("now ") + RIGHT + HERE + end,
                    run("then") + RIGHT.replace("right ", " right ") + HERE + end) == MISSING


@every_story
def test_an_ordinary_space_counts_beside_a_reworded_word_too(compared, story):
    end = run(" as agreed on Tuesday")
    # Accepting everything still shows two words, and rejecting it "thenhere".
    assert compared(story, run("now ") + SPACE + HERE + end, run("then") + SPACE + HERE + end) == MISSING
    assert compared(story, run("now ") + SPACE + HERE + end, run("then ") + SPACE + HERE + end) == CHANGED
    lost = deleted("now", number=1)
    assert compared(story, run("Report ") + lost + run(" here") + end, run("Report ") + lost + run("there") + end) == MISSING
    # Punctuation keeps words apart.
    assert compared(story, run("Report ") + lost + run(" here") + end, run("Report ") + lost + run(", there") + end) == CHANGED


SENTENCES = ("The goods are ", "The invoices are ", "The receipts are ")


def spaced(kind, at, day="Tuesday", split=False, number=5):
    """Three sentences. In one of them the space of "now here" is a pending revision."""
    space = revision(kind, " ", number=number, author="A")
    out = ""
    for n, start in enumerate(SENTENCES):
        middle = space if n == at else run(" ") if kind == "ins" else ""
        out += run(start + "now") + middle + (run("he") + run("re. ") if split else run("here. "))
    return out + run("Report for " + day + ".")


@every_story
@pytest.mark.parametrize("kind", ["ins", "del"])
def test_a_pending_space_that_went_to_another_sentence(base_docx, tmp_path, compared, story, kind):
    """Another sentence then reads "nowhere" when the revisions are rejected."""
    assert compared(story, spaced(kind, 0), spaced(kind, 0, "Friday")) == CHANGED
    for at in (1, 2):
        assert compared(story, spaced(kind, 0), spaced(kind, at, "Friday")) == MISSING
    first, second, split = histories(base_docx, tmp_path, story, spaced(kind, 0), spaced(kind, 1), spaced(kind, 2),
                                     spaced(kind, 1, split=True, number=77))
    assert {(f.code, f.severity) for found in (first, second, split) for f in found} == {("FID018", ERROR)}
    for known, new, hidden in ((first, first, True), (first, split, True), (first, second, False), (second, first, False)):
        allowance = make_baseline({"edited.docx": known})["findings"]
        assert (apply_baseline("edited.docx", new, allowance)[0] == []) is hidden


@every_story
def test_the_place_of_a_space_counts_beside_the_words_of_its_reviewer(base_docx, tmp_path, story):
    more = run(" About ") + ins("net", number=8, author="A") + run(" fees.")
    first, second = histories(base_docx, tmp_path, story, *(spaced("ins", at) + more for at in range(3)))
    assert len({fingerprint("edited.docx", f) for f in first + second}) == 2


@every_story
@pytest.mark.parametrize("kind", ["ins", "del"])
@pytest.mark.parametrize("authors", ["AA", "AB"])
def test_a_word_taken_from_between_two_pending_spaces(compared, story, kind, authors):
    one, two = (revision(kind, " ", number=n, author=author) for n, author in enumerate(authors, 5))
    end = run("due as of the agreed Tuesday.")
    before = run("Invoice ") + one + run("amount ") + two + end
    friday = [text.replace("Tuesday", "Friday") for text in (
        before, before.replace("amount", "payment"), run("Invoice ") + one + two + end)]
    assert [compared(story, before, text) for text in friday] == [CHANGED] * 3
    # Without the ordinary spaces rejecting insertions gives "Invoicedue". A
    # reader sees that a deleted space is all there was.
    joined = run("Invoice") + one + two + end
    assert compared(story, before, joined.replace("Tuesday", "Friday")) == (MISSING if kind == "ins" else CHANGED)


@every_story
def test_two_deleted_numbers_do_not_become_one(compared, story):
    """Nobody sees it before the deletions are rejected."""
    one, two, end = deleted("12", number=1), deleted("3", number=2), run(" full days of notice")
    before = run("From ") + one + run(" to ") + two + run(" days of notice")
    assert compared(story, before, run("From ") + one + two + end) == MISSING
    assert compared(story, before, run("From ") + one + run(" ") + two + end) == CHANGED


def beside(name, before, after, control):
    end = run(" before the deadline specified in the agreement")
    return pytest.param(*(text + end for text in (before, after, control)), id=name)


ORIGINAL, FINAL = deleted("original", number=3, author="A"), ins(" final ", number=3, author="A")


@every_story
@pytest.mark.parametrize(("before", "after", "control"), [
    # A new word typed onto deleted text. Accepting shows two words, rejecting one.
    beside("after-a-deletion", run("Review the ") + ORIGINAL + run(" contract"),
           run("Review the ") + ORIGINAL + run("sales contract"), run("Review the ") + ORIGINAL + run(" sales contract")),
    beside("before-a-deletion", run("Review the ") + ORIGINAL + run(" contract"),
           run("Review the signed") + ORIGINAL + run(" contract"), run("Review the signed ") + ORIGINAL + run(" contract")),
    beside("into-a-deletion", run("Review the ") + deleted("first draft") + run(" contract"),
           run("Review the ") + deleted("first") + run("signed") + deleted(" draft", number=9) + run(" contract"),
           run("Review the ") + deleted("first") + run(" signed") + deleted(" draft", number=9) + run(" contract")),
    beside("at-the-start", deleted("Draft", number=3) + run(" of the sales contract"),
           run("Final") + deleted("Draft", number=3) + run(" of the lease contract"),
           run("Final ") + deleted("Draft", number=3) + run(" of the lease contract")),
    # Both words around a revision are new, and what it separates goes with one of them.
    beside("both-words-of-an-insertion", run("Approve the ") + FINAL + run("invoice"),
           run("Approve our") + FINAL + run("estimate"), run("Approve our ") + FINAL + run("estimate")),
    beside("both-words-of-a-space", run("Confirm the payment ") + SPACE + run("date"),
           run("Confirm the") + SPACE + run("invoice"), run("Confirm the ") + SPACE + run("invoice")),
    beside("both-words-of-a-deletion", run("Review the ") + ORIGINAL + run(" contract"),
           run("Review our") + ORIGINAL + run(" lease"), run("Review our ") + ORIGINAL + run(" lease")),
])
def test_new_words_beside_a_revision_stand_apart_from_it(compared, story, before, after, control):
    assert compared(story, before, after) == MISSING
    assert compared(story, before, control) == CHANGED
    # How the ordinary text is divided into runs says nothing.
    cut = "</w:t></w:r>" + '<w:r><w:t xml:space="preserve">'
    for text, expected in ((after, MISSING), (control, CHANGED)):
        assert compared(story, before, text.replace("the deadline", "the" + cut + " deadline").replace(
            "Review ", "Rev" + cut + "iew ").replace("Approve ", "Approve" + cut + " ")) == expected


@every_story
@pytest.mark.parametrize("pending", [SPACE, FINAL, deleted(" ", number=3)], ids=["space", "insertion", "deleted-space"])
@pytest.mark.parametrize(("before", "after"), [
    (("net", "charges"), ("the", "network fees")), (("a", "deposit"), ("the", "annual fee")),
    (("invoice", "total"), ("the", "invoices")), (("the", "net"), ("cabinet", "price")), (("send", "fee"), ("coffee", "now")),
], ids=["net-network", "a-annual", "invoice-invoices", "cabinet-net", "coffee-fee"])
def test_a_word_inside_a_new_one_on_the_other_side_is_not_that_word(compared, story, pending, before, after):
    """ "net [space] charges" became "the [space] network fees". The space stayed between
    two words, and "net" was not joined to "work"."""
    def text(words, gap):
        return run(f"Please review {words[0]}{gap}") + pending + run(f"{words[1]} before the deadline specified in the agreement")

    source, same = text(before, " "), text(after, " ")
    assert compared(story, source, same) == CHANGED
    cut = "</w:t></w:r>" + '<w:r><w:t xml:space="preserve">'
    for word in after[1].split()[0], after[0]:
        assert compared(story, source, same.replace(word, word[:2] + cut + word[2:])) == CHANGED
    # Without the ordinary space rejecting the insertion joins them. A deleted one comes back.
    assert compared(story, source, text(after, "")) == (CHANGED if "w:del " in pending else MISSING)


def test_words_that_begin_or_end_alike_are_told_apart_by_what_a_reader_gets():
    """Both words around a revision are replaced, often by one that holds an old one."""
    words = ["net", "network", "cabinet", "a", "annual", "visa", "invoice", "invoices", "fee", "coffee", "the", "other"]
    known = {*words, "final", *"please send before the deadline of the agreement".split()}
    rng = random.Random(1946)
    seen = Counter()
    for _ in range(6_000):
        kind, text = rng.choice(("ins", "del")), rng.choice((" ", " final ", "final ", "final", " final"))
        old, new = rng.sample(words, 2), rng.sample(words, 2)
        if old == new:
            continue
        gaps = {"final": (" ", " "), " final": ("", " ")}.get(text, (" ", ""))
        kept = gaps if rng.random() < 0.5 else ("", gaps[1])
        before, after = ([("p", "", f"please send {one}{left}"), (kind, "A", text),
                          ("p", "", f"{right}{two} before the deadline of the agreement")]
                         for (one, two), (left, right) in ((old, gaps), (new, kept)))
        accepted, rejected = (not known.issuperset("".join(
            part for sort, _, part in after if sort == "p" or (sort == "ins") is not rejecting).split())
            for rejecting in (False, True))
        hidden = rejected and not accepted
        assert _reads_as_reworded(before, after) is not hidden, (before, after)
        seen[hidden] += 1
    assert seen[True] > 500 < seen[False]


def _lone_spaces(rng, words):
    """A text in which only spaces are pending, and the same one with other words around
    them: (before, after, whether a pending space is gone, whether an ordinary one is that
    stood beside a pending insertion)."""
    count = rng.randint(1, 5)
    old = [(rng.choice(words) + rng.choice(("", "", " ")), rng.choice(("ins", "ins", "del")), rng.choice("AAB"))
           for _ in range(count)]
    gone = rng.randrange(count) if rng.random() < 0.4 else None
    before, after, lost = [], [], False
    for n, (word, kind, author) in enumerate(old):
        before += [("p", "", word), (kind, author, " ")]
        chance = rng.random()
        new = rng.choice(words) + word[len(word.strip()):] if chance < 0.4 else word.strip() if chance < 0.5 else word
        after.append(("p", "", new))
        if n != gone:
            after.append((kind, author, " "))
            lost = lost or kind == "ins" and word != word.strip() and new == new.strip()
    last = rng.choice(words)
    before.append(("p", "", f"{last} on Tuesday"))
    after.append(("p", "", f"{rng.choice((last, rng.choice(words)))} on Friday"))
    return before, _one_text_between_revisions(after), gone is not None, lost


def test_a_pending_space_that_is_gone_is_never_taken_for_two_that_met():
    """Both words around it can be new, and other spaces of the same author stand near."""
    rng = random.Random(1961)
    seen = Counter()
    for _ in range(8_000):
        before, after, gone, lost = _lone_spaces(rng, "fee feepaid net network a annual the paid date update".split())
        if gone or lost:
            assert _spaces_changed(before, after), (before, after)
        seen[gone, lost] += 1
    assert min(seen[True, False], seen[False, True]) > 200


def test_pending_spaces_that_all_stay_between_new_words_are_no_change():
    rng = random.Random(1962)
    names = (f"{first}{second}" for first in itertools.count(10) for second in "xyz")
    seen = 0
    for _ in range(3_000):
        words = list(itertools.islice(names, 12))
        before, after, gone, _ = _lone_spaces(rng, words)
        # A word stays where it was or is a new one, and the ordinary spaces stay.
        fresh = iter(itertools.islice(names, 12))
        after = [(kind, author, text if kind != "p" or old == text else next(fresh) + old[len(old.split()[0]):])
                 for (kind, author, text), (_, _, old) in zip(after, before)] if not gone else before
        assert not _spaces_changed(before, after), (before, after)
        seen += before != after
    assert seen > 1_000


@every_story
@pytest.mark.parametrize("side", ["before", "behind"])
@pytest.mark.parametrize("other", [
    dict(author="A"), dict(author="B"), dict(author="A", date="2026-09-30T10:00:01Z"),
], ids=["one-author", "other-author", "other-second"])
def test_a_space_of_another_insertion_does_not_stand_in_for_one_that_is_gone(compared, story, side, other):
    """ "any", a pending space, "one", a pending " listed". The word is replaced and the
    first space is gone. The one before "listed" was there all the time."""
    def text(word, space=SPACE, renumber=0, split=False):
        pieces = [" listed"] if side == "behind" else ["listed "]
        if split:
            pieces = [" ", "listed"] if side == "behind" else ["listed", " "]
        listed = "".join(ins(piece, number=20 + n + renumber, **other) for n, piece in enumerate(pieces))
        middle = space + run(word) + listed if side == "behind" else listed + run(word) + space
        return run("You may choose any") + middle + run("in the table before the closing date")

    before = text("one")
    for changes in ({}, dict(renumber=50), dict(split=True)):
        assert compared(story, before, text("item", **changes)) == CHANGED
        assert compared(story, before, text("item", space="", **changes)) == MISSING
        assert compared(story, before, text("one", space="", **changes)) == MISSING


@pytest.mark.parametrize(("after", "changed"), [
    ([("ins", "A", " "), ("p", "", "item"), ("ins", "A", " listed")], False),
    ([("p", "", "item"), ("ins", "A", " listed")], True),
    ([("p", "", " item"), ("ins", "A", " listed")], True),
    ([("ins", "A", " "), ("p", "", "item"), ("ins", "A", " "), ("p", "", "new "), ("ins", "A", "listed")], False),
    # The space of the other one is ordinary text now.
    ([("ins", "A", " "), ("p", "", "item "), ("ins", "A", "listed")], False),
    ([("p", "", "item "), ("ins", "A", "listed")], True),
    # The word between them is taken out: both came together, or one of them is gone.
    ([("ins", "A", "  listed")], False),
    ([("ins", "A", " "), ("p", "", " "), ("ins", "A", "listed")], False),
    ([("ins", "A", " listed")], True),
], ids=["kept", "gone", "ordinary-instead", "typed-inside", "theirs-ordinary", "gone-theirs-ordinary", "met",
        "met-theirs-ordinary", "one-of-two"])
def test_the_spaces_a_revision_already_had_are_told_from_the_one_that_is_gone(after, changed):
    before = [("p", "", "choose any"), ("ins", "A", " "), ("p", "", "one"), ("ins", "A", " listed"), ("p", "", " on Tuesday")]
    whole = _one_text_between_revisions([before[0], *after, ("p", "", " on Friday")])
    assert _spaces_changed(before, whole) is changed


def _spaces_beside_words(rng, words):
    """Pending spaces, alone or at the edges of pending words, most of one author:
    (before, after, whether one that stood alone is gone)."""
    before, names = [], iter("PQRST")
    for _ in range(rng.randint(1, 4)):
        text = rng.choice((" ", " ", " {}", "{} ", " {} ", "{}")).format(next(names))
        before += [("p", "", next(words) + rng.choice(("", "", " "))),
                   (rng.choice(("ins", "ins", "del")), rng.choice("AAAB"), text)]
    before.append(("p", "", next(words) + " on Tuesday"))
    alone = [n for n, (kind, _, text) in enumerate(before) if kind != "p" and text == " "]
    gone = rng.choice(alone) if alone and rng.random() < 0.5 else None
    after = [(kind, author, text.replace(text.split()[0], next(words), 1) if kind == "p" and rng.random() < 0.5 else text)
             for n, (kind, author, text) in enumerate(before) if n != gone]
    after[-1] = "p", "", after[-1][2].replace("Tuesday", "Friday")
    return before, _one_text_between_revisions(after), gone is not None


def test_pending_spaces_beside_pending_words_are_counted_one_by_one():
    rng = random.Random(1972)
    seen = Counter()
    for index in range(8_000):
        few = "fee feepaid net network a annual the paid date update".split()
        words = iter(lambda: rng.choice(few), None) if index % 2 else (f"{n}x" for n in itertools.count(10))
        before, after, gone = _spaces_beside_words(rng, words)
        if gone:
            assert _spaces_changed(before, after), (before, after)
        elif not index % 2:  # no word is found again on the other side of a space
            assert not _spaces_changed(before, after), (before, after)
        seen[gone] += 1
    assert min(seen.values()) > 1_000


@every_story
@pytest.mark.parametrize("other", [dict(author="A"), dict(author="B")], ids=["one-author", "other-author"])
@pytest.mark.parametrize("width", [1, 2, 3])
def test_a_wide_space_that_was_there_does_not_stand_in_for_one_that_is_gone(compared, story, width, other):
    """ "any", a pending space, "one.", pending spaces. The word is replaced and the first
    space is gone. Behind the stop there are as many as before, in one insertion or two."""
    def text(word, space=SPACE, behind=True, split=False):
        parts = [" "] * width if split else [" " * width]
        stop = "".join(ins(part, number=30 + n, **other) for n, part in enumerate(parts))
        middle = space + run(f"{word}.") + stop if behind else stop + run(f"{word}.") + space
        return run("You may choose any") + middle + run("Please confirm the selection")

    for behind in (True, False):
        before = text("one", behind=behind)
        for split in (False, True):
            assert compared(story, before, text("item", behind=behind, split=split)) == CHANGED
            assert compared(story, before, text("item", space="", behind=behind, split=split)) == MISSING


@every_story
@pytest.mark.parametrize("other", [dict(author="A"), dict(author="B")], ids=["one-author", "other-author"])
def test_a_space_can_leave_an_insertion_while_the_word_beside_it_is_replaced(compared, story, other):
    """ "any one listed" becomes "another  listed". Both spaces are there. The one of
    "listed" is ordinary text beside it now, with or without a new word on the other side."""
    before = run("You may choose any") + SPACE + run("one") + ins(" listed", number=20, **other) + run(" for Tuesday")
    end = run(" for Friday")
    for word in ("any", "another"):
        start = run(f"You may choose {word}")
        for middle in (SPACE + run(" ") + ins("listed", number=20, **other), SPACE + ins(" listed", number=20, **other)):
            assert compared(story, before, start + middle + end) == CHANGED
        # The one that stood alone is gone. Of one author, one of two is as well.
        assert compared(story, before, start + ins(" listed", number=20, **other) + end) == MISSING
        if other["author"] == "A":
            assert compared(story, before, start + SPACE + ins("listed", number=20, **other) + end) == MISSING


@pytest.mark.parametrize(("before", "after", "changed"), [
    # A typed space is not the one that "listed" had: that one still stands beside it.
    ("any[ ]one[ listed]", "any item [ listed]", True),
    ("any[ ]one[ listed]", "any [ listed]", True),
    ("any[ ]one[ listed]", "another[ ] [listed]", False),
    ("any[ ]one[ listed]", "another [listed]", True),
    # There was an ordinary space beside it before. Then one of three is gone.
    ("any[ ]one [ listed]", "another[ ] [listed]", True),
    ("any[ ]one [ listed]", "another[ ]  [listed]", False),
    # The same on the other side.
    ("[listed ]one[ ]any", "[listed] [ ]another", False),
    ("[listed ]one[ ]any", "[listed ] item any", True),
    ("[listed ]one[ ]any", "[listed ] another", True),
    ("[listed ]one[ ]any", "[listed] another", True),
    # Between two words of one insertion the space is counted once.
    ("any[ ]one[ listed]two[more last]", "any item[ listed]two[more] [last]", True),
    # Three come together, and one of them is gone or not.
    ("any[ ]one[  ]two[ ]three", "any[    ]three", False),
    ("any[ ]one[  ]two[ ]three", "any[   ]three", True),
    ("any[ ]one[  ]two[ ]three", "any[  ]three", True),
    # One is narrower now. It is still there.
    ("any[   ]one[ ]two", "any[ ]item[ ]two", False),
    ("any[   ]one[ ]two", "anyitem[ ]two", True),
], ids=lambda value: value if isinstance(value, str) else "gone" if value else "kept")
def test_whitespace_is_counted_where_it_stands(before, after, changed):
    def pieces(text, day):
        return [("ins", "A", part[1:-1]) if part[0] == "[" else ("p", "", part)
                for part in re.findall(r"\[[^]]*\]|[^[]+", f"choose {text} on {day}")]

    assert _spaces_changed(pieces(before, "Tuesday"), pieces(after, "Friday")) is changed


@pytest.mark.parametrize("kind", ["ins", "del"])
@pytest.mark.parametrize("words", [("item.", "Kindly", "check"), ("item.", "Please", "check"), ("one.", "Kindly", "confirm")],
                         ids=["all-replaced", "one-stayed", "two-stayed"])
def test_a_row_of_pending_spaces_is_counted_by_order_and_width(kind, words):
    """Each stays between the same two others. What one place has more after all moved up
    by one is no room for the space that is gone, whatever the widths are."""
    def text(words, widths, day, gone=None):
        out = [("p", "", "You may choose any")]
        for n, (width, word) in enumerate(zip(widths, [*words, f"your selection by {day}"])):
            out += [(kind, "A", " " * width)] * (n != gone) + [("p", "", word)]
        return _one_text_between_revisions(out)

    for widths in itertools.product((1, 2, 3), repeat=4):
        before = text(("one.", "Please", "confirm"), widths, "Tuesday")
        assert not _spaces_changed(before, text(words, widths, "Friday")), widths
        for gone in range(4):
            assert _spaces_changed(before, text(words, widths, "Friday", gone)), (widths, gone)


@every_story
@pytest.mark.parametrize("author", ["A", "B"], ids=["one-author", "other-author"])
@pytest.mark.parametrize("split", [False, True], ids=["whole", "split"])
def test_two_wide_spaces_do_not_stand_in_for_a_third_one(compared, story, split, author):
    """The first of three is gone. The two others stand where they stood. In a header the
    number of insertions tells as well, unless one of the others is two now."""
    def text(noun, word, first=SPACE, split=False):
        stop = "".join(ins(part, number=40 + n, author=author) for n, part in enumerate("  " if split else ["  "]))
        return (run("You may choose any") + first + run(f"{noun}.") + stop + run(word) +
                ins(" ", number=50, author="A") + run("confirm your selection before the deadline"))

    before = text("one", "Please")
    for word in ("Please", "Kindly"):
        assert compared(story, before, text("item", word, split=split)) == CHANGED
        assert compared(story, before, text("item", word, first="", split=split)) == MISSING


@pytest.mark.parametrize(("before", "after", "changed"), [
    # Two met and a third one is narrower. Each is still between the same others.
    ("any[   ]one[ ]two[ ]three", "some[  ]item[  ]four", False),
    ("any[   ]one[ ]two[ ]three", "some[  ]item[ ]four", True),
    # All the whitespace between two words that stayed is there, in other places.
    ("any[  ]one[  ]two[ ]three", "some[   ]item[  ]four", False),
    ("any[  ]one[  ]two[ ]three", "some[  ]item[  ]four", True),
    # What one place behind "where" has more, the next one has less.
    ("any[ ]one[ ]where[  ]two[  ]three[ ]four", "someitem[ ]where[   ]six[  ]four", True),
    ("any[ ]one[ ]where[  ]two[  ]three[ ]four", "some[  ]where[   ]six[  ]four", False),
    # "letter" and "partner" share letters, and no space went past them.
    ("name[ ]unit [ ]letter[  ]premium", "partner[ ]product [  ]payment", True),
    ("name[ ]unit [ ]letter[  ]premium", "partner[ ]product [ ]item[  ]payment", False),
], ids=["met-and-narrower", "one-gone", "other-places", "narrower-and-gone", "another-stretch", "another-stretch-kept",
        "letters", "letters-kept"])
def test_a_space_is_looked_for_between_the_words_around_it(before, after, changed):
    def pieces(text, day):
        return [("ins", "A", part[1:-1]) if part[0] == "[" else ("p", "", part)
                for part in re.findall(r"\[[^]]*\]|[^[]+", f"{text} on {day}")]

    assert _spaces_changed(pieces(before, "Tuesday"), pieces(after, "Friday")) is changed


def _wide_spaces_beside_words(rng, words):
    """Pending spaces of several widths, most of one author, alone or beside a pending
    word: (before, after, whether one that stood alone is gone, whether two met)."""
    before, names = [], iter("PQRST")
    for _ in range(rng.randint(1, 4)):
        space = " " * rng.choice((1, 1, 2, 3))
        text = rng.choice((space, space, space, space + "{}", "{}" + space, "{}")).format(next(names))
        before += [("p", "", next(words) + rng.choice(("", "", " ", "."))),
                   (rng.choice(("ins", "ins", "ins", "del")), rng.choice("AAAB"), text)]
    before.append(("p", "", f"{next(words)} on Tuesday"))
    alone = [n for n, (kind, _, text) in enumerate(before) if kind != "p" and not text.strip()]
    gone = rng.choice(alone) if alone and rng.random() < 0.5 else None
    between = [n for n in range(2, len(before) - 1, 2) if gone not in (n - 1, n + 1)]
    met = rng.choice(between) if between and rng.random() < 0.3 else None
    after = []
    for n, (kind, author, text) in enumerate(before):
        if n in (gone, met):
            continue
        if kind == "p" and rng.random() < 0.5:
            text = text.replace(text.split()[0].strip("."), next(words), 1)
        if n in alone and len(text) > 1 and rng.random() < 0.5:  # as two insertions
            after.append((kind, author, text[1:]))
            text = " "
        after.append((kind, author, text))
    after[-1] = "p", "", after[-1][2].replace("Tuesday", "Friday")
    return before, _one_text_between_revisions(after), gone is not None, met is not None


def test_wide_pending_spaces_are_counted_one_by_one():
    rng = random.Random(1981)
    seen = Counter()
    for index in range(6_000):
        few = "fee paid network annual the date update any item another".split()
        words = iter(lambda: rng.choice(few), None) if index % 2 else (f"{n}x" for n in itertools.count(10))
        before, after, gone, met = _wide_spaces_beside_words(rng, words)
        if gone:
            assert _spaces_changed(before, after), (before, after)
        elif not index % 2 and not met:  # no word is found again on the other side of a space
            assert not _spaces_changed(before, after), (before, after)
        seen[gone, met] += 1
    assert min(seen.values()) > 200


def test_two_pending_spaces_can_still_meet():
    """The word between them is taken out, and both are left in one place."""
    for kind in ("ins", "del"):
        before = [("p", "", "now "), (kind, "A", " "), ("p", "", "very "), (kind, "A", " "), ("p", "", "here on Tuesday")]
        met = [before[0], (kind, "A", "  "), ("p", "", "here on Friday")]
        assert not _spaces_changed(before, met)
        assert _spaces_changed(before, [met[0], (kind, "A", " "), met[2]])


def test_many_spaces_of_one_revision_are_not_read_again_for_each(monkeypatch):
    """3,200 of them took 185 milliseconds: each looked at all the others."""
    reads = []

    class Places(list):
        def __iter__(self):
            reads.append(len(self))
            return super().__iter__()

        def __getitem__(self, index):
            found = super().__getitem__(index)
            reads.append(len(found) if isinstance(index, slice) else 1)
            return found

    held = revision_borders._held_spaces
    monkeypatch.setattr(revision_borders, "_held_spaces", lambda text, alone: {
        holders: Places(places) for holders, places in held(text, alone).items()})
    count = 500
    before = [piece for _ in range(count) for piece in (("p", "", "fee"), ("ins", "A", " "))]
    assert not _spaces_changed([*before, ("p", "", "paid on Tuesday")], [*before, ("p", "", "paid on Friday")])
    assert _spaces_changed([*before, ("p", "", "paid on Tuesday")], [*before[:-1], ("p", "", "paid on Friday")])
    assert count < sum(reads) < 200 * count  # and a million when each looks at all


@pytest.mark.parametrize("count", [1, 2, 3, 20])
@pytest.mark.parametrize("gap", ["", " "], ids=["joined", "apart"])
def test_a_pending_space_that_is_gone_is_missed_among_equal_words(count, gap):
    """The word before it is the same in many places, and now the beginning of another one."""
    before = [piece for _ in range(count) for piece in (("p", "", "fee"), ("ins", "A", " "))]
    assert _spaces_changed([*before, ("p", "", "paid on Tuesday")], [*before[:-1], ("p", "", f"{gap}paid on Friday")])
    assert not _spaces_changed([*before, ("p", "", "paid on Tuesday")], [*before, ("p", "", "paid on Friday")])


@every_story
def test_a_new_word_the_reader_sees_joined_is_part_of_the_rewording(compared, story):
    """Typed onto an insertion or into it, it shows without rejecting anything."""
    end = run(" before the deadline specified in the agreement")
    before = run("Approve the ") + ins("final", number=3) + run(" invoice") + end
    assert compared(story, before, run("Approve the ") + ins("final", number=3) + run("sales invoice") + end) == CHANGED
    assert compared(story, before, run("Approve the ") + ins("fin", number=3) + run("x") + ins("al", number=4) + (
        run(" invoice")) + end) == CHANGED


@every_story
def test_a_space_the_reader_sees_go_is_part_of_the_rewording(compared, story):
    """ "report here on" reads "report hereon" with or without the deletion."""
    old, end = deleted("now", number=1), run("on the agreed Tuesday")
    assert compared(story, run("Report here ") + old + end, run("Report here") + old + end) == CHANGED


@every_story
def test_a_revision_of_nothing_but_a_space_is_kept_or_lost(base_docx, tmp_path, story):
    """Two revisions of one reviewer. The one that holds a space is accepted or dropped."""
    fee = run("the ") + ins("net", number=6, author="A") + run(" fee on ")
    lost = {"inserted": (run("now") + ins(" ", number=5, author="A") + run("here "), run("now here ")),
            "deleted": (run("now") + deleted(" ", number=5, author="A") + run("here ") + deleted("x", number=7, author="A"),
                        run("nowhere ") + deleted("x", number=7, author="A"))}
    for before, after in lost.values():
        source, output = (text + fee + run("Tuesday") for text in (before, after))
        found, = histories(base_docx, tmp_path, story, source, output)
        assert "FID018" in {f.code for f in found} and {f.severity for f in found} == {ERROR}
        reworded_too = [output.replace("Tuesday", "Friday"), source.replace("Tuesday", "Friday")]
        damaged, whole = histories(base_docx, tmp_path, story, source, *reworded_too)
        assert ERROR in {f.severity for f in damaged} and {f.severity for f in whole} == {WARN}


@every_story
def test_several_changes_in_one_text_are_judged_together(compared, story):
    """Two separate places of one text, each with a harmless change of its own."""
    first, second = ins("12", number=1), ins("3", number=2)
    before = run("Within ") + first + run(" or ") + second + run(" days, not ") + deleted("45", number=3) + run("60 days")
    joined = run("Within ") + first + second + run(" days, not ") + deleted("4", number=3) + run("or ") + (
        deleted("5", number=4)) + run("60 days")
    assert compared(story, before, joined) == CHANGED
    assert compared(story, before, joined.replace(second, ins("4", number=2))) == MISSING


@every_story
def test_a_changed_revision_fails_even_when_the_rewording_was_expected(base_docx, tmp_path, story):
    code = STORIES[story][1]
    source = package(base_docx, tmp_path / "source.docx", story, BEFORE)
    output = package(base_docx, tmp_path / "edited.docx", story, edited(ins("milestone fee 90")))
    allowed = Expectation(code, {"change": "changed"}, reason="the wording may change")
    kept, _ = expect(compare(source, output), [allowed])
    assert [f.severity for f in kept if f.code == code] == [ERROR]
    assert [f.code for f in kept if f.code == "EXP001"] == ["EXP001"]


# --- a revision changed while the visible text stayed the same (FID018) -------------

def histories(base, directory, story, *texts):
    """FID018 findings of each text against the first."""
    source, *outputs = (package(base, directory / f"{n}.docx", story, text) for n, text in enumerate(texts))
    return [[f for f in compare(source, output) if f.severity is not INFO] for output in outputs]


def fee(text):
    return run("Fee due ") + (deleted(text, number=904) if text else "") + run(" May")


@pytest.mark.parametrize(("before", "after", "state", "said"), [
    ("1234", "", "gone", "now covers 0 of 4 original"),
    ("1234", "123", "shortened", "now covers 3 of 4 original"),
    ("1234", "24", "shortened", "now covers 2 of 4 original"),
    ("March 31", "March", "shortened", "now covers 5 of 7 original"),
    ("1234", "9235", "altered", "2 of 4 original non-space characters are left in order"),
    ("1234", "xyzw", "altered", "0 of 4 original non-space characters are left in order"),
    ("1234", "xyz", "altered", "0 of 4 original non-space characters are left in order"),
    ("1234", "1x34567", "altered", "3 of 4 original non-space characters are left in order"),
    ("March 31", "March 13", "altered", "6 of 7 original non-space characters are left in order"),
    ("now here", "nowhere", "altered", "its characters moved, or the spaces between them changed"),
])
@every_story
def test_a_changed_deletion_is_described_by_what_is_left(base_docx, tmp_path, story, before, after, state, said):
    (found,), = histories(base_docx, tmp_path, story, fee(before), fee(after))
    if (story, state) == ("header", "gone"):  # reported as a lost construct there
        assert (found.code, found.severity) == ("FID008", ERROR)
        return
    assert (found.code, found.severity, found.extra["tag"], found.extra["revision"]) == ("FID018", ERROR, "del", state)
    assert said in found.message
    left = int(said.split(" of ")[0].split()[-1]) if " of " in said else found.extra["in_source"]
    assert found.extra["in_source"] - found.extra["lost"] == left


@every_story
def test_no_accepted_change_of_a_revision_hides_a_different_one(base_docx, tmp_path, story):
    texts = ["", "123", "12", "9235", "xyzw", "xyz", "12 34"]
    findings = [found for found, in histories(base_docx, tmp_path, story, fee("1234"), *map(fee, texts))]
    for known, new in itertools.product(range(len(texts)), repeat=2):
        allowance = make_baseline({"edited.docx": [findings[known]]})["findings"]
        hidden = not apply_baseline("edited.docx", [findings[new]], allowance)[0]
        assert hidden is (known == new), (texts[known], texts[new])


@every_story
def test_no_accepted_order_or_space_hides_another(base_docx, tmp_path, story):
    a, b, c = (deleted(f"{word} ", number=n, author=author) for n, (word, author) in enumerate(
        (("good", "A"), ("very", "B"), ("old", "C")), 1))
    orders = [run("The ") + "".join(order) + run("offer") for order in itertools.permutations((a, b, c))]
    # Rejecting gives "old fees are", "oldfees are", "old feesare" and "oldfeesare".
    spaces = [run("The old") + deleted(text) + run("are due") for text in (" fees ", "fees ", " fees", "fees")]
    for texts in (orders, spaces):
        keys = [frozenset(fingerprint("edited.docx", f) for f in found)
                for found in histories(base_docx, tmp_path, story, *texts)]
        for known, new in itertools.permutations(keys, 2):
            assert known and not new <= known


def test_an_accepted_replacement_does_not_pass_the_gate_for_the_whole_loss(base_docx, tmp_path):
    source, replaced, gone = (package(base_docx, tmp_path / f"{n}.docx", "footnote", fee(text))
                              for n, text in enumerate(("1234", "9235", "")))
    allowance = make_baseline({"edited.docx": list(compare(source, replaced))})["findings"]
    known, later = (verify(path.read_bytes(), against=source, label="edited.docx", baseline=dict(allowance),
                           coverage=False) for path in (replaced, gone))
    # The sample's text also refers to a second note, which these files leave out.
    assert [f.code for f in known.findings if f.severity is ERROR] == ["FTN001"]
    assert [f.code for f in later.findings if f.severity is ERROR] == ["FTN001", "FID018"]


def test_a_complete_loss_keeps_the_key_of_the_last_release(base_docx, tmp_path):
    """The key 0.15.0 writes for the same two files. A shorter revision has another one:
    0.15.0 counted the characters, so losing "4" of "1234" also accepted losing "1"."""
    gone, shorter = (histories(base_docx, tmp_path, "footnote", fee("1234"), fee(text))[0][0] for text in ("", "123"))
    prefix = "edited.docx::FID018::word/footnotes.xml::where=footnotes::item-sha256="
    assert fingerprint("edited.docx", gone) == (
        prefix + "0974c69c6edd3825251a88d98b36e61f9114df1d836057b40f13d462203abaac")
    assert fingerprint("edited.docx", shorter) != (
        prefix + "48ee09bf6ab184680db9818bad8f3a22b49d9ff47eddd118070a89d664599f06")


def border(insertion, before=" ", after=""):
    """ "now right here" with an insertion that holds "right" and perhaps more."""
    return run("now" + before) + ins(insertion, number=5) + (run(after) if after else "")


#: What a reviewer gets back differs: "now", "now here" with one space or two, "nowhere".
CUTS = {"whole": border("right here"), "shorter": border("right ", after="here"),
        "fused": border(" right ", before="", after="here"), "apart": border("right", after=" here")}


@every_story
def test_no_accepted_cut_of_an_insertion_hides_two_words_run_together(base_docx, tmp_path, story):
    whole, shorter, fused, apart = CUTS.values()
    (one,), (two,), (three,) = histories(base_docx, tmp_path, story, whole, shorter, fused, apart)
    assert [f.extra["revision"] for f in (one, two, three)] == ["shortened"] * 3
    for known, new, hidden in ((one, one, True), (one, two, False), (two, one, False), (two, two, True),
                               (one, three, True)):  # one space or two: the same words
        allowance = make_baseline({"edited.docx": [known]})["findings"]
        assert (apply_baseline("edited.docx", [new], allowance)[0] == []) is hidden
    # And from the shorter one, each change is judged by what it gives back.
    (fusing,), same = histories(base_docx, tmp_path, story, shorter, fused, apart)
    assert (fusing.code, fusing.severity, fusing.extra["tag"], fusing.extra["revision"]) == (
        "FID018", ERROR, "ins", "altered")
    assert same == []


@every_story
def test_only_the_insertion_that_took_the_space_is_named(base_docx, tmp_path, story):
    def text(first, second, between=" "):
        return run("now" + between) + ins(first, number=5, author="A") + ins(second, number=6, author="B") + run("here")

    found, = histories(base_docx, tmp_path, story, text("a ", "b "), text(" a ", "b ", between=""))
    assert [(f.code, f.extra["author"], f.extra["tag"]) for f in found] == [("FID018", "A", "ins")]
    # A lost space is also seen when another insertion was shortened.
    more = run(" at the ") + ins("net fee", number=7, author="C")
    less = run(" at the ") + ins("net", number=7, author="C") + run(" fee")
    found, = histories(base_docx, tmp_path, story, text("a ", "b ") + more, text(" a ", "b ", between="") + less)
    assert sorted((f.extra["author"], f.extra["revision"]) for f in found) == [("A", "altered"), ("C", "shortened")]


@every_story
def test_a_lost_space_is_seen_beside_another_changed_revision(base_docx, tmp_path, story):
    def text(first, second):
        return run("The old") + deleted(first, number=1, author="A") + run(" are ") + (
            deleted(second, number=2, author="B")) + run("due")

    found, = histories(base_docx, tmp_path, story, text(" fees", "not "), text("fees", "now "))
    assert sorted((f.extra["author"], f.extra["revision"]) for f in found) == [("A", "altered"), ("B", "altered")]


@pytest.mark.parametrize("change", ["revisions", "borders"])
def test_what_a_baseline_accepts_means_the_same_to_a_reviewer(change):
    """Two random changes of one text. If accepting the first leaves nothing of the second, they are alike."""
    rng = random.Random(1813)
    rewritten = _rewritten if change == "revisions" else _borders_moved

    def keys(source, output):
        return Counter(fingerprint("edited.docx", loss.finding("body", "part", "story"))
                       for loss in fidelity._altered_revisions(source[0], source[2], output[2]))

    hidden = 0
    for _ in range(8000):
        before = _pieces(rng)
        source = _note_of(before)
        one, two = (rewritten(rng, before) for _ in range(2))
        if source[2] is None or len({_decided(pieces, ()) for pieces in (before, one, two)}) > 1:
            continue
        accepted, later = keys(source, _note_of(one)), keys(source, _note_of(two))
        if not later or later != accepted:
            continue
        hidden += 1
        reviewers = sorted({piece[:2] for piece in before + one + two if piece[0] != "p"})
        if change == "borders":  # no revision is gone here
            assert _decided(one, reviewers) == _decided(two, reviewers), (before, one, two)
        # Whitespace is all that may differ: a deletion that is gone has the key of 0.15.0.
        assert _decided(one, reviewers).replace(" ", "") == _decided(two, reviewers).replace(" ", ""), (before, one, two)
    assert hidden > 50


PLACES = run("From ") + deleted("12", number=1) + run(" to ") + deleted("3", number=2) + run(" days")


@pytest.mark.parametrize("text", [
    run("From ") + deleted("1", number=1) + run(" to ") + deleted("23", number=2) + run(" days"),
    run("From ") + deleted("123", number=1) + run(" to days"),
    run("From ") + deleted("3", number=1) + run(" to ") + deleted("12", number=2) + run(" days"),
    run("From to ") + deleted("12", number=1) + deleted("3", number=2) + run(" days"),
], ids=["shifted", "joined", "swapped", "moved"])
@every_story
def test_deleted_text_must_stay_where_it_was(base_docx, tmp_path, story, text):
    found, = histories(base_docx, tmp_path, story, PLACES, text)
    altered, = [f for f in found if f.code == "FID018"]
    assert (altered.extra["revision"], altered.extra["author"]) == ("altered", "Reviewer")


@every_story
def test_a_lost_revision_does_not_cover_for_a_changed_one(base_docx, tmp_path, story):
    def text(first, second):
        return run("From ") + first + run(" to ") + second + run(" days")

    one, two = deleted("12", number=1, author="A"), deleted("34", number=2, author="B")
    found, = histories(base_docx, tmp_path, story, text(one, two), text("", deleted("99", number=2, author="B")))
    assert ("B", "altered") in [(f.extra["author"], f.extra["revision"]) for f in found if f.code == "FID018"]
    assert "FID008" in {f.code for f in found} or ("A", "gone") in [
        (f.extra["author"], f.extra["revision"]) for f in found if f.code == "FID018"]


@every_story
def test_deletions_of_two_reviewers_cannot_trade_places(base_docx, tmp_path, story):
    def text(first, second):
        return run("From ") + first + run(" to ") + second + run(" days")

    one, two = deleted("12", number=1, author="A"), deleted("3", number=2, author="B")
    found, = histories(base_docx, tmp_path, story, text(one, two), text(two, one))
    assert sorted((f.code, f.extra["author"], f.extra["revision"]) for f in found) == [
        ("FID018", "A", "altered"), ("FID018", "B", "altered")]


@pytest.mark.parametrize(("before", "after"), [
    # "good" and "very " stand side by side, each deleted by another reviewer.
    (deleted("good ", number=1, author="A") + deleted("very ", number=2, author="B"),
     deleted("very ", number=2, author="B") + deleted("good ", number=1, author="A")),
    # Rejecting the deletion now gives "oldfees" or "feesare".
    (run(" old") + deleted(" fees") + run(" are"), run(" old") + deleted("fees") + run(" are")),
    (run(" old ") + deleted("fees ") + run("are"), run(" old ") + deleted("fees") + run("are")),
], ids=["order", "space-before", "space-after"])
@every_story
def test_neighbours_of_a_deletion_matter_too(base_docx, tmp_path, story, before, after):
    found, = histories(base_docx, tmp_path, story, *(run("The") + text + run(" due") for text in (before, after)))
    assert found and {(f.code, f.extra["revision"]) for f in found} == {("FID018", "altered")}


@pytest.mark.parametrize(("before", "after"), [
    (PLACES, PLACES.replace('w:id="1"', 'w:id="71"').replace('w:id="2"', 'w:id="72"')),
    (PLACES, PLACES.replace(run("12", "delText"), run("1", "delText") + run("2", "delText"))),
    (PLACES, PLACES.replace(deleted("12", number=1), deleted("1", number=1) + deleted("2", number=9))),
    (fee("now here"), fee("now  here")),
    (fee("now here"), run("Fee due ") + deleted("now", number=1) + run(" ") + deleted("here", number=2) + run(" May")),
    # A producer may write a replacement as deletion and insertion or the other way round.
    (run("Due in ") + deleted("March") + ins("April", number=2) + run(" 2027"),
     run("Due in ") + ins("April", number=2) + deleted("March") + run(" 2027")),
    # Text added to a deletion is not a loss, and FID014 lists the paragraph.
    (fee("March 31"), fee("March 31, 2026")),
], ids=["renumbered", "runs", "elements", "whitespace", "space-outside", "order-of-a-replacement", "longer"])
@every_story
def test_the_same_revision_written_differently_is_no_finding(base_docx, tmp_path, story, before, after):
    assert histories(base_docx, tmp_path, story, before, after) == [[]]


# A document as pieces: (kind, author, text), where "p" is ordinary text.

def _pieces(rng):
    kinds = [rng.choice(("p", "p", "ins", "del", "del")) for _ in range(rng.randint(2, 6))]
    return [(kind, "" if kind == "p" else rng.choice("AB"), _word(rng, "xyz" if kind == "p" else "ab1")) for kind in kinds]


def _word(rng, letters):
    text = "".join(rng.choices(letters, k=rng.randint(1, 3)))
    return rng.choice((text, text, text + " ", " " + text, text[0] + " " + text[1:] if len(text) > 1 else text))


def _note_of(pieces):
    return note("".join(run(text) if kind == "p" else revision(kind, text, number=n, author=author)
                        for n, (kind, author, text) in enumerate(pieces)))


def _decided(pieces, rejected):
    """What is left to read when these reviewers' insertions or deletions are rejected and the rest accepted."""
    return " ".join("".join(text for kind, author, text in pieces
                            if kind == "p" or (kind == "ins") != ((kind, author) in rejected)).split())


def _rewritten(rng, pieces):
    """The same visible text in most cases, with the revisions written or filled another way."""
    out = list(pieces)
    for _ in range(rng.randint(1, 3)):
        if not out:
            break
        at = rng.randrange(len(out))
        kind, author, text = out[at]
        if not text:
            continue
        change = rng.choice(("split", "join", "character", "shorter", "move", "shift", "drop", "space"))
        cut = rng.randrange(len(text))
        if change == "split" and cut:
            out[at:at + 1] = [(kind, author, text[:cut]), (kind, author, text[cut:])]
        elif change == "join" and at + 1 < len(out) and out[at + 1][:2] == (kind, author):
            out[at:at + 2] = [(kind, author, text + out[at + 1][2])]
        elif kind == "del":
            if change == "character":
                out[at] = (kind, author, text[:cut] + rng.choice("ab1") + text[cut + 1:])
            elif change == "shorter" and len(text) > 1:
                out[at] = (kind, author, text[:-1])
            elif change == "move":
                out.insert(rng.randint(0, len(out) - 1), out.pop(at))
            elif change == "drop":
                out.pop(at)
            elif change == "space":
                out[at] = (kind, author, text.replace(" ", ""))
            elif change == "shift":
                other = next((n for n in range(at + 1, len(out)) if out[n][:2] == (kind, author)), None)
                if other is not None and len(text) > 1:
                    out[at], out[other] = (kind, author, text[:-1]), (kind, author, text[-1] + out[other][2])
    return out


def _borders_moved(rng, pieces):
    """The same characters, with one or two spaces moved over a border, or lost."""
    out = list(pieces)
    for _ in range(rng.randint(1, 2)):
        if len(out) < 2:
            break
        at = rng.randrange(len(out) - 1)
        (kind, author, text), (next_kind, next_author, next_text) = out[at:at + 2]
        lost = rng.random() < 0.4
        if text.endswith(" "):
            out[at] = (kind, author, text[:-1])
            next_text = next_text if lost else " " + next_text
        elif next_text.startswith(" "):
            next_text = next_text[1:]
            out[at] = (kind, author, text if lost else text + " ")
        out[at + 1] = (next_kind, next_author, next_text)
    return [piece for piece in out if piece[2]]


@pytest.mark.parametrize("change", ["revisions", "borders"])
def test_fid018_reports_what_changes_the_outcome_of_a_review(change):
    """Against the texts that accepting and rejecting give, in random documents."""
    rng = random.Random(1812)
    seen = Counter()
    for _ in range(6000):
        before = _pieces(rng)
        after = (_rewritten if change == "revisions" else _borders_moved)(rng, before)
        source, output = _note_of(before), _note_of(after)
        if source[2] is None or _decided(before, ()) != _decided(after, ()):
            continue
        reviewers = sorted({piece[:2] for piece in before + after if piece[0] != "p"})
        decisions = [chosen for n in range(len(reviewers) + 1) for chosen in itertools.combinations(reviewers, n)]
        equal = all(_decided(before, chosen) == _decided(after, chosen) for chosen in decisions)
        found = fidelity._altered_revisions(source[0], source[2], output[2])
        held, now = fidelity._held(source[2]), fidelity._held(output[2])
        if equal:
            assert not found, (before, after)
        elif not found:
            # Not a loss: text was added to a deletion, or only a deletion and an
            # insertion that touch changed sides, which rejecting both undoes.
            assert any(len(now.get(c, ())) > len(h) for c, h in held.items()) or (
                _decided(before, reviewers) == _decided(after, reviewers)), (before, after)
        seen[equal, bool(found)] += 1
    assert seen[True, False] > 1000
    assert seen[False, True] > (1000 if change == "revisions" else 300)


def _reads_as_reworded(before, after):
    source, output = _note_of(before), _note_of(after)
    known = frozenset(w for _, state in source[2] for w in state)
    return fidelity._reworded(fidelity._wording(source), fidelity._wording(output, known)) is not None


def test_a_reworded_word_elsewhere_never_changes_the_answer():
    """Spaces move over the borders of revisions. With the same visible text FID018
    decides. With a word reworded far away it is a rewording or a loss, likewise."""
    rng = random.Random(1815)
    seen = Counter()
    for _ in range(8000):
        before = _pieces(rng)
        after = _borders_moved(rng, before)
        source, output = _note_of(before), _note_of(after)
        if source[2] is None or output[2] is None or _decided(before, ()) != _decided(after, ()):
            continue
        found = bool(fidelity._altered_revisions(source[0], source[2], output[2]))
        ends = [("p", "", f" as agreed with the client on {day}") for day in ("Tuesday", "Friday")]
        assert _reads_as_reworded([*before, ends[0]], [*after, ends[1]]) is not found, (before, after)
        seen[found] += 1
    assert seen[False] > 1000 and seen[True] > 300


def _spaces_changed(before, after):
    source = _note_of(before)
    known = frozenset(w for _, state in source[2] for w in state)
    old, new = fidelity._wording(source), fidelity._wording(_note_of(after), known)
    assert old.pending == new.pending, (before, after)
    assert not fidelity._moved_between(old, new), (before, after)
    return revision_borders.changed(old.borders, new.borders, mark=fidelity._MARK, accepting=fidelity._accepting,
                                    rejecting=fidelity._rejecting)


def test_no_edit_beside_a_revision_looks_like_a_change_of_it():
    """Words are typed beside the revisions and into them with a space on either side,
    or replaced by others with the same spaces around them.

    Not typed and replaced at once: with the word between two revisions gone and a
    new one typed before the space of the second, a space went from one side of a
    word to the other. That reads as a space the first one lost, and is an error.
    """
    rng = random.Random(1807)
    for index in range(6000):
        before = _one_text_between_revisions(_pieces(rng))
        if _note_of(before)[2] is None:
            continue
        after = list(before)
        for _ in range(rng.randint(1, 3)):
            at = rng.randrange(len(after) + 1)
            kind, author, text = after[at] if at < len(after) else ("p", "", "  ")
            word = _word(rng, "uvw")
            if index % 2 and kind == "p":
                after[at:at + 1] = [("p", "", text[:text.startswith(" ")] + word.strip() + (" " if text.endswith(" ") else ""))]
            elif index % 2 == 0 and kind != "p" and len(text) > 1:
                after[at:at + 1] = [(kind, author, text[:1]), ("p", "", f" {word} "), (kind, author, text[1:])]
            elif index % 2 == 0:
                after.insert(at, ("p", "", f" {word} "))
        assert not _spaces_changed(before, after), (before, after)


def _one_text_between_revisions(pieces):
    out = []
    for kind, author, text in pieces:
        if kind == "p" and out and out[-1][0] == "p":
            out[-1] = "p", "", out[-1][2] + text
        else:
            out.append((kind, author, text))
    return out


def _joined(before, after):
    """Whether a reader who rejects everything finds two characters side by side, or
    apart, that were not, and one who accepts everything does not see it there.

    Every character occurs once, so it is clear which one is which. Words typed onto
    another one are not covered: see `_met`. evidence/docx-revision-joints/measure.py
    counts with this one.
    """
    def read(pieces, rejected):
        """{character: (its number, whether a space comes before it)}, and what belongs to a revision."""
        shown, order, space, border = {}, [], False, set()
        for kind, _, text in pieces:
            for char in text:
                if kind != "p" and char != " ":
                    border.add(char)
                if kind == "p" or (kind == "ins") != rejected:
                    if char == " ":
                        space = True
                    else:
                        shown[char] = len(order), space and bool(order)
                        order.append(char)
                        space = False
        return shown, order

    def differences(rejected):
        (old, old_order), (new, new_order) = read(before, rejected), read(after, rejected)
        for x, y in zip(new_order, new_order[1:]):
            if x in old and y in old and old[x][0] < old[y][0]:
                span = old_order[old[x][0] + 1:old[y][0] + 1]
                known = [c for c in span[:-1] if c in new]
                apart = old[span[0]][1] or old[y][1]
                if not known and (apart and not new[y][1] or new[y][1] and not apart and (len(span) == 1 or not rejected)):
                    yield apart, old_order[old[x][0]:old[y][0] + 1]
        for x, y in zip(old_order, old_order[1:]):  # something typed between them
            if x in new and y in new and new[y][0] > new[x][0] + 1:
                span = new_order[new[x][0] + 1:new[y][0] + 1]
                apart = new[span[0]][1] or new[y][1]
                if not [c for c in span[:-1] if c in old] and old[y][1] != apart and (old[y][1] or not rejected):
                    yield old[y][1], [x, y]

    everything = [char for _, _, text in before for char in text if char != " "]
    where = {char: n for n, char in enumerate(everything)}
    seen = [(lost, where[span[0]], where[span[-1]]) for lost, span in differences(False)]
    return any(all(lost is not other or where[span[-1]] <= first or last <= where[span[0]] for other, first, last in seen)
               for lost, span in differences(True))


class _Told(NamedTuple):
    """A character of a reading, and what stands between it and the one before."""
    name: str
    pending: bool
    apart: bool
    #: revised characters and spaces that are left out there, or a pending space
    crossed: frozenset
    #: places of the whole text between the two, and those with an ordinary space
    places: frozenset
    spaces: frozenset


def _told(pieces, rejected):
    """A text with every revision accepted or rejected. Each character has a name of its
    own, and so has a revision that is only a space: its fourth entry."""
    out, crossed, spaces, apart, place, last = [], set(), set(), False, 0, -1
    for kind, _, text, name in pieces:
        shown = kind == "p" or (kind == "ins") != rejected
        if kind != "p" and not text.strip():
            crossed.add(name)
        for char in text:
            if char == " ":
                apart = apart or shown
                spaces |= {place} if kind == "p" else set()
                continue
            if shown:
                out.append(_Told(char, kind != "p", apart, frozenset(crossed), frozenset(range(last + 1, place + 1)),
                                 frozenset(spaces)))
                crossed, spaces, apart, last = set(), set(), False, place
            else:
                crossed.add(char)
            place += 1
    return out


def _met(before, after):
    """Whether two characters stand together after an edit, or one space apart, where
    only a reader who rejects everything finds that out.

    An independent reading of what `revision_borders` does. It needs no matching:
    every character has a name. Two ordinary characters with nothing of a revision
    between them stand together for every reader: "offers" for "offer" before a
    deletion is no word that ran into another one.
    """
    def changes(rejected):
        """(lost or gained, for the same two characters, places of the edited text)"""
        old, new = _told(before, rejected), _told(after, rejected)
        at = {told.name: n for n, told in enumerate(old)}
        across = {name: n for n, told in enumerate(old) for name in told.crossed}
        ends = lambda n: 0 < n < len(old)  # noqa: E731
        for x, y in zip(new, new[1:]):
            # A pending space alone that separated nothing for this reader before is still the
            # only one there: other ordinary words around it touch as those before did.
            alone = [across[name] for name in y.crossed if name.startswith("piece") and name in across]
            stays = any(ends(n) and not old[n].apart for n in alone)
            were, missed = [], []  # was there a space where each of the two, or what is left out, stood?
            for told, step in ((x, 1), (y, 0)):
                if told.name in at:
                    n = at[told.name] + step
                    if ends(n) or told.pending:
                        were.append(not ends(n) or old[n].apart)
                        missed.append(were[-1] and (told.pending or not stays))
            beside = list(were)
            for name in y.crossed:
                n = across.get(name, 0)
                were.append(not ends(n) or old[n].apart)
                missed.append(were[-1])
            alike = x.name in at and at.get(y.name) == at[x.name] + 1
            if any(missed) and not y.apart and (x.pending or y.pending or y.crossed):
                yield True, alike, y.places
            elif were and not any(beside or were) and y.apart:
                yield False, alike, y.spaces

    seen = {(lost, place) for lost, _, places in changes(False) for place in places}
    return any((lost or alike) and not any((lost, place) in seen for place in places)
               for lost, alike, places in changes(True))


def _named(rng):
    """Random pieces whose letters occur once. Some revisions are only a space."""
    letters = iter(rng.sample("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", 62))
    out = []
    for n, (kind, author, text) in enumerate(_pieces(rng)):
        if kind != "p" and rng.random() < 0.25:
            text = " "
        text = re.sub("[^ ]", lambda _: next(letters), text)
        if out and out[-1][:2] == (kind, author):  # one text between two revisions, and one revision
            out[-1] = kind, author, out[-1][2] + text, out[-1][3]
        else:
            out.append((kind, author, text, f"piece {n}"))
    return out, letters


def _edited_beside_revisions(rng, pieces, letters):
    """Words and spaces outside the revisions are typed, replaced and taken out, and
    words are typed into the revisions."""
    out = []

    def word():
        text = "".join(itertools.islice(letters, rng.randint(1, 2)))
        return rng.choice((text, f"{text} ", f" {text}", f" {text} "))

    for kind, author, text, name in pieces:
        chance = rng.random()
        if kind == "p":
            if chance < 0.15:
                continue
            if chance < 0.4:
                text = rng.choice((text.strip(), text.strip() + " ", " " + text.strip(), f" {text.strip()} "))
            elif chance < 0.6:
                text = word()
        elif chance < 0.1 and len(text.strip()) > 1:
            cut = rng.randint(1, len(text) - 1)
            if text[:cut].strip() and text[cut:].strip():
                out += [(kind, author, text[:cut], name), ("p", "", word(), "")]
                text = text[cut:]
        out.append((kind, author, text, name))
        if kind != "p" and rng.random() < 0.1:
            out.append(("p", "", word(), ""))
    return out


def _marked(text):
    """ "[x]" is inserted by A, "{x}" by B, "<x>" deleted by A."""
    kinds = {"[": ("ins", "A"), "{": ("ins", "B"), "<": ("del", "A")}
    return [(*kinds[part[0]], part[1:-1]) if part[0] in kinds else ("p", "", part)
            for part in re.findall(r"\[[^]]*\]|\{[^}]*\}|<[^>]*>|[^[{<]+", text)]


GONE, KEPT = True, False


@pytest.mark.parametrize(("before", "after", "gone"), [
    # The space of a pending word, and another pending one behind the word beside it.
    ("the [final ]offer[ today] expires on Tuesday", "the [final]price[ today] expires on Friday", GONE),
    ("the [final ]offer[ today] expires on Tuesday", "the [final ]price[today] expires on Friday", GONE),
    ("the [final ]offer{ today} expires on Tuesday", "the [final]price{ today} expires on Friday", GONE),
    ("the [final ]offer made in May[ today] expires", "the [final]price set for June[ today] ends", GONE),
    ("any[ ]one[ listed] on Tuesday", "any[ ]item[listed] on Friday", GONE),
    ("a [re]new[ ]fees list on Tuesday", "a [re ]old[ ]fees list on Friday", GONE),
    ("the [final ]offer[ today] expires on Tuesday", "the [final ]price[ today] expires on Friday", KEPT),
    ("the [final ]offer[ today] expires on Tuesday", "the [final] price[ today] expires on Friday", KEPT),
    ("the [final ]offer[ today] expires on Tuesday", "the [final  today] expires on Friday", KEPT),
    ("any[ ]one for you on Tuesday", "anyitem[ ] for you on Friday", KEPT),
    # Behind words that stayed another one was divided by a new word, or stands alone now.
    ("any[ ]one at the desk. Confirm[  ]your choice", "anitem at the desk. Confirm[ ]also[ ]your choice", GONE),
    ("any[ ]one at the desk [final offer] items", "anitem at the desk [final] or[ ]best [offer] items", GONE),
    ("any[ ]one at the desk. Confirm[  ]your choice", "an[ ]item at the desk. Confirm[ ]also[ ]your choice", KEPT),
    ("any[ ]one[ listed] at the desk on Tuesday", "anitem[ ]new [listed] at the desk on Friday", KEPT),
    # Two words that both stayed were closed up.
    ("any[ ]one.[  ]Please confirm on Tuesday", "anyone.[ ]Then[ ]Please confirm on Friday", GONE),
    ("any< >one.<  >Please confirm on Tuesday", "anyone.< >Then< >Please confirm on Friday", GONE),
    # A pending word has more whitespace beside it, but not as much as the wide one had.
    ("any[   ]one[ listed] on Tuesday", "anyitem[  listed] on Friday", GONE),
    ("any[  ]one [ listed] in the table on Tuesday", "anyitem[  listed] in the table on Friday", GONE),
    ("the [listed ]one[   ]item on Tuesday", "the [listed  ]anyproduct on Friday", GONE),
    ("any[   ]one[ listed] on Tuesday", "any[ ]item[ listed] on Friday", KEPT),
    ("any[ ]one[ listed] on Tuesday", "any[  listed] on Friday", KEPT),
])
def test_a_pending_space_that_is_gone_is_not_another_one(before, after, gone):
    assert _spaces_changed(_marked(f"You may choose {before}"), _marked(f"You may choose {after}")) is gone


@every_story
@pytest.mark.parametrize(("before", "lost", "kept"), [
    ("the [final ]offer[ today] expires on Tuesday", "the [final]price[ today] expires on Friday",
     "the [final ]price[ today] expires on Friday"),
    ("the [final ]offer{ today} expires on Tuesday", "the [final]price{ today} expires on Friday",
     "the [final ]price{ today} expires on Friday"),
    ("any[   ]one[ listed] in May", "anyitem[  listed] in June", "any[   ]item[ listed] in June"),
], ids=["one-author", "two-authors", "less-than-it-was-wide"])
def test_a_pending_space_that_is_gone_is_an_error_in_every_story(compared, story, before, lost, kept):
    def text(marked):
        return "".join(run(part) if kind == "p" else revision(kind, part, number=n, author=author)
                       for n, (kind, author, part) in enumerate(_marked(f"Please note for our records that {marked}"), 3))

    assert compared(story, text(before), text(lost)) == MISSING
    assert compared(story, text(before), text(kept)) == CHANGED


@pytest.mark.parametrize(("before", "after", "joined"), [
    # The lone space met the one of "due" on its left, not that of "now".
    ("the amount[ due],[ ] payable[ now] by the buyer", "the amount[ due ]owed[ now] by the seller", True),
    ("the amount[ due],[ ] payable[ now] by the buyer", "the amount[ due ] owed[ now] by the seller", False),
    ("any[ other]one[ ] item[ listed]in the table", "any[ other][ ] product[ listed]in the list", False),
    ("any[ other]one[ ] item[ listed]in the table", "any[ other][ ]product[ listed]in the list", True),
    # A word was typed into the first of two, and the word between them replaced.
    ("Sign here.[  ]Please [ ]return the form", "Sign here.[ ]Then[ ]kindly [ ]return the page", False),
    ("Sign here.[  ]Please [ ]return the form", "Sign here.[ ]Then[ ]kindly[ ]return the page", True),
    ("any[ final ]offer [ ]expires on Tuesday", "any[ final] revised[ ]price [ ]expires on Friday", False),
    ("any[ final ]offer [ ]expires on Tuesday", "any[ final] revised[ ]price[ ]expires on Friday", True),
])
def test_all_pending_spaces_of_a_row_stand_in_the_same_order(before, after, joined):
    """Nothing pending is gone. What counts is the ordinary space beside each of them:
    without it two words run together once the insertions are rejected."""
    assert _spaces_changed(_marked(before), _marked(after)) is joined


@pytest.mark.parametrize("wider", [None, 0, 1, 2], ids=["alone", "beside-a-word", "one-wider", "two-wider"])
@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
def test_every_short_row_of_pending_spaces(one, wider):
    """Up to three spaces between other words than before, and in most rows a pending word
    behind them that has a space of its own. Each is there when they fit into the places in
    the same order. One can be narrower. Two are in one place only when it is as wide as
    both were, and one is beside the pending word only when that has so much more now."""
    def row(widths, words, end):
        return _marked("".join(f"{word}{one[0]}{' ' * width}{one[1]}" for word, width in zip(words, widths)) + end)

    def fits(old, new):
        """Whether the first of the new places holds none, one or more of the old spaces, and so on."""
        if not old or not new:
            return sum(old) <= (wider or 0)
        return any(count < 2 or sum(old[:count]) <= new[0] for count in range(len(old) + 1) if fits(old[count:], new[1:]))

    rows = [widths for count in (1, 2, 3) for widths in itertools.product((1, 2, 3), repeat=count)]
    ends = [f"{last}{one[0]}{' ' * width}due{one[1]} for all" if width else f"{last} for all"
            for last, width in (("jkl", 0 if wider is None else 1), ("vwx", 0 if wider is None else 1 + wider))]
    seen = Counter()
    for old, new in itertools.product(rows, repeat=2):
        before, after = row(old, ("abc", "def", "ghi"), ends[0]), row(new, ("mno", "pqr", "stu"), ends[1])
        # All of it is there: then it only stands in other places between the new words.
        there = fits(old, new) or sum(old) <= sum(new) + (wider or 0)
        assert _spaces_changed(before, after) is not there, (old, new)
        seen[there] += 1
    assert min(seen.values()) > 100


@every_story
@pytest.mark.parametrize(("before", "after", "joined"), [
    ("Please check the offer< today>.", "Please check the offers< today>.", False),
    ("Please check the contract <today>", "Please check the contracts <today>", False),
    ("<Please >check the contract", "<Please >recheck the contract", False),
    ("Users log< >in with a password", "Users logs< >in with a password", False),
    # With the space gone, or a word typed onto the deleted one, only rejecting joins them.
    ("Please check the offer< today>.", "Please check the offers<today>.", True),
    ("Review the <original> contract today", "Review the <original>sales contract today", True),
    ("Review the <original> contract today", "Review the signed<original> contract today", True),
], ids=["ending", "ending-and-space", "prefix", "deleted-space", "space-gone", "typed-behind", "typed-before"])
def test_another_form_of_the_word_beside_a_deletion_is_a_rewording(compared, story, before, after, joined):
    def text(marked):
        return "".join(run(part) if kind == "p" else revision(kind, part, number=n, author=author)
                       for n, (kind, author, part) in enumerate(_marked(marked), 3))

    assert compared(story, text(before), text(after)) == (MISSING if joined else CHANGED)


@pytest.mark.parametrize(("before", "after", "missed"), [
    # A sum, a bracket or a sentence typed onto a deleted text whose own space is gone.
    ("The buyer pays <always >on the first day.", "The buyer pays <always>\u20ac 20 on the first day.", True),
    ("The buyer signs< always> on the first day.", "The buyer signs (in ink)<always> on the first day.", True),
    ("The buyer pays <20 \u20ac >net on delivery.", "The buyer pays <20 \u20ac>only net on delivery.", True),
    ("The fee is due. <The buyer pays it. >Interest accrues.", "The fee is due. <The buyer pays it.>Note this. Interest accrues.", True),
    ("The price < \u2013 net \u2013 >includes freight.", "The price < \u2013 net \u2013>always includes freight.", True),
    ("The fee is due. <The buyer pays it.> Interest accrues.", "The fee is due. <The buyer pays it.>Rent accrues.", True),
    # Nobody misses a space there.
    ("The buyer pays <always >on the first day.", "The buyer pays <always>, on the first day.", False),
    ("The buyer pays <always >on the first day.", "The buyer pays <always>) on the first day.", False),
    ("The buyer signs< always> on the first day.", "The buyer signs (<always> on the first day.", False),
    ("The buyer signs< always> on the first day.", "The buyer signs non-<always> on the first day.", False),
    ("The buyer pays <always >on the first day.", "The buyer pays <always >\u20ac20 on the first day.", False),
    ("\u7532\u65b9<\u5e94 >100 \u5143\u652f\u4ed8", "\u7532\u65b9<\u5e94>\u7acb\u5373\u4ee5 100 \u5143\u652f\u4ed8", False),
], ids=["sum", "bracket", "word-behind-a-sum", "sentence", "dash", "ordinary-space", "comma", "closing-bracket", "opening-bracket", "hyphen",
        "kept", "chinese"])
def test_signs_are_joined_to_a_word_as_a_reader_sees_them(before, after, missed):
    """Only a reader who rejects the deletion sees "always\u20ac 20" or "due.Rent"."""
    assert _spaces_changed(_marked(before), _marked(after)) is missed


@every_story
@pytest.mark.parametrize(("before", "lost", "kept"), [
    # What a reader who accepts sees at the other end of a deletion is no word that ran into another one.
    ("The rent is paid< in cash> on the first day.", "The rent is paid monthly<in cash>, on the first day.",
     "The rent is paid monthly< in cash>, on the first day."),
    ("All <paper >records are kept for seven years.", "All (<paper>digital) records are kept for seven years.",
     "All (<paper >digital) records are kept for seven years."),
    ("The <Supplier >[Contractor ]shall repair any part.", "The \u201c<Supplier>[Contractor ]or agent\u201d shall repair any part.",
     "The \u201c<Supplier >[Contractor ]or agent\u201d shall repair any part."),
    # The own space of an insertion is gone, also where every reader who accepts sees that.
    ("The fee is[ not] refundable.", "The fee is still[not] refundable.", "The fee is still[ not] refundable."),
    ("The report is due [in writing ]by Friday.", "The report is due [in writing]at the latest by Friday.",
     "The report is due [in writing ]at the latest by Friday."),
    ("The[ final] offer stands until May.", "The new[final] offer stands until May.", "The new[ final] offer stands until May."),
], ids=["comma", "brackets", "quotation-marks", "before", "behind", "article"])
def test_a_word_or_a_sign_typed_beside_a_revision_does_not_hide_that_its_space_is_gone(compared, story, before, lost, kept):
    def text(marked):
        return "".join(run(part) if kind == "p" else revision(kind, part, number=n, author=author)
                       for n, (kind, author, part) in enumerate(_marked(marked), 3))

    assert compared(story, text(before), text(lost)) == MISSING
    assert compared(story, text(before), text(kept)) == CHANGED


@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize(("before", "after"), [
    # Words trade places behind it, whatever stands before it.
    ("Total:[ ]EUR 500", "Total:[ ]500 EUR"),
    ("Agenda:[ ]budget, staff, rent, others", "Agenda:[ ]staff, budget, rent, others"),
    ("The fee is due within 30[ ]days or weeks of receipt.", "The fee is due within 30[ ]weeks or days of receipt."),
    ("The[ ]final and binding offer is attached.", "The[ ]binding and final offer is attached."),
    # One word was taken out there.
    ("The fee is due within 30[ ]calendar days of receipt by us.", "The fee is due within 30[ ]days of receipt by you."),
    ("The invoice is due.[ ]Please confirm the receipt.", "The invoice is payable.[ ]confirm the receipt."),
    # The new word begins like a small one that was there.
    ("The fee is due within 30[ ]days of receipt.", "The fee is due within 30[ ]office hours after receipt."),
    ("The[ ]owner of the flat pays the rent.", "The[ ]official flat owner pays the rent."),
    # The old words were typed once more in another place.
    ("The fee is due within 30[ ]days of receipt.", "The fee is due within 60[ ]days instead of 30 days of receipt."),
    ("The price is EUR[ ]500 per unit.", "The price is CHF[ ]600 instead of EUR 500 per unit."),
    ("See Clause[ ]4 of the lease.", "See Clause 4 of the contract and Clause[ ]5 of the lease."),
    ("The rate is 5[ ]% per year.", "The rate rises from 5 % to 7[ ]%, payable per year."),
])
def test_a_pending_space_that_stays_separates_whatever_stands_around_it(one, before, after):
    """It was the only one between the words around it, so these touched for one reader before
    as well. Without it they touch for everybody."""
    before, after = (text.replace("[", one[0]).replace("]", one[1]) for text in (before, after))
    assert not _spaces_changed(_marked(before), _marked(after))
    assert _spaces_changed(_marked(before), _marked(after.replace(f"{one[0]} {one[1]}", "")))


@pytest.mark.parametrize(("before", "after"), [
    # An ordinary space stood there as well.
    ("Pay the fee [ ]within 30 days or weeks.", "Pay the fee[ ]within 30 weeks or days."),
    # A new word in brackets: "(sales)" is one word, and "originalsales" is not.
    ("Review the <original> contract today.", "Review the (<original>sales) contract today."),
    # The space went from between two words that stayed to two others.
    ("Take any[ ]one of the two offers.", "Take any one[ ]of the two offers."),
    # The word went that kept two revisions apart.
    ("The fee is due<now>[ ]today <by noon >only.", "The fee is due<now>[ ]<by noon >only."),
])
def test_an_ordinary_space_beside_a_revision_is_still_missed(before, after):
    assert _spaces_changed(_marked(before), _marked(after))


@every_story
@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize("words", ["signed papers", "Signed papers", "Signed Papers", "SIGNED PAPERS", "approved lists"],
                         ids=["same", "one-in-title-case", "both-in-title-case", "capitals", "other-words"])
def test_a_pending_space_that_went_to_two_other_words_is_missed(base_docx, tmp_path, story, one, words):
    """The words between the two places stayed. One reader then sees "signedpapers" and the
    other one another "database" than before, whatever the words around the new place are now."""
    first, last = words.split()

    def text(*gaps, words=("signed", "papers")):
        marked = f"The contract covers data{gaps[0]}base records and {words[0]}{gaps[1]}{words[1]} for seven years."
        return "".join(run(part) if kind == "p" else revision(kind, part, number=n, author=author)
                       for n, (kind, author, part) in enumerate(_marked(marked), 3))

    space = f"{one[0]} {one[1]}"
    for before, there, kept in ((text(space, " "), text(" ", space, words=(first, last)), text(space, " ", words=(first, last))),
                                (text(" ", space, words=(first, last)), text(space, " "), text(" ", space))):
        moved, stays = histories(base_docx, tmp_path, story, before, there, kept)
        assert [f.severity for f in moved] == [ERROR]
        assert [(f.code, f.severity) for f in stays] == [(STORIES[story][1], WARN)] * (kept != before)


@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize("words", [
    "The fee is due within thirty days of receipt of the invoice.", "Die Anlage regelt den Kauf und die neuen Preise ab Mai.",
    "Le dossier traite de la section relative aux documents signés.", "В приложении приведён план работ и перечислены основные этапы.",
], ids=["english", "german", "french", "russian"])
def test_a_pending_space_cannot_go_past_two_words_that_stayed(one, words):
    """From any two words to any others, which are the same or in capitals now."""
    words, plain = words.split(), " " if one == "[]" else ""

    def text(words, at, places):
        gaps = [f"{one[0]} {one[1]}" if n == at else plain if n in places else " " for n in range(1, len(words))]
        return words[0] + "".join(gap + word for gap, word in zip(gaps, words[1:]))

    for here, there in itertools.permutations(range(1, len(words)), 2):
        old = _marked(text(words, here, (here, there)))
        for change in (str, str.title, str.upper):
            new = [change(word) if n in (there - 1, there) else word for n, word in enumerate(words)]
            moved, stays = (_spaces_changed(old, _marked(text(new, at, (here, there)))) for at in (there, here))
            assert not stays, (here, there, new)
            if abs(here - there) > 2:
                assert moved, (here, there, new)


@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize(("before", "after"), [
    # The words around it went along, also with another capital or sign.
    ("The meeting starts at 9|a.m. in the main hall.", "At 9|a.m. in the main hall the meeting starts."),
    ("Take the hand|book from the shelf and read it.", "From the shelf take the hand|book and read it."),
    ("Birth|day and name of the child are on the form.", "The form has the name of the child and its birth|day."),
    ("Working|days are Monday to Friday except in August.", "Except in August, Monday to Friday are working|days."),
    ("The supplier delivers the goods to the main office on|Monday.", "On|Monday the supplier delivers the goods to the main office."),
    ("The tenant pays the rent in|advance to the landlord.", "In|advance the tenant pays the rent to the landlord."),
    # One of the two is new.
    ("The supplier delivers the goods to the main office on|Monday.", "On|Friday the supplier delivers the goods to the main office."),
    ("The supplier delivers the goods to the main office next|week.", "Next|month the supplier delivers the goods to the main office."),
    # Two items that share words traded places, one with the space or each with its own.
    ("Room 12 on the first|floor and room 24 on the second floor", "Room 24 on the second floor and room 12 on the first|floor"),
    ("The price is EUR|500 per month and EUR 6000 per year.", "The price is EUR 6000 per year and EUR|500 per month."),
    ("The price is EUR|500 per month and EUR 6000 per|year.", "The price is EUR 6000 per|year and EUR|500 per month."),
    ("The rent is|due on 1 June. The fee is due|on 4 May.", "The fee is due|on 4 May. The rent is|due on 1 June."),
    ("(a) the date of the lease; (b) the price of the flat; (c) the name of the|buyer.",
     "(a) the name of the|buyer; (b) the date of the lease; (c) the price of the flat."),
    # So here, and their numbers have the same digits, or a sign alone stands before the stop.
    ("The rent (see No.|15) and the deposit (see No. 215).", "The deposit (see No. 215) and the rent (see No.|15)."),
    ("The rent is €|500 and the deposit is € 1,500.", "The deposit is € 1,500 and the rent is €|500."),
    ("The rent is 500|€ and the deposit is 2,100 €.", "The deposit is 2,100 € and the rent is 500|€."),
    # And one of the two words beside the space is new.
    ("No. 30 is the plan, No.|12 is the lease.", "No.|45 is the lease, No. 30 is the plan."),
    ("The head|office is in Graz. The car|park is closed.", "The car|park is closed. The main|office is in Graz."),
    ("The fee is due on 1|June. The keys are kept by Mr|Huber.", "The keys are kept by Mr|Huber. The fee is due on 5|June."),
    # Other words stand around it, as many as before on each side.
    ("The fee is due within 30|days of receipt of the invoice.", "The price is payable after 60|days from delivery of the invoice."),
    # So here, although one of the new words stood on the other side.
    ("The fee is due within 30|days of receipt.", "The fee is due within days|weeks of receipt."),
    ("Keep the final|binding offer until May.", "Keep the binding|final offer until May."),
    # Capitals alone.
    ("The contract covers data|base records and papers.", "THE CONTRACT COVERS DATA|BASE RECORDS AND PAPERS."),
])
def test_a_pending_space_can_go_along_with_its_words(one, before, after):
    before, after = (_marked(text.replace("|", f"{one[0]} {one[1]}")) for text in (before, after))
    assert not _spaces_changed(before, after)
    assert not _spaces_changed(after, before)


@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize(("before", "after"), [
    # A clause or a sentence traded places as well.
    ("The contract covers data|base records and signed papers for seven years.",
     "For seven|years the contract covers data base records and signed papers."),
    ("The Board|meets in the town hall on Monday morning.", "On|Monday morning the Board meets in the town hall."),
    ("Freight is paid|by the buyer. The price is fixed for one year.", "The price is|fixed for one year. Freight is paid by the buyer."),
    ("The car|park is closed in winter. Pay within 30 days of receipt.",
     "Pay within 14|days of receipt. The car park is closed in winter."),
    # "The" and "the" are the words of two sentences.
    ("The|price is fixed for one year. Freight is paid by the buyer.", "Freight is paid by the|buyer. The price is fixed for one year."),
    # Words that occur several times stand on both sides.
    ("Annex 1 to Annex 2 and Annex 2 to Annex 3 and Annex 3|to the lease.",
     "Annex A to Annex 2 and Annex 2 to Annex 3 and Annex 3 to|the lease."),
    ("Time is money|and money is time and time is short.", "Time is|money and money is time and time is up."),
    # The words at both places were replaced by more of them, or by fewer.
    ("The contract covers data|base records and signed papers for seven years.",
     "The contract covers all client base records and signed|lease forms for seven years."),
    ("The contract covers our data|base records and signed lease papers for seven years.",
     "The contract covers client base records and signed|forms for seven years."),
])
def test_a_pending_space_that_was_left_between_other_words_is_missed(one, before, after):
    before, after = (_marked(text.replace("|", f"{one[0]} {one[1]}")) for text in (before, after))
    assert _spaces_changed(before, after)
    assert _spaces_changed(after, before)


@pytest.mark.parametrize(("before", "after"), [
    # Two items traded places, each with a space of another kind or author.
    ("The price is EUR[ ]500 per month and EUR< >6000 per year.", "The price is EUR< >6000 per year and EUR[ ]500 per month."),
    ("The price is EUR 500[ ]per month and EUR 6000{ }per year.", "The price is EUR 6000{ }per year and EUR 500[ ]per month."),
    # There is an ordinary space as well in both places, so no words touch without it.
    ("Pay the fee [ ]within 30 days of receipt until May.", "Pay the fee within 30 days [ ]of receipt until June."),
    ("Pay the fee [ ]within 30 days of receipt.", "Pay the price within 30 days [ ]from delivery."),
])
def test_pending_spaces_that_moved_without_a_loss(before, after):
    assert not _spaces_changed(_marked(before), _marked(after))
    assert not _spaces_changed(_marked(after), _marked(before))


@every_story
@pytest.mark.parametrize(("before", "lost", "kept"), [
    ("The[ final] offer stands.", "The price is fixed. The[final] offer stands.", "The price is fixed. The[ final] offer stands."),
    ("The buyer accepts the[ final] offer.", "The buyer accepts the terms and the[final] offer.",
     "The buyer accepts the terms and the[ final] offer."),
    ("The fee is due[ today]. The[ net] price is fixed.", "The fee is due[ today]. The seller agrees. The[net] price is fixed.",
     "The fee is due[ today]. The seller agrees. The[ net] price is fixed."),
], ids=["sentence", "phrase", "between-two"])
def test_the_word_beside_a_revision_is_the_old_one_when_it_was_typed_again(compared, story, before, lost, kept):
    """The new sentence begins with "The" as well. The insertion lost its space beside the
    old one, and accepting gives "Thefinal"."""
    def text(marked):
        return "".join(run(part) if kind == "p" else revision(kind, part, number=n, author=author)
                       for n, (kind, author, part) in enumerate(_marked(marked), 3))

    assert compared(story, text(before), text(lost)) == MISSING
    assert compared(story, text(before), text(kept)) == CHANGED


@pytest.mark.parametrize(("before", "after"), [
    ("Any[ ]one may sign the form.", "Any one may object. Any[ ]one may sign the form."),
    ("The fee is due within 30[ ]days of receipt.", "The fee is due within 30 days of the order or 30[ ]days of receipt."),
    ("The web< >site lists all prices.", "The website is new. The web< >site lists all prices."),
    ("The fee is due within 30[ ]days of receipt.", "The fee is due within 30[ ]days of receipt or 30 days of the order."),
    # One space of two is left where a word was taken out, and nothing runs together.
    ("The invoice is due.[  ]Please [kindly ]confirm the receipt.", "The invoice is due.[ ][kindly ]confirm the receipt."),
    ("The invoice is due.[  ]Please [kindly ]confirm the receipt.", "The invoice is due.[  ][kindly ]confirm the receipt."),
], ids=["any-one", "thirty-days", "website", "behind", "narrower", "taken-out"])
def test_a_pending_space_tells_which_of_two_equal_words_is_the_old_one(before, after):
    """The same words were typed once more in front of a pending space, which stayed where it was."""
    assert not _spaces_changed(_marked(before), _marked(after))
    assert _spaces_changed(_marked(before), _marked(re.sub(r"\[ +\](?!\[)|< >", "", after).replace("[  ][", "[").replace("[ ][", "[")))


@pytest.mark.parametrize("one", ["[]", "<>"], ids=["inserted", "deleted"])
@pytest.mark.parametrize(("before", "after"), [
    ("payment[  ]garden[ ]orchid[ ]window", "bridge[  ]shipment[  ]colour"),
    ("ownership[  ]garden[ ]velvet[ ]window", "bridge[  ]membership[  ]colour"),
], ids=["payment-shipment", "ownership-membership"])
def test_letters_that_other_words_share_do_not_tell_that_a_space_is_gone(one, before, after):
    """All the spaces are there, two of them in one place now. That "shipment" stands behind
    the first one and "payment" stood before it says nothing: they are two words."""
    before, after = (text.replace("[", one[0]).replace("]", one[1]) + " by Friday" for text in (before, after))
    assert not _spaces_changed(_marked(before), _marked(after))
    assert _spaces_changed(_marked(before), _marked(after.replace(f"{one[0]}  {one[1]}colour", f"{one[0]} {one[1]}colour")))


def test_a_joint_is_read_once_however_long_the_revision_in_it_is(monkeypatch):
    """Every space between 8,000 deleted words belonged to another revision: that took 5.6
    seconds, as each of them read the whole text again."""
    read, reads = revision_borders._Reading._read, []

    class Spans(tuple):
        def __iter__(self):  # each position of a joint is looked at
            reads.append(sum(right - left for left, right in super().__iter__()))
            return super().__iter__()

    def counted(reading, place):
        found = read(reading, place)
        reads.append(sum(right - left for left, right in found.spans))
        return found._replace(spans=Spans(found.spans))

    monkeypatch.setattr(revision_borders._Reading, "_read", counted)
    count = 400
    between = [piece for _ in range(count) for piece in (("del", "A", "word"), ("ins", "B", " "))]
    typed = [piece for n in range(count) for piece in ((("ins", "A", "word "),) if n % 10 else (("ins", "A", "word "), ("p", "", "or ")))]
    for before, after in ((between, between), ([("ins", "A", "word " * count)], typed)):
        reads.clear()
        assert not _spaces_changed([("p", "", "Report "), *before, ("p", "", " on Tuesday")],
                                   [("p", "", "Report "), *after, ("p", "", " on Friday")])
        assert sum(reads) < 20 * len("word") * count  # and more than a million when each looks at all
    # Two reviewers deleted all of it, and the space before it is gone. Whoever accepts sees that.
    reads.clear()
    deleted_by_two = [("del", "B" if kind == "ins" else "A", text) for kind, _, text in between]
    assert not _spaces_changed([("p", "", "Report "), *deleted_by_two, ("p", "", "now on Tuesday")],
                               [("p", "", "Report"), *deleted_by_two, ("p", "", "now on Friday")])
    assert 0 < sum(reads) < 20 * len("word") * count


def test_words_run_together_only_where_the_checker_says_so():
    rng = random.Random(1808)
    seen = Counter()
    for _ in range(12_000):
        before, letters = _named(rng)
        after = _edited_beside_revisions(rng, before, letters)
        plain = [[piece[:3] for piece in side] for side in (before, after)]
        if _note_of(plain[0])[2] is None:
            continue
        expected = _met(before, after)
        assert _spaces_changed(*plain) is expected, (before, after)
        seen[expected] += 1
    assert seen[True] > 300 < seen[False]


def test_what_the_reader_sees_at_one_joint_excuses_no_other_one():
    """ "Paylater" and "assoon" show at once. "firstas" does only when the deletion of
    "first" is rejected."""
    before = [("p", "", "Pay "), ("del", "A", "now "), ("del", "B", "first"), ("ins", "A", "soon ")]
    for typed, lost in (("as", True), (" as", False)):
        after = [("p", "", "Pay"), ("del", "A", "now "), ("p", "", "later "), ("del", "B", "first"), ("p", "", typed),
                 ("ins", "A", "soon ")]
        assert _spaces_changed(before, after) is lost


def test_a_long_revision_is_not_read_again_for_every_letter(monkeypatch):
    """Eight thousand deleted letters took 4.6 seconds: each looked at all the others."""
    joint, read = revision_borders._Reading.joint, []

    def counted(reading, place):
        found = joint(reading, place)
        read.append(1 + sum(right - left for left, right in found.spans))
        return found

    monkeypatch.setattr(revision_borders._Reading, "joint", counted)
    text = "word " * 400
    before = [("p", "", "Report now "), ("del", "A", text), ("p", "", "here on Tuesday")]
    assert not _spaces_changed(before, [*before[:2], ("p", "", "here on Friday")])
    assert _spaces_changed(before, [*before[:1], ("del", "A", text.strip()), ("p", "", "here on Friday")])
    assert sum(read) < 20 * len(text)


@every_story
def test_accepting_one_insertion_does_not_blame_the_deletion_beside_it(base_docx, tmp_path, story):
    """After the insertion became plain text, the deletion has another neighbour."""
    before = run("Due in ") + ins("April", number=1, author="A") + deleted("March", number=2, author="B") + run(" 2027")
    after = run("Due in April") + deleted("March", number=2, author="B") + run(" 2027")
    found, = histories(base_docx, tmp_path, story, before, after)
    assert [f.extra.get("author") for f in found if f.code == "FID018"] in ([], ["A"])
    assert found and all(f.severity is ERROR for f in found)


def test_characters_in_common_are_counted_exactly():
    def table(a, b):
        row = [0] * (len(b) + 1)
        for x in a:
            corner = 0
            for j, y in enumerate(b, 1):
                corner, row[j] = row[j], corner + 1 if x == y else max(row[j], row[j - 1])
        return row[-1]

    rng = random.Random(18)
    for _ in range(3000):
        a, b = ("".join(rng.choices("abc1", k=rng.randint(0, 9))) for _ in range(2))
        assert fidelity._common_length(a, b) == table(a, b)


def test_no_number_is_given_for_texts_too_long_to_compare(base_docx, tmp_path, monkeypatch):
    monkeypatch.setattr(fidelity, "_MAX_COMMON_WORK", 10)
    (found,), = histories(base_docx, tmp_path, "footnote", fee("1234"), fee("9235"))
    assert found.extra["lost"] is None and "original non-space" not in found.message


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


def matched(source, output):
    counts = Counter()
    lost = _unmatched(list(source), list(output), reworded=counts)
    return lost, counts


def reworded(source, output):
    return matched([note(run(t)) for t in source], [note(run(t)) for t in output])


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


def test_a_tracked_edit_does_not_take_the_note_another_one_became():
    """Rejecting "today" gives the first note back. So does rejecting "all" in the
    second, but that note is what is left of the other one."""
    tax, fees = run("Payment must include tax"), run("Payment must include ") + ins("all ", author="A") + run("fees")
    today = tax + ins(" today", number=912, author="B")
    all_tax = run("Payment must include ") + ins("all ", author="A") + run("tax")
    for source in itertools.permutations([note(tax), note(fees)]):
        for output in itertools.permutations([note(today), note(all_tax)]):
            lost, counts = matched(source, output)
            assert lost == counts == Counter(["Payment must include all fees"])


@pytest.mark.parametrize("story", ["footnote", "endnote"])
def test_mixed_edits_give_one_answer_through_the_whole_check(base_docx, tmp_path, story):
    tax, fees = run("Payment must include tax"), run("Payment must include ") + ins("all ", author="A") + run("fees")
    output = [tax + ins(" today", number=912, author="B"),
              run("Payment must include ") + ins("all ", author="A") + run("tax")]
    answers = set()
    for n, (left, right) in enumerate(itertools.product(itertools.permutations([tax, fees]),
                                                        itertools.permutations(output))):
        source = package(base_docx, tmp_path / f"{n}-source.docx", story, *left)
        edited_file = package(base_docx, tmp_path / f"{n}-edited.docx", story, *right)
        answers.add(tuple((f.code, f.severity.value, f.extra.get("change")) for f in compare(source, edited_file)
                          if f.severity is not INFO))
    assert answers == {((STORIES[story][1], "warn", "changed"),)}


def _random_note(rng):
    words = lambda low, high: " ".join(rng.choices(["fee", "due", "tax", "net"], k=rng.randint(low, high)))  # noqa: E731
    text = run(words(1, 3))
    for number, author in enumerate(rng.sample("AB", rng.choice((0, 0, 1, 2)))):
        text += rng.choice((ins, deleted))(" " + words(1, 1), number=number, author=author)
    return note(text + run(" " + words(1, 1)))


def test_random_notes_reach_the_best_assignment_in_any_order():
    """Kept notes first, then reworded ones, against every possible assignment."""
    rng = random.Random(194)
    mixed = 0
    for _ in range(900):
        source, output = ([_random_note(rng) for _ in range(rng.randint(1, 4))] for _ in range(2))
        keys = fidelity._kept_keys(source, output)
        kept = [[not set(a).isdisjoint(b) for b in keys[1]] for a in keys[0]]
        alike = fidelity._reworded_pairs(source, output)
        padded = [*range(len(output)), *[None] * len(source)]
        best = max((sum(j is not None and kept[i][j] for i, j in enumerate(chosen)),
                    sum(j is not None and not kept[i][j] and j in alike.get(i, {}) for i, j in enumerate(chosen)))
                   for chosen in set(itertools.permutations(padded, len(source))))
        lost, counts = matched(source, output)
        assert (len(source) - sum(lost.values()), sum(counts.values())) == best
        mixed += best[0] > 0 < best[1]
        for _ in range(3):
            rng.shuffle(source)
            rng.shuffle(output)
            assert matched(source, output) == (lost, counts)
    assert mixed > 10  # the interesting cases did occur


def test_an_unclaimed_note_with_the_same_text_is_chosen_by_content():
    """Two edited notes read "Fee due", one of them over other deleted text."""
    source = [note(run("Fee due")), note(run("Old fee is due"))]
    first, second = note(run("Fee due") + deleted("A")), note(run("Fee due") + deleted("B"))
    results = [_unmatched(source, list(order), reworded=Counter())
               for order in itertools.permutations([first, second])]
    assert results[0] == results[1]


def test_the_work_is_bounded_and_past_the_bound_every_note_is_a_loss(monkeypatch):
    source = [note(run(f"Fee {n} due in March ") + deleted("x" * 50)) for n in range(3)]
    output = [note(run(f"Fee {n} due in April ") + deleted("x" * 50)) for n in range(3)]
    assert sum(matched(source, output)[1].values()) == 3
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_CHARACTERS", 100)
    assert matched(source, output)[1] == Counter()
    monkeypatch.undo()
    # Three notes with three each: every comparison reads some 150 characters.
    monkeypatch.setattr(fidelity, "_MAX_COMPARED_CHARACTERS", 1_000)
    assert matched(source, output)[1] == Counter()
    monkeypatch.undo()
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_PAIRS", 8)
    assert matched(source, output)[1] == Counter()


def test_a_note_is_read_once_for_all_comparisons(monkeypatch):
    """Seventy long notes with the same pending word: each comparison read both again."""
    made = Counter()
    for name in ("_Reading", "_Whitespace", "_entries"):
        def counted(text, *how, name=name, real=getattr(revision_borders, name)):
            made[name] += 1
            return real(text, *how)
        monkeypatch.setattr(revision_borders, name, counted)
    source, output = ([note(run(f"See annex {n} of the ") + ins("registered ") + run(f"{word} in Riga")) for n in range(9)]
                      for word in ("office", "branch"))
    assert sum(matched(source, output)[1].values()) == 9
    assert made == {"_Reading": 36, "_Whitespace": 18, "_entries": 18}  # and not for each of the 81 pairs


def test_equal_notes_are_compared_and_kept_once():
    """Eight hundred notes with one text took a dictionary each."""
    source, output = [note(run("Payment due in March"))] * 800, [note(run("Payment due in April"))] * 799
    answers = {id(alike) for alike in fidelity._reworded_pairs(source, output).values()}
    assert len(answers) == 1
    lost, counts = matched(source, output)
    assert (sum(lost.values()), sum(counts.values())) == (800, 799)


def test_the_number_of_possible_pairs_is_bounded_too(monkeypatch):
    source = [note(run(f"Fee {n} due in March")) for n in range(3)]
    output = [note(run(f"Fee {n} due in April")) for n in range(3)] * 2
    assert sum(matched(source, output)[1].values()) == 3
    monkeypatch.setattr(fidelity, "_MAX_REWORDED_CANDIDATES", 17)
    lost, counts = matched(source, output)
    assert sum(lost.values()) == 3 and counts == Counter()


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
