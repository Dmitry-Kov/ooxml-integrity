"""The spaces around pending revisions, for texts whose other words changed.

An untracked rewording must leave every pending revision whole, and a space is
part of it: with "now " deleted before "here", a reader who rejects the deletion
gets "now here", and "nowhere" once the space is gone. The words beside a revision
may change, so its spaces are compared by what they do.

Both texts are read twice, with every revision accepted and with every one
rejected. A joint is where two characters stand next to each other in a reading
and a revision ends there, begins there or was left out between them. The same
characters are found again in the edited text: those of a revision by their
number, ordinary ones by the words a reader sees once every revision is accepted.
Then each joint has to separate what it separated:

- A space that a revision holds may go to the text beside it, or come from there.
  It may not be lost or gained: two characters that it separates stay apart.
- An ordinary space belongs to the text that was reworded. Between the same two
  characters it may not come or go where only the reader who rejects the revisions
  would find out, and reworded or not, two words may not run together there. FID018
  reports that when nothing was reworded, and a new word elsewhere does not make it
  harmless.

Words typed between two characters, or taken from between them, leave several joints
where there was one or one where there were several. Those are compared together.
"""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import accumulate
from os.path import commonprefix
from typing import NamedTuple

#: The revisions that cover one character. None of them: ordinary text.
Holders = frozenset[tuple]
_NOBODY: Holders = frozenset()
#: Letters of other words times those in their place to compare one by one. Past it
#: only their beginning and end are.
_MAX_LETTERS = 40_000


class Space(NamedTuple):
    """The whitespace in one place."""
    #: some of it is ordinary text
    plain: bool = False
    #: the revisions that hold the rest
    holders: frozenset[Holders] = frozenset()


_NONE = Space()


class Joint(NamedTuple):
    #: whether there is ordinary whitespace, and some that a revision holds
    plain: bool
    held: bool
    #: whether a letter or digit stands on both sides
    tight: bool
    #: positions of the two characters in the text
    span: tuple[int, int]

    @property
    def apart(self) -> bool:
        return self.plain or self.held


@dataclass
class Text:
    """The characters of a text that are no whitespace, and the whitespace before each."""
    characters: list[tuple[str, Holders]] = field(default_factory=list)
    #: one more than characters: the last stands at the end
    spaces: list[Space] = field(default_factory=lambda: [_NONE])
    #: positions of the characters that a revision covers
    pending: list[int] = field(default_factory=list)
    #: the ordinary words, cut where a revision has a character, each with the
    #: positions of its letters. A deleted space leaves one word, as a reader sees
    #: it, in two pieces.
    words: list[list[list[int]]] = field(default_factory=list)
    #: how many words stand before each character of a revision
    cuts: list[int] = field(default_factory=list)

    def spelled(self, positions: Iterable[int]) -> str:
        return "".join(self.characters[p][0] for p in positions)


def read(text: Iterable[tuple[str, Holders]], *, mark: str, accepting: Callable[[Holders], bool]) -> Text:
    """`mark` ends a paragraph: one that a revision covers is a character of it."""
    out = Text()
    stays: dict[Holders, bool] = {_NOBODY: True}
    in_word = False
    for char, holders in text:
        if holders not in stays:
            stays[holders] = accepting(holders)
        if char.isspace() and not (char == mark and holders):
            here = out.spaces[-1]
            out.spaces[-1] = Space(here.plain or not holders, here.holders | {holders} if holders else here.holders)
            in_word = in_word and not stays[holders]
            continue
        position = len(out.characters)
        if holders:
            out.pending.append(position)
            out.cuts.append(len(out.words))
        elif not in_word:
            out.words.append([[position]])
        elif out.spaces[-1].holders:
            out.words[-1].append([position])
        else:
            out.words[-1][-1].append(position)
        in_word = not holders
        out.characters.append((char, holders))
        out.spaces.append(_NONE)
    return out


# --- the same characters ------------------------------------------------------------

def _in_order(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """As many of the pairs, sorted by their first number, as rise in the second."""
    ends: list[int] = []
    last: list[int] = []
    previous: list[int] = []
    for index, (_, second) in enumerate(pairs):
        at = bisect_left(ends, second)
        previous.append(last[at - 1] if at else -1)
        ends[at:at + 1], last[at:at + 1] = [second], [index]
    out = []
    index = last[-1] if last else -1
    while index >= 0:
        out.append(pairs[index])
        index = previous[index]
    return out[::-1]


def _common(old: Sequence[str], new: Sequence[str], start: tuple[int, int], end: tuple[int, int],
            depth: int = 0) -> list[tuple[int, int]]:
    """Equal entries of two lists in one order: those at both ends, then the ones
    that occur once in each, and so on between them."""
    (a, b), (c, d) = start, end
    pairs = []
    while a < c and b < d and old[a] == new[b]:
        pairs.append((a, b))
        a, b = a + 1, b + 1
    tail = []
    while a < c and b < d and old[c - 1] == new[d - 1]:
        c, d = c - 1, d - 1
        tail.append((c, d))
    if a < c and b < d and depth < 8:
        counts = Counter(old[a:c]), Counter(new[b:d])
        where = {new[n]: n for n in range(b, d)}
        once = _in_order([(n, where[old[n]]) for n in range(a, c) if counts[0][old[n]] == counts[1][old[n]] == 1])
        if once:
            at = a, b
            for n, m in once:
                pairs += _common(old, new, at, (n, m), depth + 1)
                pairs.append((n, m))
                at = n + 1, m + 1
            pairs += _common(old, new, at, (c, d), depth + 1)
    return pairs + tail[::-1]


def same_characters(before: Text, after: Text) -> dict[int, int]:
    """Position in `before` -> position in `after`. Both hold the same pending characters."""
    pairs = dict(zip(before.pending, after.pending))

    def gaps(old: list[list[int]], new: list[list[int]]) -> Iterable[tuple[range, range]]:
        """Pair the entries that are spelled alike, and tell what is left between them."""
        last = 0, 0
        spelled = [before.spelled(entry) for entry in old], [after.spelled(entry) for entry in new]
        for n, m in [*_common(*spelled, (0, 0), (len(old), len(new))), (len(old), len(new))]:
            if last[0] < n and last[1] < m:
                yield range(last[0], n), range(last[1], m)
            if n < len(old):
                pairs.update(zip(old[n], new[m]))
            last = n + 1, m + 1

    # The words between the same two characters of revisions, then those that went
    # to another place among the revisions.
    ends = [(0, 0), *zip(before.cuts, after.cuts), (len(before.words), len(after.words))]
    whole = [[[p for piece in word for p in piece] for word in text.words] for text in (before, after)]
    for (first, start), (last, stop) in zip(ends, ends[1:]):
        for some, others in gaps(whole[0][first:last], whole[1][start:stop]):
            # Other words. Their pieces may be the same, or some of their letters: a
            # word that was cut in two, or closed up, has the same ones.
            old = [piece for n in some for piece in before.words[first + n]]
            new = [piece for m in others for piece in after.words[start + m]]
            for a, b in gaps(old, new):
                letters = [p for n in a for p in old[n]], [p for m in b for p in new[m]]
                for i, j in _alike([before.spelled(old[n]) for n in a], [after.spelled(new[m]) for m in b]):
                    pairs[letters[0][i]] = letters[1][j]
    taken = set(pairs.values())
    left = [word for word in whole[0] if pairs.keys().isdisjoint(word)], [word for word in whole[1] if taken.isdisjoint(word)]
    for _ in gaps(*left):
        pass
    return pairs


def _alike(old: list[str], new: list[str]) -> Iterable[tuple[int, int]]:
    """Letters that two rows of other words have in common, by their numbers.

    "Tuesday" and "Friday" end alike and are two words. So a run of letters counts
    only when it has four or more, or is a whole word in one row and a word begins or
    ends with it in the other.
    """
    a, b = "".join(old), "".join(new)
    borders = [{0, *accumulate(map(len, side))} for side in (old, new)]
    if len(a) * len(b) <= _MAX_LETTERS:
        blocks = [tuple(block) for block in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()]
    else:
        start = len(commonprefix([a, b]))
        end = len(commonprefix([a[start:][::-1], b[start:][::-1]]))
        blocks = [(0, 0, start), (len(a) - end, len(b) - end, end)]
    for i, j, size in blocks:
        touching = [len({first, first + size} & side) for first, side in zip((i, j), borders)]
        if size >= 4 or size and max(touching) == 2 and min(touching):
            yield from ((i + n, j + n) for n in range(size))


# --- the joints ---------------------------------------------------------------------

class _Reading:
    """A text with every revision accepted, or rejected."""

    def __init__(self, text: Text, stays: Callable[[Holders], bool], mark: str) -> None:
        self._text, self._mark = text, mark
        self._stays: dict[Holders, bool] = {_NOBODY: True}
        #: positions of the characters that are left
        self.shown: list[int] = []
        #: places in `shown` after which a joint has to do with a revision
        self.borders: list[int] = []
        last = -1
        ended = False  # a revision stands at the last character or after it
        for position, (_, holders) in enumerate(text.characters):
            ended = ended or bool(text.spaces[position].holders)
            if holders not in self._stays:
                self._stays[holders] = stays(holders)
            if not self._stays[holders]:
                ended = True
                continue
            if last >= 0 and (ended or holders):
                self.borders.append(len(self.shown) - 1)
            self.shown.append(position)
            last, ended = position, bool(holders)
        for space in text.spaces:
            for holders in space.holders:
                if holders not in self._stays:
                    self._stays[holders] = stays(holders)
        self.place = {position: n for n, position in enumerate(self.shown)}

    def joint(self, first: int, last: int | None = None) -> Joint:
        """What stands between the characters at places `first` and `last`, by default the next.

        Of ordinary words between the two only the spaces at their ends count.
        """
        last = first + 1 if last is None else last
        plain = held = False
        tight = True
        for n in range(first, last):
            left, right = self.shown[n], self.shown[n + 1]
            spaces = self._text.spaces[left + 1:right + 1]
            held = held or any(self._stays[h] for space in spaces for h in space.holders)
            if n in (first, last - 1):
                ends = [self._text.characters[position][0] for position in (left, right)]
                # A paragraph mark separates whatever stands beside it.
                plain = plain or self._mark in ends or any(space.plain for space in spaces)
                tight = tight and all(char.isalnum() for char in ends)
        return Joint(plain, held, tight, (self.shown[first], self.shown[last]))


def _compared(before: _Reading, after: _Reading, same: dict[int, int],
              back: dict[int, int]) -> Iterable[tuple[Joint, Joint, bool]]:
    """Joints of the two readings that have to do the same, and whether they stand
    between the same two characters. One of each two has to do with a revision."""
    def ends(reading: _Reading, n: int, known: dict[int, int], other: _Reading) -> tuple[int | None, int | None]:
        """Where the two characters of a joint stand in the other reading."""
        left, right = (other.place.get(known[p]) if p in known else None for p in reading.shown[n:n + 2])
        return left, right

    def between(reading: _Reading, first: int, last: int, known: dict[int, int]) -> bool:
        """Only characters the other text does not have stand between two places."""
        return first < last and not any(reading.shown[n] in known for n in range(first + 1, last))

    old = set(before.borders)
    for m in after.borders:
        left, right = ends(after, m, back, before)
        old.update(n for n in (left, None if right is None else right - 1)
                   if n is not None and 0 <= n < len(before.shown) - 1)
    #: joints of `before` -> which of their ends still needs a joint of `after`
    open_ends: dict[int, list[int | None]] = {}
    new = set(after.borders)
    for n in sorted(old):
        left, right = ends(before, n, same, after)
        open_ends[n] = [left, right]
        new.update(m for m in (left, None if right is None else right - 1)
                   if m is not None and 0 <= m < len(after.shown) - 1)
        if left is not None and right is not None and between(after, left, right, back):
            # With more than one step, something was typed between them.
            yield before.joint(n), after.joint(left, right), right == left + 1
            open_ends[n] = [None, None]
    for m in sorted(new):
        left, right = ends(after, m, back, before)
        if left is not None and right is not None and right > left + 1 and between(before, left, right, same):
            # What stood between them was taken out.
            yield before.joint(left, right), after.joint(m), False
            if left in open_ends:
                open_ends[left][0] = None
            if right - 1 in open_ends:
                open_ends[right - 1][1] = None
    for n, (left, right) in open_ends.items():  # beside another word than before
        if left is not None and left < len(after.shown) - 1:
            yield before.joint(n), after.joint(left), False
        if right is not None and right > 0:
            yield before.joint(n), after.joint(right - 1), False


def _strangers(text: Text, reading: _Reading, known: dict[int, int]) -> list[Joint]:
    """Joints where a revision holds nothing but a space, between two words the other
    text does not have."""
    return [reading.joint(n) for n in reading.borders
            if (left := reading.shown[n]) not in known and left + 1 not in known and reading.shown[n + 1] == left + 1
            and text.spaces[left + 1].holders]


def changed(old: Text, new: Text, *, mark: str, accepting: Callable[[Holders], bool],
            rejecting: Callable[[Holders], bool]) -> bool:
    """Whether a pending revision lost or gained a space that matters (see above).

    Both texts hold the same pending characters under the same revisions.
    """
    same = same_characters(old, new)
    back = {after: before for before, after in same.items()}
    #: places of `old` where a reader who accepts everything finds two words joined
    #: (True) or a new space
    seen: dict[bool, set[int]] = {True: set(), False: set()}
    for stays in (accepting, rejecting):
        before, after = _Reading(old, stays, mark), _Reading(new, stays, mark)
        strangers = _strangers(old, before, same), _strangers(new, after, back)
        if len(strangers[0]) > len(strangers[1]):
            return True  # a revision that is nothing but a space, with the words around it
        pairs = [*_compared(before, after, same, back),
                 *((a, b, False) for a, b in zip(*strangers))]
        for was, now, alike in pairs:
            if was.apart == now.apart:
                continue
            if (was if was.apart else now).held:
                return True
            places = range(was.span[0] + 1, was.span[1] + 1)
            if stays is accepting:
                seen[was.apart].update(places)
            elif (alike or was.apart and now.tight) and seen[was.apart].isdisjoint(places):
                return True
    return False
