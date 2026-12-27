"""Measure FID005-FID007 where a pending space that stands alone went past other words.

    python evidence/docx-revision-moved-spaces/measure.py [--source SRC] > NEW_PATH.json

Prints JSON. One space of a sentence is a pending insertion or deletion. It goes to every
other place between two words, past words that stay, or it stays where it is. The two words
around its old place and the two around the new one stay, begin with another letter case,
are in capitals or are replaced by new words. So the script knows whether the space moved.
--source names the src directory of another version, for its answers to the same texts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Iterator
import itertools
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[2]
SENTENCES = (
    "The contract covers data base records and signed papers for seven years.",
    "Please send the final offer to every customer before the end of May.",
    "The fee of EUR 500 is due within 30 days of receipt of the invoice.",
    "Der Vertrag umfasst alle Daten und die signierten Papiere der letzten Jahre.",
    "Le contrat couvre les bases de données et les papiers signés pendant sept ans.",
    "Договор охватывает базу данных и подписанные бумаги за последние семь лет.",
)
NEW = "sealed forms brown quick".split()
CHANGES: dict[str, Callable[[str, int], str]] = {
    "the same words": lambda word, n: word, "other capitals": lambda word, n: word[0].swapcase() + word[1:],
    "in capitals": lambda word, n: word.swapcase(), "new words": lambda word, n: NEW[n]}
END = " as agreed with the client in the last letter of "


def text(words: list[str], place: int, kind: str, day: str) -> list[tuple[str, str, str]]:
    """(kind, author, string) pieces, with the pending space before the word at `place`."""
    return [("p", "", " ".join(words[:place])), (kind, "A", " "), ("p", "", " ".join(words[place:]) + END + day)]


def edits() -> Iterator[tuple[str, str, bool, list[tuple[str, str, str]], list[tuple[str, str, str]]]]:
    """(series, what is around the new place, whether the space moved, before, after)"""
    for sentence, kind in itertools.product(SENTENCES, ("ins", "del")):
        words = sentence.split()
        for old, new in itertools.product(range(1, len(words)), repeat=2):
            before = text(words, old, kind, "May")
            for (at_old, change), (at_new, other) in itertools.product(CHANGES.items(), repeat=2):
                if old == new and at_old != at_new:
                    continue
                now = list(words)
                for n, place in enumerate((old - 1, old)):
                    now[place] = change(words[place], n)
                for n, place in enumerate((new - 1, new), 2):
                    if place not in (old - 1, old):
                        now[place] = other(words[place], n)
                around = f"{at_old} around the old place, {at_new} around the new one"
                yield "the space stayed", around, False, before, text(now, old, kind, "June")
                if old != new:
                    between = range(min(old, new), max(old, new))
                    kept = sum(now[n] == words[n] for n in between)
                    series = "no word" if not kept else "one word" if kept == 1 else "two words or more"
                    yield f"past {series} that stayed", around, True, before, text(now, new, kind, "June")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(ROOT / "src"))
    sys.path[:0] = [parser.parse_args().source, str(ROOT), str(ROOT / "tests")]
    import test_rewording_review_history as texts
    from ooxml_integrity import __version__

    lines: dict[str, dict[str, Counter]] = {}
    total: dict[str, Counter] = {}
    for series, around, moved, before, after in edits():
        answer = "WARN" if texts._reads_as_reworded(before, after) else "ERROR"
        line = f"{'inserted' if before[1][0] == 'ins' else 'deleted'}, {around}"
        lines.setdefault(series, {}).setdefault(line, Counter())[answer] += 1
        total.setdefault(series, Counter())["right" if (answer == "ERROR") is moved else "not"] += 1
    print(json.dumps({"environment": {"checker": f"{__version__} development checkout", "python": platform.python_version()},
                      "total": total, "lines": lines}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
