"""Count the items FID019 names when the ids count and one paragraph has none, and in forms.

    python evidence/docx-list-marker-paragraphs-without-ids/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. One item always read "&#8226;", and after the edit another one does as well, or
none. --source names the src directory of another version of the checker.

Lists: a heading, 3 or 4 items and two sentences behind them. The ids are 1, 2, 3 and so on.
The items are put in every other order, and the ids are given out again from 1 or stay with
their paragraphs. In the last series all ids stay and the dates from the second item on
become the next one. Then one more paragraph without an id comes, at every place: an empty
one, a line or an item. Or the heading loses its id.

Forms: three questions with one answer each, of two or three kinds of answers. All ids
stay and two answers are typed again, also with a new question whose rows have no ids. Or one
question goes with its answer and the ids are given out again, also with a new question.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterator
import itertools
import json
from pathlib import Path
import platform
import sys
from typing import NamedTuple

CHARACTER, REFERENCE = "\u2022", "&#8226;"
SENTENCES = ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
             "Archive approved records for seven years.", "Confirm delivery with the account manager.")
TEXTS = {"sentences": SENTENCES, "sentences that differ in one word": [
             f"Deliver the signed forms to {city}." for city in ("London", "Paris", "Zurich", "Lisbon")],
         "names": ("Alder", "Birch", "Cedar", "Dogwood"), "dates": [f"{1 + 7 * n} March 2025" for n in range(5)]}
QUESTIONS = "Insurance of the goods during transport", "Storage of the goods at the port", "Penalties for late delivery"
ANSWERS = {"yes or no": ("Yes", "No"), "levels": ("Low", "Medium", "High"), "sentences": (
    "This provision is not applicable.", "The parties agree on a daily penalty.", "The buyer pays for the insurance.")}


class Row(NamedTuple):
    who: str
    text: str
    item: bool = False
    #: "" for none
    id: str = ""


BEHIND = Row("signed", "Signed on behalf of both parties below."), Row("court", "Any dispute goes to the courts of Riga.")
OTHERS = {"an empty paragraph came": Row("new", ""), "a line came": Row("new", "For information only."),
          "an item came": Row("new", "Keep a copy of this list.", True)}


def numbered(rows: list[Row]) -> list[Row]:
    return [row._replace(id=f"{n:08X}") for n, row in enumerate(rows, 1)]


def lists() -> Iterator[tuple[str, list[Row], list[list[Row]]]]:
    """(line, source, edited stories)"""
    def with_others(line: str, source: list[Row], edited: list[Row]) -> Iterator[tuple[str, list[Row], list[list[Row]]]]:
        yield f"{line} | every paragraph has an id", source, [edited]
        for other, row in OTHERS.items():
            yield f"{line} | {other}", source, [[*edited[:at], row, *edited[at:]] for at in range(len(edited) + 1)]
        yield f"{line} | the heading lost its id", source, [[edited[0]._replace(id=""), *edited[1:]]]

    heading = Row("heading", "Checklist")
    for (kind, texts), length in itertools.product(TEXTS.items(), (3, 4)):
        source = numbered([heading, *(Row(f"item {n}", texts[n], True) for n in range(length)), *BEHIND])
        for order in itertools.permutations(range(1, length + 1)):
            if list(order) != sorted(order):
                edited = [source[n] for n in (0, *order, length + 1, length + 2)]
                yield from with_others(f"list | another order, ids given out again | {kind}", source, numbered(edited))
                yield from with_others(f"list | another order, ids kept | {kind}", source, edited)
        if kind == "dates":
            moved = [row._replace(text=texts[n]) if row.item and n > 1 else row for n, row in enumerate(source)]
            yield from with_others(f"list | moved on under their ids | {kind}", source, moved)


def forms() -> Iterator[tuple[str, list[Row], list[list[Row]]]]:
    def form(answers: tuple[str, ...]) -> list[Row]:
        return [Row("title", "Annex to the framework contract"), *(row for n, answer in enumerate(answers) for row in (
            Row(f"question {n}", QUESTIONS[n]), Row(f"answer {n}", answer, True))), BEHIND[0]]

    for kind, choices in ANSWERS.items():
        came = [[Row("new question", "Protection of personal data"), Row("new answer", answer, True)] for answer in choices]
        for old, new in itertools.product(itertools.product(choices, repeat=3), repeat=2):
            # A sentence that occurs once names itself, also under another question.
            once = kind == "sentences" and any(old.count(text) == new.count(text) == 1 and old.index(text) != new.index(text) for text in new)
            if sum(a != b for a, b in zip(old, new)) == 2 and not once:
                source = numbered(form(old))
                edited = [row._replace(text=now.text) for row, now in zip(source, form(new))]
                yield f"form | two answers typed again, ids kept | {kind} | nothing else", source, [edited]
                yield f"form | two answers typed again, ids kept | {kind} | a question without ids came", source, [
                    [*edited[:at], *some, *edited[at:]] for some in came for at in (1, 3, 5, 7)]
        for old in itertools.product(choices, repeat=3):
            source = numbered(form(old))
            for gone in (1, 3, 5):
                left = source[:gone] + source[gone + 2:]
                yield f"form | a question went, ids given out again | {kind} | nothing else", source, [numbered(left)]
                yield f"form | a question went, ids given out again | {kind} | a question without ids came", source, [
                    [*numbered(left)[:at], *some, *numbered(left)[at:]] for some in came for at in (1, 3, 5)]


def _markers(checker, rows: list[Row], escaped: set[str]):
    levels = {False: checker._Level(CHARACTER, 0), True: checker._Level(REFERENCE, 1)}
    story = [checker._Shown(row.text, levels[row.who in escaped] if row.item else None,
                            ("3" if row.who in escaped else "2", "0") if row.item else (None, None), row.id) for row in rows]
    return checker.ListMarkers(
        "word/numbering.xml", Counter({CHARACTER: 1, REFERENCE: 1}), Counter(p.level.marker for p in story if p.level),
        {"document": story}, {("2", "0"): CHARACTER, ("3", "0"): REFERENCE})


def count(checker) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = {}
    for line, source, stories in itertools.chain(lists(), forms()):
        answers = out.setdefault(line, Counter())
        items = [row.who for row in source if row.item]
        for edited in stories:
            there = {row.who for row in edited}
            for always, damaged in itertools.product(items, items):  # the same one twice: no other one is damaged
                if damaged in there:
                    found = sum(f.extra["paragraphs"] for f in checker.assess(
                        _markers(checker, source, {always}), _markers(checker, edited, {always, damaged})) if f.code == "FID019")
                    want = int(damaged != always)
                    answers["right" if found == want else "missed" if not found else "wrong count" if want else "false"] += 1
    return {line: dict(sorted(answers.items())) for line, answers in out.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    sys.path.insert(0, parser.parse_args().source)
    from ooxml_integrity import __version__, list_markers

    lines = count(list_markers)
    total: Counter = sum(map(Counter, lines.values()), Counter())
    print(json.dumps({"environment": {"checker": f"{__version__} development checkout", "python": platform.python_version()},
                      "total": dict(sorted(total.items())), "lines": lines}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
