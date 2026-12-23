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
