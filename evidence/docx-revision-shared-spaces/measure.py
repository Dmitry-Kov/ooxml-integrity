"""Measure FID005-FID007 where a pending space is gone and another revision has one.

    python evidence/docx-revision-shared-spaces/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. Random texts with one to four revisions, most of one author and time.
Some are only a space, others are words with or without a space at their edges.
Half of the ordinary words are replaced, and in some texts one of the lone spaces is
taken out. In half of the texts every word occurs once, in the others a few words
occur again and again. --earlier names the src directory of another version, for its
answers to the same texts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import itertools
import json
from pathlib import Path
import platform
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
SEEDS, TEXTS = (194081, 194082), 40_000
FEW = ["fee", "feepaid", "net", "network", "a", "annual", "the", "paid", "date", "up", "update"]


def count(source: str, seed: int) -> dict[str, int]:
    sys.path[:0] = [source, str(ROOT), str(ROOT / "tests")]
    import test_rewording_review_history as texts

    rng = random.Random(seed)
    counts: Counter = Counter()
    for index in range(TEXTS):
        words = iter(lambda: rng.choice(FEW), None) if index % 2 else (f"{n}x" for n in itertools.count(10))
        before, after, gone = texts._spaces_beside_words(rng, words)
        # The rest of the text is long enough to be a rewording either way.
        ends = [[*side[:-1], ("p", "", side[-1][2] + " as agreed with the client in the last letter")] for side in (before, after)]
        counts[f"{'a few words' if index % 2 else 'every word once'}, {'a pending space is gone' if gone else 'all are there'}: "
               f"{'WARN' if texts._reads_as_reworded(*ends) else 'ERROR'}"] += 1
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
