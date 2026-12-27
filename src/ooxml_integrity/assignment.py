"""Which edited item stands for which source item.

Two kinds of pairs are possible. A *kept* pair is certain: the edited item has
the source's text, or rejecting the edit gives it back. A *reworded* pair is a
judgement: enough of the text is left. The best assignment has as many kept
pairs as possible and, among those, as many reworded pairs as possible. Choosing
the kept pairs first and pairing what is left over does not reach it: a kept
pair may take the only edited item that another source item could be a rewording
of, although a second kept pair was free.

This is a rank-maximal matching (R. W. Irving, T. Kavitha, K. Mehlhorn,
D. Michail and K. Paluch, "Rank-maximal matchings", 2006) with two ranks. After
a largest matching of kept pairs, every item is even (some largest matching
leaves it out), odd, or neither. Reworded pairs are allowed between even items
only, and kept pairs of two odd items, or of an odd one and one that is
neither, are dropped. Any largest matching of the remaining graph then keeps
the number of kept pairs.

Kept pairs come as shared keys, so a hundred equal notes are one key and not ten
thousand pairs. Items are numbered by the caller, and only that numbering breaks
ties: number them by content and the order in the file cannot matter.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from fractions import Fraction
from typing import Any

#: Source number -> {edited number: how alike they are}.
Candidates = Mapping[int, Mapping[int, Fraction]]


class Assignment:
    """`source_keys[i]` and `edited_keys[j]` share a key when i and j are a kept pair."""

    def __init__(self, source_keys: Sequence[Sequence[Hashable]],
                 edited_keys: Sequence[Sequence[Hashable]]) -> None:
        self._keys = {"source": source_keys, "edited": edited_keys}
        self._holders: dict[str, dict[Hashable, list[int]]] = {"source": {}, "edited": {}}
        for side, holders in self._holders.items():
            for number, keys in enumerate(self._keys[side]):
                for key in keys:
                    holders.setdefault(key, []).append(number)
        #: the kept pairs, from either side
        self.edited_of: dict[int, int] = {}
        self.source_of: dict[int, int] = {}
        #: the reworded pairs: source number -> edited number
        self.reworded: dict[int, int] = {}
        self._keep()

    def _pair(self, i: int, j: int) -> None:
        self.edited_of[i], self.source_of[j] = j, i

    def _keep(self) -> None:
        """A largest matching of kept pairs. The first keys of an item are preferred."""
        # One pass over the items of a key: those before the last one are taken.
        waiting = {key: iter(numbers) for key, numbers in self._holders["edited"].items()}
        rounds = max(map(len, self._keys["source"]), default=0)
        for position in range(rounds):
            for i, keys in enumerate(self._keys["source"]):
                if i not in self.edited_of and position < len(keys):
                    free = next((j for j in waiting.get(keys[position], ()) if j not in self.source_of), None)
                    if free is not None:
                        self._pair(i, free)
        exhausted: set[int] = set()
        for i in range(len(self._keys["source"])):
            if i not in self.edited_of and len(self.source_of) < len(self._keys["edited"]):
                self._augment(i, exhausted)

    def _augment(self, start: int, exhausted: set[int]) -> None:
        """Match one more source item, moving others along a shortest path."""
        previous: dict[int, tuple[int, int] | None] = {start: None}
        queue, seen = deque([start]), set()
        while queue:
            i = queue.popleft()
            for key in self._keys["source"][i]:
                if key in seen:
                    continue
                seen.add(key)
                for j in self._holders["edited"].get(key, ()):
                    holder = self.source_of.get(j)
                    if holder is None:
                        step: tuple[int, int] | None = (i, j)
                        while step is not None:
                            i, j = step
                            step = previous[i]
                            self._pair(i, j)
                        return
                    if holder not in previous and holder not in exhausted:
                        previous[holder] = (i, j)
                        queue.append(holder)
        # No free item is within reach of any of these, now or later.
        exhausted.update(previous)

    def _even(self, side: str) -> set[int]:
        """The items of a side that some largest matching of kept pairs leaves out."""
        other, own, back = (("edited", self.edited_of, self.source_of) if side == "source"
                            else ("source", self.source_of, self.edited_of))
        even = {number for number in range(len(self._keys[side])) if number not in own}
        queue, seen = deque(sorted(even)), set()
        while queue:
            for key in self._keys[side][queue.popleft()]:
                if key in seen:
                    continue
                seen.add(key)
                for neighbour in self._holders[other].get(key, ()):
                    mate = back.get(neighbour)
                    if mate is not None and mate not in even:
                        even.add(mate)
                        queue.append(mate)
        return even

    def reword(self, compare: Callable[[Sequence[int], Sequence[int]], Candidates]) -> None:
        """Add as many reworded pairs as the kept ones allow.

        `compare` gets the source and the edited items that can be in one, and
        returns how alike each acceptable pair is. Source items may share one
        answer: it is searched once for all of them.
        """
        even_source, even_edited = self._even("source"), self._even("edited")
        lost = [i for i in range(len(self._keys["source"])) if i not in self.edited_of]
        if not lost or not even_edited:
            return
        candidates = compare(sorted(even_source), sorted(even_edited))
        # An odd item is the partner of an even one of the other side.
        odd_source = {i for i, j in self.edited_of.items() if j in even_edited}
        odd_edited = {j for j, i in self.source_of.items() if i in even_source}

        def kept_neighbours(i: int, seen: set[Any]) -> Iterable[int]:
            wanted = "odd" if i in even_source else "even" if i in odd_source else "neither"
            for key in self._keys["source"][i]:
                if (key, wanted) in seen:
                    continue
                seen.add((key, wanted))
                for j in self._holders["edited"].get(key, ()):
                    kind = "odd" if j in odd_edited else "even" if j in even_edited else "neither"
                    if kind == wanted:
                        yield j

        owner = {j: (i, True) for i, j in self.edited_of.items()}
        exhausted: set[int] = set()
        # An answer -> its items, the most alike first, and how many of the first
        # ones are taken. A taken item never becomes free again.
        ranked = {id(alike): sorted(alike, key=lambda j: (-alike[j], j)) for alike in {
            id(alike): alike for alike in candidates.values()}.values()}
        taken = dict.fromkeys(ranked, 0)
        no_way_out: set[int] = set()  # answers with only exhausted owners
        # The items that kept most of their text ask first, then by number.
        best = {i: candidates[i][ranked[id(candidates[i])][0]] for i in lost if candidates.get(i)}
        asking = sorted(lost, key=lambda i: (-best.get(i, Fraction(0)), i))
        for start in asking:
            previous: dict[int, tuple[int, int, bool] | None] = {start: None}
            queue = deque([start])
            seen: set[Any] = set()
            searched: set[int] = set()
            found = False
            while queue and not found:
                i = queue.popleft()
                pairs: list[tuple[int, bool]] = []
                answer = id(candidates[i]) if i in candidates else None
                if answer is not None and answer not in searched and answer not in no_way_out:
                    searched.add(answer)
                    order = ranked[answer]
                    while taken[answer] < len(order) and order[taken[answer]] in owner:
                        taken[answer] += 1
                    free = order[taken[answer]:taken[answer] + 1]
                    pairs = [(j, False) for j in free or order]
                if not (pairs and pairs[0][0] not in owner):
                    pairs += [(j, True) for j in kept_neighbours(i, seen)]
                for j, kept in pairs:
                    holder = owner.get(j)
                    if holder is None:
                        step: tuple[int, int, bool] | None = (i, j, kept)
                        while step is not None:
                            i, j, kept = step
                            step = previous[i]
                            owner[j] = (i, kept)
                        found = True
                        break
                    if holder[0] not in previous and holder[0] not in exhausted:
                        previous[holder[0]] = (i, j, kept)
                        queue.append(holder[0])
            if not found:
                exhausted.update(previous)
                no_way_out |= searched
        self.edited_of = {i: j for j, (i, kept) in owner.items() if kept}
        self.source_of = {j: i for i, j in self.edited_of.items()}
        self.reworded = {i: j for j, (i, kept) in owner.items() if not kept}
