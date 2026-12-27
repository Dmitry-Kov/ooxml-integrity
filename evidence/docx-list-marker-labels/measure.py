"""Count the items FID019 names when short labels move on from item to item.

    python evidence/docx-list-marker-labels/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. Random documents in which some items form a row of labels and each
takes the label of the next one: years, single digits, or names without a common
letter. In half of them other items are also moved, added and removed. Some
definitions are escaped, so the damaged items are known. The ids of the paragraphs
are kept, missing, or given out again while saving: counted from 1, or the same
random ones in the same order. --source names the src directory of another version
of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import random
import sys

SEEDS, DOCUMENTS = (5195, 5196), 5_000
CHARACTER, REFERENCE = "\u2022", "&#8226;"
LABELS = {"years": [str(year) for year in range(2020, 2032)], "digits": list("123456789"),
          "names": ["Spring", "Humid", "Yellow", "Box", "Quartz", "Lemon", "Hut", "Draft"],
          "sentences": [f"Fees and expenses for the year {year}" for year in range(2020, 2032)]}


def _side(markers, items):
    from ooxml_integrity import list_markers as checker

    levels = {number: checker._Level(marker, n) for n, (number, marker) in enumerate(markers.items())}
    story = [checker._Shown(text, levels[number], (number, "0"), id) for text, number, id in items]
    return checker.ListMarkers("word/numbering.xml", Counter(markers.values()), Counter(p.level.marker for p in story),
                               {"document": story}, {(number, "0"): marker for number, marker in markers.items()})


def count(source: str, seed: int) -> dict[str, dict[str, int]]:
    sys.path.insert(0, source)
    from ooxml_integrity import list_markers as checker

    rng = random.Random(seed)
    issued = [f"{rng.randrange(1 << 31):08X}" for _ in range(40)]
    out: dict[str, Counter] = {}
    done = 0
    while done < DOCUMENTS:
        lists = {str(number): rng.random() < 0.4 for number in range(2, 2 + rng.randint(2, 3))}  # always read so?
        if len(set(lists.values())) == 1:
            continue
        kind = rng.choice(list(LABELS))
        row = rng.randint(2, 4)
        first = rng.randrange(len(LABELS[kind]) - row)
        labels = LABELS[kind][first:first + row + 1]
        texts = [f"clause {n} of the agreement with the client" for n in range(rng.randint(2, 6))]
        # Side by side, or with other items between them.
        close = rng.random() < 0.6
        at = rng.randint(0, len(texts))
        places = [at] * row if close else sorted(rng.choices(range(len(texts) + 1), k=row))
        before, after = [], []
        for n in range(len(texts) + 1):
            for number, place in enumerate(places):
                if place == n:
                    before.append(labels[number])
                    after.append(labels[number + 1])
            if n < len(texts):
                before.append(texts[n])
                after.append(texts[n])
        used = [rng.choice(list(lists)) for _ in before]
        known = [f"{rng.randrange(1 << 31):08X}" for _ in before]
        old = list(zip(before, used, known))
        new = [[text, number, id, not lists[number]] for text, number, id in zip(after, used, known)]
        more = rng.random() < 0.5
        if more:
            others = [item for item in new if item[0].startswith("clause")]
            for item in rng.sample(others, min(len(others), rng.randint(1, 2))):
                edit = rng.choice(("move", "remove", "list"))
                if edit == "list":
                    item[1] = rng.choice(list(lists))
                else:
                    new.remove(item)
                    if edit == "move":
                        new.insert(rng.randint(0, len(new)), item)
            if rng.random() < 0.6:
                new.insert(rng.randint(0, len(new)), [f"new clause {rng.random():.6f}", rng.choice(list(lists)),
                                                      f"{rng.randrange(1 << 31):08X}", False])
        escaped = {number for number, always in lists.items() if not always and rng.random() < 0.35}
        listed = {id: number for _, number, id in old}
        if {number for _, number, _, _ in new} - {number for _, number, id, _ in new if listed.get(id) == number}:
            continue  # a list without an old item says little
        done += 1
        want = sum(number in escaped or (lists[number] and bullet) for _, number, _, bullet in new)
        markers = {number: REFERENCE if always else CHARACTER for number, always in lists.items()}
        damaged = {number: REFERENCE if always or number in escaped else CHARACTER for number, always in lists.items()}
        for mode, ids in (("kept", None), ("none", lambda n: ""), ("counted from 1", lambda n: f"{n + 1:08X}"),
                          ("given out again", lambda n: issued[n])):
            sides = [[(text, number, id if ids is None else ids(n)) for n, (text, number, id, *_) in enumerate(side)]
                     for side in (old, new)]
            found = checker.assess(_side(markers, sides[0]), _side(damaged, sides[1]))
            got = sum(f.extra["paragraphs"] for f in found if f.code == "FID019")
            answer = ("right count" if got == want else "damage missed" if not got else
                      "false error" if not want else "error with a wrong count")
            group = f"{kind}, {'side by side' if close else 'apart'}{', other edits' if more else ''}"
            out.setdefault(f"ids {mode}: {group}", Counter())[answer] += 1
    return {name: dict(row) for name, row in out.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    args = parser.parse_args()
    total: dict[str, Counter] = {}
    with ProcessPoolExecutor(2) as pool:
        for part in pool.map(count, [args.source] * len(SEEDS), SEEDS):
            for name, row in part.items():
                total.setdefault(name, Counter()).update(row)
    print(json.dumps({"python": platform.python_version(), "seeds": SEEDS, "documents_per_seed": DOCUMENTS,
                      "outcomes": {name: dict(sorted(row.items())) for name, row in sorted(total.items())}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
