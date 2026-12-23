"""Measure FID005-FID007 and FID018 with the spaces around pending revisions compared.

    python evidence/docx-revision-borders/measure.py [--corpora DIR] [--word-saved DIR] > NEW_PATH.json

Prints JSON. Repeats the measurements of ../docx-revision-places with this
checkout's checker and adds random texts whose spaces cross the borders of
revisions. --word-saved names a directory with the files of
../docx-revision-places/word/cases.py and, as OOPlaces-Resaved-*, the copies Word
saved of them. The parts run in --workers processes (default 4).
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import importlib.util
import itertools
import json
from pathlib import Path
import platform
import random
import resource
import sys
import time

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "tests")]
from ooxml_integrity import __version__, fidelity, verify  # noqa: E402
import test_rewording_review_history as texts  # noqa: E402

_spec = importlib.util.spec_from_file_location("revision_places", ROOT / "evidence/docx-revision-places/measure.py")
places = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(places)
rewording, story = places.earlier, places.earlier.earlier
SEED, TEXTS = 194003, 20_000


def spaces(seed: int) -> dict[str, int]:
    """The same visible text, with spaces moved over borders or lost. Then a word
    far away is reworded too: is it still a rewording?"""
    rng = random.Random(seed)
    counts: Counter = Counter()
    for _ in range(TEXTS):
        before = texts._pieces(rng)
        after = texts._borders_moved(rng, before)
        source, output = texts._note_of(before), texts._note_of(after)
        if source[2] is None or output[2] is None or texts._decided(before, ()) != texts._decided(after, ()):
            continue
        reviewers = sorted({piece[:2] for piece in before + after if piece[0] != "p"})
        decisions = [chosen for n in range(len(reviewers) + 1) for chosen in itertools.combinations(reviewers, n)]
        if all(texts._decided(before, chosen) == texts._decided(after, chosen) for chosen in decisions):
            kind = "every decision gives the same text"
        elif texts._decided(before, reviewers) == texts._decided(after, reviewers):
            kind = "only accepting some and rejecting others gives another text"
        else:
            kind = "rejecting everything gives another text"
        found = fidelity._altered_revisions(source[0], source[2], output[2])
        ends = [("p", "", f" as agreed with the client on {day}") for day in ("Tuesday", "Friday")]
        same = texts._reads_as_reworded([*before, ends[0]], [*after, ends[1]])
        counts[f"{kind}: {'FID018 ERROR' if found else 'no finding'}; with a reworded day {'WARN' if same else 'ERROR'}"] += 1
    return dict(sorted(counts.items()))


def equal_notes(count: int) -> dict[str, float]:
    """Pair `count` equal notes with as many equal rewordings, in a process of its own."""
    source, edited = ([texts.note(texts.run(f"Payment is due in {month}"))] * count for month in ("March", "April"))
    reworded: Counter = Counter()
    unit = 2 ** 20 if sys.platform == "darwin" else 2 ** 10
    before, start = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, time.perf_counter()
    fidelity._unmatched(source, edited, reworded=reworded, review_losses=[])
    seconds = time.perf_counter() - start
    return {"seconds": round(seconds, 3), "reworded": sum(reworded.values()),
            "peak_rss_growth_mib": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) / unit, 2)}


def word_saved(directory: Path) -> dict[str, list[str]]:
    """What the checker says about each file after Word saved it with its revisions pending."""
    out = {}
    for path in sorted(directory.rglob("OOPlaces-Resaved-*.docx")):
        name = path.name.replace("-Resaved", "")
        original, = [p for p in directory.rglob(name)]
        report = verify(path.read_bytes(), against=original.read_bytes(), coverage=False)
        out[name] = sorted({f"{f.code} {f.severity.value}" for f in report.findings if f.severity.value != "info"})
    return out


PARTS = {"review_history": lambda _: story.benchmark(), "labelled_corpus": lambda _: story.labelled(),
         "earlier_random_texts": lambda _: places.random_texts(),
         "earlier_after_accepting_another_change": lambda _: places.accepted_changes(),
         "public_corpora": lambda corpora: story.public(corpora),
         "public_pending_revisions": lambda corpora: rewording.pending(corpora)}


def part(name: str, corpora: Path | None):
    return PARTS[name](corpora)


def slowest() -> dict[str, float]:
    return places.worst_cases()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path, help="checkout made by research/realworld_scan.py fetch")
    parser.add_argument("--word-saved", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    names = [name for name in PARTS if args.corpora or not name.startswith("public_")]
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool:
        moved = [pool.submit(spaces, SEED + n) for n in range(4)]
        parts = {name: pool.submit(part, name, args.corpora) for name in names}
        result = {name: done.result() for name, done in parts.items()}
        total: Counter = Counter()
        for done in moved:
            total.update(done.result())
    result["spaces_over_borders"] = {"seeds": [SEED + n for n in range(4)], "texts_each": TEXTS,
                                     "outcomes": dict(sorted(total.items()))}
    with ProcessPoolExecutor(1, max_tasks_per_child=1) as pool:  # alone, for the times
        result["seconds"] = pool.submit(slowest).result()
        result["equal_notes_reworded"] = {
            str(count): pool.submit(equal_notes, count).result() for count in (400, 800, 5000)}
    if args.word_saved:
        result["word_saved_copies"] = word_saved(args.word_saved)
    result["environment"] = {"checker": f"{__version__} development checkout",
                             "python": platform.python_version(), "lxml": etree.__version__}
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
