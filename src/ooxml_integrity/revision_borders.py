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

A reader who accepts everything finds out when two words run together at the same
place in that reading, too.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import accumulate, groupby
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
    #: positions of the two characters in the text, or of the two at either end of a word
    spans: tuple[tuple[int, int], ...]

    @property
    def apart(self) -> bool:
        return self.plain or self.held


#: The start or the end of a text: whatever stands there has nothing beside it.
_EDGE = Joint(True, False, False, ())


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


def same_characters(before: Text, after: Text) -> tuple[dict[int, int], set[int], bool]:
    """Position in `before` -> position in `after`. Both hold the same pending characters.

    Also the positions in `before` of words that went to another place among them, and
    whether the whole words alone tell that a lone space of a revision is gone.
    """
    pairs = dict(zip(before.pending, after.pending))
    unsure: set[int] = set()  # letters that two other words have in common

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
                    unsure.add(letters[0][i])
    taken, stayed = set(pairs.values()), set(pairs)
    left = [word for word in whole[0] if stayed.isdisjoint(word)], [word for word in whole[1] if taken.isdisjoint(word)]
    for _ in gaps(*left):
        pass
    moved = pairs.keys() - stayed
    # "net" before a pending space and "network" behind it are two words. The whole
    # words around the space tell where it stands.
    spaces = _placed_spaces(before, after, pairs, moved | unsure) if unsure else None
    if spaces and spaces[0]:
        old_places, new_places = map(sorted, zip(*spaces[0]))
        for p in unsure:
            if bisect_right(old_places, p) != bisect_right(new_places, pairs[p]):
                del pairs[p]
    return pairs, moved, bool(unsure) and spaces is None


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

    def joint(self, n: int) -> Joint:
        """What stands between the characters at places n and n + 1, or at an end of the text."""
        if not 0 <= n < len(self.shown) - 1:
            return _EDGE
        left, right = self.shown[n], self.shown[n + 1]
        spaces = self._text.spaces[left + 1:right + 1]
        ends = [self._text.characters[position][0] for position in (left, right)]
        # A paragraph mark separates whatever stands beside it.
        return Joint(self._mark in ends or any(space.plain for space in spaces),
                     any(self._stays[h] for space in spaces for h in space.holders),
                     all(char.isalnum() for char in ends), ((left, right),))

    def around(self, first: int, last: int) -> Joint:
        """The joints from place `first` to place `last` with the words between them as
        one: apart when a space at either end is, or one that a revision holds."""
        joints = [self.joint(n) for n in range(first, last)]
        return Joint(joints[0].plain or joints[-1].plain, any(joint.held for joint in joints), False,
                     joints[0].spans + joints[-1].spans)

    def holds(self, n: int, step: int, known: dict[int, int]) -> bool:
        """Whether a revision holds a space between the character at place n and the
        next one in a direction that the other text has as well."""
        while True:
            here = self.shown[n]
            n += step
            inside = 0 <= n < len(self.shown)
            other = self.shown[n] if inside else -1 if step < 0 else len(self._text.characters)
            if any(self._stays[h] for space in self._text.spaces[min(here, other) + 1:max(here, other) + 1]
                   for h in space.holders):
                return True
            if not inside or other in known:
                return False

    def across(self, position: int) -> int:
        """The joint in which the character at a position of the text was left out, or
        that holds the whitespace before it."""
        return bisect_left(self.shown, position) - 1


class _Pair(NamedTuple):
    was: Joint
    now: Joint
    #: whether the same two characters stand on both sides
    alike: bool = False
    #: only whether two words ran together: other characters stand here than before,
    #: and a space of a revision can be on the other side of them
    beside: bool = False


def _compared(old: Text, new: Text, before: _Reading, after: _Reading, same: dict[int, int],
              back: dict[int, int], moved: set[int]) -> Iterator[_Pair]:
    """Joints of the two readings that have to do the same. One of each two has to do
    with a revision. `moved` words stand at other joints than before."""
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
        left, right = (after.place.get(same[p]) if p in same else None for p in before.shown[n:n + 2])
        open_ends[n] = [left, right]
        if left is None or right is None or left >= right or known(left + 1, right, after.shown, back):
            continue
        was = before.joint(n)
        if right == left + 1:
            yield _Pair(was, after.joint(left), alike=True)
        else:  # something was typed between them
            yield _Pair(was, after.around(left, right))
            yield _Pair(was, after.joint(left), beside=True)
            yield _Pair(was, after.joint(right - 1), beside=True)
        open_ends[n] = [None, None]
    for m in sorted(m_joints):
        if not 0 <= m < len(after.shown) - 1:
            continue
        left, right = (before.place.get(back[p]) if p in back else None for p in after.shown[m:m + 2])
        if left is None or right is None or left + 1 >= right or known(left + 1, right, before.shown, same):
            continue
        yield _Pair(before.around(left, right), after.joint(m))  # what stood between them was taken out
        open_ends.setdefault(left, [None, None])[0] = None
        open_ends.setdefault(right - 1, [None, None])[1] = None
    for n, (left, right) in open_ends.items():  # beside another word than before
        for position, place, step in ((before.shown[n], left, 1), (before.shown[n + 1], right, -1)):
            if place is None or position in moved:
                continue
            was, now = before.joint(n), after.joint(place if step == 1 else place - 1)
            if was.held and not now.apart and after.holds(place, step, back):
                yield _Pair(was, now, beside=True)  # the space is on the other side of a new word
            elif now.held and not was.apart and before.holds(before.place[position], step, same):
                yield _Pair(was, now._replace(plain=True, held=False))
            else:
                yield _Pair(was, now)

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


def _between_words(places: Counter[int], widths: list[int]) -> list[int]:
    """The places that hold these lone spaces between two words that stayed.

    `places` tells how much whitespace is in each. The order of the spaces is the same,
    so what is free in one after they were given out is no sign of another space, unless
    all their whitespace is there: then it only stands in other places between new words.
    """
    room = sorted(places.items())
    out = _filled([(place, width, True) for place, width in room], widths)
    if len(out) < len(widths) and sum(widths) <= sum(places.values()):
        ends = list(accumulate(width for _, width in room))
        out = [room[bisect_right(ends, start)][0] for start in accumulate([0, *widths[:-1]])]
    return out


def _elsewhere(places: dict[int, int], had: Mapping[int, int], widths: list[int], barred: Sequence[range]) -> list[int]:
    """The places that hold the lone spaces that are not between the words around them any
    more. `had` tells how much whitespace others had before in each of the `places`: that
    is no sign of another one."""
    spare = [(place, width - had.get(place, 0), place not in had) for place, width in sorted(places.items())]
    # One that is narrower now is no reason to miss another one.
    whole = sum(max(free, 0) for _, free, _ in spare)
    fit = sum(total <= whole for total in accumulate(sorted(widths)))
    return _filled(spare, widths, barred)[:max(fit, sum(alone for *_, alone in spare))]


def _placed_spaces(old: Text, new: Text, same: dict[int, int], unsure: set[int],
                   ) -> tuple[list[tuple[int, int]], list[tuple[int, int]]] | None:
    """The lone spaces of the revisions in both texts: those that surely stayed in their
    place, and the others. None when one is gone.

    A space is the one that stands between the nearest characters both texts have,
    leaving out the `unsure` ones. It can have come together with another one of its
    revision, or with a character of it, when the word between them was taken out. One
    that is not there went past those characters to another place: they stay in order.
    """
    before = _held_spaces(old, alone=True)
    if not before:
        return [], []
    # The nearest characters around each place, as positions in `new`.
    size = len(old.characters)
    since, until = [-1] * (size + 1), [len(new.characters)] * (size + 1)
    for place in range(1, size + 1):
        since[place] = since[place - 1] if place - 1 not in same or place - 1 in unsure else same[place - 1]
    for place in range(size - 1, -1, -1):
        until[place] = until[place + 1] if place not in same or place in unsure else same[place]
    every, alone = (_held_spaces(new, alone=only) for only in (False, True))
    # How much whitespace each revision had beside a character of its own, by the stretch.
    # Some of it can be ordinary text beside that character now.
    own: Counter[tuple[Holders, int, int]] = Counter()
    now = dict(zip(old.pending, new.pending))
    for holders, places in _held_spaces(old, alone=False).items():
        for place in {*places}.difference(before.get(holders, places)):
            own[holders, since[place], until[place]] += (
                old.widths[holders, place] - _now_ordinary(old, new, now, holders, place))
    stayed: list[tuple[int, int]] = []
    rest: list[tuple[int, int]] = []
    for holders, places in before.items():
        everywhere, by_itself = every.get(holders, []), alone.get(holders, [])
        lone = {*by_itself}
        others: list[tuple[list[int], list[int], range]] = []
        taken: set[int] = set()
        had: Counter[int] = Counter()  # how much whitespace the lone spaces in a place had

        def give(pairs: list[tuple[int, int]]) -> None:
            """Note who is in the places of a stretch. What is more in one and less in
            the next one is no whitespace that somebody else brought there."""
            for place, place_now in pairs:
                had[place_now] += old.widths[holders, place]
            taken.update(place_now for _, place_now in pairs)
            more = {place: had[place] - new.widths[holders, place] for _, place in pairs if place in lone}
            over = sum(count for count in more.values() if count > 0)
            for place, count in more.items():
                if count < 0 < over:
                    had[place] += min(over, -count)
                    over -= min(over, -count)

        for (first, last), group in groupby(places, key=lambda place: (since[place] + 1, until[place])):
            here = list(group)
            found, held = (some[bisect_left(some, first):bisect_right(some, last)] for some in (by_itself, everywhere))
            if len(found) == len(here):
                stayed += zip(here, found)
                give([*zip(here, found)])
                continue
            # Of fewer, two came together, or one with a character of the revision: then
            # as many characters of whitespace are left, beside those it had there.
            slots = found
            if len(found) < len(here):
                slots = [place for place in found for _ in range(new.widths[holders, place])]
                beside = [place for place in sorted({*held}.difference(found)) for _ in range(new.widths[holders, place])]
                slots = _between_words(Counter(slots + beside[own[holders, first - 1, last]:]),
                                       [old.widths[holders, place] for place in here])
            others.append((here, slots, range(first, last + 1)))
        free = [place for place in by_itself if place not in taken]
        left: list[int] = []
        barred: list[range] = []  # one that is not between the words around it is outside them
        known = len(taken)
        for here, slots, stretch in others:
            if slots:  # one that went, or came here, is before these when there is a place
                ahead = bisect_left(free, slots[0]) - (len(taken) - known) - len(left)
                went, came = (max(min(more, places), 0) for more, places in (
                    (len(here) - len(slots), ahead), (len(slots) - len(here), -ahead)))
                left += here[:went]
                here, slots = here[went:], slots[came:]
            rest += zip(here, slots)
            give([*zip(here, slots)])
            left += here[len(slots):]
            barred += [stretch] * (len(left) - len(barred))
        elsewhere = _elsewhere({place: new.widths[holders, place] for place in by_itself}, had,
                               [old.widths[holders, place] for place in left], barred)
        if len(left) > len(elsewhere):
            return None
        rest += zip(left, elsewhere)
    return stayed, rest


def _same_spaces(old: Text, new: Text, same: dict[int, int], moved: set[int]) -> list[tuple[int, int]] | None:
    """The lone spaces of the revisions in both texts. None when one is gone."""
    found = _placed_spaces(old, new, same, moved)
    return None if found is None else [*found[0], *found[1]]


def changed(old: Text, new: Text, *, mark: str, accepting: Callable[[Holders], bool],
            rejecting: Callable[[Holders], bool]) -> bool:
    """Whether a pending revision lost or gained a space that matters (see above).

    Both texts hold the same pending characters under the same revisions.
    """
    same, moved, gone = same_characters(old, new)
    # Letters that two other words have in common are no sign that a space went past them.
    spaces = None if gone else _same_spaces(old, new, same, moved)
    if spaces is None:
        return True
    back = {after: before for before, after in same.items()}
    #: places of `new` where a reader who accepts everything finds two words joined
    #: (True) or a new space
    seen: dict[bool, set[int]] = {True: set(), False: set()}
    for stays in (accepting, rejecting):
        before, after = _Reading(old, stays, mark), _Reading(new, stays, mark)
        pairs = [*_compared(old, new, before, after, same, back, moved), *(
            _Pair(before.joint(before.across(a)), after.joint(after.across(b)), beside=True) for a, b in spaces)]
        for was, now, alike, beside in pairs:
            lost = was.apart
            if lost == now.apart or beside and not lost:
                continue
            if not beside and (was if lost else now).held:
                return True
            places = [place for left, right in now.spans for place in range(left + 1, right + 1)
                      if lost or new.spaces[place].plain]
            if stays is accepting:
                seen[lost].update(places)
            elif (alike or lost and now.tight) and seen[lost].isdisjoint(places):
                return True
    return False
