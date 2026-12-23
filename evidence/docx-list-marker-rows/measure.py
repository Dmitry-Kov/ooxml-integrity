"""Count the items FID019 names in rows of labels of any length.

    python evidence/docx-list-marker-rows/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. A row has 2 to 14 items. One of them always read "&#8226;". Then the
labels change, and another item reads so as well, or none: every place of both is
tried. The labels move on by one, go round, so that the first gets the last place, or
two neighbours trade theirs. They are names without a common letter, numbers, years,
or sentences with a year. All paragraphs have an id that they keep, one of them has
none, the ids count from 1, or there are none and another paragraph stands behind
every item. --source names the src directory of another version of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import sys

LENGTHS = range(2, 15)
CHARACTER, REFERENCE = "\u2022", "&#8226;"
LABELS = {"names": lambda n: chr(97 + n) * 4, "numbers": lambda n: str(n + 1), "years": lambda n: str(2001 + n),
          "sentences": lambda n: f"Fees and expenses for the year {2001 + n}"}
IDS = ("kept", "one without", "counted from 1", "none, apart")
CHANGES = ("move on", "go round", "two trade")


def _id(n: int) -> str:
    return f"{7919 * (n * n + 5) + 104729 * (n % 3):08X}"


def _side(texts: list[str], escaped: set[int], ids: list[str], apart: bool):
    from ooxml_integrity import list_markers as checker

    levels = {2: checker._Level(CHARACTER, 0), 3: checker._Level(REFERENCE, 1)}
    story = []
    for n, text in enumerate(texts):
        number = 3 if n in escaped else 2
        story.append(checker._Shown(text, levels[number], (str(number), "0"), ids[n]))
        if apart:
            story.append(checker._Shown(f"plain text number {n} between the items", None, ("", ""), ""))
    return checker.ListMarkers(
        "word/numbering.xml", Counter({CHARACTER: 1, REFERENCE: 1}),
        Counter(p.level.marker for p in story if p.level), {"document": story},
        {("2", "0"): CHARACTER, ("3", "0"): REFERENCE})


def count(source: str, kind: str) -> dict[str, dict[str, dict[str, int]]]:
    sys.path.insert(0, source)
    from ooxml_integrity import list_markers as checker

    out: dict[str, dict[str, dict[str, int]]] = {}
    for how in IDS:
        for change in CHANGES:
            for length in LENGTHS:
                texts = [LABELS[kind](n) for n in range(length + 1)]
                before = texts[:length]
                after = {"move on": texts[1:], "go round": [*before[1:], before[0]],
                         "two trade": [before[1], before[0], *before[2:]]}[change]
                row: Counter = Counter()
                for always in range(length):
                    for another in range(length):
                        ids = ([""] * length if how == "none, apart" else [f"{n + 1:08X}" for n in range(length)]
                               if how == "counted from 1" else [_id(n) for n in range(length)])
                        if how == "one without":
                            ids[(always + another) % length] = ""
                        apart = how == "none, apart"
                        found = checker.assess(_side(before, {always}, ids, apart),
                                               _side(after, {always, another}, ids, apart))
                        got = sum(f.extra["paragraphs"] for f in found if f.code == "FID019")
                        want = int(always != another)
                        row["right" if got == want else "missed" if not got else
                            "false error" if not want else "wrong count"] += 1
                size = "2 to 8 items" if length < 9 else "9 to 14 items"
                total = out.setdefault(f"ids {how}: {change}", {}).setdefault(size, {})
                for answer, number in row.items():
                    total[answer] = total.get(answer, 0) + number
    return {f"{name}: {kind}": sizes for name, sizes in out.items()}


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
