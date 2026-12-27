"""Measure FID005-FID007 where only a space is pending and the words around it are new.

    python evidence/docx-revision-spaces/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. Two kinds of random texts. In the first both words around one pending
space or phrase are replaced, often by one that holds an old one: "net" and
"network". A reader's text with the revisions rejected tells whether words ran
together. In the second only spaces are pending, several of them, most of one author,
and the same few words occur again and again. It is known whether a pending space is
gone. --earlier names the src directory of another version, for its answers to the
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
SEEDS, TEXTS = (194071, 194072), 40_000
WORDS = ["net", "network", "cabinet", "a", "annual", "visa", "invoice", "invoices", "fee", "coffee", "the", "other"]
FEW = ["fee", "feepaid", "net", "network", "a", "annual", "the", "paid", "date", "up", "update"]


def _texts(source: str):
    sys.path[:0] = [source, str(ROOT), str(ROOT / "tests")]
    import test_rewording_review_history as texts

    return texts


def one_revision(source: str, seed: int) -> dict[str, int]:
    texts = _texts(source)
    known = {*WORDS, "final", *"please send before the deadline of the agreement".split()}
    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        kind, text = rng.choice(("ins", "del")), rng.choice((" ", " final ", "final ", "final", " final"))
        old, new = rng.sample(WORDS, 2), rng.sample(WORDS, 2)
        gaps = {"final": (" ", " "), " final": ("", " ")}.get(text, (" ", ""))
        kept = gaps if rng.random() < 0.5 else ("", gaps[1])
        before, after = ([("p", "", f"please send {one}{left}"), (kind, "A", text),
                          ("p", "", f"{right}{two} before the deadline of the agreement")]
                         for (one, two), (left, right) in ((old, gaps), (new, kept)))
        joined = [not known.issuperset("".join(part for sort, _, part in after if sort == "p" or (sort == "ins") is not no).split())
                  for no in (False, True)]
        what = "words joined only when rejecting" if joined[1] and not joined[0] else "none, or visible"
        counts[f"{what}: {'WARN' if texts._reads_as_reworded(before, after) else 'ERROR'}"] += old != new
    return dict(counts)


def many_spaces(source: str, seed: int) -> dict[str, int]:
    texts = _texts(source)
    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        before, after, gone, lost = texts._lone_spaces(rng, FEW)
        what = ("a pending space is gone" if gone else
                "an ordinary space beside a pending insertion is gone" if lost else "neither")
        ends = [[*side[:-1], ("p", "", side[-1][2] + " as agreed with the client in the last letter")] for side in (before, after)]
        counts[f"{what}: {'WARN' if texts._reads_as_reworded(*ends) else 'ERROR'}"] += 1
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
            out[name] = {}
            for question in (one_revision, many_spaces):
                total: Counter = Counter()
                for part in pool.map(question, [source] * len(SEEDS), SEEDS):
                    total.update(part)
                out[name][question.__name__] = dict(sorted(total.items()))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
