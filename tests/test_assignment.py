"""The assignment of edited to source items, against an exhaustive search."""
from __future__ import annotations

import random
from fractions import Fraction
from functools import lru_cache

import pytest

from ooxml_integrity.assignment import Assignment

HALF = Fraction(1, 2)


def assign(source_keys, edited_keys, alike):
    result = Assignment(source_keys, edited_keys)
    kept = len(result.edited_of)
    result.reword(lambda left, right: {
        i: {j: alike[i, j] for j in right if (i, j) in alike} for i in left})
    assert len(result.edited_of) == kept  # a rewording never costs a kept pair
    return result


def test_a_kept_pair_gives_way_when_another_is_free():
    # Source 0 can keep either edited item. Source 1 can only be reworded as item 0.
    result = assign([("x",), ("y",)], [("x",), ("x",)], {(1, 0): HALF})
    assert (result.edited_of, result.reworded) == ({0: 1}, {1: 0})


def test_a_kept_pair_is_never_given_up_for_two_rewordings():
    result = assign([("x",), ("y",)], [("x",), ()], {(0, 1): HALF, (1, 0): HALF})
    assert (result.edited_of, result.reworded) == ({0: 0}, {})


def test_the_lost_item_can_be_the_one_that_has_a_rewording():
    # One edited item for two equal source items, and only the first has a rewording.
    result = assign([("x",), ("x",)], [("x",), ()], {(0, 1): HALF})
    assert (result.edited_of, result.reworded) == ({1: 0}, {0: 1})


def test_the_closest_item_is_served_first():
    result = assign([("a",), ("b",), ("c",)], [()], {(0, 0): HALF, (1, 0): Fraction(3, 4), (2, 0): HALF})
    assert result.reworded == {1: 0}


@pytest.mark.parametrize("seed", range(4))
def test_random_graphs_reach_the_best_assignment(seed):
    rng = random.Random(seed)
    for _ in range(1500):
        sources, edits, keys = rng.randint(1, 6), rng.randint(0, 6), rng.randint(1, 6)
        source_keys = [tuple(rng.sample(range(keys), rng.randint(1, min(2, keys)))) for _ in range(sources)]
        edited_keys = [tuple(rng.sample(range(keys), rng.randint(0, min(3, keys)))) for _ in range(edits)]
        kept = {(i, j) for i in range(sources) for j in range(edits)
                if not set(source_keys[i]).isdisjoint(edited_keys[j])}
        density = rng.choice((0.15, 0.4, 0.7))
        alike = {(i, j): Fraction(rng.randint(1, 4), 4) for i in range(sources) for j in range(edits)
                 if (i, j) not in kept and rng.random() < density}

        @lru_cache(None)
        def best(i, used):
            if i == sources:
                return 0, 0
            found = best(i + 1, used)
            for j in range(edits):
                if not used >> j & 1 and ((i, j) in kept or (i, j) in alike):
                    a, b = best(i + 1, used | 1 << j)
                    found = max(found, (a + 1, b) if (i, j) in kept else (a, b + 1))
            return found

        result = assign(source_keys, edited_keys, alike)
        assert (len(result.edited_of), len(result.reworded)) == best(0, 0)
        chosen = [*result.edited_of.values(), *result.reworded.values()]
        assert len(chosen) == len(set(chosen))
        assert set(result.edited_of.items()) <= kept and set(result.reworded.items()) <= set(alike)


def test_many_equal_items_are_one_key():
    count = 20_000
    result = assign([("same",)] * count, [("same",)] * (count - 1), {})
    assert len(result.edited_of) == count - 1


@pytest.mark.parametrize("seed", range(3))
def test_items_that_share_an_answer_get_what_separate_answers_give(seed):
    """Equal source items may pass one dictionary. It is searched once for all of them."""
    rng = random.Random(seed)
    for _ in range(1000):
        edits, kinds = rng.randint(1, 8), rng.randint(1, 3)
        answers = [{j: Fraction(rng.randint(1, 4), 4) for j in range(edits) if rng.random() < 0.6} for _ in range(kinds)]
        owners = [rng.randrange(kinds) for _ in range(rng.randint(1, 9))]
        keys = [("k", kind) if rng.random() < 0.3 else () for kind in owners]
        edited_keys = [("k", rng.randrange(kinds)) if rng.random() < 0.3 else () for _ in range(edits)]
        results = []
        for answer in (lambda kind: answers[kind], lambda kind: dict(answers[kind])):
            result = Assignment(keys, edited_keys)
            result.reword(lambda left, right: {i: answer(owners[i]) for i in left if answers[owners[i]]})  # noqa: B023
            results.append((result.edited_of, result.reworded))
        assert results[0] == results[1]


def test_many_equal_items_with_one_answer_take_one_search():
    """Quadratic before: 20,000 items looked at the same 19,999 candidates each."""
    count = 20_000
    result = Assignment([()] * count, [()] * (count - 1))
    answer = dict.fromkeys(range(count - 1), HALF)
    result.reword(lambda left, right: dict.fromkeys(left, answer))
    assert len(result.reworded) == count - 1
