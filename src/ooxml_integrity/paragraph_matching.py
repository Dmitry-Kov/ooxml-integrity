"""Which paragraph of an edited story was which paragraph of the source.

FID019 asks what one paragraph showed before the edit, so a wrong pair is a wrong
answer. Pairs are made from the most to the least reliable sign:

1. A text that occurs once in both stories.
2. ``w14:paraId``, when it occurs once in both. Word keeps it while the text of a
   paragraph changes, but nothing obliges a tool to: some number all paragraphs
   again while saving, and then an id names another paragraph. An id is believed
   unless the texts say otherwise, for the paragraph itself or for the nearest
   one with a text of its own on either side.
3. Between those, equal texts in order. Repeated ones can be aligned in several
   ways. An item that stayed in its list (a key the caller gives) is worth a third
   more than one that did not: three items may have changed their lists, but when
   five in a row seem to, one was added and another removed.
4. What is left between them is a rewording when it keeps half of the words. If
   it does not, and as many paragraphs came as went, they only share a place.
"""
from __future__ import annotations

import collections
import re
from bisect import bisect_left
from collections.abc import Callable, Hashable, Iterator, Sequence
from typing import NamedTuple

#: Pairs of paragraphs to align with texts and lists weighed together, between two
#: known ones. Past it, those that kept both are aligned first and the other equal
#: texts between them.
MAX_WEIGHED_PAIRS = 100_000
#: Lines that may differ in such a longer stretch. Past it nothing is paired there.
MAX_DIFFERENCES = 1_000
#: Pairs of other paragraphs to compare word by word, likewise.
MAX_REWORDED_PAIRS = 10_000
_CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
_WORDS = re.compile(rf"[{_CJK}]|[^\W{_CJK}]+")


class Paragraph(NamedTuple):
    text: str
    #: w14:paraId, or "" without one
    id: str = ""


def _once(values: Sequence[str]) -> dict[str, int]:
    """The values that occur once, with their positions. The empty one says nothing."""
    counts = collections.Counter(values)
    return {value: n for n, value in enumerate(values) if value and counts[value] == 1}


def _counted(ids: list[str]) -> bool:
    """Whether ids are 1, 2, 3 and so on in the order of the text."""
    for base in (16, 10):
        try:
            numbers = [int(value, base) for value in ids]
        except ValueError:
            continue
        if len(numbers) > 1 and all(b - a == 1 for a, b in zip(numbers, numbers[1:])):
            return True
    return False


def certain(source: Sequence[Paragraph], edited: Sequence[Paragraph]) -> dict[int, int]:
    """Edited position -> source position, for texts and ids that occur once in both."""
    texts, ids = ([_once([getattr(p, name) for p in side]) for side in (source, edited)] for name in ("text", "id"))
    pairs = {n: texts[0][text] for text, n in texts[1].items() if text in texts[0]}
    written = [[p.id for p in side if p.id] for side in (source, edited)]
    if len(written[0]) != len(written[1]) and all(map(_counted, written)):
        return pairs  # counted again while saving: such an id is a place
    # Where the texts are sure, do the ids agree with them? An id that is only
    # new, or gone, says nothing about the others.
    signs, wrong = [], set()
    instead: dict[int, tuple[int, int]] = {}
    for n in sorted(pairs):
        m = pairs[n]
        before, now = source[m].id, edited[n].id
        if before == now:
            signs += [n] if now else []
            continue
        # A text can also be typed again somewhere. Then the paragraph that had it
        # keeps its id, or one with another id got it, and was reworded.
        kept, had = ids[1].get(before), ids[0].get(now)
        if had is None and kept is not None and kept not in pairs and _reworded(
                _words(source[m].text), _words(edited[kept].text)):
            instead[n] = kept, m
        elif kept is None and had is not None and _reworded(_words(source[had].text), _words(edited[n].text)):
            instead[n] = n, had
        elif kept is not None or had is not None:
            signs.append(n)
            wrong.add(n)

    def believed(n: int) -> bool:
        at = bisect_left(signs, n)
        return not wrong.intersection(signs[max(at - 1, 0):at + 1])

    taken = set(pairs.values())
    for n, (kept, m) in instead.items():
        if believed(n) and (m == pairs[n] or m not in taken):
            taken.discard(pairs.pop(n))
            pairs[kept] = m
            taken.add(m)
    for value, n in ids[1].items():
        at_source = ids[0].get(value)
        if at_source is not None and n not in pairs and at_source not in taken and believed(n):
            pairs[n] = at_source
            taken.add(at_source)
    return pairs


def _in_order(pairs: dict[int, int]) -> list[tuple[int, int]]:
    """As many of the pairs as possible that stand in one order on both sides."""
    ordered = sorted(pairs.items())
    ends: list[int] = []  # smallest last source position of a chain, by length
    last: list[int] = []
    previous: list[int | None] = []
    for index, (_, m) in enumerate(ordered):
        at = bisect_left(ends, m)
        previous.append(last[at - 1] if at else None)
        ends[at:at + 1], last[at:at + 1] = [m], [index]
    out = []
    index_or_none: int | None = last[-1] if last else None
    while index_or_none is not None:
        out.append(ordered[index_or_none])
        index_or_none = previous[index_or_none]
    return out[::-1]


def _words(text: str) -> collections.Counter:
    return collections.Counter(_WORDS.findall(text))


def _reworded(before: collections.Counter, now: collections.Counter) -> int:
    """How many words two texts share, if that is half of the first one's."""
    kept = sum((before & now).values())
    return kept if kept * 2 >= sum(before.values()) else 0


def _gaps(known: list[tuple[int, int]], length: int, source_length: int) -> Iterator[tuple[range, range]]:
    """What stands before, between and after pairs in order: (edited, source) positions."""
    start = source_start = 0
    for n, m in [*known, (length, source_length)]:
        yield range(start, n), range(source_start, m)
        start, source_start = n + 1, m + 1


def match(source: Sequence[Paragraph], edited: Sequence[Paragraph], known: dict[int, int],
          source_keys: Sequence[Hashable], edited_keys: Sequence[Hashable],
          ) -> tuple[dict[int, int], dict[int, int]]:
    """Pairs of the other paragraphs, given the certain ones: (reliable, by place alone).

    Both map edited to source positions. Paragraphs without a text are paired by
    their id or not at all.
    """
    reliable = dict(known)
    by_place: dict[int, int] = {}
    taken = set(known.values())
    source_lines = [(p.text, key) for p, key in zip(source, source_keys)]
    edited_lines = [(p.text, key) for p, key in zip(edited, edited_keys)]
    source_texts, texts = ([p.text for p in side] for side in (source, edited))

    def pair(new: list[int], old: list[int], found: list[tuple[int, int]]) -> list[tuple[list[int], list[int]]]:
        """Note the pairs found in a gap and return what is left between them."""
        reliable.update((new[n], old[m]) for n, m in found)
        return [([new[n] for n in b], [old[m] for m in a]) for b, a in _gaps(found, len(new), len(old)) if b and a]

    def equal(new: list[int], old: list[int]) -> list[tuple[list[int], list[int]]]:
        """Pair equal texts and return what is left between them."""
        a, b = [source_lines[m] for m in old], [edited_lines[n] for n in new]
        if len(a) * len(b) <= MAX_WEIGHED_PAIRS:
            more = min(len(a), len(b)) + 1  # of two equal sums, more pairs win
            return pair(new, old, _heaviest(len(b), len(a), lambda n, m: (
                4 * more if b[n] == a[m] else 3 * more + 1 if b[n][0] == a[m][0] else 0)))
        left = [(new, old)]
        for values, source_values in ((edited_lines, source_lines), (texts, source_texts)):
            parts, left = left, []
            for new_part, old_part in parts:
                found = _equal([values[n] for n in new_part], [source_values[m] for m in old_part])
                if found is None:  # one place too far, and every pair would be wrong
                    if [texts[n] for n in new_part] != [source_texts[m] for m in old_part]:
                        continue
                    found = [(n, n) for n in range(len(new_part))]
                left += pair(new_part, old_part, found)
        return left

    for new_range, old_range in _gaps(_in_order(known), len(edited), len(source)):
        new = [n for n in new_range if n not in known and edited[n].text]
        old = [m for m in old_range if m not in taken and source[m].text]
        if not new or not old:
            continue
        for rest, old_rest in equal(new, old):
            found = []
            if len(rest) * len(old_rest) <= MAX_REWORDED_PAIRS:
                words, old_words = [_words(texts[n]) for n in rest], [_words(source_texts[m]) for m in old_rest]
                shared = [[_reworded(before, now) for before in old_words] for now in words]
                found = _heaviest(len(rest), len(old_rest), lambda n, m: shared[n][m])
            for last, old_last in pair(rest, old_rest, found):
                if len(last) == len(old_last):
                    by_place.update(zip(last, old_last))
    return reliable, by_place


def _equal(new: Sequence[Hashable], old: Sequence[Hashable]) -> list[tuple[int, int]] | None:
    """Equal values of two long lists in order, as positions in `new` and `old`.

    The shortest edit script (Myers 1986), whose cost depends on the number of
    differences and not on how often a value occurs. None when it is too long.
    """
    if set(new).isdisjoint(old):
        return []
    limit = min(len(new) + len(old), MAX_DIFFERENCES)
    reach = {1: 0}  # diagonal -> how far in `new` this many differences lead
    trace = []
    for differences in range(limit + 1):
        trace.append(dict(reach))
        for k in range(-differences, differences + 1, 2):
            down = k == -differences or (k != differences and reach[k - 1] < reach[k + 1])
            n = reach[k + 1] if down else reach[k - 1] + 1
            while n < len(new) and 0 <= n - k < len(old) and new[n] == old[n - k]:
                n += 1
            reach[k] = n
            if n >= len(new) and n - k >= len(old):
                return _followed(trace, len(new), len(old))
    return None


def _followed(trace: list[dict[int, int]], n: int, m: int) -> list[tuple[int, int]]:
    """The equal values on the way back from the end."""
    pairs = []
    for differences in range(len(trace) - 1, -1, -1):
        reach, k = trace[differences], n - m
        down = k == -differences or (k != differences and reach[k - 1] < reach[k + 1])
        before = k + 1 if down else k - 1
        start = reach[before] if differences else 0
        from_n = start if down or not differences else start + 1
        while n > from_n:
            n, m = n - 1, m - 1
            pairs.append((n, m))
        if differences:
            n, m = start, start - before
    return pairs[::-1]


def _heaviest(length: int, other_length: int, weight: Callable[[int, int], int]) -> list[tuple[int, int]]:
    """The pairs in order with the greatest total weight. Without a weight there is no pair."""
    weights = [[weight(n, m) for m in range(other_length)] for n in range(length)]
    best = [[0] * (other_length + 1) for _ in range(length + 1)]
    for n in range(length - 1, -1, -1):
        for m in range(other_length - 1, -1, -1):
            best[n][m] = max(best[n + 1][m], best[n][m + 1],
                             weights[n][m] + best[n + 1][m + 1] if weights[n][m] else 0)
    out = []
    n = m = 0
    while n < length and m < other_length and best[n][m]:
        if weights[n][m] and best[n][m] == weights[n][m] + best[n + 1][m + 1]:
            out.append((n, m))
            n, m = n + 1, m + 1
        elif best[n][m] == best[n + 1][m]:
            n += 1
        else:
            m += 1
    return out
