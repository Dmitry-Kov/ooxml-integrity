"""Measure FID005-FID007 and FID018 with every joint of a revision compared.

    python evidence/docx-revision-joints/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. Compares the checker with an independent reading of random texts whose
letters occur once: do two characters stand together after the edit that stood
apart? And moves a pending space from sentence to sentence, to see whether an
accepted FID018 hides another one. --earlier names the src directory of another
version, for its answers to the same texts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
SEEDS, TEXTS = (194051, 194052), 20_000


def _modules(source: str):
    sys.path[:0] = [source, str(ROOT), str(ROOT / "tests")]
    from ooxml_integrity import fidelity, policy
    import test_rewording_review_history as texts

    return fidelity, policy, texts


def joined(source: str, seed: int) -> dict[str, int]:
    """Ordinary words and spaces come and go beside the revisions."""
    fidelity, _, texts = _modules(source)
    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        letters = iter(rng.sample("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", 52))
        before = [(kind, author, re.sub("[^ ]", lambda _: next(letters), text))
                  for kind, author, text in texts._one_text_between_revisions(texts._pieces(rng))]
        if texts._note_of(before)[2] is None:
            continue
        after, typed = [], rng.random() < 0.5
        for kind, author, text in before:
            chance = rng.random()
            if kind == "p" and chance < 0.2 and not typed:
                continue
            if kind == "p" and chance < 0.5:
                text = rng.choice((text.strip(), text.strip() + " ", " " + text.strip()))
            after.append((kind, author, text))
            if chance > 0.9 and typed:
                after.append(("p", "", rng.choice((" ", f" {next(letters)} "))))
        lost = texts._joined(before, after)
        # The rest of the text is long enough to be a rewording either way.
        ends = [("p", "", f" as agreed with the client in the letter of last {day}") for day in ("Tuesday", "Friday")]
        same = texts._reads_as_reworded([*before, ends[0]], [*after, ends[1]])
        counts[f"{'two characters met or parted unseen' if lost else 'none did'}: {'WARN' if same else 'ERROR'}"] += 1
    return dict(counts)


def moved_spaces(source: str, seed: int) -> dict[str, int]:
    """One pending space among four to eight sentences goes to two other places."""
    fidelity, policy, texts = _modules(source)
    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(3_000):
        kind, total = rng.choice(("ins", "del")), rng.randint(4, 8)
        places = rng.sample(range(total), 3)

        def written(at: int):
            pieces = []
            for n in range(total):
                gap = [(kind, "A", " ")] if n == at else [("p", "", " ")] if kind == "ins" else []
                pieces += [("p", "", f"The part {n} is now"), *gap, ("p", "", "here. ")]
            return texts._note_of(pieces)

        first, one, two = map(written, places)
        keys = [Counter(policy.fingerprint("edited.docx", loss.finding("body", "part", "story"))
                        for loss in fidelity._altered_revisions(first[0], first[2], text[2])) for text in (one, two)]
        if not all(keys):
            counts["no FID018"] += 1
            continue
        counts["accepting one hides the other" if not keys[1] - keys[0] else "the other is reported"] += 1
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
            for question in (joined, moved_spaces):
                total: Counter = Counter()
                for part in pool.map(question, [source] * len(SEEDS), SEEDS):
                    total.update(part)
                out[name][question.__name__] = dict(sorted(total.items()))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
