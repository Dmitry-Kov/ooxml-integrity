"""The spaces around pending revisions, for texts whose other words changed.

An untracked rewording must leave every pending revision whole, and a space is
part of it: with "now " deleted before "here", a reader who rejects the deletion
gets "now here", and "nowhere" once the space is gone. The words beside a revision
may change, so its spaces are compared by what they do. Whitespace may go from a
revision to the text beside it, or back, as long as what it separated stays
separated for the reader who accepts every revision and for the one who rejects
every one.

Whitespace outside the revisions belongs to the text that was reworded, with one
exception. Between the same two words or characters it may not come or go where
only the reader who rejects the revisions would see it: FID018 reports that when
nothing was reworded, and a reworded word elsewhere does not make it harmless.

A gap is what stands between two pending characters, before the first or after
the last. It has two sides, 2n and 2n + 1 for gap n: before its first ordinary
word and after its last one. Without a word they are one place.
"""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
import re

#: The revisions that cover one character. None of them: ordinary text.
Holders = frozenset[tuple]
#: (first side, last side) of two neighbours -> whether whitespace separates them
_View = dict[tuple[int, int], bool]
_NOTHING: frozenset[Holders] = frozenset()


@dataclass
class Borders:
    #: side of a gap -> the holders of its whitespace, where there is any
    sides: dict[int, frozenset[Holders]] = field(default_factory=dict)
    #: gap -> the revisions that hold whitespace between two of its words
    inner: dict[int, list[frozenset[Holders]]] = field(default_factory=dict)
    #: gap -> its first and its last word, None where punctuation stands there
    words: dict[int, tuple[str | None, str | None]] = field(default_factory=dict)
    #: number of the last gap
    last: int = 0
    accepted: _View = field(default_factory=dict)
    rejected: _View = field(default_factory=dict)
    #: gaps beside a pending character that is left when every revision is
    #: accepted, or rejected
    beside_accepted: set[int] = field(default_factory=set)
    beside_rejected: set[int] = field(default_factory=set)

    def held(self, gap: int) -> list[frozenset[Holders]]:
        """The revisions with whitespace in a gap, place by place."""
        first, last = (_revisions(self.sides.get(2 * gap + n, _NOTHING)) for n in (0, 1))
        places = [first, *self.inner.get(gap, ()), last] if gap in self.words else [first]
        return [place for place in places if place]

    def separates(self, gap: int, stays: Callable[[Holders], bool]) -> bool:
        return any(stays(holders) for side in (2 * gap, 2 * gap + 1) for holders in self.sides.get(side, _NOTHING))


def _revisions(whitespace: frozenset[Holders]) -> frozenset[Holders]:
    return frozenset(holders for holders in whitespace if holders)


def read(text: Iterable[tuple[str, Holders]], *, mark: str, words: re.Pattern[str],
         accepting: Callable[[Holders], bool], rejecting: Callable[[Holders], bool]) -> Borders:
    """Read the borders of a text.

    `accepting` and `rejecting` tell whether a character with these holders is
    left once every revision is accepted, or rejected. `mark` ends a paragraph:
    one that a revision covers is a character of it, with whitespace around it.
    """
    out = Borders()
    pending: list[tuple[str, Holders]] = []
    #: gap -> its words (strings) and the whitespace around them (sets of holders)
    gaps: dict[int, list[list[str] | set[Holders]]] = {}
    for char, holders in text:
        if holders and (char == mark or not char.isspace()):
            pending.append((char, holders))
            continue
        pieces = gaps.setdefault(len(pending), [])
        last = pieces[-1] if pieces else None
        if char.isspace():
            if isinstance(last, set):
                last.add(holders)
            else:
                pieces.append({holders})
        elif isinstance(last, list):
            last.append(char)
        else:
            pieces.append([char])
    out.last = len(pending)

    for gap, pieces in gaps.items():
        texts = ["".join(piece) for piece in pieces if isinstance(piece, list)]
        spaces = [frozenset(piece) if isinstance(piece, set) else None for piece in pieces]
        if not texts:
            out.sides[2 * gap] = out.sides[2 * gap + 1] = spaces[0] or _NOTHING
            continue
        for side, space in ((2 * gap, spaces[0]), (2 * gap + 1, spaces[-1])):
            if space is not None:
                out.sides[side] = space
        inner = [held for space in spaces[1:-1] if space is not None and (held := _revisions(space))]
        if inner:
            out.inner[gap] = inner
        start, tokens = words.match(texts[0]), words.findall(texts[-1])
        out.words[gap] = (start.group() if start else None,
                          tokens[-1] if tokens and texts[-1].endswith(tokens[-1]) else None)

    for view, beside, stays in ((out.accepted, out.beside_accepted, accepting),
                                (out.rejected, out.beside_rejected, rejecting)):
        start_side: int | None = None  # nothing yet: whitespace that begins a text separates nothing
        separated = False
        for gap in range(len(pending) + 1):
            separated |= any(map(stays, out.sides.get(2 * gap, _NOTHING)))
            if gap in out.words:
                if start_side is not None:
                    view[start_side, 2 * gap] = separated
                start_side, separated = 2 * gap + 1, any(map(stays, out.sides.get(2 * gap + 1, _NOTHING)))
            if gap < len(pending) and stays(pending[gap][1]):
                is_mark = pending[gap][0] == mark
                if start_side is not None:
                    view[start_side, 2 * gap + 1] = separated or is_mark
                start_side, separated = 2 * gap + 2, is_mark
                beside.update((gap, gap + 1))
    return out


def changed(before: Borders, after: Borders, *,
            accepting: Callable[[Holders], bool], rejecting: Callable[[Holders], bool]) -> bool:
    """Whether a pending revision lost or gained a space that matters (see above).

    Both texts hold the same pending characters under the same revisions.
    """
    moved: set[int] = set()  # sides where the revisions hold other whitespace than before
    shifted: set[int] = set()  # the same whitespace, with other words around it
    for gap in {side // 2 for text in (before, after) for side in text.sides} | {*before.inner, *after.inner}:
        sides = [side for side in (2 * gap, 2 * gap + 1) if _revisions(
            before.sides.get(side, _NOTHING)) != _revisions(after.sides.get(side, _NOTHING))]
        old, new = before.held(gap), after.held(gap)
        came_or_went = (gap in before.words) != (gap in after.words)
        inner = before.inner.get(gap) != after.inner.get(gap)
        if old == new and (came_or_went or inner):
            shifted.update(sides)
        elif came_or_went:
            # All words between two revisions came or went. At either end of the
            # text there is nothing left to separate.
            if 0 < gap < before.last and frozenset().union(*old) != frozenset().union(*new) and any(
                    before.separates(gap, stays) != after.separates(gap, stays)
                    for stays, beside in ((accepting, before.beside_accepted), (rejecting, before.beside_rejected))
                    if gap in beside):
                return True
        elif inner:
            return True  # a revision that is nothing but whitespace
        else:
            moved.update(sides)
    visible = _differences(before.accepted, after.accepted)
    places, unlike = sorted(moved), sorted(shifted)
    seen = sorted(side for start, end in visible for side in range(start, end + 1))
    return any(_within(places, *border) for border in visible) or any(
        _within(places, *border) or not (_within(seen, *border) or _within(unlike, *border))
        and _same_neighbours(before, after, *border) for border in _differences(before.rejected, after.rejected))


def _differences(before: _View, after: _View) -> list[tuple[int, int]]:
    return [border for border, separated in before.items() if after.get(border, separated) != separated]


def _within(places: list[int], start: int, end: int) -> bool:
    """Whether one of the sorted places is between start and end."""
    n = bisect_left(places, start)
    return n < len(places) and places[n] <= end


def _same_neighbours(before: Borders, after: Borders, start: int, end: int) -> bool:
    """An odd start and an even end are words, the others are pending characters."""
    pairs = []
    if start % 2:
        pairs.append(tuple(text.words[start // 2][1] for text in (before, after)))
    if not end % 2:
        pairs.append(tuple(text.words[end // 2][0] for text in (before, after)))
    return all(old is not None and old == new for old, new in pairs)
