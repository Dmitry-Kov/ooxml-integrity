"""The spaces around pending revisions, for texts whose other words changed.

An untracked rewording must leave every pending revision whole, and a space is
part of it: with "now " deleted before "here", a reader who rejects the deletion
gets "now here", and "nowhere" once the space is gone. The words beside a revision
may change, so its spaces are compared by what they do.

Both texts are read twice, with every revision accepted and with every one
rejected. A joint is where two characters stand next to each other in a reading
and a revision ends there, begins there or was left out between them. It is found
again in the edited text in every way there is:

- by the characters of the revisions, which are the same in both texts: the one it
  stands beside, or the ones that were left out in it;
- by a pending space without any characters: the one between the same whole words;
- by the ordinary characters beside it, matched by the words a reader sees.

Then it has to separate what it separated:

- A space that a revision holds may go to the text beside it, or come from there.
  It may not be lost or gained: two characters that it separates stay apart.
- An ordinary space belongs to the text that was reworded. Between the same two
  characters it may not come or go where only the reader who rejects the revisions
  would find out, and reworded or not, two words may not run together there. FID018
  reports that when nothing was reworded, and a new word elsewhere does not make it
  harmless. A new word next to a revision counts as well: "sales" typed onto a
  deleted "original" reads "originalsales" once the deletion is rejected.
- A space of a revision that stands alone was the only one between two words for one
  of the readers. It stays where it is, and other words may stand around it: they
  touch for that reader as the ones before did. It may go along with its two words,
  and not past others to a new place.

A reader who accepts everything finds out when two words run together at the same
place in that reading, too. So does every reader where two ordinary characters stand
together with nothing pending between them: "offers" for "offer" before a deletion.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Container, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import accumulate, groupby
from os.path import commonprefix
import re
from typing import Any, NamedTuple, TypeVar
import unicodedata

#: The revisions that cover one character. None of them: ordinary text.
Holders = frozenset[tuple]
_NOBODY: Holders = frozenset()
#: Letters of other words times those in their place to compare one by one. Past it
#: only their beginning and end are.
_MAX_LETTERS = 40_000
#: Chinese and Japanese characters, and the punctuation that goes with them.
_SIGNS = re.compile(r"^\W+|\W+$")
_NO_SPACES = re.compile("[\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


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
    #: positions of the two characters in the text, or of the two at either end of a word
    spans: tuple[tuple[int, int], ...]

    @property
    def apart(self) -> bool:
        return self.plain or self.held


#: The start or the end of a text: whatever stands there has nothing beside it.
_EDGE = Joint(True, False, ())


@dataclass
class Text:
    """The characters of a text that are no whitespace, and the whitespace before each."""
    characters: list[tuple[str, Holders]] = field(default_factory=list)
    #: one more than characters: the last stands at the end
    spaces: list[Space] = field(default_factory=lambda: [_NONE])
    #: how many characters of whitespace a revision holds in a place
    widths: Counter[tuple[Holders, int]] = field(default_factory=Counter)
    #: who holds each character of the whitespace in a place
    rows: dict[int, list[Holders]] = field(default_factory=dict)
    #: positions of the characters that a revision covers
    pending: list[int] = field(default_factory=list)
    #: the ordinary words, cut where a revision has a character, each with the
    #: positions of its letters. A deleted space leaves one word, as a reader sees
    #: it, in two pieces.
    words: list[list[list[int]]] = field(default_factory=list)
    #: how many words stand before each character of a revision
    cuts: list[int] = field(default_factory=list)
    #: what comparisons have worked out about it
    known: dict[Hashable, Any] = field(default_factory=dict)

    def spelled(self, positions: Iterable[int]) -> str:
        return "".join(self.characters[p][0] for p in positions)


_Found = TypeVar("_Found")


def _once(text: Text, what: Callable[..., _Found], *how: Hashable) -> _Found:
    """`what` is found out about a text. One note is compared with many others."""
    key = (what, *how)
    if key not in text.known:
        text.known[key] = what(text, *how)
    return text.known[key]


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
            out.rows.setdefault(len(out.characters), []).append(holders)
            if holders:
                out.widths[holders, len(out.characters)] += 1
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


def _common(old: Sequence[Hashable], new: Sequence[Hashable], start: tuple[int, int], end: tuple[int, int],
            beside: tuple[bool, bool] = (True, False), depth: int = 0) -> list[tuple[int, int]]:
    """Equal entries of two lists in one order: those at both ends, then the ones
    that occur once in each, and so on between them.

    A lone space of a revision only tells which of several equal words it stands beside.
    `beside` tells at which end a revision stands. The words there come first, and those
    at two such ends in turn: with "The price is fixed." typed before "The [final] offer",
    the "The" beside the insertion is the old one.
    """
    (a, b), (c, d) = start, end
    pairs, tail = [], []
    ends = [1, -1] if beside[0] or not beside[1] else [-1, 1]
    while ends and a < c and b < d:
        if ends[0] == 1 and old[a] == new[b]:
            pairs.append((a, b))
            a, b = a + 1, b + 1
        elif ends[0] == -1 and old[c - 1] == new[d - 1]:
            c, d = c - 1, d - 1
            tail.append((c, d))
        else:
            del ends[0]
            continue
        if all(beside):
            ends.append(ends.pop(0))
    if a < c and b < d and depth < 8:
        counts = Counter(old[a:c]), Counter(new[b:d])
        where = {new[n]: n for n in range(b, d)}
        once = _in_order([(n, where[old[n]]) for n in range(a, c)
                          if counts[0][old[n]] == counts[1][old[n]] == 1 and not isinstance(old[n], frozenset)])
        if once:
            at = a, b
            for n, m in once:
                pairs += _common(old, new, at, (n, m), depth=depth + 1)
                pairs.append((n, m))
                at = n + 1, m + 1
            pairs += _common(old, new, at, (c, d), depth=depth + 1)
    return pairs + tail[::-1]


class _Entry(NamedTuple):
    """A word, or a space of a revision that stands alone between two."""
    #: how it is spelled, or who holds the space
    name: Hashable
    positions: list[int]
    #: how wide a space is
    width: int = 0
    #: the words around a deleted space, and that space, which are one word for a reader who accepts
    parts: Sequence[_Entry] = ()


def _plain(word: str) -> str:
    """A word in small letters without the signs around it."""
    return _SIGNS.sub("", word).casefold() or word.strip(".,;:!?()[]") or word


def _same_spaces(old: Iterable[_Entry], new: Iterable[_Entry]) -> bool:
    """Whether two rows have the same lone spaces in the same order."""
    spaces, others = ([(entry.name, entry.width) for entry in row if entry.width] for row in (old, new))
    return spaces == others


def _around_spaces(old: Sequence[_Entry], new: Sequence[_Entry], beside: tuple[bool, bool]) -> list[tuple[int, int]]:
    """The entries of one row that are equal, in one order. A lone space of a revision that
    stands between two new words can still be where it was, when the row has the same spaces
    as before: with "60[ ]days instead of 30 days" for "30[ ]days" the words were typed
    around it, and the old ones are not those that were typed again.

    That is so when two words more than before stand there. Where the new ones replace two
    others, only the space went. But it is where it was when as many words as before stand on
    both sides, up to the next ones that stayed on their side of it: these were replaced, and
    one of the new ones can read as one from its other side did.
    """
    names, now = [entry.name for entry in old], [entry.name for entry in new]
    pairs = _common(names, now, (0, 0), (len(old), len(new)), beside)
    lone, there = ([n for n, entry in enumerate(row) if entry.width] for row in (old, new))
    if not lone or not _same_spaces(old, new):
        return pairs
    words = [[0, *accumulate(not entry.width for entry in row)] for row in (old, new)]
    ends = [(-1, -1), *pairs, (len(old), len(new))]
    on_its_side = [(n, m) for n, m in ends if n in (-1, len(old)) or not old[n].width and bisect_left(lone, n) == bisect_left(there, m)]
    known = [m for _, m in ends]
    stayed = []
    for n, m in zip(lone, there):
        at, row = bisect_left(on_its_side, (n, m)), bisect_left(known, m) - 1
        (a, b), (c, d) = on_its_side[at - 1:at + 1]
        before, behind = (words[1][q] - words[1][m] - words[0][p] + words[0][n] for p, q in ((a + 1, b + 1), (c, d)))
        (e, f), (g, h) = ends[row:row + 2]
        more = words[1][h] - words[1][f + 1] - words[0][g] + words[0][e + 1]
        if before == behind == 0 or known[row] < m - 1 and m + 1 < known[row + 1] and more >= 2:
            stayed.append((n, m))
    if not stayed:
        return pairs
    out: list[tuple[int, int]] = []
    last = 0, 0
    for n, m in stayed:
        out += _common(names, now, last, (n, m), (beside[0] or bool(out), True))
        out.append((n, m))
        last = n + 1, m + 1
    return out + _common(names, now, last, (len(old), len(new)), (True, beside[1]))


def _entries(text: Text) -> list[list[_Entry]]:
    """The words between two characters of revisions, and the lone spaces among them. A space
    tells which of two equal words is meant: "30 days, or 30[ ]days"."""
    at_place: dict[int, set[Holders]] = {}
    for holders, places in _once(text, _held_spaces, True).items():
        for place in places:
            at_place.setdefault(place, set()).add(holders)
    alone = [(place, holders) for place in sorted(at_place) for holders in dict.fromkeys(text.rows[place]) if holders in at_place[place]]
    out: list[list[_Entry]] = []
    ends = [0, *text.cuts, len(text.words)]
    borders = [*text.pending, len(text.characters)]
    at = 0

    def spaces(until: int) -> Iterator[_Entry]:
        nonlocal at
        while at < len(alone) and alone[at][0] <= until:
            yield _Entry(alone[at][1], [], text.widths[alone[at][::-1]])
            at += 1

    for first, last, border in zip(ends, ends[1:], borders):
        row: list[_Entry] = []
        for word in text.words[first:last]:
            row += spaces(word[0][0])
            parts: list[_Entry] = []
            for piece in word:
                parts += [*spaces(piece[0]), _Entry(text.spelled(piece), piece)]
            positions = [p for piece in word for p in piece]
            row.append(parts[0] if len(word) == 1 else _Entry(text.spelled(positions), positions, 0, parts))
        out.append([*row, *spaces(border)])
    return out


def _parts(row: Iterable[_Entry]) -> list[_Entry]:
    return [part for entry in row for part in entry.parts or (entry,)]


def same_characters(before: Text, after: Text) -> tuple[dict[int, int], set[int], set[int], bool]:
    """Position in `before` -> position in `after`. Both hold the same pending characters.

    Also the positions in `before` of words that went to another place among them, those of
    letters that two other words have in common, and whether the whole words alone tell that
    a lone space of a revision is gone.
    """
    pairs = dict(zip(before.pending, after.pending))
    unsure: set[int] = set()  # letters that two other words have in common
    closed: set[int] = set()  # and those of words that were closed up or cut in two

    def gaps(old: list[_Entry], new: list[_Entry], beside: tuple[bool, bool], found: dict[int, int],
             even: bool) -> Iterable[tuple[range, range]]:
        """Pair the entries that are spelled alike, and tell what is left between them."""
        last = 0, 0
        pairs = _around_spaces(old, new, beside) if even else _common(
            [entry.name for entry in old], [entry.name for entry in new], (0, 0), (len(old), len(new)), beside)
        for n, m in [*pairs, (len(old), len(new))]:
            if last[0] < n and last[1] < m:
                yield range(last[0], n), range(last[1], m)
            if n < len(old):
                found.update(zip(old[n].positions, new[m].positions))
            last = n + 1, m + 1

    def folded(row: list[_Entry]) -> list[_Entry]:
        """The words in small letters, where these are as many. Not one letter alone: "A" and
        "a" can be two clauses."""
        return [entry._replace(name=entry.name.casefold()) if isinstance(entry.name, str) and
                len(entry.name.casefold()) == len(entry.name) > 1 else entry for entry in row]

    def in_any_case(old: list[_Entry], new: list[_Entry], beside: tuple[bool, bool], found: dict[int, int],
                    even: bool) -> list[tuple[list[_Entry], list[_Entry]]]:
        """The same, and between those the words that only have other capitals now."""
        out = []
        for some, others in gaps(old, new, beside, found, even):
            rest, rest_now = old[some.start:some.stop], new[others.start:others.stop]
            ends = beside[0] or some.start > 0, beside[1] or some.stop < len(old)
            out += [(rest[a.start:a.stop], rest_now[b.start:b.stop]) for a, b in gaps(folded(rest), folded(rest_now), ends, found, even)]
        return out

    # The words between the same two characters of revisions, then those that went
    # to another place among the revisions.
    rows = [_once(text, _entries) for text in (before, after)]
    for number, (row, row_now) in enumerate(zip(*rows)):
        beside = number > 0, number < len(rows[0]) - 1
        found: dict[int, int] = {}
        even = _same_spaces(_parts(row), _parts(row_now))
        left = in_any_case(_parts(row), _parts(row_now), beside, found, even)
        if any(entry.parts for entry in (*row, *row_now)):
            # "nowhere" with a deleted space in it is the word that stands there without one,
            # when more of the text is the same then.
            joined: dict[int, int] = {}
            rest = [others for a, b in in_any_case(row, row_now, beside, joined, even)
                    for others in in_any_case(_parts(a), _parts(b), (True, False), joined, even)]
            if len(joined) > len(found):
                found, left = joined, rest
        pairs.update(found)
        for a, b in left:
            # Other words. Some of their letters may be the same: a word that was cut in
            # two, or closed up, has the same ones.
            letters = [p for entry in a for p in entry.positions], [p for entry in b for p in entry.positions]
            for i, j, whole_words in _alike([str(entry.name) for entry in a if not entry.width],
                                            [str(entry.name) for entry in b if not entry.width]):
                pairs[letters[0][i]] = letters[1][j]
                (closed if whole_words else unsure).add(letters[0][i])
    taken, stayed = set(pairs.values()), set(pairs)
    away, away_now = ([word for row in some for word in _parts(row) if not word.width and known.isdisjoint(word.positions)]
                      for some, known in zip(rows, (stayed, taken)))
    for _ in gaps(away, away_now, (True, False), pairs, False):
        pass
    moved = pairs.keys() - stayed
    unsure |= _in_whole_rows(before, after, pairs, closed, moved | unsure)
    # "net" before a pending space and "network" behind it are two words. The whole
    # words around the space tell where it stands.
    spaces = _placed_spaces(before, after, pairs, moved | unsure) if unsure else None
    if spaces:
        old_places, new_places = map(sorted, zip(*spaces))
        for p in unsure:
            if bisect_right(old_places, p) != bisect_right(new_places, pairs[p]):
                del pairs[p]
    return pairs, moved, unsure, bool(unsure) and spaces is None


def _in_whole_rows(old: Text, new: Text, same: dict[int, int], closed: set[int], unsure: set[int]) -> set[int]:
    """The letters of `closed` words between two characters that stayed where no revision
    has less whitespace than before. "Anyone" for "any" and "one" is another word there: a
    space that stood between the two would be gone."""
    out: set[int] = set()
    if not closed:
        return out
    certain = sorted(same.keys() - closed - unsure)
    ends = ([-1, *certain, len(old.characters)], [-1, *(same[p] for p in certain), len(new.characters)])
    for row, letters in groupby(sorted(closed), key=lambda p: bisect_left(certain, p)):
        held: tuple[Counter[Holders], Counter[Holders]] = Counter(), Counter()
        for text, places, here in zip((old, new), ends, held):
            for place in range(places[row] + 1, places[row + 1] + 1):
                for holders in text.spaces[place].holders:
                    here[holders] += text.widths[holders, place]
        if not held[0] - held[1]:
            out.update(letters)
    return out


def _alike(old: list[str], new: list[str]) -> Iterable[tuple[int, int, bool]]:
    """Letters that two rows of other words have in common, by their numbers.

    "Tuesday" and "Friday" end alike and are two words. So a run of letters counts
    only when it has four or more, or is a whole word in one row and a word begins or
    ends with it in the other. Where it is made of whole words in both, words were cut in
    two or closed up. The last value tells that: no other words are spelled like this.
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
            yield from ((i + n, j + n, min(touching) == 2) for n in range(size))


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
        self._joints: dict[int, Joint] = {}

    def joint(self, n: int) -> Joint:
        """What stands between the characters at places n and n + 1, or at an end of the text."""
        if not 0 <= n < len(self.shown) - 1:
            return _EDGE
        if n not in self._joints:  # a long revision can be left out there
            self._joints[n] = self._read(n)
        return self._joints[n]

    def _read(self, n: int) -> Joint:
        left, right = self.shown[n], self.shown[n + 1]
        spaces = self._text.spaces[left + 1:right + 1]
        ends = [self._text.characters[position][0] for position in (left, right)]
        # A paragraph mark separates whatever stands beside it.
        return Joint(self._mark in ends or any(space.plain for space in spaces),
                     any(self._stays[h] for space in spaces for h in space.holders),
                     ((left, right),))

    def around(self, first: int, last: int) -> Joint:
        """The joints from place `first` to place `last` with the words between them as
        one: apart when a space at either end is, or one that a revision holds."""
        joints = [self.joint(n) for n in range(first, last)]
        return Joint(joints[0].plain or joints[-1].plain, any(joint.held for joint in joints),
                     joints[0].spans + joints[-1].spans)

    def holding(self, n: int, left_out: bool = False) -> set[Holders]:
        """The revisions with a space at the joint after place n that is shown, or left out."""
        return {holders for space in self._text.spaces[self.shown[n] + 1:self.shown[n + 1] + 1]
                for holders in space.holders if self._stays[holders] is not left_out}

    def next(self, n: int, step: int, known: Container[int]) -> int:
        """The position of the next character in a direction that is one of the `known`."""
        n += step
        while 0 <= n < len(self.shown):
            if self.shown[n] in known:
                return self.shown[n]
            n += step
        return -1 if step < 0 else len(self._text.characters)

    def across(self, position: int) -> int:
        """The joint in which the character at a position of the text was left out, or
        that holds the whitespace before it."""
        return bisect_left(self.shown, position) - 1


class _Pair(NamedTuple):
    was: Joint
    now: Joint
    #: whether the character on the left is the same and had a space there, and the one on the right
    kept: tuple[bool, bool] = (False, False)
    #: only whether two words ran together: other characters stand here than before,
    #: and a space of a revision can be on the other side of them
    beside: bool = False


class _Whitespace:
    """How much whitespace the revisions hold in a text."""

    def __init__(self, text: Text) -> None:
        self._places = _once(text, _held_spaces, False)
        self._totals = {holders: [0, *accumulate(text.widths[holders, place] for place in places)]
                        for holders, places in self._places.items()}

    def between(self, holders: Holders, one: int, other: int) -> tuple[int, int]:
        """In how many places a revision has some between two characters, and how much."""
        places = self._places.get(holders, [])
        first, last = bisect_right(places, min(one, other)), bisect_right(places, max(one, other))
        totals = self._totals.get(holders, [0])
        return last - first, totals[last] - totals[first]


def _compared(old: Text, new: Text, before: _Reading, after: _Reading, same: dict[int, int],
              back: dict[int, int], moved: set[int], spaces: tuple[_Whitespace, _Whitespace],
              placed: Sequence[tuple[int, int]]) -> Iterator[_Pair]:
    """Joints of the two readings that have to do the same. One of each two has to do
    with a revision. `moved` words stand at other joints than before. `placed` are the
    places of the spaces of revisions that stand alone, now and before."""
    stayed = same.keys() - moved, {same[p] for p in same.keys() - moved}
    places_now = [place for place, _ in placed]

    def went_past(joint: int, reading: _Reading, place: int, other: _Reading, step: int, kept: Container[int],
                  theirs: Mapping[int, int], held: tuple[_Whitespace, _Whitespace]) -> bool:
        """Whether the spaces that revisions hold at a joint of one reading can be on the
        other side of the word that stands beside the same character in the `other` one: as
        many as there were up to the next character that stayed, or as much of them."""
        ends = other.shown[place], other.next(place, step, kept)
        size = len(old.characters) if theirs is back else len(new.characters)
        were = tuple(theirs.get(end, -1 if end < 0 else size) for end in ends)
        for holders in reading.holding(joint):
            some, there = held[0].between(holders, *were), held[1].between(holders, *ends)
            if there[0] < some[0] and there[1] < some[1] or not there[0]:
                return False
        return True

    def own_space_gone(joint: int, left: int, right: int, side: int) -> bool:
        """Whether the character of a revision at one side of a joint had a space of its own
        there, and has less between the same two characters now that a word was typed there."""
        ends = before.shown[joint], before.shown[joint + 1]
        holders = old.characters[ends[side]][1]
        if not holders or holders not in before.holding(joint):
            return False
        some = spaces[0].between(holders, *ends)
        there = spaces[1].between(holders, after.shown[left], after.shown[right])
        return there[0] < some[0] and there[1] < some[1] and _misses_a_space(
            new, after.joint(right - 1 if side else left), (not side, bool(side)))

    at_place: dict[int, bool] = {}

    def same_place(joint: int) -> bool:
        """Whether a space of a revision that stands alone is left out at a joint of the edited
        text, and nothing else separated what stood around it before: it stayed, and other
        words stand there now. "30[ ]calendar days" can become "30[ ]days"."""
        if joint not in at_place:
            first, last = (bisect_right(places_now, after.shown[joint + end]) for end in (0, 1))
            at_place[joint] = any(not before.joint(before.across(was_at)).apart for _, was_at in placed[first:last])
        return at_place[joint]

    def known(first: int, last: int, places: list[int], other: dict[int, int]) -> bool:
        return any(places[n] in other for n in range(first, last))

    # By the ordinary characters beside a joint, and those of revisions.
    n_joints, m_joints = set(before.borders), set(after.borders)
    for joints, reading, others, other, match in ((m_joints, after, n_joints, before, back),
                                                  (n_joints, before, m_joints, after, same)):
        for n in tuple(joints):
            for position, step in zip(reading.shown[n:n + 2], (0, -1)):
                if position in match and match[position] in other.place:
                    others.add(other.place[match[position]] + step)
    open_ends: dict[int, list[int | None]] = {}
    for n in sorted(n_joints):
        if not 0 <= n < len(before.shown) - 1:
            continue
        ends = before.shown[n:n + 2]
        left, right = (after.place.get(same[p]) if p in same else None for p in ends)
        open_ends[n] = [left, right]
        if left is None or right is None or left >= right or known(left + 1, right, after.shown, back):
            continue
        if (ends[0] in moved) is not (ends[1] in moved):
            continue  # they came together again somewhere else
        was = before.joint(n)
        if right == left + 1:
            yield _Pair(was, after.joint(left), (True, True))
        else:  # something was typed between them
            yield _Pair(was, after.around(left, right))
            yield _Pair(was, after.joint(left), (True, False), beside=not own_space_gone(n, left, right, 0))
            yield _Pair(was, after.joint(right - 1), (False, True), beside=not own_space_gone(n, left, right, 1))
        open_ends[n] = [None, None]
    for m in sorted(m_joints):
        if not 0 <= m < len(after.shown) - 1:
            continue
        left, right = (before.place.get(back[p]) if p in back else None for p in after.shown[m:m + 2])
        if left is None or right is None or left + 1 >= right or known(left + 1, right, before.shown, same):
            continue
        # What stood between them was taken out. A space is left when there was one on both sides.
        sides, was, now = (before.joint(left), before.joint(right - 1)), before.around(left, right), after.joint(m)
        if was.held or now.apart or not same_place(m) or any(
                side.plain and old.characters[before.shown[at]][1] for side, at in zip(sides, (left, right))):
            yield _Pair(was, now, (all(side.apart for side in sides), False))
        open_ends.setdefault(left, [None, None])[0] = None
        open_ends.setdefault(right - 1, [None, None])[1] = None
    for n, (left, right) in open_ends.items():  # beside another word than before
        for position, place, step in ((before.shown[n], left, 1), (before.shown[n + 1], right, -1)):
            if place is None or position in moved:
                continue
            there, stays = place if step == 1 else place - 1, (step == 1, step == -1)
            was, now = before.joint(n), after.joint(there)
            if was.apart and not was.held and not now.apart and not old.characters[position][1] and same_place(there):
                continue
            if was.held and not now.apart and went_past(n, before, place, after, step, stayed[1], back, spaces):
                yield _Pair(was, now, stays, beside=True)  # the space is on the other side of a new word
            elif now.held and not was.apart and went_past(there, after, before.place[position], before, step, stayed[0],
                                                          same, spaces[::-1]):
                yield _Pair(was, now._replace(plain=True, held=False), stays)
            else:
                yield _Pair(was, now, stays)

    # By the characters of a revision, whatever words stand around it now.
    last = None
    for was_at, now_at in zip(old.pending, new.pending):
        if was_at not in before.place:
            here = before.across(was_at), after.across(now_at)
            if here != last:  # a long revision is left out in one joint
                yield _Pair(before.joint(here[0]), after.joint(here[1]), beside=True)
                last = here
            continue
        n, m = before.place[was_at], after.place[now_at]
        for step in (0, -1):
            if before.joint(n + step) is _EDGE:
                yield _Pair(_EDGE, after.joint(m + step), beside=True)


def _held_spaces(text: Text, alone: bool) -> dict[Holders, list[int]]:
    """The places where a revision holds a space, or only those without a character of
    the same revision beside it."""
    out: dict[Holders, list[int]] = {}
    for position, space in enumerate(text.spaces):
        for holders in space.holders:
            if not alone or all(text.characters[p][1] != holders for p in (position - 1, position)
                                if 0 <= p < len(text.characters)):
                out.setdefault(holders, []).append(position)
    return out


class _Space(NamedTuple):
    """The whitespace that one revision holds in one place."""
    place: int
    width: int
    #: no character of the same revision stands beside it
    alone: bool


#: The spaces of one revision in a row of words, for each row where it has any.
_Rows = dict[int, list[_Space]]


def _rows(text: Text, certain: Sequence[int]) -> dict[Holders, _Rows]:
    """The spaces of each revision between two `certain` characters: those are in both
    texts, so a row has the same number in both."""
    every, alone = (_once(text, _held_spaces, only) for only in (False, True))
    out: dict[Holders, _Rows] = {}
    for holders, places in every.items():
        by_itself = {*alone.get(holders, ())}
        rows = out[holders] = {}
        for place in places:
            rows.setdefault(bisect_left(certain, place), []).append(
                _Space(place, text.widths[holders, place], place in by_itself))
    return out


def _beside(text: Text, position: int, behind: bool) -> tuple[int, int]:
    """The whitespace next to a character of a revision, on one side: how much of it the
    same revision holds, and how much ordinary text follows on that."""
    row = text.rows.get(position + behind, [])
    runs = [(holders, len(list(group))) for holders, group in groupby(row if behind else row[::-1])]
    own = runs.pop(0)[1] if runs and runs[0][0] == text.characters[position][1] else 0
    return own, runs[0][1] if runs and runs[0][0] == _NOBODY else 0


def _now_ordinary(old: Text, new: Text, now: dict[int, int], holders: Holders, place: int) -> int:
    """How much whitespace that a revision had beside a character of its own is ordinary
    text beside the same character `now`."""
    behind = place > 0 and old.characters[place - 1][1] == holders
    position = place - behind
    (own, plain), (own_now, plain_now) = (_beside(text, at, behind) for text, at in (
        (old, position), (new, now[position])))
    return max(min(own - own_now, plain_now - plain), 0)


def _grown(old: Text, new: Text, holders: Holders, now: dict[int, int], was: list[_Space], widths: list[int],
           here: list[_Space]) -> list[tuple[int, int, bool]]:
    """The places beside a character of this revision that have more of its whitespace than
    before, how much more, and whether there was none. `widths` tells how much there was."""
    beside = {now[p]: n for n, space in enumerate(was) for p in (space.place - 1, space.place)
              if p in now and old.characters[p][1] == holders}
    left = list(widths)
    out = []
    for place, width, alone in here:
        if alone:
            continue
        more = width
        for n in sorted({beside[p] for p in (place - 1, place) if p in beside and new.characters[p][1] == holders}):
            before = min(more, left[n])
            more, left[n] = more - before, left[n] - before
        if more:
            out.append((place, more, more == width))
    return out


def _filled(places: Iterable[tuple[int, int, bool]], widths: list[int], barred: Sequence[range] = ()) -> list[int]:
    """The places that hold the lone spaces of these widths, in order, once for each, as
    far as there are any.

    For each place, how much whitespace is free in it, and whether nobody has it: then it
    holds one space, however wide that was. More than that came together there only if
    all their whitespace is left. A space is not in the places `barred` for it.
    """
    out: list[int] = []
    room = iter(places)
    nowhere = -1, 0, False
    place, free, alone = next(room, nowhere)
    for n, width in enumerate(widths):
        while place >= 0 and (not alone and width > free or barred and place in barred[n]):
            place, free, alone = next(room, nowhere)
        if place < 0:
            break
        out.append(place)
        free, alone = free - width, False
    return out


def _between_words(places: list[_Space], edges: list[tuple[int, int, bool]], widths: list[int]) -> list[int]:
    """The places that hold these lone spaces of one row: those where one stands alone, and
    the `edges`, each with what it has more than before beside a character of the revision.

    One that met whitespace beside such a character brought all of its own there. The order
    of the spaces is the same, so what is free in a place after they were given out is no
    sign of another space, unless all their whitespace is there: then it only stands in
    other places between new words.
    """
    room = sorted([*((space.place, space.width, True) for space in places), *edges])
    out = _filled(room, widths)
    if len(out) < len(widths) and sum(widths) <= sum(width for _, width, _ in room):
        ends = list(accumulate(width for _, width, _ in room))
        out = [room[bisect_right(ends, start)][0] for start in accumulate([0, *widths[:-1]])]
    return out


def _elsewhere(rows: _Rows, more: dict[int, int], had: Mapping[int, int], widths: list[int], barred: Sequence[range],
               ) -> list[int]:
    """The places that hold the lone spaces that are not between the words around them any
    more. Such a space came to a row that has `more` than before, and `had` tells how much
    of that belongs to others in each place."""
    spare = []
    for row, count in more.items():
        for place, width, alone in rows[row]:
            free = min(width - had.get(place, 0), count)
            if alone and free > 0:
                spare.append((place, free, place not in had))
                count -= free
    # One that is narrower now is no reason to miss another one.
    whole = sum(free for _, free, _ in spare)
    fit = sum(total <= whole for total in accumulate(sorted(widths)))
    return _filled(spare, widths, barred)[:max(fit, sum(alone for *_, alone in spare))]


def _placed_spaces(old: Text, new: Text, same: dict[int, int], unsure: set[int]) -> list[tuple[int, int]] | None:
    """The places of the lone spaces of the revisions in both texts. None when one is gone.

    A space stands in a row of words, between two characters that both texts have, leaving
    out the `unsure` ones. A row that has all the whitespace of a revision has it in the
    same order. In another one a space can have come together with the next one of its
    revision, or with a character of it, when the word between them was taken out. One
    that is not there went past those characters to another row: they stay in order, too.
    """
    certain = sorted(p for p in same if p not in unsure)
    rows = _rows(old, certain)
    if not any(space.alone for of_one in rows.values() for row in of_one.values() for space in row):
        return []
    rows_now = _rows(new, [same[p] for p in certain])
    now = dict(zip(old.pending, new.pending))
    # The places of a row, between its two characters.
    ends = [-1, *(same[p] for p in certain), len(new.characters)]
    out: list[tuple[int, int]] = []
    for holders, was in rows.items():
        if not any(space.alone for row in was.values() for space in row):
            continue
        here = rows_now.get(holders, {})
        more: dict[int, int] = {}  # how much whitespace came to a row
        had: dict[int, int] = {}  # how much the lone spaces had that stand in a place now
        others: list[tuple[int, list[_Space], list[int]]] = []
        for row in sorted({*was, *here}):
            before, after = was.get(row, []), here.get(row, [])
            widths, whole = [space.width for space in before], sum(space.width for space in after)
            if sum(widths) != whole:  # some of it can be ordinary text beside its own character now
                widths = [width if alone else width - _now_ordinary(old, new, now, holders, place)
                          for place, width, alone in before]
            if whole > sum(widths):
                more[row] = whole - sum(widths)
            alone, found = [space for space in before if space.alone], [space.place for space in after if space.alone]
            if whole == sum(widths):
                each = [space.place for space in after for _ in range(space.width)]
                found = [each[start] for start, space in zip(accumulate([0, *widths]), before) if space.alone]
            elif len(found) < len(alone):
                found = _between_words([space for space in after if space.alone],
                                       _grown(old, new, holders, now, before, widths, after),
                                       [space.width for space in alone])
            if len(found) == len(alone):
                for space, place in zip(alone, found):
                    out.append((space.place, place))
                    had[place] = had.get(place, 0) + space.width
            else:
                others.append((row, alone, found))
        # Places that nobody has, in the rows where something came.
        free = [space.place for row in sorted(more) for space in here[row] if space.alone and space.place not in had]
        nobody, given = {*free}, 0
        left: list[_Space] = []
        barred: list[range] = []  # one that is not between the words around it is outside them
        for row, alone, found in others:
            if found:  # one that went, or came here, is before these when there is a place
                ahead = bisect_left(free, found[0]) - given - len(left)
                went, came = (max(min(count, places), 0) for count, places in (
                    (len(alone) - len(found), ahead), (len(found) - len(alone), -ahead)))
                left += alone[:went]
                alone, found = alone[went:], found[came:]
            for space, place in zip(alone, found):
                out.append((space.place, place))
                had[place] = had.get(place, 0) + space.width
                given += place in nobody
            left += alone[len(found):]
            barred += [range(ends[row] + 1, ends[row + 1] + 1)] * (len(left) - len(barred))
        elsewhere = _elsewhere(here, more, had, [space.width for space in left], barred)
        if len(left) > len(elsewhere):
            return None
        out += zip((space.place for space in left), elsewhere)
    return out


def _misses_a_space(text: Text, joint: Joint, kept: tuple[bool, bool] | None = None) -> bool:
    """Whether a reader who sees two characters together misses a space there. No space is
    missed before "." or ")", behind "(" or in "\u20ac20", nor beside a dash, a slash or an
    apostrophe, which also stand inside a word. That does not matter for a character that was
    `kept`: it had a space there before. When neither was, only two words run together.
    Chinese and Japanese are written without spaces.
    """
    if len(joint.spans) != 1:
        return False
    one, other = (text.characters[place][0] for place in joint.spans[0])
    left, right = kept or (False, False)
    if not (left and right) and (_NO_SPACES.match(one) or _NO_SPACES.match(other)):
        return False
    if kept and not (left or right):
        return one.isalnum() and other.isalnum()
    signs = unicodedata.category(one), unicodedata.category(other)
    if not left and (signs[0] in ("Pd", "Pc", "Ps", "Pi") or one in "/'\"\u2019\u00a7#\u2116" or
                     signs[0] == "Sc" and other.isdigit()):
        return False
    return right or not (signs[1] in ("Pd", "Pc", "Pe", "Pf") or other in "/'\"\u2019.,;:!?%\u2030\u2026")


def _words_beside(text: Text, size: int) -> dict[int, tuple[str, ...]]:
    """The words, or parts of one, on both sides of each place between two of them."""
    parts = [piece for word in text.words for piece in word]
    names = [_plain(text.spelled(piece)) for piece in parts]
    return {piece[0]: tuple(names[max(n - size, 0):n + size]) for n, piece in enumerate(parts) if n}


def _once_in_both(old: Text, new: Text) -> set[str]:
    """The words, or parts of one, that occur once in each text."""
    counts = [Counter(_plain(text.spelled(piece)) for word in text.words for piece in word) for text in (old, new)]
    return {word for word, count in counts[0].items() if count == counts[1][word] == 1}


def _told_by_words(old: Text, new: Text) -> list[dict[int, tuple[str, ...]]]:
    """The places that the words around them name in both texts, with these words. The two
    stand together only once in each text, or do so with one more on each side, and nowhere
    as one word."""
    out: list[dict[int, tuple[str, ...]]] = [{}, {}]
    close = [_once(text, _words_beside, 1) for text in (old, new)]
    joined = {_plain(text.spelled(piece)) for text in (old, new) for word in text.words for piece in word}
    for size in (2, 1):
        around = [_once(text, _words_beside, size) for text in (old, new)]
        counts = [Counter(some.values()) for some in around]
        for places, some, pairs in zip(out, around, close):
            places.update((place, words) for place, words in some.items()
                          if counts[0][words] == counts[1][words] == 1 and "".join(pairs[place]) not in joined)
    return out


def _by_their_words(old: Text, new: Text, spaces: list[tuple[int, int]], same: dict[int, int], moved: set[int],
                    ) -> tuple[list[tuple[int, int]], bool]:
    """The places of the lone spaces, now paired by the two words around them where these stand
    together only once in each text: a clause can have moved with its space. Those words are the
    same ones then. And whether a space moved for certain. It did when its two words still stand
    together, without it, and it is beside another one that had none there before."""
    beside, single = _told_by_words(old, new), _once_in_both(old, new)
    close = [_once(text, _words_beside, 1) for text in (old, new)]
    back = {now: was for was, now in same.items()}
    out: list[tuple[int, int]] = []
    went = False
    by_holders: dict[tuple[frozenset[Holders], ...], list[tuple[int, int]]] = {}
    for was, now in spaces:
        by_holders.setdefault((old.spaces[was].holders, new.spaces[now].holders), []).append((was, now))
    for some in by_holders.values():
        places = [sorted({*side}) for side in zip(*some)]
        if any(len(side) < len(some) for side in places):  # two met in one place
            out += some
            continue
        around = [{words[place]: place for place in side if place in words} for words, side in zip(beside, places)]
        stayed = {around[0][pair]: around[1][pair] for pair in around[0].keys() & around[1].keys()}
        for was, now in stayed.items():
            _pair_words_beside(old, new, was, now, same, back, moved)
        gone = [place for pair, place in around[0].items() if pair not in around[1] and _separates(old, place)]
        rest = [[place for place in side if place not in known] for side, known in zip(places, (stayed.keys(), {*stayed.values()}))]
        out += [*stayed.items(), *zip(*rest)]
        went = went or bool(gone) and any(_separates(new, place) and (
            place in beside[1] or not single.isdisjoint(close[1].get(place, ()))) for place in rest[1])
    return sorted(out), went


def _pair_words_beside(old: Text, new: Text, was: int, now: int, same: dict[int, int], back: dict[int, int],
                       moved: set[int]) -> None:
    """Pair the ordinary characters of the two words around a space, which are spelled alike."""
    for step in (-1, 1):
        p, q = (place - (step < 0) for place in (was, now))
        pairs = []
        while (0 <= p < len(old.characters) and 0 <= q < len(new.characters) and
               not old.characters[p][1] and not new.characters[q][1] and
               old.characters[p][0].casefold() == new.characters[q][0].casefold()):
            pairs.append((p, q))
            p, q = p + step, q + step
            if p + (step < 0) in old.rows or q + (step < 0) in new.rows:
                break  # the word ends there
        if any(same.get(p) != q for p, q in pairs):
            for p, q in pairs:
                if back.get(q, p) != p:
                    same.pop(back[q], None)
                if same.get(p, q) != q:
                    back.pop(same[p], None)
                same[p], back[q] = q, p
                moved.add(p)


def _separates(text: Text, place: int) -> bool:
    """Whether a lone space of a revision is the only one between two words."""
    space = text.spaces[place]
    return 0 < place < len(text.characters) and not space.plain and len(space.holders) == 1 and _misses_a_space(
        text, Joint(False, False, ((place - 1, place),)))


def _crossed(old: Text, new: Text, same: dict[int, int], moved: set[int], unsure: set[int],
             spaces: list[tuple[int, int]]) -> bool:
    """Whether a lone space of a revision went past words that stayed, and was the only one
    between two words where it stood, or is now. Rejecting or accepting it does something
    else then, also where every reader can see that.

    It did not between the same two words, or beside one of them that is there once. And words
    that stand on its other side now did not have to stay. They were replaced around the space
    when as many stand on one side as before, up to the next one that did stay. They traded
    places around it when there are more on one side of them and less on the other.
    """
    certain = sorted(p for p in same if p not in moved and p not in unsure)
    single = _once_in_both(old, new)
    telling = {p for word in old.words for piece in word if _plain(old.spelled(piece)) in single for p in piece}
    # How many of them belong to a word that is there once: "the" can be another one when
    # other words moved.
    told = [0, 0, *accumulate(p in telling for p in certain)]
    texts = (old, [-1, *certain, len(old.characters)]), (new, [-1, *(same[p] for p in certain), len(new.characters)])
    apart = [sorted(text.rows) for text, _ in texts]
    beside = [_once(text, _words_beside, 1) for text, _ in texts]
    for places in spaces:
        rows = [bisect_left(known, place) for (_, known), place in zip(texts, places)]
        if rows[0] == rows[1] or moved and told[rows[0]] == told[rows[1]] or not any(
                _separates(text, place) for (text, _), place in zip(texts, places)):
            continue
        around = [some.get(place, ("", "")) for some, place in zip(beside, places)]
        if around[0] == around[1] or any(word == other and word in single for word, other in zip(*around)):
            continue
        first, last = min(rows) - 1, max(rows)
        counts = []  # places with a space: before this one, behind it, before the words it went past, behind them
        for (_, known), gaps, place in zip(texts, apart, places):
            begin, until, past, end = (bisect_right(gaps, known[n]) for n in (first, first + 1, last - 1, last))
            counts.append((bisect_left(gaps, place) - begin, end - bisect_right(gaps, place), until - begin, end - past))
        before, behind, ahead, after = (now - was for was, now in zip(*counts))
        if before and behind and ahead * after >= 0:
            return True
    return False


def _seen_by_all(text: Text, joint: Joint) -> bool:
    """Whether two ordinary characters stand together with nothing pending between them."""
    (left, right), *others = joint.spans
    return not others and right == left + 1 and not (
        text.characters[left][1] or text.characters[right][1] or text.spaces[right].holders)


def changed(old: Text, new: Text, *, mark: str, accepting: Callable[[Holders], bool],
            rejecting: Callable[[Holders], bool]) -> bool:
    """Whether a pending revision lost or gained a space that matters (see above).

    Both texts hold the same pending characters under the same revisions.
    """
    if not (old.pending or old.widths or new.widths):
        return False
    same, moved, unsure, gone = same_characters(old, new)
    # Letters that two other words have in common are no sign that a space went past them.
    spaces = None if gone else _placed_spaces(old, new, same, moved)
    if spaces is None:
        return True
    if spaces:
        spaces, went = _by_their_words(old, new, spaces, same, moved)
        if went or _crossed(old, new, same, moved, unsure, spaces):
            return True
    back = {after: before for before, after in same.items()}
    #: places of `new` where a reader who accepts everything finds two words joined
    #: (True) or a new space
    seen: dict[bool, set[int]] = {True: set(), False: set()}
    held = _once(old, _Whitespace), _once(new, _Whitespace)
    placed = sorted((now, was) for was, now in spaces)
    for stays in (accepting, rejecting):
        before, after = _once(old, _Reading, stays, mark), _once(new, _Reading, stays, mark)
        pairs = [*_compared(old, new, before, after, same, back, moved, held, placed), *(
            _Pair(before.joint(before.across(a)), after.joint(after.across(b)), beside=True) for a, b in spaces)]
        unseen: dict[tuple, bool] = {}
        noted: set[tuple] = set()
        for was, now, kept, beside in pairs:
            lost = was.apart
            if lost == now.apart or beside and not lost:
                continue
            if not beside and (was if lost else now).held:
                return True
            if (now.spans, lost) not in unseen:  # once, however much of a revision is left out there
                places = [place for left, right in now.spans for place in range(left + 1, right + 1)
                          if lost or new.spaces[place].plain]
                unseen[now.spans, lost] = seen[lost].isdisjoint(places)
            if stays is accepting:
                # A comma typed behind a word joins nothing.
                if (now.spans, lost) not in noted and (not lost or _misses_a_space(new, now)):
                    noted.add((now.spans, lost))
                    seen[lost].update(place for left, right in now.spans for place in range(left + 1, right + 1)
                                      if lost or new.spaces[place].plain)
            elif unseen[now.spans, lost] and (
                    _misses_a_space(new, now, kept) and not _seen_by_all(new, now) if lost else all(kept)):
                return True
    return False
