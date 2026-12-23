"""Measure FID005-FID007 where new words stand beside a pending revision.

    python evidence/docx-revision-neighbours/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. Compares the checker with an independent reading of random texts in
which every character has a name. Words are typed next to pending revisions and into
them, and both neighbours of a revision can be replaced. Some revisions are only a
space. --earlier names the src directory of another version, for its answers to the
same texts.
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

ROOT = Path(__file__).resolve().parents[2]
SEEDS, TEXTS = (194061, 194062), 25_000


def count(source: str, seed: int) -> dict[str, int]:
    sys.path[:0] = [source, str(ROOT), str(ROOT / "tests")]
    import test_rewording_review_history as texts

    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        before, letters = texts._named(rng)
        after = texts._edited_beside_revisions(rng, before, letters)
        plain = [[piece[:3] for piece in side] for side in (before, after)]
        if texts._note_of(plain[0])[2] is None:
            continue
        lost = texts._met(before, after)
        # The rest of the text is long enough to be a rewording either way.
        ends = [("p", "", f" as agreed with the client in the letter of last {day}") for day in ("Tuesday", "Friday")]
        same = texts._reads_as_reworded(*([*side, end] for side, end in zip(plain, ends)))
        counts[f"{'two characters met or parted unseen' if lost else 'none did'}: {'WARN' if same else 'ERROR'}"] += 1
    return dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--earlier")
    args = parser.parse_args()
    out: dict = {"python": platform.python_version(), "seeds": SEEDS, "texts_per_seed": TEXTS}
    with ProcessPoolExecutor(2, max_tasks_per_child=1) as pool:
        for name, source in (("now", str(ROOT / "src")), ("earlier", args.earlier)):
            if source is None:
                continue
            total: Counter = Counter()
            for part in pool.map(count, [source] * len(SEEDS), SEEDS):
                total.update(part)
            out[name] = dict(sorted(total.items()))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
