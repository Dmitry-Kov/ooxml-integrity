"""Which paragraph was which, when texts repeat and ids may or may not be kept."""
from __future__ import annotations

import itertools
import random
import re

import pytest

from ooxml_integrity import paragraph_matching
from ooxml_integrity.paragraph_matching import Paragraph, _equal, _heaviest, certain, match


def story(text):
    """ "yes#1/a no#2" -> texts, ids and the lists they are in."""
    items = [re.fullmatch(r"([^#/]*)(?:#(\w+))?(?:/(\w+))?", word).groups("") for word in text.split()]
    return [Paragraph(words.replace("_", " "), id) for words, id, _ in items], [key for *_, key in items]


def paired(source, edited):
    (old, old_keys), (new, new_keys) = story(source), story(edited)
    reliable, by_place = match(old, new, certain(old, new), old_keys, new_keys)
    assert not reliable.keys() & by_place.keys()
    return reliable, by_place


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # An id tells repeated texts apart.
    ("no#1 no#2", "no#1 no#9 no#2", {0: 0, 2: 1}),
    ("no#1 no#2", "no#2", {0: 1}),
    ("no#1 no#2", "no#2 no#1", {0: 1, 1: 0}),
    # And finds a paragraph with other words, or none.
    ("a#1 fee#2 b#3", "a#1 price#2 b#3", {0: 0, 1: 1, 2: 2}),
    ("a#1 #2 b#3", "a#1 #9 #2 b#3", {0: 0, 2: 1, 3: 2}),
    # An id that occurs twice names nobody.
    ("a#1 no#5 no#5", "a#1 no#5 new#5 no#5", {0: 0, 1: 1, 3: 2}),
    # Without ids: in order, with the lists where the order leaves a choice.
    ("no/a no/b", "no/a no/a no/b", {0: 0, 2: 1}),
    ("no/a no/b", "no/b new/b", {0: 1}),
    ("no/a no/b no/a", "no/b no/a no/b", {0: 0, 1: 1, 2: 2}),
    # Two that changed their lists rather than one that stayed.
    ("no/a no/b", "no/b no/c new/c", {0: 0, 1: 1}),
    # One removed and one added rather than five that changed their lists.
    ("no/a no/b no/a no/b no/a", "no/b no/a no/b no/a no/b", {1: 0, 2: 1, 3: 2, 4: 3}),
    # A rewording that keeps half of the words.
    ("a fee_due b", "a new fee_due_now b", {0: 0, 2: 1, 3: 2}),
], ids=["inserted", "removed", "moved", "retyped", "empty", "twice", "no-ids", "no-ids-removed", "same-texts",
        "few-lists-changed", "shifted", "reworded"])
def test_a_paragraph_is_found_again(source, edited, expected):
    assert paired(source, edited)[0] == expected


def test_a_place_alone_is_no_reliable_sign():
    assert paired("a one b", "a two b") == ({0: 0, 2: 2}, {1: 1})
    assert paired("a one b", "a two three b") == ({0: 0, 3: 2}, {})


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Counted again while saving: an inserted paragraph moves every id after it on.
    ("no#1/a no#2/b", "no#1/a no#2/a no#3/b", {0: 0, 2: 1}),
    ("no#01/a no#02/b no#03/b", "no#01/b no#02/b", {0: 1, 1: 2}),
    ("a#7 no#8/a no#9/b end#10", "a#7 no#8/a no#9/a no#10/b end#11", {0: 0, 1: 1, 3: 2, 4: 3}),
    # The texts beside it contradict the ids: "end" had another one.
    ("a#a1 no#b2/a no#c3/b end#d4", "a#a1 no#b2/a no#c3/a no#d4/b end#e5", {0: 0, 1: 1, 3: 2, 4: 3}),
    # New ids for all.
    ("no#a1/a no#b2/b", "no#c1/a no#c2/a no#c3/b", {0: 0, 2: 1}),
])
def test_ids_that_name_another_paragraph_are_not_believed(source, edited, expected):
    assert paired(source, edited)[0] == expected


def test_a_contradiction_far_away_does_not_matter():
    """Two paragraphs traded their texts. The repeated ones elsewhere keep their ids."""
    source = "x#1 y#2 a#3 no#4/a no#5/b b#6"
    assert paired(source, "y#1 x#2 a#3 no#4/a no#9/a no#5/b b#6")[0] == {0: 1, 1: 0, 2: 2, 3: 3, 5: 4, 6: 5}


def test_a_text_typed_again_does_not_take_the_place_of_the_paragraph_that_had_it():
    assert paired("a#1 fee#2 b#3", "a#1 fee#9 fee_(USD)#2 b#3")[0] == {0: 0, 2: 1, 3: 2}
    assert paired("a#1 fee_(USD)#2 fee#7 b#3", "a#1 fee#2 b#3")[0] == {0: 0, 1: 1, 2: 3}


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Every year moves on by one, and the first gets the name the last one had.
    ("y_25#a7 now#b3 next#c9 y_26#d1", "y_26#a7 now#b3 next#c9 y_27#d1", {0: 0, 1: 1, 2: 2, 3: 3}),
    ("y_25 now next y_26", "y_26 now next y_27", {0: 0, 1: 1, 2: 2, 3: 3}),
    # Down instead of up, side by side, and three in a chain.
    ("y_26#a7 now#b3 y_25#d1", "y_25#a7 now#b3 y_24#d1", {0: 0, 1: 1, 2: 2}),
    ("y_25#a7 y_26#d1", "y_26#a7 y_27#d1", {0: 0, 1: 1}),
    ("y_25#a7 a#1 y_26#d1 b#2 y_27#e4", "y_26#a7 a#1 y_27#d1 b#2 y_28#e4", {n: n for n in range(5)}),
    ("y_25 a y_26 b y_27", "y_26 a y_27 b y_28", {n: n for n in range(5)}),
    # The last one got other words altogether, or a new paragraph follows.
    ("y_25#a7 now#b3 y_26#d1", "y_26#a7 now#b3 archive#d1", {0: 0, 1: 1, 2: 2}),
    ("y_25#a7 now#b3 y_26#d1", "y_26#a7 now#b3 y_27#d1 y_28#f5", {0: 0, 1: 1, 2: 2}),
], ids=["ids", "no-ids", "down", "side-by-side", "chain", "chain-no-ids", "retyped", "one-more"])
def test_a_text_that_its_neighbour_takes_over_is_not_the_same_paragraph(source, edited, expected):
    assert paired(source, edited)[0] == expected


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Moved, with or without ids: the texts are the same ones in another order.
    ("y_25#a7 now#b3 y_26#d1", "y_26#d1 now#b3 y_25#a7", {0: 2, 1: 1, 2: 0}),
    ("y_25 now y_26", "y_26 now y_25", {0: 2, 1: 1, 2: 0}),
    ("y_25 a b y_26", "y_26 y_25 a b", {0: 3, 1: 0, 2: 1, 3: 2}),
    # One paragraph went, and one text stayed.
    ("y_25 now y_26", "y_26 now", {0: 2, 1: 1}),
    # Numbered again after one was put in, although every text is like the next one.
    ("y_1#a1 y_2#b7 y_3#c2 y_4#d9 y_5#e4", "y_1#a1 y_1b#b7 y_2#c2 y_3#d9 y_4#e4 y_5#f8", {0: 0, 2: 1, 3: 2, 4: 3, 5: 4}),
], ids=["moved", "moved-no-ids", "moved-up", "removed", "numbered-again"])
def test_a_text_that_moved_is_the_same_paragraph(source, edited, expected):
    assert paired(source, edited)[0] == expected


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Side by side, up and down, and with nothing in common.
    ("2025#a7 2026#d1", "2026#a7 2027#d1", {0: 0, 1: 1}),
    ("FY26#a7 FY25#d1", "FY25#a7 FY24#d1", {0: 0, 1: 1}),
    ("7#a7 8#d1 9#e4", "8#a7 9#d1 10#e4", {0: 0, 1: 1, 2: 2}),
    ("Spring#a7 Humid#d1", "Humid#a7 Yellow#d1", {0: 0, 1: 1}),
    ("a#1 Spring#a7 Humid#d1 b#2", "a#1 Humid#a7 Yellow#d1 b#2", {n: n for n in range(4)}),
    # Another paragraph came at the end, or went before them or behind them.
    ("Spring#a7 Humid#d1", "Humid#a7 Yellow#d1 more#f5", {0: 0, 1: 1}),
    ("a#1 Spring#a7 Humid#d1 b#2", "Humid#a7 Yellow#d1 b#2", {0: 1, 1: 2, 2: 3}),
    ("a#1 Spring#a7 Humid#d1 b#2 c#5", "a#1 Humid#a7 Yellow#d1 c#5", {0: 0, 1: 1, 2: 2, 3: 4}),
], ids=["years", "down", "digits", "names", "names-between", "one-more", "one-less-before", "one-less-after"])
def test_a_short_label_that_its_neighbour_takes_over_is_not_the_same_paragraph(source, edited, expected):
    """One text is the same by chance. Two ids that kept their order are not."""
    assert paired(source, edited)[0] == expected


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Given out again while saving, after one went or came: the ids name the places.
    ("Spring#a7 Humid#d1 Box#c2", "Humid#a7 Box#d1", {0: 1, 1: 2}),
    ("Spring#a7 Humid#d1 Box#c2", "new#a7 Spring#d1 Humid#c2 Box#f9", {1: 0, 2: 1, 3: 2}),
    # Counted: the same two ids are in any file with two paragraphs.
    ("Spring#1 Humid#2", "Humid#1 Yellow#2", {0: 1}),
    # One id for both names neither.
    ("Spring#a7 Humid#a7", "Humid#a7 Yellow#a7", {0: 1}),
    # They traded places, whether or not their ids went along.
    ("Spring#a7 Humid#d1", "Humid#d1 Spring#a7", {0: 1, 1: 0}),
    ("Spring#a7 Humid#d1", "Humid#a7 Spring#d1", {0: 1, 1: 0}),
], ids=["again-one-less", "again-one-more", "counted", "twice", "moved", "texts-traded"])
def test_ids_beside_short_labels_are_not_believed_blindly(source, edited, expected):
    assert paired(source, edited)[0] == expected


LABELS = {"years": lambda n: str(2003 + n), "numbers": lambda n: str(n + 1), "names": lambda n: chr(97 + n) * 4,
          "sentences": lambda n: f"fees for the year {2003 + n}"}


def _row(label, length, step, ids):
    """A row before and after every label moved on by `step`."""
    return [[Paragraph(label(n + 2 + later), id) for n, id in enumerate(ids[:length])] for later in (0, step)]


def _whole(source, edited):
    reliable, by_place = match(source, edited, certain(source, edited), [0] * len(source), [0] * len(edited))
    return {**by_place, **reliable}


@pytest.mark.parametrize("length", [2, 3, 5, 8, 9, 10, 11, 20])
@pytest.mark.parametrize("step", [1, -1, 2])
@pytest.mark.parametrize("label", LABELS)
def test_a_row_of_labels_moves_on_whatever_its_length(label, step, length):
    """Each equal text used to count against the ids, so from nine labels on they lost.
    One step of the whole row is one thing that happened."""
    rng = random.Random(length)
    ids = [f"{rng.randrange(1 << 31):08X}" for _ in range(length + 2)]
    source, edited = _row(LABELS[label], length, step, ids)
    same = {n: n for n in range(length)}
    assert certain(source, edited) == same
    # Beside other paragraphs, one of which went, or with one more at the end.
    first, last, new = (Paragraph(f"{word} paragraph", id) for word, id in zip(("first", "last", "new"), (*ids[-2:], "5EED")))
    assert certain([first, *source, last], [first, *edited, last]) == {n: n for n in range(length + 2)}
    assert certain([first, *source, last], [*edited, last]) == {n: n + 1 for n in range(length + 1)}
    assert certain(source, [*edited, new]) == same


@pytest.mark.parametrize("length", [3, 9, 12])
@pytest.mark.parametrize("id", ["", "0000AAAA"], ids=["without-an-id", "one-id-for-two"])
def test_a_paragraph_without_an_id_of_its_own_keeps_its_place_in_a_row(length, id):
    rng = random.Random(length)
    for label in LABELS.values():
        for unnamed in range(length):
            ids = [f"{rng.randrange(1 << 31):08X}" for _ in range(length)]
            ids[unnamed] = id
            source, edited = _row(label, length, 1, ids)
            if id:  # the other paragraph with it
                source, edited = ([*side, Paragraph("end", id)] for side in (source, edited))
            assert _whole(source, edited) == {n: n for n in range(len(source))}, (source, edited)


@pytest.mark.parametrize("length", [2, 3, 9])
@pytest.mark.parametrize("change", ["lost", "new", "gained"])
@pytest.mark.parametrize("label", LABELS)
def test_one_id_that_was_lost_or_replaced_does_not_shift_the_row(label, change, length):
    """The others kept theirs, so nobody numbered the file again. It does not matter
    which one it is, what stands behind the row or whether another paragraph came."""
    ids = [f"{7919 * (n * n + 3):08X}" for n in range(length)]
    for place in range(length):
        old, new = (["" if n == place and change == side else {"new": "5EED"}.get(change, "") if n == place and side == "lost"
                     and change != "gained" else id for n, id in enumerate(ids)] for side in ("gained", "lost"))
        source, edited = ([Paragraph(LABELS[label](n + 2 + later), id) for n, id in enumerate(side)]
                          for later, side in ((0, old), (1, new)))
        same = {n: n for n in range(length)}
        assert _whole(source, edited) == same, (source, edited)
        for last in (Paragraph("end", ""), Paragraph("end", "0000AAAA")):
            assert _whole([*source, last], [*edited, last]) == {**same, length: length}, (source, edited)
            assert certain([*source, last], [*edited, last])[place] == place
            # Another paragraph came behind it, or before the row, or the last one went.
            added = Paragraph("one more paragraph", "")
            assert _whole([*source, last], [*edited, added, last]) == {**same, length + 1: length}, (source, edited)
            if length > 2:
                assert _whole([*source, last], [added, *edited, last]) == {
                    **{n + 1: n for n in range(length)}, length + 1: length}, (source, edited)
                assert _whole([*source, last], edited) == same, (source, edited)


def test_a_paragraph_that_moved_with_its_id_leaves_no_place_to_another():
    """One text and one id each say something else about the same paragraph."""
    rng = random.Random(1971)
    for _ in range(3_000):
        texts, ids = ([rng.choice("abcdefgh") if rng.random() < 0.8 else "" for _ in range(rng.randint(1, 8))] for _ in range(2))
        source, edited = ([Paragraph(text, id) for text, id in zip(rng.sample(texts, len(texts)), rng.sample(
            [*ids, *texts], len(texts)))] for _ in range(2))
        found = certain(source, edited)
        assert len(set(found.values())) == len(found), (source, edited)
        reliable, by_place = match(source, edited, found, [0] * len(source), [0] * len(edited))
        pairs = [*reliable.values(), *by_place.values()]
        assert len(set(pairs)) == len(pairs), (source, edited)


CLAUSES = ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
           "Archive approved records for seven years.", "Confirm delivery with the account manager.",
           "Inspect incoming goods for transit damage.", "Notify local authorities of material changes.",
           "Return unused supplies after project completion.")
BODY = ("Signed on behalf of both parties below.", "Any dispute goes to the courts of Riga.")


def _given_out(ids, texts, extra=None, at=None):
    """Every paragraph that has an id gets the next one. An `extra` one has none."""
    items = [Paragraph(text, id, True) for text, id in zip(texts, ids)]
    items += [Paragraph(text) for text in BODY]
    if extra is not None:
        items.insert(at if at >= 0 else len(items) + 1 + at, Paragraph(extra))
    return items


@pytest.mark.parametrize("extra", ["", "Summary", "Prepared by the project office on request."], ids=["empty", "word", "sentence"])
@pytest.mark.parametrize("counted", [True, False], ids=["counted", "given-out-again"])
@pytest.mark.parametrize("length", [3, 4, 7])
def test_a_new_paragraph_without_an_id_is_no_lost_id(length, counted, extra):
    """One item comes and all ids are given out again. They name the next item then.
    A paragraph without an id anywhere else says nothing about that."""
    ids = [f"{n + 1 if counted else 7919 * (n * n + 3):08X}" for n in range(length + 1)]
    for name in (*LABELS.values(), CLAUSES.__getitem__):
        texts = [name(n) for n in range(length)]
        source = _given_out(ids, texts)
        for came in range(length + 1):
            now = [*texts[:came], "Another item that nobody had before.", *texts[came:]]
            for at in (0, length + 1, length + 2, -1):
                edited = _given_out(ids, now, extra, at)
                expected = {n: source.index(next(p for p in source if p.text == paragraph.text))
                            for n, paragraph in enumerate(edited) if paragraph.text in [*texts, *BODY]}
                assert _whole(source, edited) == expected, (source, edited)


@pytest.mark.parametrize("extra", [None, "", "Summary"], ids=["none", "empty", "word"])
@pytest.mark.parametrize("counted", [True, False], ids=["counted", "given-out-again"])
def test_whole_sentences_are_the_same_items_when_one_went(counted, extra):
    """Nobody types a row of sentences again, each in the place of the one before."""
    for length in (3, 4, 7):
        ids = [f"{n + 1 if counted else 7919 * (n * n + 3):08X}" for n in range(length)]
        source = _given_out(ids, CLAUSES[:length])
        for went in range(length):
            texts = [*CLAUSES[:went], *CLAUSES[went + 1:length]]
            for at in (0, length - 1, -1):
                edited = _given_out(ids, texts, extra, at)
                found = certain(source, edited)
                assert all(source[m].text == edited[n].text for n, m in found.items()), (source, edited)
                assert len(found) == length - 1 + len(BODY), (source, edited)


@pytest.mark.parametrize("extra", [None, "", "Summary"], ids=["none", "empty", "word"])
@pytest.mark.parametrize("label", LABELS)
def test_a_lost_id_in_a_row_is_told_from_a_new_paragraph_elsewhere(label, extra):
    """The names move on, one item lost its id, and another paragraph without one came."""
    for length in (3, 4, 7):
        ids = [f"{7919 * (n * n + 3):08X}" for n in range(length)]
        source = _given_out(ids, [LABELS[label](n) for n in range(length)])
        for lost in range(length):
            now = [LABELS[label](n + 1) for n in range(length)]
            for at in (length, -1):
                edited = _given_out([*ids[:lost], "", *ids[lost + 1:]], now, extra, at)
                assert {n: m for n, m in _whole(source, edited).items() if edited[n].listed} == {
                    n: n for n in range(length)}, (source, edited)


def test_sentences_that_moved_with_or_without_their_ids_are_followed():
    rng = random.Random(1983)
    for _ in range(1_500):
        length = rng.randint(3, 7)
        ids = [f"{rng.randrange(1 << 31):08X}" for _ in range(length)]
        order = rng.sample(range(length), length)
        kept = rng.random() < 0.5
        source = _given_out(ids, CLAUSES[:length])
        edited = _given_out([ids[n] for n in order] if kept else ids, [CLAUSES[n] for n in order],
                            rng.choice((None, "", "Summary")), rng.choice((0, length, -1)))
        found = certain(source, edited)
        assert {edited[n].text: source[m].text for n, m in found.items()} == {
            text: text for text in (*CLAUSES[:length], *BODY)}, (source, edited)


CITIES = "London Paris Zurich Lisbon Boston Berlin Rome Dublin Prague Vienna".split()


def _to_cities(cities, ids, last="7E503305"):
    """Sentences that differ in one word, before a paragraph that stays as it is."""
    items = [Paragraph(f"Deliver the signed forms to {city}.", id, True) for city, id in zip(cities, ids)]
    return [*items, Paragraph("All deliveries require a receipt.", last)]


def _same_texts(source, edited):
    places = {paragraph.text: m for m, paragraph in enumerate(source)}
    return {n: places[p.text] for n, p in enumerate(edited) if p.text in places}


@pytest.mark.parametrize("last", ["7E503305", ""], ids=["last-id", "no-last-id"])
@pytest.mark.parametrize("counted", [True, False], ids=["counted", "given-out-again"])
@pytest.mark.parametrize("length", [1, 2, 3, 6, 9])
def test_sentences_that_differ_in_one_word_are_the_same_items(length, counted, last):
    """The ids of the list were given out again. One item came or went, or two traded
    places. The paragraph behind the list kept its id, and that tells nothing about it.
    With ids that do not count, two that traded places look like two that were reworded."""
    ids = [f"{n + 1 if counted else 7919 * (n * n + 3):08X}" for n in range(length + 1)]
    cities = CITIES[:length]
    source = _to_cities(cities, ids, last)
    edits = [[*cities[:n], "Vienna", *cities[n:]] for n in range(length + 1)]
    edits += [[*cities[:n], *cities[n + 1:]] for n in range(length)]
    if counted:
        edits += [[cities[{a: b, b: a}.get(n, n)] for n in range(length)] for a in range(length) for b in range(a)]
    for texts in edits:
        edited = _to_cities(texts, ids, last)
        assert _whole(source, edited) == _same_texts(source, edited), (source, edited)


@pytest.mark.parametrize("last", ["7E503305", ""], ids=["last-id", "no-last-id"])
@pytest.mark.parametrize("length", [1, 2, 3, 6, 9])
def test_a_row_of_similar_sentences_with_its_own_ids_stays_in_its_places(length, last):
    """The control: the ids were kept. All sentences move on by one, one is reworded, or
    two trade their words."""
    ids = [f"{7919 * (n * n + 3):08X}" for n in range(length + 1)]
    whole = {n: n for n in range(length + 1)}
    source, later = (_to_cities(CITIES[n:length + n], ids, last) for n in (0, 1))
    assert _whole(source, later) == _whole(later, source) == whole
    for n in range(length):
        assert _whole(source, _to_cities([*CITIES[:n], "Vienna", *CITIES[n + 1:length]], ids, last)) == whole
        for other in range(n):
            traded = [CITIES[{n: other, other: n}.get(place, place)] for place in range(length)]
            assert _whole(source, _to_cities(traded, ids, last)) == whole


@pytest.mark.parametrize("counted", [True, False], ids=["counted", "given-out-again"])
def test_a_reworded_sentence_between_whole_ones_does_not_make_the_ids_right(counted):
    """One comes first and another one is reworded. The whole one behind it tells that
    the ids name other paragraphs, and that holds for the one before it as well."""
    ids = [f"{n + 1 if counted else 7919 * (n * n + 3):08X}" for n in range(8)]
    for length in (3, 5, 7):
        source = _to_cities(CITIES[:length], ids)
        for n in range(1, length - 1):
            edited = _to_cities(["Vienna", *CITIES[:n], "Prague", *CITIES[n + 1:length]], ids)
            assert _whole(source, edited) == {**_same_texts(source, edited), n + 1: n}, (source, edited)


@pytest.mark.parametrize("label", [*LABELS.values(), CLAUSES.__getitem__], ids=[*LABELS, "clauses"])
def test_counted_ids_of_a_list_are_seen_beside_a_paragraph_that_kept_its_own(label):
    """Names and years too: only a tool that gave out the ids of the list counts them."""
    last = Paragraph("All deliveries require a receipt.", "7E503305")
    for length in (3, 6):
        texts = [label(n) for n in range(length)]
        source = [*(Paragraph(text, f"{n + 1:08X}", True) for n, text in enumerate(texts)), last]
        for came in range(length - 1):
            now = [*texts[:came], "Another item", *texts[came:]]
            edited = [*(Paragraph(text, f"{n + 1:08X}", True) for n, text in enumerate(now)), last]
            assert _whole(source, edited) == _same_texts(source, edited), (source, edited)


def test_an_id_does_not_make_an_empty_paragraph_of_an_item_that_is_there():
    """The first item went, and a new empty paragraph behind the list got the last id."""
    for ids in ([f"{n + 1:08X}" for n in range(5)], [f"{7919 * (n * n + 3):08X}" for n in range(5)]):
        source = _to_cities(CITIES[:5], ids)
        *items, last = _to_cities(CITIES[1:5], ids)
        assert _whole(source, [*items, Paragraph("", ids[4]), last]) == {**{n: n + 1 for n in range(4)}, 5: 5}


KEPT = [f"{7919 * (n * n + 3):08X}" for n in range(12)]
COUNTED = [f"{n + 1:08X}" for n in range(12)]
END = Paragraph("All deliveries require a receipt.", "7E503305")
SENTENCES = {"years": lambda n: f"Fees and expenses for the year {2021 + n}", "cities": lambda n: f"Deliver the signed forms to {CITIES[n]}."}


def _items(texts, ids):
    return [Paragraph(text, id, True) for text, id in zip(texts, ids)]


@pytest.mark.parametrize("sentence", SENTENCES.values(), ids=SENTENCES)
@pytest.mark.parametrize("length", [2, 3, 5, 8])
def test_a_row_of_sentences_moves_on_while_an_item_comes_or_goes(length, sentence):
    """All ids were kept, and every year became the next one. The item whose number is
    missing went, or the new number is another one's."""
    source = [*_items(map(sentence, range(length)), KEPT), END]
    later = _items(map(sentence, range(1, length + 1)), KEPT)
    for n in range(length):
        # Without the last one it reads as if the first went and the ids were given out again.
        if n < length - 1:
            assert _whole(source, [*later[:n], *later[n + 1:], END]) == {
                **{m - (m > n): m for m in range(length) if m != n}, length - 1: length}
        # It is an ordinary paragraph now, or got other words.
        for text, listed in ((later[n].text, False), ("Subject to written approval by the board", True)):
            edited = [*later[:n], Paragraph(text, KEPT[n], listed), *later[n + 1:], END]
            assert _whole(source, edited) == {m: m for m in range(length + 1)}, edited
        # Another one came before it, with a year of its own.
        came = _items(map(sentence, range(1, length + 2)), [*KEPT[:n], "5EED0001", *KEPT[n:]])
        assert _whole(source, [*came, END]) == {**{m + (m >= n): m for m in range(length)}, length + 1: length}


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
@pytest.mark.parametrize("length", [1, 2, 3, 6])
def test_a_sentence_like_the_others_that_came_last_is_not_a_step_of_the_row(length, ids):
    """The first item went and had other words. The new last one makes as many items as before."""
    cities = [SENTENCES["cities"](n) for n in range(length + 1)]
    source, edited = _items([CLAUSES[0], *cities[:length]], ids), _items(cities, ids)
    assert _whole([*source, END], [*edited, END]) == {**{n: n + 1 for n in range(length)}, length + 1: length + 1}


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_ids_given_out_again_in_one_list_tell_nothing_about_the_next_one(ids):
    """A clause came first in the list before, or two traded places. The row behind it kept
    its ids, and its years moved on."""
    for length in (2, 3, 6):
        row, later = ([*_items([SENTENCES["years"](n + step) for n in range(length)], KEPT[8 - length:]), END] for step in (0, 1))
        for texts, expected in (((CLAUSES[6], *CLAUSES[:2]), {1: 0, 2: 1}), ((CLAUSES[1], CLAUSES[0]), {0: 1, 1: 0})):
            source, edited = [*_items(CLAUSES[:2], ids), *row], [*_items(texts, ids), *later]
            more = len(texts) - 2
            assert _whole(source, edited) == {**expected, **{n + 2 + more: n + 2 for n in range(length + 1)}}, (source, edited)


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
@pytest.mark.parametrize("other", [
    [Paragraph(CLAUSES[1], "")], [Paragraph("", "5EED0002"), Paragraph(CLAUSES[1], "5EED0003")],
    [Paragraph("Summary", "5EED0003")], [Paragraph(CLAUSES[1], "5EED0003"), Paragraph("Prepared on request", "5EED0004")],
], ids=["lost-its-id", "empty-one", "reworded", "one-more"])
def test_what_happens_elsewhere_does_not_decide_what_the_ids_of_a_list_are(ids, other):
    """One item came first and the ids of the list were given out again. Behind an unchanged
    clause another paragraph lost its id, got other words, or came."""
    rest = [Paragraph(CLAUSES[0], "5EED0001"), *([other[0]] if not other[0].text else []), Paragraph(CLAUSES[1], "5EED0003")]
    for length in (1, 2, 5):
        for label in (SENTENCES["cities"], lambda n: CITIES[n]) if ids is COUNTED else (SENTENCES["cities"],):
            texts = [label(n) for n in range(length + 1)]
            source, edited = _items(texts[1:], ids), _items(texts, ids)
            found = _whole([*source, *rest], [*edited, rest[0], *other])
            assert {n: found.get(n) for n in range(length + 1)} == {0: None, **{n + 1: n for n in range(length)}}, (texts, found)


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_an_item_that_lost_its_id_beside_a_list_does_not_make_the_other_ids_right(ids):
    """It belongs to the next list and follows directly. One item came into the first one."""
    for length in (2, 3, 6):
        cities = [SENTENCES["cities"](n) for n in range(length)]
        source = [*_items(cities, ids), Paragraph(CLAUSES[1], "5EED0003", True), END]
        for place in range(length + 1):
            edited = [*_items([*cities[:place], SENTENCES["cities"](9), *cities[place:]], ids), Paragraph(CLAUSES[1], "", True), END]
            assert _whole(source, edited) == _same_texts(source, edited), (length, place)


@pytest.mark.parametrize("texts", [
    ("The supplier shall insure the goods until delivery.", "The supplier shall label the pallets before delivery.",
     "The supplier shall replace the parts without delivery."),
    ("Send the report to the office.", "Return the forms to the vendor.", "Pay the invoice to the bank."),
    ("供应商应在交货前检查货物。", "供应商应在交货后保留收据。", "供应商应在交货时提交文件。"),
], ids=["obligations", "requests", "chinese"])
@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_sentences_that_share_half_of_their_words_are_no_row(texts, ids):
    """The first went and a new one came last. They differ in more than a word or two."""
    source, edited = [*_items(texts[:2], ids), END], [*_items(texts[1:], ids), END]
    assert _whole(source, edited)[0] == 1, (source, edited)


@pytest.mark.parametrize("texts", [
    ("1,234,567.89", "2,345,678.90", "3,456,789.01"), ("+371 20123456", "+44 171-496-0000", "+1 212-555-0147"),
    ("विशाखापत्तनम", "भुवनेश्वर", "गुवाहाटी"), ("人力资源部", "市场营销处", "财务管理科"), ("Q1/2026 (net)", "Q2/2026 (net)", "Q3/2026 (net)"),
    ("EUR 1 234 567,89", "EUR 2 345 678,90", "EUR 3 456 789,01"), ("+44 20 7946 0958", "+49 30 901820 15", "+33 1 23 45 67 89"),
], ids=["amounts", "phones", "hindi", "chinese", "quarters", "groups", "phones-in-groups"])
def test_a_label_has_as_many_words_as_a_reader_counts(texts):
    """All ids were kept, and each label became the next one. An amount or the name of a
    department is one word or two, whatever signs are in it."""
    source, edited = [*_items(texts[:2], KEPT), END], [*_items(texts[1:], KEPT), END]
    assert _whole(source, edited) == {0: 0, 1: 1, 2: 2}


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
@pytest.mark.parametrize("length", [2, 3, 5])
def test_an_item_that_got_another_word_is_followed_beside_one_that_came_or_went(length, ids):
    """The ids were given out again, so its own names the item that stood there. Five of its
    six words are left."""
    row = [*CLAUSES[:length], BODY[0]]
    for n in range(length):
        words = row[n].split()
        texts = [*row[:n], " ".join([*words[:2], "all", *words[3:]]), *row[n + 1:]]
        source, truth = _items(row, ids), list(range(length + 1))
        for place in range(length + 1):
            edits = [([*texts[:place], CLAUSES[6], *texts[place:]], [*truth[:place], None, *truth[place:]])]
            if place not in (n, length):
                edits.append((texts[:place] + texts[place + 1:], truth[:place] + truth[place + 1:]))
            for now, expected in edits:
                found = _whole(source, _items(now, ids))
                assert found == {k: m for k, m in enumerate(expected) if m is not None}, (now, found)


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_items_with_entirely_other_words_are_not_the_ones_whose_ids_they_have(ids):
    """The line above the list went or another one came there, and every item was translated.
    Their places can tell which one is which, but no id does."""
    german = ("Unterschriebene Zertifikate einholen.", "Rechnungen binnen dreißig Werktagen begleichen.", "Unterlagen lange aufbewahren.")
    for length in (1, 2, 3):
        source = _items([BODY[1], "Tasks of the supplier", *CLAUSES[:length], BODY[0], END.text], ids)
        for above in (["Tasks of the supplier"], ["Draft of December", BODY[1], "Tasks of the supplier"]):
            edited = _items([*above, *german[:length], BODY[0], END.text], ids)
            reliable, by_place = match(source, edited, certain(source, edited), [0] * len(source), [0] * len(edited))
            shift = 2 - len(above)
            assert reliable.items() <= {n: n + shift for n in range(len(edited))}.items(), (edited, reliable)
            assert by_place == {len(above) + n: 2 + n for n in range(length)}


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_a_sentence_that_stands_twice_does_not_hide_the_others(ids):
    """One item went and the ids were given out again. Two of the items read the same."""
    texts = [SENTENCES["cities"](n) for n in (0, 1, 2, 0, 3)]
    for gone in (1, 2, 4):
        now = [text for n, text in enumerate(texts) if n != gone]
        found = _whole([*_items(texts, ids), END], [*_items(now, ids), END])
        assert found == {**{n: n + (n >= gone) for n in range(4)}, 4: 5}, (gone, found)


@pytest.mark.parametrize("ids", [("", "", "", ""), tuple(COUNTED[:4])], ids=["no-ids", "counted"])
def test_two_that_trade_places_around_an_empty_paragraph_are_followed(ids):
    """Nothing came or went, so nothing was reworded."""
    a, b = SENTENCES["cities"](0), SENTENCES["cities"](1)
    source, edited = ([Paragraph(text, id, bool(text)) for text, id in zip((*texts, END.text), ids)]
                      for texts in ((a, "", b), (b, "", a)))
    found = _whole(source, edited)
    assert (found[0], found[2], found[3]) == (2, 0, 3)


@pytest.mark.parametrize("label", [SENTENCES["years"], lambda n: f"Annex {n + 1}", lambda n: str(2021 + n)],
                         ids=["sentences", "annexes", "years"])
def test_items_that_were_numbered_again_by_hand_are_followed_by_their_ids(label):
    """One item went, another one came, and the numbers were typed again. Every text stands
    where it stood, but the ids went on with their items."""
    for length in (3, 4, 6):
        ids = KEPT[:length]
        source = [*_items(map(label, range(length)), ids), END]
        for gone in range(length):
            for place in range(length):
                # With an id less the ones behind it all moved by one, as when a list is numbered in a row.
                if gone == place or {gone, place} == {0, length - 1}:
                    continue
                left = [n for n in range(length) if n != gone]
                left[place:place] = [None]
                edited = [*_items(map(label, range(length)), ["5EED0001" if n is None else ids[n] for n in left]), END]
                assert _whole(source, edited) == {**{k: n for k, n in enumerate(left) if n is not None}, length: length}, edited
        # Nothing but the ids moved on: they count through several parts of the file.
        moved = [*_items(map(label, range(length)), KEPT[1:length + 1]), END]
        assert _whole(source, moved) == {n: n for n in range(length + 1)}


WAYS = {"counted": (COUNTED, COUNTED), "given-out-again": (KEPT, KEPT), "none": ([""] * 12, [""] * 12),
        "new": (KEPT, [f"5EED{n:04X}" for n in range(12)])}


@pytest.mark.parametrize("answers", [("Yes", "Yes", "No", "No"), ("Open", "Open"), ("Done", "Open", "Open", "Open", "Done"),
                                     (CLAUSES[0], CLAUSES[0]), (CLAUSES[0], CLAUSES[1], CLAUSES[0])],
                         ids=["answers", "two", "states", "sentences", "apart"])
@pytest.mark.parametrize("way", WAYS)
def test_a_list_with_equal_items_is_the_same_when_only_another_paragraph_moved(way, answers):
    """A paragraph from above the list stands below it now, or came there while the last one
    went. Whatever became of the ids, the items are the same in their order."""
    before, after = WAYS[way]
    size = len(answers)
    source = [*_items([BODY[0], *answers, CLAUSES[5]], before), Paragraph(END.text, before[size + 2])]
    for texts, expected in (
            ([*answers, CLAUSES[5], BODY[0], END.text], [*range(1, size + 2), 0, size + 2]),
            (["Draft of December, not to be signed", BODY[0], *answers, CLAUSES[5]], [None, *range(size + 2)])):
        edited = _items(texts, after)
        assert _whole(source, edited) == {n: m for n, m in enumerate(expected) if m is not None}, (source, edited)


@pytest.mark.parametrize("words", [CLAUSES[0], "Yes"], ids=["sentence", "answer"])
@pytest.mark.parametrize("way", WAYS)
def test_a_paragraph_that_moved_over_equal_items_only_does_not_hide_them(way, words):
    """No text that occurs once crosses another one. All the items stand behind the paragraph
    before, and all of them before it now."""
    before, after = WAYS[way]
    for length in (2, 3, 5):
        items, line = [words] * length, BODY[0]
        source = _items([BODY[1], line, *items, END.text], before)
        assert _whole(source, _items([BODY[1], *items, line, END.text], after)) == {
            0: 0, **{n + 1: n + 2 for n in range(length)}, length + 1: 1, length + 2: length + 2}
    # Control: one of two went, and an equal one came in another place. Nothing tells that it moved.
    source, edited = (_items(texts, ids) for texts, ids in (
        ([words, BODY[0], words, END.text], [""] * 4), ([BODY[0], words, words, END.text], [""] * 4)))
    assert _whole(source, edited) == {0: 1, 1: 2, 3: 3}


@pytest.mark.parametrize("texts", [("Yes", "Yes", "No", "No"), ("Signature", "Name", "Signature", "Name"),
                                   (CLAUSES[0], CLAUSES[0], CLAUSES[1], CLAUSES[1])], ids=["answers", "form", "sentences"])
def test_two_answers_that_were_corrected_are_followed_by_their_ids(texts):
    """One of each became the other. The rest of the file and all ids are as before."""
    other = dict(zip(sorted({*texts}), sorted({*texts}, reverse=True)))
    source = [*_items(texts, KEPT), END]
    for first, second in itertools.combinations(range(4), 2):
        if texts[first] != texts[second]:
            edited = [*_items([other[text] if n in (first, second) else text for n, text in enumerate(texts)], KEPT), END]
            assert _whole(source, edited) == {n: n for n in range(5)}, edited


@pytest.mark.parametrize(("words", "others"), [
    ("Signature of a witness", "Signature of the second witness"),
    (SENTENCES["cities"](1), SENTENCES["cities"](1)[:-1] + " today."), ("Yes", "Yes, always")], ids=["form", "sentence", "answer"])
def test_an_equal_item_that_came_is_not_the_one_that_got_other_words(words, others):
    """All ids were kept. Of several equal items one was reworded, and a new one came."""
    for length in (2, 3, 5):
        source = [*_items([words] * length, KEPT), END]
        for changed in range(length):
            texts = [others if n == changed else words for n in range(length)]
            assert _whole(source, [*_items(texts, KEPT), END]) == {n: n for n in range(length + 1)}
            for place in range(length + 1):
                edited = [*_items([*texts[:place], words, *texts[place:]], [*KEPT[:place], "5EED0001", *KEPT[place:length]]), END]
                assert _whole(source, edited) == {n + (n >= place): n for n in range(length + 1)}, edited


def test_a_new_equal_item_in_the_next_list_is_not_the_one_that_was_reworded():
    words, others = "Signature of a witness", "Signature of the second witness"
    line = Paragraph("Attachments of the parties:", "5EED0002")
    source = [*_items([words], KEPT), line, *_items([words], KEPT[1:]), END]
    for ids, expected in ((("5EED0001", KEPT[1]), {0: 0, 1: 1, 3: 2, 4: 3}), ((KEPT[1], "5EED0001"), {0: 0, 1: 1, 2: 2, 4: 3})):
        assert _whole(source, [*_items([others], KEPT), line, *_items([words] * 2, ids), END]) == expected


@pytest.mark.parametrize("label", [SENTENCES["years"], lambda n: f"Annex {n + 1}", lambda n: CITIES[n]],
                         ids=["sentences", "annexes", "names"])
def test_ids_that_count_were_kept_when_one_of_them_is_missing_or_a_new_one_does_not_count(label):
    """A tool had numbered all paragraphs of the source. Word keeps such ids: the first item
    went, or a line came above, and the labels moved on."""
    for length in (2, 3, 6):
        source = _items([*BODY, *map(label, range(length)), *CLAUSES[:2]], COUNTED)
        went = [*_items(BODY, COUNTED), *_items(map(label, range(length - 1)), COUNTED[3:]), *source[-2:]]
        assert _whole(source, went) == {0: 0, 1: 1, **{n: n + 1 for n in range(2, length + 3)}}, went
        came = [Paragraph("Draft of December, not to be signed", "5EED0001"),
                *_items([*BODY, *map(label, range(1, length + 1)), *CLAUSES[:2]], COUNTED)]
        assert _whole(source, came) == {n + 1: n for n in range(length + 4)}, came
        # Control: the tool numbered them again, and the first item went.
        again = _items([*BODY, *map(label, range(1, length)), *CLAUSES[:2]], COUNTED)
        assert _whole(source, again) == {0: 0, 1: 1, **{n: n + 1 for n in range(2, length + 3)}}, again


@pytest.mark.parametrize("words", ["EUR 8,000.00", CLAUSES[0]], ids=["amount", "sentence"])
@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "random"])
def test_an_equal_item_that_went_is_told_by_the_ids_around_it(words, ids):
    """A tool had numbered all paragraphs of the source, and Word keeps such ids. One of the
    equal items went, so its number is missing before the paragraph behind the list. Another
    one is in the list of that one now."""
    for length in (2, 3, 4):
        source = _items([BODY[1], *[words] * length, BODY[0]], ids)
        keys = [None, *range(length), None]
        for gone, other in itertools.product(range(1, length + 1), repeat=2):
            left = [n for n in range(length + 2) if n != gone]
            edited_keys = [keys[gone] if n == other else keys[n] for n in left]
            edited = [source[n] for n in left]
            found, _ = match(source, edited, certain(source, edited), keys, edited_keys)
            assert found == dict(enumerate(left)), (edited, edited_keys)


@pytest.mark.parametrize("names", [("Anna Kalnina", "Boris Ozols", "Clara Berzina", "Diana Liepa"), CITIES[:4]], ids=["people", "cities"])
def test_a_new_item_above_tells_that_the_ids_of_a_list_were_kept(names):
    """The names move on, the last item went and a new one stands first. If the ids had been
    given out again, it would have the first one."""
    for length in (2, 3, 4):
        source = [*_items(names[:length], KEPT), END]
        for id in ("5EED0001", ""):
            edited = [*_items(["Head office", *names[1:length]], [id, *KEPT]), END]
            assert _whole(source, edited) == {**{n: n - 1 for n in range(1, length)}, length: length}, edited


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_an_item_without_an_id_among_others_that_were_given_out_again(ids):
    """A sentence came first. One of the items behind it has no id, and its number is missing."""
    source, texts = [*_items(map(SENTENCES["cities"], range(1, 4)), ids), END], list(map(SENTENCES["cities"], range(4)))
    for lost in (None, 1, 2):
        edited = [*_items(texts, ["" if n == lost else id for n, id in enumerate(ids[:4])]), END]
        assert _whole(source, edited) == {n + 1: n for n in range(4)}, edited


@pytest.mark.parametrize("texts", [[SENTENCES["cities"](n) for n in range(3)], ["Yes", "No", "Not applicable"], ["2025", "2026", "2027"]],
                         ids=["sentences", "answers", "years"])
def test_what_another_list_says_again_does_not_decide_who_traded_places(texts):
    """All ids were kept, two items of the first list got each other's text, and the second
    list has the same texts."""
    traded = [texts[1], texts[0], texts[2]]
    for line in ([], [END]):
        source, edited = ([*_items(first, KEPT), *line, *_items(texts, KEPT[3:])] for first in (texts, traded))
        assert _whole(source, edited) == {n: n for n in range(len(source))}, edited


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_equal_sentences_beside_each_other_are_the_same_in_order(ids):
    """The ids were given out again after one of the others went. The list ends with two
    equal ones, and one of these has the id that it had."""
    for length in (1, 2, 4):
        texts = [*map(SENTENCES["cities"], range(length)), *[SENTENCES["cities"](length)] * 2]
        source = [*_items(texts, ids), END]
        for gone in range(length):
            left = [n for n in range(length + 2) if n != gone]
            edited = [*_items([texts[n] for n in left], ids), END]
            assert _whole(source, edited) == dict(enumerate([*left, length + 2])), edited


@pytest.mark.parametrize("answers", [("Yes",), ("Yes", "No"), ("Yes", "No", "Not applicable")], ids=["one", "two", "three"])
def test_a_question_moves_with_its_answers_when_the_ids_count_again(answers):
    """All paragraphs were counted again from 1. The answers under every question read the
    same, so neither their texts nor their ids tell which ones they are."""
    questions = ["Is the fire exit free?", "Are the extinguishers sealed?", "Is the alarm tested every month?"]
    size = len(answers) + 1
    blocks = [[(question, False), *((answer, True) for answer in answers)] for question in questions]
    for order in itertools.permutations(range(3)):
        rows = [[("Safety inspection of the site", False), *(row for n in some for row in blocks[n]), ("Inspector on duty that day:", False)]
                for some in (range(3), order)]
        source, edited = ([Paragraph(text, f"{n:08X}", listed) for n, (text, listed) in enumerate(some, 1)] for some in rows)
        found, _ = match(source, edited, certain(source, edited), [0] * len(source), [0] * len(edited))
        truth = [0, *(1 + size * n + k for n in order for k in range(size)), 1 + 3 * size]
        assert found == dict(enumerate(truth)), (order, found)


def _form(answers, order, ids):
    """Three questions with the same answers under each, between two lines, in this order."""
    questions = ["Is the fire exit free?", "Are the extinguishers sealed?", "Is the alarm tested every month?"]
    size = len(answers) + 1
    rows = [(BODY[1], False), *((text, bool(k)) for question in questions for k, text in enumerate((question, *answers))), (BODY[0], False)]
    places = [0, *(1 + size * n + k for n in order for k in range(size)), 1 + 3 * size]
    return [Paragraph(*rows[n][:1], ids[at], rows[n][1]) for at, n in enumerate(places)], places


@pytest.mark.parametrize("answers", [("Yes",), ("Yes", "No"), ("Yes", "No", "Not applicable")], ids=["one", "two", "three"])
def test_a_question_that_was_cut_and_pasted_takes_its_answers_along(answers):
    """Word keeps the ids of the others. The pasted paragraphs have new ones."""
    size = len(answers) + 1
    own = [f"{0x10000000 + 7919 * (n * n + 3):08X}" for n in range(20)]
    source, _ = _form(answers, range(3), own)
    for order in itertools.permutations(range(3)):
        _, places = _form(answers, order, own)
        for pasted in range(3):
            block = range(1 + size * pasted, 1 + size * (pasted + 1))
            if [n for n in order if n != pasted] != [n for n in range(3) if n != pasted]:
                continue
            ids = [f"5EED{n:04X}" if n in block else own[n] for n in places]
            edited, _ = _form(answers, order, ids)
            found, _ = match(source, edited, certain(source, edited), [0] * len(source), [0] * len(edited))
            assert found == dict(enumerate(places)), (order, pasted, found)


def test_a_question_without_ids_does_not_make_the_other_ids_wrong():
    """A tool had numbered all paragraphs. python-docx puts a question with its answers among
    the others and gives them no ids, so nobody numbered the paragraphs again. One answer is
    in the list of the last one now, and the new ones are in the list where it was."""
    source, _ = _form(("Yes", "No"), range(3), [f"{n + 1:08X}" for n in range(20)])
    new = [Paragraph("Is the first-aid kit complete?"), Paragraph("Yes", "", True), Paragraph("No", "", True)]
    keys = [int(n == 9) for n in range(len(source))]
    for place, other in itertools.product((1, 4, 7, 10), (2, 3, 5, 6)):
        edited = [*source[:place], *new, *source[place:]]
        now = [int(n in (other, 9)) for n in range(len(source))]
        found, _ = match(source, edited, certain(source, edited), keys, [*now[:place], 0, 0, 0, *now[place:]])
        assert found == {n + 3 * (n >= place): n for n in range(len(source))}, (place, other, found)


WITHOUT_ID = {"empty": Paragraph(""), "line": Paragraph("For information only."), "item": Paragraph("Keep a copy of this list.", "", True)}


def _with_one_more(edited, paired, extra):
    """The edited story with `extra` in each place, and what is paired then."""
    for place in range(len(edited) + 1):
        yield [*edited[:place], extra, *edited[place:]], {n + (n >= place): m for n, m in paired.items()}


@pytest.mark.parametrize("extra", WITHOUT_ID.values(), ids=WITHOUT_ID)
@pytest.mark.parametrize("ids", ["given-out-again", "kept"])
@pytest.mark.parametrize("texts", [CLAUSES[:4], [SENTENCES["cities"](n) for n in range(4)]], ids=["clauses", "cities"])
def test_a_paragraph_without_an_id_does_not_tell_who_the_others_are(texts, ids, extra):
    """Every paragraph had a number for its id. The items were put in another order. Then one
    more paragraph came without an id, or one that is no item lost its own."""
    texts = ["Checklist", *texts, *BODY]
    source = [Paragraph(text, id, text in texts[1:5]) for text, id in zip(texts, COUNTED)]
    for order in itertools.permutations(range(1, 5)):
        edited = [source[m] for m in (0, *order, 5, 6)]
        if ids == "given-out-again":
            edited = [p._replace(id=id) for p, id in zip(edited, COUNTED)]
        same = dict(enumerate((0, *order, 5, 6)))
        assert _whole(source, edited) == same
        for story, expected in _with_one_more(edited, same, extra):
            assert _whole(source, story) == expected, story
        for place in (0, 5, 6):
            story = [p._replace(id="") if n == place else p for n, p in enumerate(edited)]
            assert _whole(source, story) == same, story


@pytest.mark.parametrize("extra", WITHOUT_ID.values(), ids=WITHOUT_ID)
@pytest.mark.parametrize("labels", [CITIES[:4], [f"{1 + 7 * n} March 2025" for n in range(4)]], ids=["names", "dates"])
def test_labels_in_another_order_are_read_as_without_that_paragraph(labels, extra):
    """Two dates that traded places can have been typed again, so not every order is certain."""
    source = [Paragraph("Order", COUNTED[0]), *_items(labels, COUNTED[1:]), Paragraph(BODY[0], COUNTED[5])]
    for order in itertools.permutations(range(4)):
        edited = [source[0], *_items([labels[n] for n in order], COUNTED[1:]), source[5]]
        alone = _whole(source, edited)
        for story, expected in _with_one_more(edited, alone, extra):
            assert _whole(source, story) == expected, story


@pytest.mark.parametrize("extra", WITHOUT_ID.values(), ids=WITHOUT_ID)
def test_labels_that_moved_on_keep_their_ids_beside_a_paragraph_without_one(extra):
    """Dates are typed again sooner than sentences. All ids were kept, and those from the second
    item on became the next one. When every paragraph has an id, it can as well be that the
    second date went and the ids were given out again."""
    dates = [f"{1 + 7 * n} March 2025" for n in range(5)]
    source = [Paragraph("Dates", COUNTED[0]), *_items(dates[:4], COUNTED[1:]), Paragraph(BODY[0], COUNTED[5])]
    edited = [source[0], *_items([dates[0], *dates[2:]], COUNTED[1:]), source[5]]
    kept = {n: n for n in range(6)}
    for story, expected in _with_one_more(edited, kept, extra):
        assert _whole(source, story) == expected, story
    assert _whole(source, [edited[0]._replace(id=""), *edited[1:]]) == kept


QUESTIONS = ("Insurance of the goods during transport", "Storage of the goods at the port", "Penalties for late delivery",
             "Return of empty containers")
SENTENCE = "This provision is not applicable."


def _questions(answers, ids, questions=QUESTIONS):
    """A form in which one answer stands under each question, and which row was which."""
    rows = [Paragraph("Annex to the framework contract"), *(p for question, answer in zip(questions, answers) for p in (
        Paragraph(question), Paragraph(answer, "", True))), Paragraph(BODY[0])]
    return [p._replace(id=id) for p, id in zip(rows, ids)]


@pytest.mark.parametrize("extra", [None, *WITHOUT_ID.values()], ids=["nothing", *WITHOUT_ID])
@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "random"])
@pytest.mark.parametrize("choices", [("Yes", "No"), ("Low", "Medium", "High"), (SENTENCE, *CLAUSES[:2])], ids=["yes-no", "risks", "sentences"])
def test_answers_that_were_corrected_stay_with_their_questions(choices, ids, extra):
    """All ids were kept. "No" occurs once, and is under another question now."""
    for old in itertools.product(choices, repeat=3):
        for new in itertools.product(choices, repeat=3):
            if sum(a != b for a, b in zip(old, new)) == 2 and len({*old, *new}) < len({*old}) + len({*new}):
                if len({*old}) == 3 and choices[0] == SENTENCE:
                    continue  # sentences that all differ are the same ones in another place
                source, edited = (_questions(answers, ids, QUESTIONS[:3]) for answers in (old, new))
                same = {n: n for n in range(len(source))}
                stories = [(edited, same)] if extra is None else [
                    # Not a line between a question and its answer, or an item beside an answer.
                    some for place, some in enumerate(_with_one_more(edited, same, extra))
                    if not extra.text or place not in ((2, 3, 4, 5, 6, 7) if extra.listed else (2, 4, 6))]
                for story, expected in stories:
                    found = _whole(source, story)
                    assert found.items() <= expected.items() and {n for n in found if story[n].listed} == {
                        n for n in expected if story[n].listed}, (story, found)


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "random"])
def test_an_answer_does_not_take_the_place_of_the_one_that_went_with_its_question(ids):
    """The ids were kept. The answer above says now what that one said, and so does the next one."""
    source = _questions((CLAUSES[0], SENTENCE, SENTENCE, CLAUSES[1]), ids)
    edited = [*source[:2], source[2]._replace(text=SENTENCE), *source[5:]]
    assert _whole(source, edited) == {0: 0, 1: 1, 2: 2, **{n: n + 2 for n in range(3, 8)}}


def test_a_label_that_stays_under_its_question_is_the_same_whatever_its_id_is():
    """The first question went, the ids count again, and another question came without ids."""
    source = _questions(("Yes", "No", "Yes"), COUNTED, QUESTIONS[:3])
    left = _questions(("No", "Yes"), COUNTED, QUESTIONS[1:3])
    came = [Paragraph("Protection of personal data"), Paragraph("Yes", "", True)]
    for place in (1, 3, 5):
        found = _whole(source, [*left[:place], *came, *left[place:]])
        answers = {n + 2 * (n >= place): m for n, m in ((2, 4), (4, 6))}
        assert answers.items() <= found.items(), (place, found)


def test_an_answer_is_not_the_one_that_had_its_id_under_another_question():
    """The second question went with its answer and the ids count again, so the third answer
    has the id of the second one, and the same text. A question came, with an answer like it."""
    source = _questions([SENTENCE] * 3, COUNTED, QUESTIONS[:3])
    left = _questions([SENTENCE] * 2, COUNTED, (QUESTIONS[0], QUESTIONS[2]))
    same = {0: 0, 1: 1, 2: 2, 3: 5, 4: 6, 5: 7}
    assert _whole(source, left) == same
    came = [Paragraph("Protection of personal data"), Paragraph(SENTENCE, "", True)]
    assert _whole(source, [*left[:-1], *came, left[-1]]) == {**{n: m for n, m in same.items() if n < 5}, 7: 7}
    # Two answers changed and an empty paragraph came first: no question moved.
    source = _questions((SENTENCE, SENTENCE, CLAUSES[0], SENTENCE), COUNTED)
    edited = _questions((CLAUSES[1], SENTENCE, SENTENCE, SENTENCE), COUNTED)
    edited = [p._replace(id=id) for p, id in zip([edited[0], Paragraph(""), *edited[1:]], COUNTED)]
    found = _whole(source, edited)
    assert {n: m for n, m in found.items() if edited[n].listed} == {3: 2, 5: 4, 7: 6, 9: 8}


@pytest.mark.parametrize("headings", [
    [f"Year {2021 + n}" for n in range(5)], [f"Article {n + 1}" for n in range(5)], [f"{9 + n}:00" for n in range(5)]],
    ids=["years", "articles", "times"])
@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "random"])
def test_an_item_with_its_text_and_id_does_not_go_with_a_heading_that_moved_on(headings, ids):
    """Only the headings were typed again. "Year 2022" stands above the item of 2021 now."""
    answers = (CLAUSES[0], SENTENCE, SENTENCE, CLAUSES[1])
    source, edited = (_questions(answers, ids, some) for some in (headings[:4], headings[1:]))
    assert _whole(source, edited) == {n: n for n in range(len(source))}


@pytest.mark.parametrize("question", [
    "Does the policy cover the year {}?", "Действует ли договор в {} году?",
    "Was the rent for the year {0} paid in full before the end of {0}?"], ids=["english", "russian", "twice"])
@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "random"])
@pytest.mark.parametrize("answers", [("Yes", "No"), (SENTENCE, CLAUSES[0])], ids=["labels", "sentences"])
def test_answers_and_questions_agree_when_a_number_in_the_questions_moves_on(answers, ids, question):
    """The questions and the answers are in their places, whatever text the next question had."""
    for size in (2, 3, 4, 5):
        for some in itertools.product(answers, repeat=size):
            source = _questions(some, ids, [question.format(2021 + n) for n in range(size)])
            for step in (1, -1, 2, 10):
                edited = _questions(some, ids, [question.format(2021 + n + step) for n in range(size)])
                assert _whole(source, edited) == {n: n for n in range(len(source))}, (some, step)
            for gone in range(size) if ids is COUNTED else ():  # one went, and the ids count again
                left = [n for n in range(size) if n != gone]
                edited = _questions([some[n] for n in left], ids, [question.format(2021 + n) for n in left])
                found = _whole(source, edited)
                assert {n: m for n, m in found.items() if edited[n].listed} == {2 * n + 2: 2 * m + 2 for n, m in enumerate(left)}, (some, gone)


def test_a_question_whose_answer_was_found_by_it_is_that_question():
    """The second answer went without its question, and the ids count again: the third question
    has the id of that answer now. Then a question came without ids."""
    source = _questions(("No", "No", "No"), COUNTED, QUESTIONS[:3])
    left = [p._replace(id=id) for p, id in zip([*source[:4], *source[5:]], COUNTED)]
    edited = [*left[:3], Paragraph("Protection of personal data"), Paragraph("No", "", True), *left[3:]]
    assert _whole(source, edited) == {0: 0, 1: 1, 2: 2, 5: 3, 6: 5, 7: 6, 8: 7}


def test_answers_that_went_to_other_questions_with_their_ids_are_followed():
    """Word moves a paragraph with its id. The questions stayed."""
    source = _questions((CLAUSES[0], SENTENCE, CLAUSES[1], SENTENCE), KEPT)
    for places in ((0, 1, 4, 3, 2, 5, 6, 7, 8, 9), (0, 1, 6, 3, 2, 5, 4, 7, 8, 9)):
        assert _whole(source, [source[n] for n in places]) == dict(enumerate(places))


@pytest.mark.parametrize("ids", [COUNTED, KEPT, [""] * 12], ids=["counted", "random", "none"])
def test_a_heading_with_an_empty_paragraph_between_its_items_is_no_question(ids):
    """The first of its two items went with the empty paragraph behind it, or came."""
    heading, keys = Paragraph("The rules of this house at a glance"), Paragraph("The keys to the building and the cellar")
    rows = [heading, Paragraph(SENTENCE, "", True), Paragraph(""), Paragraph(CLAUSES[0], "", True), keys, Paragraph(SENTENCE, "", True)]
    source = [p._replace(id=id) for p, id in zip(rows, ids)]
    found = _whole(source, [source[0], *source[3:]])
    assert found == {0: 0, 1: 3, 2: 4, 3: 5}
    found = _whole([source[0], *source[3:]], source)
    assert (found.get(1), found[3], found[5]) == (None, 1, 3)


def test_an_item_that_says_the_same_as_two_others_now_does_not_take_the_place_of_one():
    """A list with empty paragraphs between its items, whose ids count and were kept."""
    texts = ("Report", "Heating", SENTENCE, "", CLAUSES[0], "", SENTENCE, "Keys", CLAUSES[1], BODY[0])
    source = [Paragraph(text, id, text in (SENTENCE, *CLAUSES)) for text, id in zip(texts, COUNTED)]
    edited = [*source[:4], source[4]._replace(text=SENTENCE), *source[5:]]
    assert _whole(source, edited) == {n: n for n in range(len(source))}


@pytest.mark.parametrize("extra", [None, WITHOUT_ID["empty"]], ids=["nothing", "empty"])
def test_a_sentence_that_moved_to_the_top_is_found_when_the_first_one_was_replaced(extra):
    """The ids count again. Nobody types a whole sentence that is there already."""
    source = [Paragraph("Checklist", COUNTED[0]), *_items(CLAUSES[:3], COUNTED[1:]), Paragraph(BODY[0], COUNTED[4])]
    edited = [source[0], *_items((CLAUSES[2], CLAUSES[1], CLAUSES[4]), COUNTED[1:]), source[4], *([extra] if extra else [])]
    found = _whole(source, edited)
    assert (found[1], found[2], found.get(3) in (None, 1)) == (3, 2, True)


def test_equal_answers_are_not_all_looked_up_for_each_one(monkeypatch):
    """Twice as many took four times as long: each one was looked for among all the others."""
    class Place(int):
        looked_at = 0
        __hash__ = int.__hash__

        def __eq__(self, other):
            Place.looked_at += 1
            return super().__eq__(other)

    def looked_at(count):
        source = _items(["This provision is not applicable."] * count, [f"{0x41410000 + 7919 * n:08X}" for n in range(count)])
        signs = paragraph_matching._Signs(source, [*source[:-1], source[-1]._replace(text="The updated terms apply here.")])
        pairs = signs._of_several()
        monkeypatch.setattr(signs, "_agreed", {n: Place(m) for n, m in signs._agreed.items()})
        Place.looked_at = 0
        assert signs._of_several() == pairs
        return Place.looked_at

    assert looked_at(400) <= max(3 * looked_at(200), 10 * 400)


@pytest.mark.parametrize("change", ["nothing", "numbers", "added", "removed", "corrected"])
def test_a_chapter_that_moved_past_a_form_is_found_again_without_ids(change):
    """The clauses occur once and stand there word for word. The answers of the form occur
    several times, and one more thing changed: the numbers of both chapters, or a clause."""
    form = _form(("Yes", "No", "Not applicable"), range(3), [""] * 20)[0][1:-1]
    clauses = [Paragraph(text, "", True) for text in CLAUSES[:4]]
    numbers = ("1. ", "2. ") if change == "numbers" else ("", "")
    source = [Paragraph(numbers[0] + "Safety inspection"), *form, Paragraph(numbers[1] + "Duties of the supplier"), *clauses]
    first = len(form) + 1
    chapter = [(Paragraph(numbers[0] + "Duties of the supplier"), first), *((p, first + 1 + n) for n, p in enumerate(clauses))]
    if change == "added":
        chapter.append((Paragraph(CLAUSES[5], "", True), None))
    elif change == "removed":
        del chapter[2]
    elif change == "corrected":
        chapter[2] = Paragraph(CLAUSES[1].replace("thirty", "sixty"), "", True), first + 2
    rows = [*chapter, (Paragraph(numbers[1] + "Safety inspection"), 0), *((p, 1 + n) for n, p in enumerate(form))]
    for some, places in ((source, rows), ([p for p, _ in rows], None)):  # and the other way round
        edited = [p for p, _ in rows] if places else source
        found, _ = match(some, edited, certain(some, edited), [0] * len(some), [0] * len(edited))
        truth = {n: m for n, (_, m) in enumerate(rows) if m is not None}
        truth = truth if places else {m: n for n, m in truth.items()}
        assert found.items() <= truth.items(), found
        same = {n for n, m in truth.items() if edited[n].text == some[m].text and edited[n].text in CLAUSES}
        assert same <= found.keys(), (change, bool(places), found)


def test_chapters_with_the_same_list_trade_places_with_their_items():
    headings = ("Chapter one: the office on the ground floor", "Chapter two: the storage in the basement")
    source = _items([BODY[1], headings[0], *CLAUSES[:3], headings[1], *CLAUSES[:3], BODY[0]], COUNTED)
    edited = _items([BODY[1], headings[1], *CLAUSES[:3], headings[0], *CLAUSES[:3], BODY[0]], COUNTED)
    assert _whole(source, edited) == dict(enumerate([0, 5, 6, 7, 8, 1, 2, 3, 4, 9]))


@pytest.mark.parametrize("reworded", ["Keep all signed certificates from the vendor.", "Subject to written approval by the board."],
                         ids=["half-of-the-words", "other-words"])
def test_a_list_that_was_pasted_once_more_does_not_take_the_place_of_the_old_one(reworded):
    """The copy has new ids. One item of the old list got other words, so its old ones stand
    in the copy only."""
    for length in (2, 3, 5):
        source = [*_items(CLAUSES[:length], KEPT), END]
        for n in range(length):
            old = [*CLAUSES[:n], reworded, *CLAUSES[n + 1:length]]
            for line in ([], [END]):
                edited = [*_items(old, KEPT), *line, *_items(CLAUSES[:length], [f"5EED{k:04X}" for k in range(length)]), *([] if line else [END])]
                found = _whole(source, edited)
                assert found == {**{k: k for k in range(length)}, edited.index(END): length}, (edited, found)


@pytest.mark.parametrize("ids", [COUNTED, KEPT], ids=["counted", "given-out-again"])
def test_an_item_with_entirely_other_words_is_not_found_by_an_id_that_was_given_out_again(ids):
    """One item went or a paragraph came, and one or two others were translated. Nobody can
    tell which ones they were, but the id is that of another one."""
    german = ("Im Labor ist ein Kittel zu tragen.", "Unterlagen lange aufbewahren.", "Rechnungen binnen Monatsfrist begleichen.")
    source = _items([BODY[1], *CLAUSES[:4], BODY[0]], ids)
    for changed in ((1,), (2,), (3,), (1, 2), (2, 3), (3, 4)):
        texts = [german[changed.index(n)] if n in changed else p.text for n, p in enumerate(source)]
        for gone in (n for n in range(1, 5) if n not in changed):
            left = [n for n in range(6) if n != gone]
            reliable, _ = match(source, (edited := _items([texts[n] for n in left], ids)), certain(source, edited), [0] * 6, [0] * 5)
            assert reliable.items() <= dict(enumerate(left)).items(), (edited, reliable)
        edited = _items([texts[0], "Please read these rules carefully.", *texts[1:]], ids)
        reliable, _ = match(source, edited, certain(source, edited), [0] * 6, [0] * 7)
        assert reliable.items() <= {n + (n > 0): n for n in range(6)}.items(), (edited, reliable)


def test_reworded_paragraphs_are_not_all_read_again_for_each_one(monkeypatch):
    """20,000 of them took 9 seconds: each one looked at all the others."""
    in_place, reads = paragraph_matching._Signs._in_place, []

    class Pairs(dict):
        def values(self):
            reads.append(len(self))
            return super().values()

    monkeypatch.setattr(paragraph_matching._Signs, "_in_place", lambda signs: tuple(map(Pairs, in_place(signs))))
    count = 300
    source, edited = ([Paragraph(f"Deliver form {n} to the office{end}.", f"{0x10000000 + 7919 * n:08X}", True) for n in range(count)]
                      for end in ("", " now"))
    assert _whole(source, edited) == {n: n for n in range(count)}
    assert count <= sum(reads) < 5 * count


def test_nothing_but_the_ids_moved_on():
    """The ids count through several parts of the file, and one paragraph more came before
    this one."""
    for ids in (COUNTED, KEPT):
        for length in (2, 3, 7):
            texts = [SENTENCES["cities"](n) for n in range(length)]
            source, edited = ([*_items(texts, ids[shift:]), Paragraph(BODY[0], "5EED0001")] for shift in (2, 3))
            assert _whole(source, edited) == {n: n for n in range(length + 1)}


def test_an_item_that_replaced_another_one_is_new():
    """Nothing around it moved on. It has other words, and a new id or none."""
    for id in ("5EED", ""):
        assert 1 not in certain(*(story(side)[0] for side in ("a#a7 fee#b3 b#c9", f"a#a7 price{'#' * bool(id)}{id} b#c9")))


@pytest.mark.parametrize("length", [3, 9, 12])
@pytest.mark.parametrize("label", LABELS)
def test_labels_that_go_round_stay_in_their_places(label, length):
    """December takes the place of January. All texts are still there, and so are the ids."""
    ids = [f"{7919 * (n * n + 3):08X}" for n in range(length)]
    texts = [LABELS[label](n + 1) for n in range(length)]
    for round_ in ([*texts[1:], texts[0]], [texts[-1], *texts[:-1]]):
        assert certain(*([Paragraph(*item) for item in zip(side, ids)] for side in (texts, round_))) == {
            n: n for n in range(length)}


@pytest.mark.parametrize("length", [3, 9, 12])
@pytest.mark.parametrize("label", LABELS)
def test_ids_given_out_again_are_not_believed_in_a_long_row(label, length):
    """The first item went, or a new one came before it, and every id names the next one."""
    counted = [f"{n + 1:08X}" for n in range(length + 1)]
    others = [f"{7919 * (n * n + 3):08X}" for n in range(length + 1)]
    texts = [LABELS[label](n + 1) for n in range(length)]
    for ids in (counted, others):
        whole, short, long = ([Paragraph(*item) for item in zip(side, ids)] for side in (texts, texts[1:], ["new one", *texts]))
        assert certain(whole, short) == {n: n + 1 for n in range(length - 1)}
        assert certain(whole, long) == {n + 1: n for n in range(length)}
    # They count, and one item went from the top to the end.
    moved = [*texts[1:], texts[0]]
    assert certain(*([Paragraph(*item) for item in zip(side, counted)] for side in (texts, moved))) == {
        n: (n + 1) % length for n in range(length)}


@pytest.mark.parametrize("after", ["", " end", " end#e7"], ids=["nothing", "no-id", "id"])
def test_what_follows_two_names_does_not_decide_which_is_which(after):
    """Similar names that trade places were reworded. Others moved. The paragraph after
    them stays as it is, and whether it has an id tells nothing about them."""
    last = {2: 2} if after else {}
    for one, two in (("Year_2025", "Year_2026"), ("fees_for_2025", "fees_for_2026"), ("FY2025", "FY2026")):
        assert paired(f"{one}#a7 {two}#d1{after}", f"{two}#a7 {one}#d1{after}")[0] == {0: 0, 1: 1, **last}
        assert paired(f"{one}#a7 {two}#d1{after}", f"{two}#d1 {one}#a7{after}")[0] == {0: 1, 1: 0, **last}
    assert paired(f"Spring#a7 Humid#d1{after}", f"Humid#a7 Spring#d1{after}")[0] == {0: 1, 1: 0, **last}


@pytest.mark.parametrize("step", [1, -1])
def test_a_long_row_apart_keeps_its_places_without_ids(step):
    """Each label crosses the paragraph beside it. Rewording them all explains it better."""
    for length in range(2, 16):
        before, after = ([Paragraph(text, "") for n in range(length) for text in (
            f"fees for the year {2010 + n + later}", f"plain text {n}")] for later in (0, step))
        assert _whole(before, after) == {n: n for n in range(2 * length)}, length


@pytest.mark.parametrize(("before", "now", "same"), [
    ("2025", "2026", True), ("FY2025", "FY2026", True), ("Box", "Boxes", True), ("Q3-2025", "Q4-2025", True),
    ("Spring", "Humid", False), ("7", "8", False), ("a1", "a2", False), ("2025", "1999", False),
    ("Tax", "Tax and duties for all goods", True), ("Tax", "Taxes and duties", False), ("", "2026", False),
])
def test_a_single_word_can_be_reworded_in_part(before, now, same):
    assert bool(paragraph_matching._reworded(*map(paragraph_matching._words, (before, now)))) is same


@pytest.mark.parametrize("label", [
    lambda n: str(2020 + n), lambda n: f"FY{2020 + n}", lambda n: "123456789"[n], lambda n: "abcdefghi"[n] * 5,
    lambda n: f"fees for the year {2020 + n}"], ids=["years", "FY", "digits", "names", "sentences"])
def test_labels_that_move_on_keep_their_ids_in_random_stories(label):
    """A row of items, each with the name of the next one, side by side or apart.
    Other paragraphs come, go and move at the same time. The ids are the truth."""
    rng = random.Random(5195)
    for _ in range(400):
        others = [f"plain text {n}" for n in range(rng.randint(2, 8))]
        row = rng.randint(2, 4)
        places = [rng.randrange(len(others) + 1)] * row if rng.random() < 0.6 else sorted(
            rng.choices(range(len(others) + 1), k=row))
        first = rng.randrange(9 - row)
        before = []
        for n in range(len(others) + 1):
            before += [(first + number, None) for number, place in enumerate(places) if place == n]
            before += [(None, text) for text in others[n:n + 1]]
        ids = [f"{rng.randrange(1 << 31):08X}" for _ in before]
        after = [(label(number + 1) if text is None else text, id) for (number, text), id in zip(before, ids)]
        for item in rng.sample([item for item in after if item[0] in others], rng.randint(0, 2)):
            after.remove(item)
            if rng.random() < 0.5:
                after.insert(rng.randint(0, len(after)), item)
        if rng.random() < 0.5:
            after.insert(rng.randint(0, len(after)), ("a new paragraph", f"{rng.randrange(1 << 31):08X}"))
        source = [Paragraph(label(number) if text is None else text, id) for (number, text), id in zip(before, ids)]
        edited = [Paragraph(*item) for item in after]
        known = match(source, edited, certain(source, edited), [0] * len(source), [0] * len(edited))[0]
        assert known == {n: ids.index(id) for n, (_, id) in enumerate(after) if id in ids}, (source, edited)


def test_names_that_move_on_in_long_random_stories():
    """Some items take the name of the next one of their kind. All keep their places."""
    rng = random.Random(1954)
    for index in range(400):
        years = sorted(rng.sample(range(12), rng.randint(2, 4)))
        before = [f"plain text {n}" for n in range(12)]
        after = list(before)
        for number, n in enumerate(years):
            before[n], after[n] = (f"fees for the year {2020 + number + later}" for later in (0, 1))
        ids = [f"{rng.randrange(1 << 31):08X}" if index % 2 else "" for _ in before]
        found = certain(*([Paragraph(text, id) for text, id in zip(side, ids)] for side in (before, after)))
        known = match(*([Paragraph(text, id) for text, id in zip(side, ids)] for side in (before, after)),
                      found, [0] * 12, [0] * 12)[0]
        assert index % 2 == 0 or known == {n: n for n in range(12)}, (before, after)
        # Without ids neighbours can also be one that went and one that came.
        assert all(known.get(n) == n for n in range(12) if n not in years), (before, after)
        if all(b - a > 1 for a, b in zip(years, years[1:])):
            assert known == {n: n for n in range(12)}, (before, after)


def _longest(a, b):
    row = [0] * (len(b) + 1)
    for x in a:
        corner = 0
        for j, y in enumerate(b, 1):
            corner, row[j] = row[j], corner + 1 if x == y else max(row[j], row[j - 1])
    return row[-1]


def test_both_alignments_find_the_longest_common_order():
    rng = random.Random(195)
    for _ in range(3000):
        new, old = ([rng.choice("abc") for _ in range(rng.randint(0, 9))] for _ in range(2))
        for pairs in (_equal(new, old), _heaviest(len(new), len(old), lambda n, m: int(new[n] == old[m]))):
            assert len(pairs) == _longest(new, old)
            assert all(new[n] == old[m] for n, m in pairs)
            assert all(n < k and m < l for (n, m), (k, l) in zip(pairs, pairs[1:]))


@pytest.mark.parametrize("count", [300, 20_000])
def test_one_new_paragraph_among_thousands_with_one_text(count):
    """Two lists take turns. A pair one place off would blame every item."""
    old = [Paragraph("no")] * count
    keys = ["a", "b"] * (count // 2)
    new_keys = [*keys[:count // 3], "b", *keys[count // 3:count // 2], *keys[count // 2 + 1:]]
    reliable, _ = match(old, [Paragraph("no")] * len(new_keys), {}, keys, new_keys)
    assert all(keys[m] == new_keys[n] for n, m in reliable.items())
    assert len(reliable) >= count - 1


def test_past_the_limit_nothing_is_paired(monkeypatch):
    monkeypatch.setattr(paragraph_matching, "MAX_DIFFERENCES", 10)
    old, new = (["ab"[(n + shift) % 2] for n in range(1000)] for shift in (0, 1))
    assert len(_equal(new, old)) == 999
    rng = random.Random(1)
    old, new = ([rng.choice("ab") for _ in range(1000)] for _ in range(2))
    assert _equal(new, old) is None
    assert match([Paragraph("no")] * 1000, [Paragraph("no")] * 1001, {}, old, [*new, "a"]) == ({}, {})
