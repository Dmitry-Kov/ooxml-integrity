"""Which paragraph of an edited story was which paragraph of the source.

FID019 asks what one paragraph showed before the edit, so a wrong pair is a wrong
answer. Pairs are made from the most to the least reliable sign:

1. A text that occurs once in both stories, and ``w14:paraId``, when it does. Word
   keeps an id while the text of a paragraph changes, but nothing obliges a tool
   to: some number all paragraphs again while saving, and then an id names another
   paragraph. A text can move on as well: when "Year 2025" becomes "Year 2026", and
   "Year 2026" below it "Year 2027", one text occurs once in both and is not the
   same item. Where the two signs disagree, the explanation with the fewest changes
   is taken (see `_settled`). A whole sentence that stands elsewhere word for word
   is the same one, whatever its id says: nobody types each over the one before.
   Only when sentences differ in a word or two, one of them is gone and a new one is
   there, they can be labels that moved on: then ids that were kept decide.
   A paragraph without an id lost it only where one is gone. Any other is new.
2. Without ids, a text that crossed others stays where it stands if that explains
   more: both places then hold a rewording.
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
from os.path import commonprefix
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
    #: whether it is an item of a list
    listed: bool = False


def _once(values: Sequence[str]) -> dict[str, int]:
    """The values that occur once, with their positions. The empty one says nothing."""
    counts = collections.Counter(values)
    return {value: n for n, value in enumerate(values) if value and counts[value] == 1}


def _counted(ids: list[tuple[int, str]]) -> set[tuple[int, int]]:
    """The base and the number that ids begin with which are 1, 2, 3 and so on in the
    order of the text. Each comes with its place among all ids of the story, so some
    can be left out."""
    out = set()
    for base in (16, 10):
        try:
            first = {int(value, base) - place for place, value in ids}
        except ValueError:
            continue
        out |= {(base, number) for number in first if len(first) == 1}
    return out


#: What an explanation costs. A paragraph that came or went, or moved, is one
#: change, and so is a rewording that keeps half of the words. Other words under an
#: old id are three: more likely the id was given to a new paragraph.
_CAME_OR_WENT = _MOVED = _REWORDED = 1.0
_RETYPED = 3.0
#: More than a label of so many words that another paragraph had is that paragraph.
#: Names and years move on in a row. Nobody types whole sentences again, each in the
#: place of the one before, or leaves all of them there and in other places.
_LABEL_WORDS = 3
_ANOTHER_ONE = 2 * _RETYPED
#: So is an id on another paragraph, but it is a rare one. It counts once when several
#: in a row did that and none after them is in its place: the file may have been
#: numbered again. When that cannot be, it counts a little more than other words under
#: the old id, so in a longer row the ids win. A tool that gives out new ids while
#: saving gives the first ones to the first paragraphs. When it counts, that is easy to
#: see. Otherwise one file begins with all ids of the other, and an id is gone or new
#: where a paragraph came or went. Two that traded their texts can as well be two that
#: moved: there the weight is the usual one.
_ID_REUSED, _ID_COUNTED_AGAIN, _ID_KEPT = 2.0, 1.0, 3.25
#: Texts that are the same by chance are little to explain. In one disagreement they
#: hang together: when all labels of a list move on by one, that is one thing that
#: happened, however long the list is.
_CHANCE = 0.25


def certain(source: Sequence[Paragraph], edited: Sequence[Paragraph]) -> dict[int, int]:
    """Edited position -> source position, for texts and ids that occur once in both."""
    texts, ids = ([_once([getattr(p, name) for p in side]) for side in (source, edited)] for name in ("text", "id"))
    by_text = {n: texts[0][text] for text, n in texts[1].items() if text in texts[0]}
    by_id = {n: ids[0][value] for value, n in ids[1].items() if value in ids[0]}
    written = [[(n, p.id) for n, p in enumerate(side) if p.id] for side in (source, edited)]
    named = set(ids[0].values()), set(ids[1].values())
    # A sentence that never had an id and stands there word for word is as good as one.
    whole = {n: m for n, m in by_text.items() if not edited[n].id and not source[m].id and _is_sentence(edited[n].text)}
    between = {n: m for n, m in _between({**by_id, **whole}, by_text, (len(source), len(edited))).items()
               # Not one that was emptied, or is in a list now or no longer: that is another one.
               if edited[n].listed == source[m].listed and (edited[n].text or not source[m].text)}
    # A tool that gives out ids while saving gives one to every paragraph.
    lost = _lost_ids(source, edited, by_text, by_id, between, named[0])
    # One that numbered only a list leaves the ids of the others, and those agree.
    agreed = {n: m for n, m in by_text.items() if by_id.get(n) == m}
    ranked = [[(rank, id) for rank, (_, id) in enumerate(side)] for side in written]
    others = [[item for item, (n, _) in zip(items, side) if n not in known]
              for items, side, known in zip(ranked, written, ({*agreed.values()}, agreed))]
    counted = not lost and (all(len(side) > 1 and _counted(side) for side in ranked) or
                            max(map(len, others)) > 1 and not _counted(others[0]).isdisjoint(_counted(others[1])))
    if counted and len(written[0]) != len(written[1]):
        # Counted again while saving: such an id is a place. It is still the right one as
        # far as the texts are all in the places they had.
        ranks = [{n: rank for rank, (n, _) in enumerate(side)} for side in written]
        found = set(by_text.values())
        first = min((n for n, m in by_id.items() if by_text.get(n) != m and (n in by_text or m in found)), default=len(edited))
        last = max((n for n, m in agreed.items() if n < first and ranks[0][m] == ranks[1][n]), default=-1)
        by_id, between = {n: m for n, m in by_id.items() if n <= last}, {}
    shorter = min(map(len, written))
    pairs, signs, wrong = _settled(source, edited, by_text, by_id, between, named, counted,
                                   ranked[0][:shorter] == ranked[1][:shorter] and not lost)
    # An id alone is believed unless the texts nearest to it speak against the ids.
    taken = set(pairs.values())
    for n, m in by_id.items():
        at = bisect_left(signs, n)
        if n not in pairs and m not in taken and not wrong.intersection(signs[max(at - 1, 0):at + 1]):
            pairs[n] = m
            taken.add(m)
    return _in_place(source, edited, pairs, {n for n, m in pairs.items() if by_id.get(n) == m})


def _is_sentence(text: str) -> bool:
    return _words(text).total > _LABEL_WORDS


def _between(known: dict[int, int], by_text: dict[int, int], lengths: tuple[int, int]) -> dict[int, int]:
    """Edited position -> source position of paragraphs whose id tells nothing, because it
    is missing, lost, new or not the only one.

    They stand between the same two `known` ones, or at the same end, and are as many
    as before. When they are not, another paragraph came or went there. Then the ones
    beside those two can still be the same: when the text of one, or the one that stood
    there, is found in another place, labels move on there.
    """
    out: dict[int, int] = {}
    taken, text_of = set(known.values()), {m: n for n, m in by_text.items()}

    def sign(new: int, old: int, beside: tuple[int, int]) -> int:
        """How much tells that these two are one: their texts, and first of all whether
        the label of the paragraph beside them moved on, too."""
        return (new in by_text) + (old in text_of) and (new in by_text) + (old in text_of) + 2 * (
            by_text.get(beside[0], beside[1]) != beside[1] or text_of.get(beside[1], beside[0]) != beside[0])

    last = -1, -1
    for n, m in [*sorted(known.items()), lengths[::-1]]:
        new, old = range(last[0] + 1, n), range(last[1] + 1, m)
        if new and old and taken.isdisjoint(old):  # none of them moved away with its id
            if len(new) == len(old):
                out.update(zip(new, old))
            else:
                first, end = sign(new[0], old[0], last), sign(new[-1], old[-1], (n, m))
                one_place = min(len(new), len(old)) == 1
                if first and not (one_place and first <= end):
                    out[new[0]] = old[0]
                if end and not (one_place and end <= first):
                    out[new[-1]] = old[-1]
        last = n, m
    return out


def _lost_ids(source: Sequence[Paragraph], edited: Sequence[Paragraph], by_text: dict[int, int],
              by_id: dict[int, int], between: dict[int, int], named: set[int]) -> bool:
    """Whether a paragraph without an id is one that had an id, now gone from the story.

    More paragraphs without an id can as well be new ones. So it has to stand where that
    id stood, and in a row where every label became a similar one, be similar as well.
    """
    kept, found = set(by_id.values()), set(by_text.values())
    moved_on = [_reworded(_words(source[m].text), _words(edited[n].text)) > 0
                for n, m in by_id.items() if source[m].text != edited[n].text]
    for n, m in between.items():
        now, was = edited[n], source[m]
        if now.id or m not in named or m in kept:
            continue
        if n in by_text and not source[by_text[n]].id or m in found and _is_sentence(was.text):
            continue  # its text never had one, or the other one is there with another id
        if now.text == was.text or _reworded(_words(was.text), _words(now.text)) or not (moved_on and all(moved_on)):
            return True
    return False


def _settled(source: Sequence[Paragraph], edited: Sequence[Paragraph], by_text: dict[int, int], by_id: dict[int, int],
             between: dict[int, int], named: tuple[set[int], set[int]], counted: bool, alike: bool,
             ) -> tuple[dict[int, int], list[int], set[int]]:
    """The pairs by text, or by id where that explains a disagreement with fewer changes.

    Also the edited positions where both signs can be compared, in order, and those
    where the ids turned out to name other paragraphs. A disagreement can go on from
    one paragraph to the next, so all that hang together are settled at once. One
    without an id is `between` two that have one, and goes with them. Ids that occur
    once are at the positions `named` in the source and in the edited story. They are
    `counted` ones, or `alike` in both files as far as the shorter one goes.
    """
    agreed = sorted(n for n, m in by_text.items() if by_id.get(n) == m)
    line = _in_order({n: by_text[n] for n in agreed})
    places = [n for n, _ in line], [m for _, m in line]
    stay = {**between, **by_id}
    text_of, id_of = ({m: n for n, m in pairs.items()} for pairs in (by_text, stay))
    pairs, signs, wrong = dict(by_text), list(agreed), set()
    done: set[int] = set(agreed)
    # An item that is there and has no id any more: nobody gave out new ones to the items.
    kept_ids = any(edited[n].listed and not edited[n].id and source[m].id for n, m in by_text.items())
    doubtful: list[tuple[set[int], dict[int, int], dict[int, int]]] = []

    def moved(some: dict[int, int]) -> int:
        """How many of these pairs stand in another order than those that agree, or than each other."""
        kept = {n: m for n, m in some.items() if bisect_left(places[0], n) == bisect_left(places[1], m)}
        return len(some) - len(_in_order(kept))

    def by_ids(texts: dict[int, int], stays: dict[int, int]) -> None:
        for n in texts:
            del pairs[n]
        # Also those whose id tells nothing. One id that was lost or replaced is less than
        # a paragraph that went and another one that came to end the same row.
        pairs.update(stays)

    for start in sorted(by_text):
        if start in done or start not in stay and by_text[start] not in id_of:
            continue
        found, waiting = {start}, [start]
        while waiting:
            n = waiting.pop()
            for pair, back in ((stay, text_of), (by_text, id_of)):
                other = back.get(pair[n]) if n in pair else None
                if other is not None and other not in found:
                    found.add(other)
                    waiting.append(other)
        done |= found
        texts, stays = ({n: pair[n] for n in found if n in pair} for pair in (by_text, stay))
        ids = {n: m for n, m in stays.items() if n in by_id}
        if not ids:
            continue
        before = {*texts.values(), *stays.values()}
        # What is there word for word did not become an empty or ordinary paragraph as well.
        others = {n for n, m in ids.items() if texts.get(n) != m and (n in texts or m in text_of) and (
            edited[n].listed != source[m].listed or bool(edited[n].text) != bool(source[m].text))}
        stays = {n: m for n, m in stays.items() if n not in others}

        def left(some: dict[int, int]) -> int:
            return len(found) - len(some) + len(before) - len(some)

        traded = not left(texts)
        # Has a paragraph after them kept its id? Is an id of theirs gone, or new?
        later = bool(agreed) and agreed[-1] > min(found)
        lost = not named[1].isdisjoint(found - stays.keys()) or not named[0].isdisjoint(before - set(stays.values()))
        if not counted and (later or not alike or not lost):
            wrong_ids = (_ID_REUSED if traded and len(found) == 2 else _ID_KEPT) * len(ids)
        elif traded:
            wrong_ids = _ID_REUSED  # none came or went, so they were counted once more
        else:
            wrong_ids = (_ID_REUSED if later or len(ids) == 1 else _ID_COUNTED_AGAIN) * len(ids)
        cost_of_texts = _CAME_OR_WENT * left(texts) + _MOVED * moved(texts) + wrong_ids
        cost_of_ids = _CAME_OR_WENT * left(stays) + _MOVED * moved(stays) + _CHANCE
        # Do the texts say that no more came or went than the ids do? Then nothing was
        # reworded at all. When all texts and all ids are there, in the places they had,
        # the texts went from one to the other: that takes ids that were counted.
        whole = left(texts) <= left(stays) and (counted or not traded) and not kept_ids
        sentences = False
        for n, m in ids.items():
            if source[m].text != edited[n].text:
                was, now = _words(source[m].text), _words(edited[n].text)
                # Is one of the two there word for word, in another place?
                elsewhere = n in texts and now.total > _LABEL_WORDS or m in text_of and was.total > _LABEL_WORDS
                sentences = sentences or elsewhere
                alike_words = _reworded(was, now)
                cost_of_ids += (_ANOTHER_ONE if elsewhere and (whole or not alike_words or n in others) else
                                _REWORDED if alike_words else _RETYPED)
        signs += found
        if cost_of_ids >= cost_of_texts:
            wrong |= found
        elif sentences and not traded:
            doubtful.append((found, texts, stays))
        else:
            by_ids(texts, stays)
    signs.sort()
    # Where the ids beside whole sentences name other paragraphs, they do so here as well.
    for some in (doubtful, doubtful[::-1]):
        for found, _, _ in some:
            beside = signs[max(bisect_left(signs, min(found)) - 1, 0):bisect_left(signs, max(found)) + 2]
            if not wrong.isdisjoint(beside):
                wrong |= found
    for found, texts, stays in doubtful:
        if wrong.isdisjoint(found):
            by_ids(texts, stays)
    return pairs, signs, wrong


def _in_place(source: Sequence[Paragraph], edited: Sequence[Paragraph], pairs: dict[int, int],
              known: set[int]) -> dict[int, int]:
    """The same pairs, with texts that crossed others put back where that explains more.

    `known` are edited positions whose ids agree: those paragraphs did move.
    """
    ordered = sorted(pairs.items())
    highest = -1
    lowest = [len(source)]
    for _, m in reversed(ordered):
        lowest.append(min(lowest[-1], m))
    straight = []  # pairs that cross no other
    for index, (n, m) in enumerate(ordered):
        if highest < m < lowest[len(ordered) - index - 1]:
            straight.append((n, m))
        highest = max(highest, m)
    if len(straight) == len(ordered):
        return pairs
    out = dict(pairs)
    for new, old in _gaps(straight, len(edited), len(source)):
        crossed = {n: pairs[n] for n in new if n in pairs}
        if not crossed or not known.isdisjoint(crossed) or len(new) * len(old) > MAX_REWORDED_PAIRS:
            continue
        kept = dict(_in_order(crossed))
        moved = {n: m for n, m in crossed.items() if n not in kept}
        rest = [n for n in new if n not in moved], [m for m in old if m not in moved.values()]
        texts = [_words(edited[n].text) for n in new], [_words(source[m].text) for m in old]
        first = new.start, old.start

        def cost(n: int, m: int) -> float | None:
            if edited[n].text == source[m].text:
                return 0
            return _REWORDED if _reworded(texts[1][m - first[1]], texts[0][n - first[0]]) else None

        _, moving = _cheapest(*rest, cost)
        in_place, staying = _cheapest(new, old, cost)
        if staying + _CHANCE < moving + _MOVED * len(moved):
            for n in crossed:
                del out[n]
            # Repeated texts are aligned later, with their lists.
            out.update((n, m) for n, m in in_place.items() if n in crossed or edited[n].text != source[m].text)
    return out


def _cheapest(new: Sequence[int], old: Sequence[int],
              cost: Callable[[int, int], float | None]) -> tuple[dict[int, int], float]:
    """Pairs in order with the fewest changes between them, and how many those are."""
    costs = [[cost(n, m) for m in old] for n in new]
    best = [[_CAME_OR_WENT * (len(old) - m + len(new) - n) for m in range(len(old) + 1)] for n in range(len(new) + 1)]
    for n in range(len(new) - 1, -1, -1):
        for m in range(len(old) - 1, -1, -1):
            skip = _CAME_OR_WENT + min(best[n + 1][m], best[n][m + 1])
            pair = costs[n][m]
            best[n][m] = skip if pair is None else min(skip, pair + best[n + 1][m + 1])
    pairs = {}
    n = m = 0
    while n < len(new) and m < len(old):
        pair = costs[n][m]
        if pair is not None and best[n][m] == pair + best[n + 1][m + 1]:
            pairs[new[n]] = old[m]
            n, m = n + 1, m + 1
        elif best[n][m] == _CAME_OR_WENT + best[n + 1][m]:
            n += 1
        else:
            m += 1
    return pairs, best[0][0]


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


class _Words(NamedTuple):
    text: str
    counts: collections.Counter
    total: int


def _words(text: str) -> _Words:
    counts = collections.Counter(_WORDS.findall(text))
    return _Words(text, counts, sum(counts.values()))


def _reworded(before: _Words, now: _Words) -> int:
    """How many words two texts share, if that is half of the first one's.

    A label can be a single word, and part of it changes: "FY2025" and "FY2026". It
    shares one when the two begin and end alike for half of the longer one.
    """
    kept = sum((before.counts & now.counts).values())
    if kept * 2 >= before.total and kept:
        return kept
    if before.total == now.total == 1:
        shorter, longer = sorted((before.text, now.text), key=len)
        start = len(commonprefix([shorter, longer]))
        end = len(commonprefix([shorter[start:][::-1], longer[start:][::-1]]))
        return int(start + end >= 3 and (start + end) * 2 >= len(longer))
    return 0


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
