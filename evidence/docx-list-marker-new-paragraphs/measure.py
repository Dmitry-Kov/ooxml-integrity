"""Count the items FID019 names when ids were given out again and another paragraph came.

    python evidence/docx-list-marker-new-paragraphs/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. A list has 3 to 6 items and two sentences behind it. One item always read
"&#8226;". After the edit another one does as well, or none. An item comes or goes at
every place, and all paragraphs with an id get the next one, counted from 1 or in the
order the ids had. In the last series the ids stay, all labels move on by one and one
item loses its id. In each a paragraph can come besides: an empty one, one with a word
or one with an id, right behind the list or at the end. --source names the src
directory of another version of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import sys

CHARACTER, REFERENCE = "\u2022", "&#8226;"
SENTENCES = ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
             "Archive approved records for seven years.", "Confirm delivery with the account manager.",
             "Inspect incoming goods for transit damage.", "Notify local authorities of material changes.",
             "Return unused supplies after project completion.")
LABELS = {"sentences": SENTENCES.__getitem__, "names": "Alder Birch Cedar Dogwood Elm Fir Ginkgo".split().__getitem__,
          "years": lambda n: str(2020 + n)}
BEHIND = ("Signed on behalf of both parties below.", "Any dispute goes to the courts of Riga.")
OTHERS = {"none": None, "empty": ("", False), "word": ("Summary", False), "with an id": ("", True)}
IDS = {"counted": lambda n: f"{n + 1:08X}", "given out again": lambda n: f"{7919 * (n * n + 5) + 104729 * (n % 3):08X}"}


def _markers(checker, items, others, ids):
    """`items` are (text, whether it reads as the reference, id or None for the next one)."""
    levels = {False: checker._Level(CHARACTER, 0), True: checker._Level(REFERENCE, 1)}
    given = (ids(n) for n in range(0 if items[0][2] is None or others is None else 50, 99))  # new ones where the old stay
    story = [checker._Shown(text, levels[escaped], ("3" if escaped else "2", "0"), next(given) if id is None else id)
             for text, escaped, id in items]
    rest = [(text, False) for text in BEHIND]
    if others:
        rest.insert(others[2], others[:2])
    story += [checker._Shown(text, None, (None, None), next(given) if has_id else "") for text, has_id in rest]
    return checker.ListMarkers(
        "word/numbering.xml", Counter({CHARACTER: 1, REFERENCE: 1}), Counter(p.level.marker for p in story if p.level),
        {"document": story}, {("2", "0"): CHARACTER, ("3", "0"): REFERENCE})


def edits(length: int, label, ids):
    """(series, true source item or None for each edited one, texts, ids)"""
    whole = list(range(length))
    for place in range(length + 1):
        yield "one came", [*whole[:place], None, *whole[place:]], None
    for place in range(length):
        yield "one went", [*whole[:place], *whole[place + 1:]], None
    if ids is IDS["given out again"]:
        for lost in range(length):
            yield "one lost its id", whole, ["" if n == lost else ids(n) for n in whole]


def count(checker) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = {}
    for name, label in LABELS.items():
        for kind, ids in IDS.items():
            for length in range(3, 7):
                for series, items, kept in edits(length, label, ids):
                    if kept and name == "sentences":
                        continue  # nobody types a whole sentence over the one before
                    for other, extra in OTHERS.items():
                        for at in ((0, 2) if extra else (0,)):
                            for always in range(length):
                                source = _markers(checker, [(label(n), n == always, ids(n)) for n in range(length)], None, ids)
                                for damaged in range(length):
                                    edited = _markers(checker, [
                                        ("Another item that is new" if n is None else label(n + 1 if kept else n),
                                         n in (always, damaged), kept[place] if kept else None)
                                        for place, n in enumerate(items)], (*extra, at) if extra else None, ids)
                                    want = int(damaged != always and damaged in items)
                                    found = sum(f.extra["paragraphs"] for f in checker.assess(source, edited) if f.code == "FID019")
                                    answer = ("right" if found == want else "missed" if not found else
                                              "wrong count" if want else "false")
                                    out.setdefault(f"{series} | {kind} | {name} | {other}", Counter())[answer] += 1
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
