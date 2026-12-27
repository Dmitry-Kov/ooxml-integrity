"""Count the items FID019 names in lists of sentences that share their wording.

    python evidence/docx-list-marker-similar-sentences/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. A list has 1 to 6 sentences that differ in one word, or in most, or names of
one word. A paragraph behind it has an id of its own, or none, and stays as it is. One
item always read "&#8226;". After the edit another one does as well, or none. Items come,
go, trade places or are reworded at every place. Their ids count from 1, are given out
again in the order they had, or are kept. --source names the src directory of another
version of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import sys

CHARACTER, REFERENCE = "\u2022", "&#8226;"
CITIES = "London Paris Zurich Lisbon Boston Berlin Rome Dublin Prague".split()
CLAUSES = ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
           "Archive approved records for seven years.", "Confirm delivery with the account manager.",
           "Inspect incoming goods for transit damage.", "Notify local authorities of material changes.",
           "Return unused supplies after project completion.", "Retain original receipts until the audit closes.",
           "Publish the final schedule on the project site.")
TEXTS = {"one word differs": lambda n: f"Deliver the signed forms to {CITIES[n]}.", "other sentences": CLAUSES.__getitem__,
         "names": CITIES.__getitem__}
LAST = "All deliveries require a receipt."
IDS = {"counted": lambda n: f"{n + 1:08X}", "given out again": lambda n: f"{7919 * (n * n + 5) + 104729 * (n % 3):08X}"}
NEW, OTHER = 8, 7  # texts nobody had


def edits(length: int):
    """(what happened, [(source item or None, number of its text)])"""
    whole = [(n, n) for n in range(length)]
    for place in range(length + 1):
        yield "one came", [*whole[:place], (None, NEW), *whole[place:]]
    for place in range(length):
        yield "one went", [*whole[:place], *whole[place + 1:]]
        yield "one reworded", [*whole[:place], (place, OTHER), *whole[place + 1:]]
        for other in range(place):
            traded = [*whole]
            traded[place], traded[other] = traded[other], traded[place]
            yield "two traded places", traded
    for came in range(length + 1):
        for place in range(length):
            if place not in (came - 1, came):  # beside each other nobody can tell which one is new
                items = [(n, OTHER if n == place else n) for n in range(length)]
                yield "one came, one reworded", [*items[:came], (None, NEW), *items[came:]]


def _markers(checker, items, last_id):
    levels = {False: checker._Level(CHARACTER, 0), True: checker._Level(REFERENCE, 1)}
    story = [checker._Shown(text, levels[escaped], ("3" if escaped else "2", "0"), id) for text, escaped, id in items]
    story.append(checker._Shown(LAST, None, (None, None), last_id))
    return checker.ListMarkers(
        "word/numbering.xml", Counter({CHARACTER: 1, REFERENCE: 1}), Counter(p.level.marker for p in story if p.level),
        {"document": story}, {("2", "0"): CHARACTER, ("3", "0"): REFERENCE})


def count(checker) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = {}
    for name, text in TEXTS.items():
        for length in range(1, 7):
            for what, items in edits(length):
                for kind, ids in {**IDS, "kept": IDS["given out again"]}.items():
                    written = [ids(place) if kind != "kept" else "5EED0001" if n is None else ids(n)
                               for place, (n, _) in enumerate(items)]
                    for last_id in ("7E503305", ""):
                        for always in range(length):
                            source = _markers(checker, [(text(n), n == always, ids(n)) for n in range(length)], last_id)
                            for damaged in range(length):
                                edited = _markers(checker, [(text(number), n in (always, damaged), id) for (n, number), id
                                                            in zip(items, written)], last_id)
                                want = int(damaged != always and any(n == damaged for n, _ in items))
                                found = sum(f.extra["paragraphs"] for f in checker.assess(source, edited) if f.code == "FID019")
                                answer = ("right" if found == want else "missed" if not found else
                                          "wrong count" if want else "false")
                                line = f"{name} | ids {kind} | last paragraph with{'' if last_id else 'out'} an id | {what}"
                                out.setdefault(line, Counter())[answer] += 1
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
