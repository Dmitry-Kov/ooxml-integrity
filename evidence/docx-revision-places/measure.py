"""Measure FID005-FID007 and FID018 with the places of pending revisions compared.

    python evidence/docx-revision-places/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Repeats the measurements of ../docx-rewording-history with this
checkout's checker, and compares FID018 with what accepting and rejecting gives
in random synthetic texts.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import itertools
import json
from pathlib import Path
import platform
import random
import sys
import time

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "tests")]
from ooxml_integrity import __version__, fidelity  # noqa: E402
from ooxml_integrity.policy import fingerprint  # noqa: E402
import test_rewording_review_history as texts  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "rewording_history", ROOT / "evidence/docx-rewording-history/measure.py")
earlier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(earlier)
SEED, TEXTS = 194196, 100_000


def random_texts() -> dict[str, int]:
    """Two versions of a text whose visible words are the same, by what they mean."""
    rng = random.Random(SEED)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        before = texts._pieces(rng)
        after = texts._rewritten(rng, before)
        source, output = texts._note_of(before), texts._note_of(after)
        if source[2] is None or texts._decided(before, ()) != texts._decided(after, ()):
            continue
        reviewers = sorted({piece[:2] for piece in before + after if piece[0] != "p"})
        decisions = [chosen for n in range(len(reviewers) + 1) for chosen in itertools.combinations(reviewers, n)]
        equal = all(texts._decided(before, chosen) == texts._decided(after, chosen) for chosen in decisions)
        found = bool(fidelity._altered_revisions(source[0], source[2], output[2]))
        held, now = fidelity._held(source[2]), fidelity._held(output[2])
        if equal:
            kind = "every decision gives the same text"
        elif found:
            kind = "some decision gives another text"
        elif any(len(now.get(c, ())) > len(h) for c, h in held.items()):
            kind = "some decision gives another text, a deletion only got longer"
        elif texts._decided(before, reviewers) == texts._decided(after, reviewers):
            kind = "only accepting some and rejecting others gives another text"
        else:
            kind = "some decision gives another text"
        counts[f"{kind}: {'FID018' if found else 'no finding'}"] += 1
    return dict(sorted(counts.items()))


def accepted_changes() -> dict[str, int]:
    """Two changes of one random text: what is left of the second after accepting the first."""
    rng = random.Random(SEED)
    counts: Counter = Counter()

    def findings(source, output):
        return Counter(fingerprint("edited.docx", loss.finding("body", "part", "story"))
                       for loss in fidelity._altered_revisions(source[0], source[2], output[2]))

    for _ in range(TEXTS):
        before = texts._pieces(rng)
        one, two = (texts._rewritten(rng, before) for _ in range(2))
        source = texts._note_of(before)
        if source[2] is None or len({texts._decided(pieces, ()) for pieces in (before, one, two)}) > 1:
            continue
        accepted, later = findings(source, texts._note_of(one)), findings(source, texts._note_of(two))
        if not accepted or not later:
            continue
        reviewers = sorted({piece[:2] for piece in before + one + two if piece[0] != "p"})
        decisions = [chosen for n in range(len(reviewers) + 1) for chosen in itertools.combinations(reviewers, n)]
        held = [fidelity._held(texts._note_of(pieces)[2]) for pieces in (before, one, two)]
        longer = any(len(side.get(context, ())) > len(characters)
                     for context, characters in held[0].items() for side in held[1:])
        everything = [texts._decided(pieces, reviewers) for pieces in (one, two)]
        if later - accepted:
            kind = "a finding is left"
        elif all(texts._decided(one, chosen) == texts._decided(two, chosen) for chosen in decisions):
            kind = "none is left, every decision gives the same text"
        elif accepted - later:
            kind = "none is left, less damage"
        elif longer or everything[0] == everything[1]:
            kind = "none is left, a listed limit"
        elif everything[0].replace(" ", "") == everything[1].replace(" ", ""):
            kind = "none is left, only a space differs"
        else:
            kind = "none is left, another text"
        counts[kind] += 1
    return dict(sorted(counts.items()))


def worst_cases() -> dict[str, float]:
    """Seconds to pair notes that are costly to compare, on this machine."""
    def words(n: int, count: int) -> str:
        return " ".join(f"w{i}" for i in range(count)) + f" x{n} y{n}"

    note, run, deleted = texts.note, texts.run, texts.deleted
    every = "".join(deleted("d" * 20, date=str(i)) for i in range(100))
    out = {}
    for name, source, edited in (
            ("100 notes with one revision each, 100 with all 100 of them",
             [note(run(words(i, 20)) + deleted("d" * 20, date=str(i))) for i in range(100)],
             [note(run(words(-i - 1, 20)) + every) for i in range(100)]),
            ("5,000 equal notes, one of them gone", [note(run("Ibid."))] * 5000, [note(run("Ibid."))] * 4999),
            ("2,000 kept notes and 90 reworded ones", [note(run(words(i, 8))) for i in range(2090)],
             [note(run(words(i, 8).replace("y", "y" if i < 2000 else "z"))) for i in range(2090)])):
        start = time.perf_counter()
        fidelity._unmatched(source, edited, reworded=Counter(), review_losses=[])
        out[name] = round(time.perf_counter() - start, 2)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path,
                        help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "review_history": earlier.earlier.benchmark(), "labelled_corpus": earlier.earlier.labelled(),
              "random_texts": {"seed": SEED, "texts": TEXTS, "outcomes": random_texts(),
                               "after_accepting_another_change": accepted_changes()},
              "seconds": worst_cases()}
    if args.corpora:
        result["public_corpora"] = earlier.earlier.public(args.corpora)
        result["public_pending_revisions"] = earlier.pending(args.corpora)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
