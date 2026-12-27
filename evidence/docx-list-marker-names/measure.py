"""Count the items FID019 names when texts take over the names of their neighbours.

    python evidence/docx-list-marker-names/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. Random documents whose items keep their places. Some items form a row
of years, and each takes the name the next one had. Some lists number their levels
the other way round, with all references. Then some definitions are escaped, so the
damaged items are known. --source names the src directory of another version of the
checker.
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

SEEDS, DOCUMENTS = (2025, 2026), 6_000
CHARACTER, REFERENCE = "\u2022", "&#8226;"


def _side(markers, items):
    from ooxml_integrity import list_markers as checker

    levels = {place: checker._Level(marker, n) for n, (place, marker) in enumerate(markers.items())}
    story = [checker._Shown(text, levels[place], place, id) for text, place, id in items]
    return checker.ListMarkers("word/numbering.xml", Counter(markers.values()),
                               Counter(p.level.marker for p in story), {"document": story}, dict(markers))


def count(source: str, seed: int) -> dict[str, dict[str, int]]:
    sys.path.insert(0, source)
    from ooxml_integrity import list_markers as checker

    rng = random.Random(seed)
    out: dict[str, Counter] = {}
    for _ in range(DOCUMENTS):
        places = [(str(number), str(level)) for number in range(2, 2 + rng.randint(1, 3)) for level in range(rng.randint(1, 2))]
        always = {place: rng.random() < 0.4 for place in places}
        if len(set(always.values())) == 1:
            continue  # the source has to define both texts
        texts = [f"item {n} of the agreement" for n in range(rng.randint(3, 9))]
        years = sorted(rng.sample(range(len(texts)), rng.randint(0, min(4, len(texts)))))
        before, after = list(texts), list(texts)
        for number, n in enumerate(years):
            before[n], after[n] = (f"fees for {2020 + number + later}" for later in (0, 1))
        used = [rng.choice(places) for _ in texts]
        escaped = {place for place in places if not always[place] and rng.random() < 0.35}
        turned = {number for number, level in places if level == "1" and rng.random() < 0.4}
        new = {place: (place[0], str(1 - int(place[1]))) if place[0] in turned else place for place in places}
        want = sum(place in escaped for place in used)
        old = {place: REFERENCE if always[place] else CHARACTER for place in places}
        edited = {new[place]: REFERENCE if always[place] or place in escaped else CHARACTER for place in places}
        ids = [f"{rng.randrange(1 << 31):08X}" for _ in texts]
        apart = all(b - a > 1 for a, b in zip(years, years[1:]))
        group = ", ".join(filter(None, (
            "names move on" + ("" if apart else ", side by side") if len(years) > 1 else "", "levels traded" if turned else "")))
        for mode, known in (("ids kept", ids), ("no ids", [""] * len(ids))):
            found = checker.assess(_side(old, list(zip(before, used, known))),
                                   _side(edited, [(t, new[p], i) for t, p, i in zip(after, used, known)]))
            got = sum(f.extra["paragraphs"] for f in found if f.code == "FID019")
            answer = ("right count" if got == want else "damage missed" if not got else
                      "false error" if not want else "error with a wrong count")
            out.setdefault(f"{group or 'neither'}: {mode}", Counter())[answer] += 1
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
