"""Count the items FID019 names when some paragraphs of a row did not keep their id.

    python evidence/docx-list-marker-partial-ids/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. A row has 2 to 8 items and a paragraph behind it. One item always read
"&#8226;". After the edit another one does as well, or none: every place of both is
tried, and every place of the id that changed. The labels move on by one, go round,
or stay. They are names without a common letter or sentences with a year. The ids
are random ones that keep their order. One or two are lost, one is new, or one is
there that was missing before. Another paragraph can be added behind the row or
before it, or the one behind it can go. --source names the src directory of another
version of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import sys

LENGTHS = range(2, 9)
CHARACTER, REFERENCE = "\u2022", "&#8226;"
LABELS = {"names": lambda n: chr(97 + n) * 4, "sentences": lambda n: f"Fees and expenses for the year {2001 + n}"}
IDS = ("one lost", "two lost", "one new", "one gained")
CHANGES = ("move on", "go round", "stay")
OTHERS = ("last with an id", "last without", "one added behind", "one added before", "last removed")


def _id(n: int) -> str:
    return f"{7919 * (n * n + 5) + 104729 * (n % 3):08X}"


def _side(items: list[tuple[str, bool, str]]):
    from ooxml_integrity import list_markers as checker

    levels = {False: checker._Level(CHARACTER, 0), True: checker._Level(REFERENCE, 1)}
    story = [checker._Shown(text, levels[escaped], ("3" if escaped else "2", "0"), id) for text, escaped, id in items]
    return checker.ListMarkers(
        "word/numbering.xml", Counter({CHARACTER: 1, REFERENCE: 1}), Counter(p.level.marker for p in story),
        {"document": story}, {("2", "0"): CHARACTER, ("3", "0"): REFERENCE})


def count(source: str, kind: str) -> dict[str, dict[str, int]]:
    sys.path.insert(0, source)
    from ooxml_integrity import list_markers as checker

    out: dict[str, Counter] = {}
    for how in IDS:
        for change in CHANGES:
            for other in OTHERS:
                total = out.setdefault(f"{how}: {change}: {other}", Counter())
                for length in LENGTHS:
                    texts = [LABELS[kind](n) for n in range(length + 1)]
                    after = {"move on": texts[1:], "go round": [*texts[1:length], texts[0]], "stay": texts[:length]}[change]
                    for place in range(length):
                        old, new = ([_id(n) for n in range(length)] for _ in range(2))
                        for n in {place, (place + length // 2) % length} if how == "two lost" else {place}:
                            if how == "one gained":
                                old[n] = ""
                            else:
                                new[n] = "6B5E1D07" if how == "one new" else ""
                        last = ("Totals", False, "" if other == "last without" else "5C1A77E0")
                        added = ("Another paragraph", False, "31F0C2B9" if how == "one new" else "")
                        for always in range(length):
                            for another in range(length):
                                before = [(texts[n], n == always, old[n]) for n in range(length)] + [last]
                                now = [(after[n], n in (always, another), new[n]) for n in range(length)] + [last]
                                if other == "one added behind":
                                    now.append(added)
                                elif other == "one added before":
                                    now.insert(0, added)
                                elif other == "last removed":
                                    del now[-1]
                                got = sum(f.extra["paragraphs"] for f in checker.assess(_side(before), _side(now))
                                          if f.code == "FID019")
                                want = int(always != another)
                                total["right" if got == want else "missed" if not got else
                                      "false error" if not want else "wrong count"] += 1
    return {f"{name}: {kind}": dict(row) for name, row in out.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    args = parser.parse_args()
    outcomes: dict = {}
    with ProcessPoolExecutor(2) as pool:
        for part in pool.map(count, [args.source] * len(LABELS), LABELS):
            outcomes.update(part)
    print(json.dumps({"python": platform.python_version(), "lengths": [LENGTHS[0], LENGTHS[-1]],
                      "outcomes": dict(sorted(outcomes.items()))}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
