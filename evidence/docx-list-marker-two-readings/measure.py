#!/usr/bin/env python3
"""Lists before and after an edit whose history is known: is every item found again?

A story is a row of paragraphs with a text, an id, and whether it is a list item. The edit
is made here, so it is known which paragraph each edited one was. The checker sees texts,
ids and lists only. An item is right when it is paired with the one it was, or with none
when it is new.

Two edits can lead to the same file. Such stories are counted apart, because no answer is
right for both.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
from pathlib import Path
import platform
import sys

CITIES = "London Paris Zurich Lisbon Boston Berlin Rome Dublin Prague Vienna Madrid Oslo Cairo Athens Quito".split()
TREES = "Alder Birch Cedar Dogwood Elm Fir Ginkgo Hazel Ironwood Juniper Kapok Larch Maple Neem Oak".split()
CLAUSES = ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
           "Archive approved records for seven years.", "Confirm delivery with the account manager.",
           "Inspect incoming goods for transit damage.", "Notify local authorities of material changes.",
           "Return unused supplies after project completion.", "Retain original receipts until the audit closes.",
           "Publish the final schedule on the project site.", "Keep every key in the safe behind reception.",
           "Answer each complaint before the next working day.", "Test all alarms once a month without notice.",
           "Store hazardous liquids below eye level only.", "Replace worn cables before the winter season starts.",
           "Escort visitors through the laboratory at all times.")
GERMAN = ("Unterschriebene Zertifikate beim Lieferanten einholen.", "Rechnungen binnen dreißig Werktagen begleichen.",
          "Genehmigte Unterlagen sieben Jahre lang aufbewahren.", "Die Lieferung mit dem Kundenbetreuer abstimmen.")
TEXTS = {
    "sentences, a city differs": lambda n: f"Deliver the signed forms to {CITIES[n]}.",
    "sentences, a year differs": lambda n: f"Fees and expenses for the year {2021 + n}",
    "other sentences": lambda n: CLAUSES[n],
    "names": lambda n: TREES[n],
    "years": lambda n: str(2021 + n),
}
COUNTED = [f"{n + 1:08X}" for n in range(40)]
RANDOM, OWN, NEW = ([f"{start + 7919 * (n * n + 5) + 104729 * (n % 3):08X}" for n in range(40)]
                    for start in (0x10000000, 0x5A000000, 0x3B000000))
FIRST, LAST = ("first", "Terms of delivery for both parties.", False), ("last", "All deliveries require a receipt.", False)
TAILS = {"a paragraph with an id": [(*LAST, OWN[1])], "one without": [(*LAST, "")],
         "an empty one": [("empty", "", False, OWN[2]), (*LAST, OWN[1])]}
#: numbers of texts that no item of the source has
CAME, OTHER = 14, 13


def orders(count):
    """(what happened, [(item of the source or None, number of its text)])"""
    whole = [(n, n) for n in range(count)]
    for place in range(count + 1):
        yield "one came", [*whole[:place], (None, CAME), *whole[place:]]
    for one in range(count):
        if count > 1:
            yield "one went", whole[:one] + whole[one + 1:]
        for other in range(count):
            if other < one:
                traded = list(whole)
                traded[one], traded[other] = traded[other], traded[one]
                yield "two traded places", traded
            if abs(other - one) > 1:
                moved = whole[:one] + whole[one + 1:]
                moved.insert(other, whole[one])
                yield "one moved past others", moved


def numbered(rows, ids, every):
    """The ids given out in order, to `every` paragraph or to the items."""
    pool = iter(ids)
    return [(*row, next(pool) if every or row[2] else id) for *row, id in rows]


#: items of a list whose ids are given out again. Lists with kept ids have one more.
LONGEST = 5


def given_out_again():
    for (how, ids), (kind, text), (what, tail) in product(
            {"count": COUNTED, "are the old ones in order": RANDOM}.items(), TEXTS.items(), TAILS.items()):
        for every in (False, True) if what == "a paragraph with an id" else (False,):
            def story(items):
                return numbered([(*FIRST, OWN[0]), *((item, text(n), True, "") for item, n in items), *tail], ids, every)
            for count in range(1, LONGEST + 1):
                for change, items in orders(count):
                    yield f"given out again, {how} | {kind} | {change}", story([(n, n) for n in range(count)]), story(items)


def kept():
    for (kind, text), step, count in product(TEXTS.items(), (0, 1, -1), range(1, LONGEST + 2)):
        if step and kind == "other sentences":
            continue
        def story(items):
            return [(*FIRST, OWN[0]), *items, (*LAST, OWN[1])]
        def row(by, also=0, after=count):
            return [(n, text(3 + n + by + also * (n >= after)), True, RANDOM[n]) for n in range(count)]
        source, now = story(row(0)), row(step)
        name = f"kept | {kind}{', all of them move on' if step else ''} | "
        if step:
            yield name + "nothing else", source, story(now)
        for change, items in orders(count) if not step and count <= LONGEST else ():
            if len(items) == count > 1:  # nobody moved: the texts were typed again in another order
                typed = [(*row[:1], text(3 + n), *row[2:]) for row, (_, n) in zip(now, items)]
                for tail in TAILS.values():
                    yield (name + "the texts stand in another order", *([(*FIRST, OWN[0]), *side, *tail] for side in (now, typed)))
        for n in range(count):
            before, item, behind = now[:n], now[n], now[n + 1:]
            for change, instead in (("one went", []), ("one lost its id", [(*item[:3], "")]), ("one was emptied", [(n, "", True, item[3])]),
                                    ("one is no item any more", [(*item[:2], False, item[3])]),
                                    ("one got other words", [(n, "Subject to written approval by the board", True, item[3])])):
                if instead or count > 1:
                    yield name + change, source, story([*before, *instead, *behind])
            for other in range(count):
                if other != n:
                    moved = before + behind
                    moved.insert(other, item)
                    yield name + "one moved with its id", source, story(moved)
        for n, id in product(range(count + 1), (NEW[0], "")):
            yield name + "one came", source, story([*now[:n], (None, "Subject to written approval by the board", True, id), *now[n:]])
            if kind != "other sentences":
                later = row(step, 1, n)
                yield name + "one came with a text of the row", source, story([*later[:n], (None, text(3 + n + step), True, id), *later[n:]])


def without_ids():
    between = {"nothing": lambda n: [], "a paragraph": lambda n: [(f"p{n}", f"Remark number {n} of the office.", False)],
               "an empty one": lambda n: [(f"p{n}", "", False)]}
    for (kind, text), gap, count in product(TEXTS.items(), between.values(), range(2, 6)):
        for how in ("none", "all new"):
            def story(items, version):
                rows = [FIRST, *(row for place, (item, n) in enumerate(items) for row in ((item, text(n), True), *gap(place))), LAST]
                return [(*row, NEW[version + n] if how == "all new" else "") for n, row in enumerate(rows)]
            for change, items in orders(count):
                source, edited = story([(n, n) for n in range(count)], 0), story(items, 20)
                there = {row[0] for row in source}
                yield f"{how} | {kind} | {change}", source, [(row[0] if row[0] in there else None, *row[1:]) for row in edited]


def two_lists():
    """The ids of the first list were given out again. Those of the second one were kept, and its years move on."""
    first = ("sentences, a city differs", "other sentences", "names")
    gaps = ([], [("head", "Contact details of both parties.", False, OWN[2])], [("empty", "", False, "")])
    for (how, ids), kind, gap, count, size in product({"count": COUNTED, "are new": NEW}.items(), first, gaps, (2, 3), (2, 4)):
        def story(items, step):
            return [(*FIRST, OWN[0]), *((item, TEXTS[kind](n), True, ids[place]) for place, (item, n) in enumerate(items)), *gap,
                    *((f"year {n}", TEXTS["sentences, a year differs"](3 + n + step), True, RANDOM[n]) for n in range(size)), (*LAST, OWN[1])]
        for change, items in orders(count):
            if change in ("one came", "one went") or change == "two traded places" and kind == "other sentences":
                yield f"of one list {how}, kept in the next | {kind} | {change}", story([(n, n) for n in range(count)], 0), story(items, 1)


def elsewhere():
    """One item came or went, and something else happened behind the list."""
    line, item = "Prepared by the project office on request.", ("next", CLAUSES[8], True, OWN[9])
    others = {
        "a paragraph lost its id": ([("x", line, False, OWN[7])], [("x", line, False, "")]),
        "a paragraph got other words": ([("x", line, False, OWN[7])], [("x", "Summary", False, OWN[7])]),
        "a paragraph came": ([], [(None, line, False, OWN[7])]), "a paragraph went": ([("x", line, False, OWN[7])], []),
        "an empty paragraph came": ([], [(None, "", False, "")]),
        "an item of another list lost its id": ([item], [(*item[:3], "")]),
        "an item of another list became an ordinary paragraph": ([item], [(item[0], item[1], False, item[3])]),
        "two equal lines stand there": ([("y", "N/A", False, OWN[8]), ("z", "N/A", False, OWN[9])],) * 2,
    }
    for (how, ids), kind, (what, (was, now)) in product(
            {"count": COUNTED, "are the old ones in order": RANDOM}.items(), ("sentences, a city differs", "other sentences", "names"), others.items()):
        def story(items, more):
            return numbered([(*FIRST, OWN[0]), *((item, TEXTS[kind](n), True, "") for item, n in items)], ids, False) + [
                *more, (*LAST, OWN[1])]
        for change, items in orders(3):
            if change in ("one came", "one went"):
                yield f"given out again, {how}, and {what} | {kind} | {change}", story([(n, n) for n in range(3)], was), story(items, now)


def numbered_by_hand():
    """The items carry a number, as in "Annex 1", or a year. One went, another one came, and the
    numbers were typed again, so every text stands where it stood. All ids were kept."""
    for kind, count in product(("sentences, a year differs", "years"), (2, 3, 4, 5)):
        def story(items):
            return [(*FIRST, OWN[0]), *((item, TEXTS[kind](n), True, NEW[0] if item is None else RANDOM[item]) for n, item in enumerate(items)),
                    (*LAST, OWN[1])]
        source = story(range(count))
        for gone, place in product(range(count), repeat=2):
            left = [n for n in range(count) if n != gone]
            yield f"kept | {kind}, numbered by hand | one went and one came", source, story([*left[:place], None, *left[place:]])
            if gone == place:  # the same file as when the item was given another id
                rows = [(*row[:3], NEW[0]) if row[0] == gone else row for row in source]
                yield f"kept | {kind} | one got another id", source, rows


def only_the_ids():
    """A paragraph came or went in a part of the file that is read before this one, and the ids
    count through all parts."""
    for (how, ids), (kind, text), count in product(
            {"count": COUNTED, "are the old ones in order": RANDOM}.items(), TEXTS.items(), (2, 3, 4, 5)):
        sides = [[(*FIRST, OWN[0]), *((n, text(n), True, ids[n + first]) for n in range(count)), (*LAST, OWN[1])] for first in (3, 4)]
        for source, edited in (sides, sides[::-1]):
            yield f"given out again, {how}, and nothing else happened here | {kind} | they moved by one", source, edited


def reworded():
    """An item or the line above the list came or went, and one item got another word or two,
    or one or all of them were written in another language."""
    line = ("line", "Tasks of the supplier named above", False)
    def another(n):
        words = CLAUSES[n].split()
        return " ".join([*words[:2], "all", *words[3:]])
    for how, ids in (("given out again, count", COUNTED), ("given out again, are the old ones in order", RANDOM), ("kept", RANDOM), ("none", [""] * 40)):
        def story(rows):
            if how != "kept":
                return numbered([(*row[:3], "") for row in rows], ids, True)
            own = {who: id for who, id in zip(("first", "line", 0, 1, 2, 3, "last"), ids)}
            return [(*row[:3], own.get(row[0], NEW[0])) for row in rows]
        for count in (2, 3, 4):
            rows = [FIRST, line, *((n, CLAUSES[n], True) for n in range(count)), LAST]
            source = story(rows)
            texts = [("one item got another word", {n: another(n)}) for n in range(count)]
            texts += [("one item was translated", {n: GERMAN[n]}) for n in range(count)]
            texts.append(("all items were translated", {n: GERMAN[n] for n in range(count)}))
            for what, typed in texts:
                now = [(who, typed.get(who, text), listed) for who, text, listed in rows]
                for place in range(len(rows)):
                    if place < len(rows) - 1 and now[place][0] not in typed:
                        change = f"{'an item' if now[place][2] else 'a line above the list'} went"
                        yield f"{how}, and {what} | other sentences | {change}", source, story(now[:place] + now[place + 1:])
                    new = (None, CLAUSES[9], True) if place > 1 else (None, "Draft of December, not for signature.", False)
                    yield (f"{how}, and {what} | other sentences | {'an item' if new[2] else 'a line above the list'} came", source,
                           story(now[:place] + [new] + now[place:]))


#: which text each item has where several read the same
EQUAL = ("aa", "aab", "aba", "baa", "aabb", "abab")
SAME = {"sentences, a city differs": (TEXTS["sentences, a city differs"](1), TEXTS["sentences, a city differs"](2), TEXTS["sentences, a city differs"](3)),
        "other sentences": CLAUSES[:3], "answers": ("Yes", "No", "Not applicable")}


def equal_items():
    """Two or more items read the same. An item or a paragraph came, went or moved, and the ids
    were given out again, or there are none. Or they were kept, and one of the equal items got
    other words while an equal one came, or two items got each other's text."""
    line = ("line", "This agreement binds both parties.", False)
    ways = {"given out again, count": (COUNTED, COUNTED), "given out again, are the old ones in order": (RANDOM, RANDOM),
            "none": ([""] * 40, [""] * 40), "all new": (NEW, NEW[20:])}
    for (kind, (a, b, c)), order in product(SAME.items(), EQUAL):
        items = [(n, {"a": a, "b": b}[sign], True) for n, sign in enumerate(order)]
        count, new = len(items), (None, c, True)
        edits = [("one came", [FIRST, line, *items[:n], new, *items[n:], LAST]) for n in range(count + 1)]
        edits += [("one went", [FIRST, line, *items[:n], *items[n + 1:], LAST]) for n in range(count)]
        edits.append(("a paragraph moved over the list", [FIRST, *items, line, LAST]))
        for (how, (old, now)), (change, rows) in product(ways.items(), edits):
            source, edited = (numbered([(*row, "") for row in side], ids, True) for side, ids in (([FIRST, line, *items, LAST], old), (rows, now)))
            yield f"{how}; some items read the same | {kind} | {change}", source, edited
        def story(rows):
            return [(*FIRST, OWN[0]), *((*row, NEW[0] if row[0] is None else RANDOM[row[0]]) for row in rows), (*LAST, OWN[1])]
        source = story(items)
        for n in range(count):
            other = [*items[:n], (n, items[n][1].rstrip(".") + " today", True), *items[n + 1:]]
            yield f"kept; some items read the same | {kind} | one got other words", source, story(other)
            for place in range(count + 1):
                edited = story([*other[:place], (None, items[n][1], True), *other[place:]])
                yield f"kept; some items read the same | {kind} | one got other words and an equal one came", source, edited
            for m in range(n):
                if items[m][1] != items[n][1]:
                    typed = {n: items[m][1], m: items[n][1]}
                    edited = story([(who, typed.get(who, text), True) for who, text, _ in items])
                    yield f"kept; some items read the same | {kind} | two got each other's text", source, edited


def all_counted():
    """A tool had counted all paragraphs of the source. Then its ids were kept: one item went
    and the numbers were typed again, or a line with an id of its own came above the list."""
    for kind, count in product(("sentences, a year differs", "years", "names"), (2, 3, 4)):
        def rows(items):
            return [FIRST, ("line", "This agreement binds both parties.", False), *items, *((f"c{n}", CLAUSES[n], False) for n in range(2)), LAST]
        source = numbered([(*row, "") for row in rows([(n, TEXTS[kind](n), True) for n in range(count)])], COUNTED, True)
        own = {row[0]: row[3] for row in source}
        def story(items, first=()):
            return [*first, *((*row, own[row[0]]) for row in rows(items))]
        for gone in range(count):
            left = [n for n in range(count) if n != gone]
            for change, step in (("one went", None), ("one went, numbered by hand", 0)):
                texts = [TEXTS[kind](n if step is None else at) for at, n in enumerate(left)]
                yield f"kept, the source counts | {kind} | {change}", source, story([(n, text, True) for n, text in zip(left, texts)])
        for step in (0, 1):
            edited = story([(n, TEXTS[kind](n + step), True) for n in range(count)], [(None, "Draft of December, not for signature.", False, NEW[0])])
            yield f"kept, the source counts | {kind}{', all of them move on' if step else ''} | a line came above", source, edited


def one_without():
    """An item came first and the ids were given out again. An item behind it has none, and its
    number is missing."""
    for (how, ids), (kind, text), count in product({"count": COUNTED, "are the old ones in order": RANDOM}.items(), TEXTS.items(), (2, 3, 4)):
        source = [(*FIRST, OWN[0]), *((n, text(n), True, ids[n]) for n in range(count)), (*LAST, OWN[1])]
        for lost in range(1, count):
            items = [(None, text(CAME), True), *((n, text(n), True) for n in range(count))]
            edited = [(*FIRST, OWN[0]), *((*row, "" if n == lost else ids[n]) for n, row in enumerate(items)), (*LAST, OWN[1])]
            yield f"given out again, {how}; one is missing | {kind} | one came first", source, edited


FAMILIES = (given_out_again, kept, without_ids, two_lists, elsewhere, numbered_by_hand, only_the_ids, reworded, equal_items, all_counted, one_without)


def form(source, edited):
    """What the checker sees, without the words and the numbers themselves: the same for two
    files that differ in nothing else."""
    kinds = {text(n): kind for kind, text in TEXTS.items() for n in range(15)}
    texts, ids, out = {}, {}, []
    for _, text, listed, id in (*source, ("", "|", False, ""), *edited):
        counts = id and int(id, 16) < 1_000
        out.append((kinds.get(text, text), texts.setdefault(text, len(texts)), listed, id if counts or not id else ids.setdefault(id, len(ids))))
    return tuple(out)


def partners(source, edited):
    where = {who: n for n, (who, *_) in enumerate(source)}
    return tuple(where.get(who) for who, _, listed, _ in edited if listed)


def measure(source_dir, family):
    sys.path.insert(0, source_dir)
    from ooxml_integrity import paragraph_matching as pm

    listed = len(pm.Paragraph._fields) > 2  # an earlier version did not ask
    out = []
    for name, source, edited in FAMILIES[family]():
        rows, now = ([pm.Paragraph(text, id, item) if listed else pm.Paragraph(text, id) for _, text, item, id in side]
                     for side in (source, edited))
        found, _ = pm.match(rows, now, pm.certain(rows, now), [p[2] for p in source], [p[2] for p in edited])
        got = tuple(found.get(n) for n, row in enumerate(edited) if row[2])
        want = partners(source, edited)
        out.append((name, form(source, edited), want,
                    "right" if got == want else "wrong pair" if any(a not in (None, b) for a, b in zip(got, want)) else "not found"))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    args = parser.parse_args()
    with ProcessPoolExecutor(3) as pool:
        stories = [story for part in pool.map(measure, [args.source] * len(FAMILIES), range(len(FAMILIES))) for story in part]
    histories = defaultdict(set)
    for _, file, want, _ in stories:
        histories[file].add(want)
    lines: dict = {"one history": defaultdict(Counter), "two histories": defaultdict(Counter)}
    for name, file, _, answer in stories:
        lines["one history" if len(histories[file]) == 1 else "two histories"][name][answer] += 1
    print(json.dumps({"python": platform.python_version(), "stories": len(stories),
                      "lines": {part: {name: dict(sorted(count.items())) for name, count in sorted(table.items())}
                                for part, table in lines.items()}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
