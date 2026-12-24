"""Which paragraph was which, when texts repeat and ids may or may not be kept."""
from __future__ import annotations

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
