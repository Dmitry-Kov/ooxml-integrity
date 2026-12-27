"""Which paragraph of an edited story was which paragraph of the source.

FID019 asks what one paragraph showed before the edit, so a wrong pair is a wrong
answer. Pairs are made from the most to the least reliable sign:

1. A text that occurs once in both stories, and ``w14:paraId``, when it does. Word
   keeps an id while the text of a paragraph changes, but nothing obliges a tool
   to: some number all paragraphs again while saving, and then an id names another
   paragraph. A text can move on as well: when "Year 2025" becomes "Year 2026", and
   "Year 2026" below it "Year 2027", one text occurs once in both and is not the
   same item. Where the two signs disagree, each is believed in turn, and what that
   leaves to explain is counted: what came, went, moved or was reworded (see `_Signs`).
   Between two paragraphs on which both signs agree the way with the fewest changes is
   taken, and the ids where two are equal. A few items can have come about in two ways:
   then the file does not tell, and one of the two answers is wrong.
   A paragraph without an id lost it only where one is gone. Any other is new.
   Where ids were given out again or pasted paragraphs have new ones, a text that occurs
   several times goes with the paragraph beside it, as an answer goes with its question.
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
from itertools import accumulate, groupby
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
_CHARACTERS = re.compile(f"[{_CJK}]")
_NUMBER = re.compile(r"\d+")
#: The space between two groups of digits, as in "1 234 567,89" or "+44 20 7946 0958".
_GROUPS = re.compile(r"(?<=\d)\s(?=\d)")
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


#: What came or went, moved or was reworded where paragraphs have no ids.
_CAME_OR_WENT = _MOVED = _REWORDED = 1.0
_CHANCE = 0.25

# How much each reading leaves to explain, where texts and ids name different paragraphs
# (see `_Signs`). An item or an id that came or went, an item that moved, and other words
# under an id that stayed are one thing each. It is two when these are the words of another
# item and unlike the old ones, or when the item is an ordinary paragraph now as well.
_ONE, _TWO = 1.0, 2.0
#: That the ids were given out again is one more thing to believe, unless they only count.
#: For a single label it is as much as for the label to be typed again.
_AGAIN, _AGAIN_ONE_LABEL = 0.25, 1.0
#: So is it that ids are right which only count.
_COUNTED = 0.25
#: A tool that gives out ids gives the first ones to the first paragraphs. One that is
#: missing before others or is new there tells that the ids were kept. So does an item
#: without an id, but less where it is a sentence at the end.
_OUT_OF_LINE, _WITHOUT = 2.0, 1.0
#: A label that stands there several times says little about which one is which.
_ONE_OF_MANY = 0.75
#: One reading for some paragraphs and the other one for those behind them. Where the two
#: signs do not disagree themselves, the paragraphs beside them only settle a tie.
_SWITCH, _TIE = 0.6, 0.05
#: As many words has a label. Longer texts are alike when they differ in as many as this.
_LABEL_WORDS, _OTHER_WORDS = 3, 2
#: Word gives out random numbers of up to 31 bits. Smaller ones that go up with the text
#: are a count.
_SMALL = 10_000


def _is_label(words: _Words) -> bool:
    """Whether a text has as few words as a label, as a reader counts them: "1,240.75" is
    one, and so are "1 240,75", a phone number and a word in any script. Two characters of
    Chinese or Japanese are one."""
    length = 0
    for word in _GROUPS.sub("", words.text).split():
        characters = len(_CHARACTERS.findall(word))
        length += (characters + 1) // 2 + (characters < len(word) and bool(_WORDS.search(_CHARACTERS.sub("", word))))
    return length <= _LABEL_WORDS


def _alike(before: _Words, now: _Words) -> bool:
    """Whether two texts differ as little as one item of a row and the next one: in a
    number, or in part of a word. Longer ones differ in a word or two."""
    if _is_label(before) and _is_label(now):
        numbers = [_NUMBER.subn("0", words.text) for words in (before, now)]
        return bool(_reworded(before, now)) or numbers[0] == numbers[1] and numbers[0][1] > 0
    return max(before.total, now.total) - _reworded(before, now) <= _OTHER_WORDS


def _without(pairs: dict[int, int], others: dict[int, int]) -> dict[int, int]:
    """The pairs that do not name a paragraph of the others for another one."""
    taken = {*others.values()}
    return {n: m for n, m in pairs.items() if (others[n] == m if n in others else m not in taken)}


def _goes_up(ids: Sequence[tuple[int, str]]) -> bool:
    """Whether ids are small numbers that go up with their places, and no faster than those."""
    for base in (16, 10):
        try:
            numbers = [(place, int(id, base)) for place, id in ids]
        except ValueError:
            continue
        if all(number < _SMALL for _, number in numbers) and all(
                0 < b[1] - a[1] <= b[0] - a[0] for a, b in zip(numbers, numbers[1:])):
            return True
    return False


def certain(source: Sequence[Paragraph], edited: Sequence[Paragraph]) -> dict[int, int]:
    """Edited position -> source position, for texts and ids that occur once in both."""
    signs = _Signs(source, edited)
    pairs, known = dict(signs.settled), {*signs.settled} & signs.by_id.keys()
    cuts = [n for n, _ in signs.line], [m for _, m in signs.line]

    def stretch_of(n: int) -> int:
        return bisect_left(cuts[0], n)

    # Between two paragraphs on which both signs agree, the groups are read together.
    readings: list[tuple[_Group, bool]] = []
    for _, some in groupby(signs.groups(), key=lambda group: stretch_of(group.new[0])):
        stretch = list(some)
        readings += zip(stretch, _readings(stretch))
    doubted = dict(sorted((n, ids) for group, ids in readings if group.doubt for n in group.new))
    places = list(doubted)
    crossed = {stretch_of(n) for n, ids in doubted.items() if not ids}  # there texts were believed
    moved: set[int] = set()  # paragraphs in those with as many as before
    aligned: dict[int, bool] = {}  # whether equal texts are paired later, with their lists

    def look_at(at: int) -> None:
        """Ids may only name places in a stretch. Then the texts that occur several times there
        are aligned later, or go with the paragraphs beside them."""
        new, old = (range(cut[at - 1] + 1 if at else 0, cut[at] if at < len(cut) else len(side))
                    for cut, side in zip(cuts, (edited, source)))
        aligned[at] = len(new) != len(old) and (at in crossed or signs.counted_again(old, new))
        if len(new) == len(old) and at in crossed:
            moved.update(new)

    def alone(n: int) -> bool:
        """Whether an id stands among others that were given out again."""
        at, beside = stretch_of(n), bisect_left(places, n)
        return at in crossed and not any(doubted[m] for m in places[max(beside - 1, 0):beside + 1] if stretch_of(m) == at)

    same_id: dict[int, int] = {}  # equal texts among those that moved
    given_again: tuple[set[int], set[int]] = set(), set()
    for group, ids in readings:
        for at in {*map(stretch_of, group.new)} - aligned.keys():
            look_at(at)
        for n, m in signs.pairs(group, ids).items():
            equal = n not in signs.by_text and edited[n].text == source[m].text
            if equal and n in moved:
                same_id[n] = m
            elif not (ids and (equal and aligned[stretch_of(n)] or not (equal or group.doubt) and alone(n) and
                               not signs.stands_there(n, m))):
                pairs[n] = m
                if ids and n in signs.by_id:
                    known.add(n)
        if not (ids or group.nameless or aligned[stretch_of(group.new[0])]):
            given_again[0].update(group.new)
            given_again[1].update(group.old)
    # A question moves with its answer, whatever other answers read the same: when ids were given
    # out again there, or when both were pasted and have new ones.
    signs.follow(moved, pairs)
    taken = {*pairs.values()}
    same_id = {n: m for n, m in same_id.items() if n not in pairs and m not in taken}
    pairs.update(same_id)
    known.update(same_id.keys() & signs.by_id.keys())
    # Where ids say nothing, texts that occur several times are the same in order.
    given_again[1].difference_update(pairs.values())
    pairs.update([(n, m) for n, m in signs.ordered.items() if n in given_again[0] and n not in pairs and m in given_again[1]])
    pairs = _in_place(source, edited, pairs, known)
    # A question whose answer went with it is the one that this was the answer to.
    asked = {was: question for question, was in signs.questions.items() if pairs.get(question) != was}
    if asked:
        pairs = {n: m for n, m in pairs.items() if m not in asked}
        pairs.update((question, was) for was, question in asked.items())
    return pairs


class _Group:
    """Paragraphs of both stories that hang together by their texts and by their ids, and
    how much is left to explain when one of the two signs is believed."""

    def __init__(self, new: list[int], old: list[int]) -> None:
        self.new, self.old = new, old
        #: whether the two signs name different paragraphs
        self.doubt = False
        #: whether none of them has an id of the source
        self.nameless = False
        #: when the texts are believed: the ids were given out again
        self.given = 0.0
        #: when the ids are: the texts were changed. What belongs to a row that moved on is
        #: told by how many places the texts moved, and by how many of them are new.
        self.kept = 0.0
        self.steps: list[int] = []
        self.fresh = 0
        self.moved_on = False
        #: a text of that row, whether the texts in doubt are labels, and whether it is a
        #: single one that is much like the one before
        self.row: _Words | None = None
        self.labels = True
        self.alone = False
        #: whether the ids only count, and how much it takes to believe that they were given out again
        self.counted = False
        self.again = 0.0
        #: whether all of its texts are sentences that occur once
        self.sentences = False


class _Signs:
    """What texts and ids tell about the paragraphs of two stories.

    Where the two disagree, there are two readings. The ids were kept, and texts moved on
    under them: "Year 2025" became "Year 2026" and "Year 2026" below it "Year 2027". Or
    the ids were given out again, and each text is the paragraph that had it before. Each
    leaves something to explain, and the one that leaves less is taken.
    """

    def __init__(self, source: Sequence[Paragraph], edited: Sequence[Paragraph]) -> None:
        self.source, self.edited = source, edited
        texts, ids = ([_once([getattr(p, name) for p in side]) for side in (source, edited)] for name in ("text", "id"))
        #: how often a text occurs, in the story that has it more often
        self._counts = collections.Counter(p.text for p in source) | collections.Counter(p.text for p in edited)
        #: edited position -> source position by a text, or an id, that occurs once in both
        self.by_text = {n: texts[0][text] for text, n in texts[1].items() if text in texts[0]}
        self.by_id = {n: ids[0][id] for id, n in ids[1].items() if id in ids[0]}
        #: whether the ids can have been counted again: where those of the source are a single
        #: count, those of the edited story are one, too. A paragraph without an id says nothing
        #: about the others: it can have come after that, or have lost its own.
        counts = [[(n, p.id) for n, p in enumerate(side) if p.id] for side in (source, edited)]
        up = [_goes_up(some) for some in counts]
        self._counting, self._only_count = not up[0] or up[1], all(up)
        #: whether the whole story can: when every paragraph of the source has an id of that
        #: count, every one of the edited story has
        self._all_counting = self._counting and (
            not up[0] or len(counts[1]) == len(edited) or len(counts[0]) < len(source))
        #: questions that are found by their text, and the single answers that go with them
        self.questions: dict[int, int] = {}
        self._answers = answers = self._under_questions()
        self.by_text, self.by_id = {**_without(self.by_text, answers), **answers}, _without(self.by_id, answers)
        #: those with one text and one id, also of a text that occurs several times
        self._agreed = {n: m for n, m in self.by_id.items() if edited[n].text == source[m].text != ""}
        self._several = self._of_several()
        self._phrases = {edited[n].text for n in self._several}
        #: paragraphs with a new id that say what one says that stayed
        stayed = {edited[n].text for n in self._agreed}
        self._copies = {n for n, p in enumerate(edited) if p.text in stayed and p.id not in ids[0]}
        self.by_text.update(self._several)
        # A sentence that never had an id and stands there word for word is as good as one.
        named = {**self.by_id, **{n: m for n, m in self.by_text.items() if not (
            edited[n].id or source[m].id or _is_label(_words(edited[n].text)))}}
        #: the same by the id, or by the place between two paragraphs that have one
        self.stay = {**{n: m for n, m in _between(named, self.by_text, (len(source), len(edited))).items()
                        # Not one that was emptied, or is in a list now or no longer: that is another one.
                        if edited[n].listed == source[m].listed and (edited[n].text or not source[m].text)}, **self.by_id}
        self.stay = {**_without(self.stay, answers), **answers}
        #: paragraphs without an id in the place of one that had it
        self._lost = {n: m for n, m in self.stay.items() if edited[n].text and source[m].id and not edited[n].id}
        #: pairs on which both signs agree, and most of those with an id in one order
        self.settled = {n: m for n, m in self.by_text.items() if self.stay.get(n) == m}
        self.line = _in_order({n: m for n, m in self.settled.items() if n in self.by_id})
        self._line = [m for _, m in self.line], [n for n, _ in self.line]
        self._done = {*self.settled.values()}
        self._twins, self.ordered = self._repeated()
        self._same = {**self.by_text, **self._twins}
        self._unique = {*self.by_text.values()}
        self._text_of, self._id_of = ({m: n for n, m in pairs.items()} for pairs in (self._same, self.stay))
        #: texts that crossed no other one
        self._straight = _in_order({**dict(self.line), **{n: m for n, m in self.by_text.items() if n not in self.settled}})
        #: new texts in the place of one that is gone, with half of its words or with others
        self._changed, self._replaced = self._in_place()
        self._changed_from, self._replaced_from = ({*pairs.values()} for pairs in (self._changed, self._replaced))

    def _under_questions(self) -> dict[int, int]:
        """Pairs of the single items under the same question of a form, when a text like that
        says little: one that occurs several times, or a label that has its text or its id
        still."""
        places: tuple[dict[int, int], dict[int, int]] = {}, {}
        for answers, story in zip(places, (self.edited, self.source)):
            items: dict[int, list[int]] = {}
            question = -1
            for n, p in enumerate(story):
                if p.listed:
                    items.setdefault(question, []).append(n)
                elif p.text:
                    question = n
            answers.update((question, some[0]) for question, some in items.items() if question >= 0 and len(some) == 1)
        if len(places[1]) < 2:
            return {}  # below one heading it can be any list
        id_of = {m: n for n, m in self.by_id.items()}

        def is_another(n: int, m: int) -> bool:
            """Whether the text and the id of an item both name another one than its question
            does. An id that only counts can do that by chance, but not under a sentence that
            occurs once."""
            was = self.by_id.get(n, m)
            return was != m and self.edited[n].text == self.source[was].text and (
                not self._only_count or n in self.by_text and not _is_label(_words(self.edited[n].text)))

        def moved_on(question: int, was: int) -> bool:
            """Whether a question can be another one whose text moved on: "Year 2022" can be the
            heading of 2021, and so can a sentence that has most of its words in common with the
            one that had its id."""
            own, now = self.by_id.get(question), _words(self.edited[question].text)
            if own == was:
                return False
            if own is None or _is_label(now):
                return _is_label(now)
            before = _words(self.source[own].text)
            return _alike(before, now) or 3 * _reworded(before, now) >= 2 * max(before.total, now.total)

        out = {}
        for question, was in self.by_text.items():
            if question in places[0] and was in places[1]:
                n, m = places[0][question], places[1][was]
                if moved_on(question, was) or is_another(n, m) or m in id_of and id_of[m] != n and is_another(id_of[m], -1):
                    continue
                texts = self.edited[n].text, self.source[m].text
                if any(self._counts[text] > 1 or _is_label(_words(text)) and m in (self.by_id.get(n), self.by_text.get(n))
                       for text in texts):
                    out[n] = m
                    self.questions[question] = was
        return out

    def _of_several(self) -> dict[int, int]:
        """Pairs of a sentence that occurs more than once in one of the stories. When its ids
        only count, the sentences are the same in order, and more of them are copies behind
        them. Otherwise one that is left on both sides is the same, when those are taken out
        that have the same id as well."""
        places: tuple[dict[str, list[int]], dict[str, list[int]]] = {}, {}
        for found, story, answers in zip(places, (self.edited, self.source), (self._answers.keys(), {*self._answers.values()})):
            for n, p in enumerate(story):
                if n not in answers:
                    found.setdefault(p.text, []).append(n)
        id_of = {m: n for n, m in self.by_id.items()}
        lines = [_in_order(self._agreed), _in_order({n: m for n, m in self._agreed.items() if n in self.by_text})]
        beside, others = (([n for n, _ in line], [m for _, m in line]) for line in lines)
        # The last source position of a text before, and the first one behind, by edited position.
        before = [-1, *accumulate((self.by_text.get(n, -1) for n in range(len(self.edited))), max)]
        behind = [*accumulate((self.by_text.get(n, len(self.source)) for n in reversed(range(len(self.edited)))), min)][::-1]
        behind = [*behind[1:], len(self.source)]
        out: dict[int, int] = {}
        for text, new in places[0].items():
            old = places[1].get(text, [])
            if len(new) + len(old) < 3 or not old or _is_label(_words(text)):
                continue
            if len(new) >= len(old) and all(_goes_up([(n, story[n].id) for n in some]) for some, story in (
                    (new, self.edited), (old, self.source))) and all(before[n] < m < behind[n] for n, m in zip(new, old)):
                out.update(zip(new, old))
                continue
            known = {n: self._agreed[n] for n in new if n in self._agreed}
            paired = {*known.values()}
            left, gone = [n for n in new if n not in known], [m for m in old if m not in paired]
            # Unless it would have crossed one that is certain, or has a new id while that of the
            # other is on a new text: then one went or was reworded, and another one came.
            if known and len(left) == len(gone) == 1 and bisect_left(beside[0], left[0]) == bisect_left(beside[1], gone[0]):
                if left[0] in self.by_id or id_of.get(gone[0]) is None or id_of[gone[0]] in self.by_text:
                    out[left[0]] = gone[0]
            # They are the same in order, too, when the others have ids of other paragraphs.
            elif left and len(left) == len(gone) and all(n in self.by_id for n in left) and (
                    [bisect_left(others[0], n) for n in new] == [bisect_left(others[1], m) for m in old]):
                out.update(zip(new, old))
        return out

    def _repeated(self) -> tuple[dict[int, int], dict[int, int]]:
        """Pairs of the other texts that occur more than once, and of empty ones: as many as
        there are in both, the ones with the same id first and the others in order. And those
        that are in order when the ids say nothing, where there are as many in both."""
        done = self._done | {*self.by_text.values()}
        counts = [collections.Counter(p.text for p in side) for side in (self.source, self.edited)]
        old: dict[str, list[int]] = {}
        for m, p in enumerate(self.source):
            if m not in done and (not p.text or max(count[p.text] for count in counts) > 1):
                old.setdefault(p.text, []).append(m)
        out = {n: m for n, m in self.stay.items() if n not in self.by_text and m not in done and
               self.edited[n].text == self.source[m].text and self.edited[n].text in old}
        taken = {*out.values()}
        left = {text: iter([m for m in some if m not in taken]) for text, some in old.items()}
        for n, p in enumerate(self.edited):
            if n not in out and n not in self.by_text and p.text in left:
                other = next(left[p.text], None)
                if other is not None:
                    out[n] = other
        new: dict[str, list[int]] = {}
        for n, p in enumerate(self.edited):
            if p.text in old and p.text and n not in self.by_text:
                new.setdefault(p.text, []).append(n)
        return out, {n: m for text, some in new.items() if len(some) == len(old[text]) for n, m in zip(some, old[text])}

    def _in_place(self) -> tuple[dict[int, int], dict[int, int]]:
        """Paragraphs with a new text, each with one that is gone from the same place between
        two others: those that share half of their words, and those that only share the place."""
        reworded: dict[int, int] = {}
        replaced: dict[int, int] = {}
        for new, old in _gaps(self._straight, len(self.edited), len(self.source)):
            came = [n for n in new if n not in self._same and self.edited[n].text]
            went = [m for m in old if m not in self._text_of and self.source[m].text]
            if not came or not went:
                continue
            words = [_words(self.edited[n].text) for n in came], [_words(self.source[m].text) for m in went]
            if len(came) == len(went) and all(self.stay.get(n, m) == m for n, m in zip(came, went)):
                found = [(n, n) for n in range(len(came)) if _reworded(words[1][n], words[0][n])]
            elif len(came) * len(went) <= MAX_REWORDED_PAIRS:
                shared = [[_reworded(before, now) for before in words[1]] for now in words[0]]
                found = _heaviest(len(came), len(went), lambda n, m: shared[n][m])
            else:
                found = []
            reworded.update((came[n], went[m]) for n, m in found)
            for some, others in _gaps(found, len(came), len(went)):
                for listed in (True, False):
                    items = [came[n] for n in some if self.edited[came[n]].listed == listed]
                    before = [went[m] for m in others if self.source[went[m]].listed == listed]
                    if len(items) == len(before):
                        replaced.update(zip(items, before))
        return reworded, replaced

    def groups(self) -> list[_Group]:
        """The paragraphs on which the signs do not agree, in the order of the edited story,
        each with those of the source that have its text, its id or its place."""
        parent: dict[tuple[bool, int], tuple[bool, int]] = {}

        def root(node: tuple[bool, int]) -> tuple[bool, int]:
            parent.setdefault(node, node)
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        for n in range(len(self.edited)):
            if n not in self.settled:
                root((True, n))
                for pairs in (self._same, self.stay, self._changed):
                    if n in pairs and pairs[n] not in self._done:
                        parent[root((False, pairs[n]))] = root((True, n))
        members: dict[tuple[bool, int], tuple[list[int], list[int]]] = {}
        for node in sorted(parent):
            members.setdefault(root(node), ([], []))[not node[0]].append(node[1])
        groups = sorted((_Group(new, old) for new, old in members.values()), key=lambda group: group.new[0])
        # The items of a row: those whose text or place another one has now.
        row = sorted(m for group in groups for m in group.old if
                     m in self._text_of and self._text_of[m] != self._id_of.get(m) or
                     m in self._id_of and self._same.get(self._id_of[m], m) != m)
        rank = {m: at for at, m in enumerate(row)}
        straight = {n for n, _ in self._straight}
        by_id = {n for n, _ in _in_order(self.by_id)}
        # An id that its paragraph has lost, or the one at that place, tells nothing about the others.
        lost = {m for m, n in self._text_of.items() if self.source[m].text and not self.edited[n].id and n not in self._lost}
        lost.update(self._lost.values())
        for group in groups:
            ids = [[(n, side[n].id) for n in some if side[n].id]
                   for some, side in (([m for m in group.old if m not in lost], self.source), (group.new, self.edited))]
            texts = [side[n].text for some, side in ((group.new, self.edited), (group.old, self.source)) for n in some]
            group.sentences = not any(text and (self._counts[text] > 1 or _is_label(_words(text))) for text in texts)
            group.counted = self._can_count(group) and all(ids) and all(
                _goes_up(self._with_neighbours(side, some)) for side, some in enumerate(ids))
            self._weigh_ids(group, by_id, rank)
            self._weigh_texts(group, straight, [[id for _, id in side] for side in ids])
            if not group.counted:
                group.again = _AGAIN_ONE_LABEL if group.labels and group.alone else _AGAIN
            elif group.doubt and group.sentences:
                group.kept += _TIE
            if not any(n in self.by_id for n in group.new):
                group.doubt, group.nameless = False, True
        return groups

    def _can_count(self, group: _Group) -> bool:
        """Whether the ids of a group can have been counted again, when a paragraph of the
        story has none. Sentences that occur once are the same ones, and so are labels when all
        of them are there in another order. New labels are typed under the ids they have."""
        if self._all_counting or not self._counting:
            return self._counting
        if {self.by_text.get(n) for n in group.new} == {*group.old} and self._several.keys().isdisjoint(group.new):
            return True
        return group.sentences

    def stands_there(self, n: int, m: int) -> bool:
        """Whether the place of a paragraph tells the same as its id."""
        return m in (self._changed.get(n), self._replaced.get(n))

    def counted_again(self, old: range, new: range) -> bool:
        """Whether the ids of a stretch count in both stories, and begin with the same number."""
        ids = [[(n, side[n].id) for n in some if side[n].id]
               for side, some in ((self.source, old), (self.edited, new))]
        return self._all_counting and all(ids) and ids[0][0][1] == ids[1][0][1] and all(
            _goes_up(self._with_neighbours(side, some)) for side, some in enumerate(ids))

    def _with_neighbours(self, side: int, ids: list[tuple[int, str]]) -> list[tuple[int, str]]:
        """The ids of a group in the source (0) or the edited story (1), between those of the
        paragraphs that stayed before and behind it when these can be part of the same count."""
        places = self._line[side]
        story = (self.source, self.edited)[side]
        before, behind = bisect_left(places, ids[0][0]) - 1, bisect_left(places, ids[-1][0])
        beside = [[(places[at], story[places[at]].id)] if 0 <= at < len(places) else [] for at in (before, behind)]
        first, last = (some if some and _goes_up(some) else [] for some in beside)
        return [*first, *ids, *last]

    def pairs(self, group: _Group, ids: bool) -> dict[int, int]:
        """Edited position -> source position in a group whose ids are believed, or its texts."""
        out = {}
        for n in group.new:
            m = self.stay.get(n) if ids else self.by_text.get(n)
            if ids and m is not None and n not in self.by_id and not (
                    group.moved_on or group.doubt and self.edited[n].text == self.source[m].text):
                m = None  # its place alone tells who it is only where a row moved on
            elif not ids and m is None and n in self.by_id and self.stands_there(n, self.by_id[n]):
                m = self.by_id[n]
            if m is None and not group.doubt:
                m = self.by_text.get(n)
            if m is not None:
                out[n] = m
        return out

    def follow(self, again: set[int], pairs: dict[int, int]) -> None:
        """Pair the texts that stand beside the same paragraph as before, one after another.
        One that could be two of them waits until another text has taken one. If none does, it
        goes with the paragraph above it, as an answer does. `again` are those whose ids were
        given out again. Any other one has a new id, and the old one is gone while others stayed."""
        if not self.by_id:
            return
        back = {m: n for n, m in pairs.items()}
        old, new = ({p.id for p in side if p.id} for side in (self.source, self.edited))

        def fits(n: int, m: int) -> bool:
            was, now = self.source[m], self.edited[n]
            return was.text == now.text and was.listed == now.listed and m not in back and (
                n in again or now.id not in old and bool(was.id) and was.id not in new)

        def settle(waiting: collections.deque[int], steps: tuple[int, ...]) -> None:
            while waiting:
                n = waiting.popleft()
                if n in pairs or not 0 <= n < len(self.edited) or not self.edited[n].text:
                    continue
                places = {pairs[n + step] - step for step in steps if n + step in pairs}
                places = {m for m in places if 0 <= m < len(self.source) and fits(n, m)}
                if len(places) == 1:
                    m = places.pop()
                    pairs[n], back[m] = m, n
                    waiting.extend((n - 1, n + 1))
                    waiting.extend(back[m + step] - step for step in (-1, 1) if m + step in back)
                    steps = -1, 1

        settle(collections.deque(range(len(self.edited))), (-1, 1))
        for n in sorted(again):
            settle(collections.deque([n]), (-1,))

    def _weigh_ids(self, group: _Group, straight: set[int], rank: dict[int, int]) -> None:
        """What happened to the paragraphs when their ids, or their places, tell who they are."""
        changed, again = [], 0
        for n in group.new:
            m = self.stay.get(n)
            if m is None:  # it came, alone or with others that were pasted once more
                if not (n in self.by_text and self.edited[n].text and {n - 1, n + 1} & self._copies):
                    group.kept += _ONE
                    again += n in self.by_text and n not in self._several and not _is_label(_words(self.edited[n].text))
                group.doubt = group.doubt or self.by_text.get(n) in self._id_of
            elif self.edited[n].text != self.source[m].text:
                changed.append((n, m))
                known = [_words(text) for text, there in ((self.edited[n].text, n in self._same),
                                                          (self.source[m].text, m in self._text_of)) if text and there]
                # A text that stands there several times names nobody.
                group.doubt = group.doubt or n in self.by_text or m in self._unique
                group.labels = group.labels and all(map(_is_label, known))
            group.kept += _ONE * (n in self.by_id and n not in straight)
        group.kept += _ONE * sum(m not in self._id_of for m in group.old)
        self._moved_on(group, changed, rank)
        if not group.moved_on:  # nobody types a whole sentence that is there already
            group.kept += _ONE * again

    def _moved_on(self, group: _Group, changed: list[tuple[int, int]], rank: dict[int, int]) -> None:
        """How far the texts of a row moved on under their ids, and what else changed there."""
        went_on, alike = [], []
        for n, m in changed:
            texts = _words(self.source[m].text), _words(self.edited[n].text)
            # What several paragraphs say is typed again as a label is.
            alike.append(_alike(*texts) or n in self._several and self.source[m].text in self._phrases)
            labels = all(words.total and _is_label(words) for words in texts)
            if n in self.by_text and (alike[-1] or labels and len(changed) > 1):
                went_on.append((rank[self.by_text[n]] - rank[m], m, self.by_text[n], alike[-1]))
            elif n in self.by_text:
                group.kept += _TWO
            elif alike[-1] or labels and not group.counted:
                group.fresh += 1
            else:  # it got other words, or is another paragraph
                group.kept += _ONE if self.edited[n].listed == self.source[m].listed else _TWO
        if changed:
            group.row = _words(self.source[changed[0][1]].text)
            group.alone = len(changed) == 1 and alike[0]
        if not went_on:
            return
        group.moved_on = True
        group.steps = [step for step, *_ in went_on]
        if group.counted and not all(like for *_, like in went_on):  # names do not count up
            group.kept += _ONE
        size = len(went_on)
        if size < len(changed) or sorted(self.source[m].text for _, m in changed) != sorted(self.edited[n].text for n, _ in changed):
            return
        # All texts and all ids are still there, and each text has the id of another one.
        steps, group.steps = {*group.steps}, []
        if size == 2:  # two traded their texts
            group.kept += (_ONE / 2 if group.labels else _ONE) if all(like for *_, like in went_on) else 2 * _TWO
        elif len(steps) == 2 and max(steps) - min(steps) == size == changed[-1][0] - changed[0][0] + 1:
            group.kept += _ONE  # they went round
        else:
            group.kept += size
        group.kept += _COUNTED if group.counted else 0

    def _weigh_texts(self, group: _Group, straight: set[int], ids: list[list[str]]) -> None:
        """What happened to them when their texts tell who they are."""
        there = all(m in self._id_of for m in group.old)
        for n in group.new:
            p = self.edited[n]
            if n not in self._same:
                # It got other words, half a change on each side, or it came. Entirely other
                # words count as much where its id does not name another paragraph.
                group.given += _ONE / 2 if n in self._changed or n in self._replaced and not group.doubt else _ONE
                continue
            label = _is_label(_words(p.text))
            if n in self.by_text and n not in straight:
                group.given += _ONE
            if p.text and not p.id and self.source[self._same[n]].id and n not in self._lost:
                group.given += _OUT_OF_LINE if not group.counted and (label or there and n != group.new[-1]) else _WITHOUT
            if p.text and label and n in self._twins and self.stay.get(n) != self._twins[n]:
                group.given += _ONE_OF_MANY
        group.given += sum(_ONE / 2 if m in self._changed_from or m in self._replaced_from and not group.doubt else _ONE
                           for m in group.old if m not in self._text_of)
        if len(group.new) == 2 and all(n in self.by_text and n in self.stay for n in group.new):
            (a, b), text, id = group.new, self.by_text, self.stay
            if text[a] == id[b] != text[b] == id[a]:  # they traded places
                group.given = _ONE
        if all(ids) and not group.counted:
            if self._came_before(group):
                group.given += _OUT_OF_LINE
            size = min(map(len, ids))
            behind = self._stayed_beside(group, -1, 1)
            if ids[0][:size] != ids[1][:size]:  # twice, when the row itself tells that nobody numbered it again
                group.given += _OUT_OF_LINE * (1 + (behind or self._stayed_beside(group, 0, -1)))
            elif len(ids[0]) != len(ids[1]) and behind:
                group.given += _OUT_OF_LINE

    def _came_before(self, group: _Group) -> bool:
        """Whether a new item of the list stands directly before the group. It would have the
        first id if those had been given out again."""
        n = group.new[0] - 1
        return n >= 0 and self.edited[n].listed and self.edited[n + 1].listed and n not in self._same and n not in self.by_id

    def _stayed_beside(self, group: _Group, end: int, step: int) -> bool:
        """Whether the item of the same row that stands beside the group kept its text and its id."""
        n, m = group.new[end] + step, group.old[end] + step
        if self._agreed.get(n) != m or not (self.edited[n].listed and self.edited[n - step].listed):
            return False
        texts = [_words(self.edited[place].text) for place in (n, n - step)]
        return _alike(*texts) or all(map(_is_label, texts))


class _Way(NamedTuple):
    """One way through the groups of a stretch, and what it leaves to explain."""

    cost: float
    readings: tuple | None = None  # whether the ids of the last group are believed, and the way before it
    believed: bool = True
    #: whether a group in doubt was read like this since the reading changed
    doubt: bool = False
    #: the row that moves on: by how many places, how many new labels belong to that
    #: step, how many were seen before it, and one of its texts
    step: int = 0
    free: int = 0
    early: int = 0
    row: _Words | None = None

    def ids(self, group: _Group) -> _Way:
        """The ids of the group are believed."""
        cost, step, free, early, row = self.cost + group.kept, self.step, self.free, self.early, self.row
        if self.readings and not self.believed:
            cost += _SWITCH if self.doubt and group.doubt else _TIE
        if row and group.row and not (_alike(row, group.row) or _is_label(row) and _is_label(group.row)):
            step = free = early = 0  # another row begins
        for move in group.steps:
            if move != step:
                back = min(-move, early) if move < 0 else 0  # the new ones stand before a row that moved back
                cost += _ONE + (_COUNTED if group.counted else 0) - back * _ONE
                step, free, early = move, free + abs(move) - back, early - back
        for _ in range(group.fresh):
            if free:
                free -= 1
            else:
                cost, early = cost + _ONE, early + 1
        doubt = group.doubt or self.believed and self.doubt
        return _Way(cost, (True, self.readings), True, doubt, step, free, early, group.row or row)

    def texts(self, group: _Group) -> _Way:
        """They were given out again."""
        cost, doubt = self.cost + group.given, not self.believed and self.doubt
        if group.doubt and not doubt:
            cost += group.again
        if self.readings and self.believed:
            cost += _SWITCH if self.doubt and group.doubt else _TIE
        return _Way(cost, (False, self.readings), False, group.doubt or doubt)


def _readings(groups: list[_Group]) -> list[bool]:
    """For each group of one stretch whether its ids are believed: the way through them
    that leaves the least to explain. Of two equal ones the ids are."""
    if not any(group.doubt for group in groups):
        return [not group.nameless for group in groups]
    ids = texts = _Way(0.0)
    for group in groups:
        if group.nameless:
            ids, texts = (way._replace(readings=(False, way.readings)) for way in (ids, texts))
            continue
        ids, texts = (min((getattr(way, reading)(group) for way in ways), key=lambda way: way.cost)
                      for reading, ways in (("ids", (ids, texts)), ("texts", (texts, ids))))
    readings = min(ids, texts, key=lambda way: way.cost).readings
    out = []
    while readings is not None:
        believed, readings = readings
        out.append(believed)
    return out[::-1]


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
                    out.update(zip(new, old) if not end else [(new[0], old[0])])
                if end and not (one_place and end <= first):
                    out.update(zip(new[::-1], old[::-1]) if not first else [(new[-1], old[-1])])
        last = n, m
    return out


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
        if sorted(edited[n].text for n in new) == sorted(source[m].text for m in old):
            continue  # they are all there: they moved, and none was reworded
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
            # What is left over on both sides moved.
            taken = {*in_place.values()}
            for n, m in crossed.items():
                if n in in_place or m in taken:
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

    line = _in_order(known)
    for new_range, old_range in _gaps(line, len(edited), len(source)):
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
    if {p.id for p in source if p.id}.isdisjoint(p.id for p in edited):
        # Without ids a paragraph that moved can hide that the ones it passed are in order.
        paired = {*reliable.values()}
        new = [n for n, p in enumerate(edited) if p.text and n not in reliable]
        old = [m for m, p in enumerate(source) if p.text and m not in paired]
        if new and old and (len(line) < len(known) or len(new) > 1 and [texts[n] for n in new] == [source_texts[m] for m in old]):
            equal(new, old)
            paired = {*reliable.values()}
            by_place = {n: m for n, m in by_place.items() if n not in reliable and m not in paired}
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
