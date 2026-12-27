"""Count the items FID019 names in random documents where the damage is known.

    python evidence/docx-list-marker-items/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. The texts of the items repeat. An edit moves items to other lists,
rewords, adds and removes some, numbers the lists again and escapes some of them.
Each document is compared three times: with w14:paraId kept, without ids, and with
new ones for all paragraphs. --source names the src directory of another version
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

SEEDS, DOCUMENTS = (1951, 1952, 1953, 1954), 6_000
CHARACTER, REFERENCE = "\u2022", "&#8226;"


def _side(markers, items):
    from ooxml_integrity import list_markers

    levels = {number: list_markers._Level(marker, n) for n, (number, marker) in enumerate(markers.items())}
    story = []
    for text, number, id in items:
        found = list_markers._Shown(text, levels.get(number), (str(number), "0") if number else (None, None))
        story.append(found._replace(id=id) if "id" in found._fields else found)
    return list_markers.ListMarkers(
        "word/numbering.xml", Counter(markers.values()), Counter(p.level.marker for p in story if p.level),
        {"document": story}, {(str(number), "0"): marker for number, marker in markers.items()})


def _document(rng):
    """(lists that always read so, items, escaped lists, new list ids, edited items)."""
    lists = {number: rng.random() < 0.4 for number in range(2, 2 + rng.randint(2, 4))}
    new_id = lambda: f"{rng.randrange(1 << 31):08X}"  # noqa: E731
    before = [(rng.choice(("N/A", "N/A", "yes", f"text number {n}")),
               None if rng.random() < 0.06 else rng.choice(list(lists)), new_id()) for n in range(rng.randint(2, 9))]
    escaped = {number for number, always in lists.items() if not always and rng.random() < 0.35}
    numbers = {number: number for number in lists}
    if (chance := rng.random()) < 0.5:
        numbers = dict(zip(lists, rng.sample(range(2, 20) if chance < 0.35 else list(lists), len(lists))))
    after = []  # (text, list, id, whether the item had the bullet)
    for text, number, id in before:
        chance = rng.random()
        if chance < 0.1:
            continue
        to = rng.choice(list(lists)) if number and chance < 0.2 else number
        after.append((text + (" (USD)" if chance > 0.9 else ""), to, id, number is not None and not lists[number]))
        if rng.random() < 0.15:
            after.append((rng.choice(("N/A", "brand new")), rng.choice(list(lists)), new_id(), False))
    return lists, before, escaped, numbers, after


def count(source: str, seed: int) -> dict[str, dict[str, int]]:
    sys.path.insert(0, source)
    from ooxml_integrity import list_markers

    rng = random.Random(seed)
    out: dict[str, Counter] = {}
    for _ in range(DOCUMENTS):
        lists, before, escaped, numbers, after = _document(rng)
        if len(set(lists.values())) == 1:
            continue  # the source has to define both texts
        want = sum(number is not None and (number in escaped or (lists[number] and bullet))
                   for _, number, _, bullet in after)
        ids = {id: number for _, number, id in before}
        keeps = {number for _, number, id, _ in after if number and ids.get(id) == number}
        group = "each list shown keeps an item" if {n for _, n, _, _ in after if n} <= keeps else "a list shown keeps no item"
        old = {number: REFERENCE if always else CHARACTER for number, always in lists.items()}
        new = {numbers[n]: REFERENCE if always or n in escaped else CHARACTER for n, always in lists.items()}
        for mode, first, second in (("ids kept", lambda id, n: id, lambda id, n: id), ("no ids", lambda id, n: "", lambda id, n: ""),
                                    ("new ids", lambda id, n: id, lambda id, n: f"5{7919 * (n + 3):07X}")):
            source_side = _side(old, [(text, number, first(id, n)) for n, (text, number, id) in enumerate(before)])
            edited_side = _side(new, [(text, number and numbers[number], second(id, n))
                                      for n, (text, number, id, _) in enumerate(after)])
            got = sum(f.extra["paragraphs"] for f in list_markers.assess(source_side, edited_side) if f.code == "FID019")
            answer = ("right count" if got == want else "damage missed" if not got else
                      "false error" if not want else "error with a wrong count")
            out.setdefault(f"{mode}, {group}", Counter())[answer] += 1
    return {name: dict(row) for name, row in out.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    total: dict[str, Counter] = {}
    with ProcessPoolExecutor(args.workers) as pool:
        for part in pool.map(count, [args.source] * len(SEEDS), SEEDS):
            for name, row in part.items():
                total.setdefault(name, Counter()).update(row)
    print(json.dumps({"python": platform.python_version(), "seeds": SEEDS, "documents_per_seed": DOCUMENTS,
                      "outcomes": {name: dict(sorted(row.items())) for name, row in sorted(total.items())}},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
