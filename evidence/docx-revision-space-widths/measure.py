"""Measure FID005-FID007 where pending spaces are wide, meet, or lose an edge to the text.

    python evidence/docx-revision-space-widths/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. Random texts with one to four revisions, most of one author and time: one
to three spaces, alone or at the edge of a pending word. Half of the ordinary words are
replaced. In some texts one lone space is taken out, in some the word between two
revisions is, and in some an edge of a pending word becomes ordinary text beside it. In
a third of the texts a few words occur again and again. --earlier names the src
directory of another version, for its answers to the same texts.
"""
from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
from pathlib import Path
import platform
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SEED, TEXTS = 194091, 24_000
FEW = "fee paid network annual the date update any item another".split()


def text(rng: random.Random, words) -> tuple[list, list, bool, str]:
    """(before, after, whether a lone space is gone, what else happened to the spaces)"""
    before, names = [], iter("PQRST")
    for _ in range(rng.randint(1, 4)):
        space = " " * rng.choice((1, 1, 2, 3))
        held = rng.choice((space, space, space, space + "{}", "{}" + space, "{}")).format(next(names))
        before += [("p", "", next(words) + rng.choice(("", "", "", " ", "."))),
                   (rng.choice(("ins", "ins", "ins", "del")), rng.choice("AAAB"), held)]
    before.append(("p", "", f"{next(words)} on Tuesday"))
    alone = [n for n, (kind, _, held) in enumerate(before) if kind != "p" and not held.strip()]
    gone = rng.choice(alone) if alone and rng.random() < 0.45 else None
    after = [list(piece) for piece in before]
    for piece in after:
        if piece[0] == "p" and rng.random() < 0.5:
            piece[2] = piece[2].replace(piece[2].split()[0].strip("."), next(words), 1)
    happened = "nothing else"
    between = [n for n in range(2, len(after) - 1, 2) if gone not in (n - 1, n + 1)]
    if between and rng.random() < 0.3:
        after[rng.choice(between)][2] = ""
        happened = "a word between two revisions is taken out"
    for n in range(1, len(after) - 1, 2):
        held = after[n][2]
        if held.strip() and held != held.strip() and rng.random() < 0.35:
            if held[0] == " ":
                after[n][2], after[n - 1][2] = held[1:], after[n - 1][2] + " "
            else:
                after[n][2], after[n + 1][2] = held[:-1], " " + after[n + 1][2]
            happened = "an edge became ordinary text"
    out: list[tuple[str, str, str]] = []
    for n, (kind, author, held) in enumerate(after):
        if n == gone or not held:
            continue
        if kind != "p" and not held.strip() and len(held) > 1 and rng.random() < 0.3:  # as two elements
            out.append((kind, author, held[1:]))
            held = " "
        if kind == "p" and out and out[-1][0] == "p":
            held = out.pop()[2] + held
        out.append((kind, author, held))
    out[-1] = "p", "", out[-1][2].replace("Tuesday", "Friday")
    return before, out, gone is not None, happened


def answers() -> list[tuple[str, bool]]:
    from test_rewording_review_history import _spaces_changed

    rng = random.Random(SEED)
    out = []
    for index in range(TEXTS):
        few = index % 3 == 2
        words = iter(lambda: rng.choice(FEW), None) if few else (f"{n}x" for n in itertools.count(10))
        before, after, gone, happened = text(rng, words)
        out.append((f"{'a few words again and again' if few else 'each word once'} | "
                    f"{'a lone space is gone' if gone else 'all are there'} | {happened}", _spaces_changed(before, after)))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--earlier")
    parser.add_argument("--answers", help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path[:0] = [args.answers or str(ROOT / "src"), str(ROOT), str(ROOT / "tests")]
    if args.answers:  # one version for each process
        print(json.dumps(answers()))
        return 0
    from ooxml_integrity import __version__

    versions = {"now": answers()}
    if args.earlier:
        versions["earlier"] = json.loads(subprocess.run(
            [sys.executable, __file__, "--answers", args.earlier], capture_output=True, text=True, check=True).stdout)
    lines: dict[str, dict[str, Counter]] = {}
    for name, found in versions.items():
        for line, changed in found:
            lines.setdefault(line, {}).setdefault(name, Counter())["ERROR" if changed else "WARN"] += 1
    result = {"environment": {"checker": f"{__version__} development checkout", "python": platform.python_version()},
              "seed": SEED, "texts": TEXTS, "lines": {k: lines[k] for k in sorted(lines)}}
    if args.earlier:
        result["changed"] = dict(sorted(Counter(
            f"{line} | {'ERROR' if was else 'WARN'} -> {'ERROR' if now else 'WARN'}"
            for (line, now), (_, was) in zip(versions["now"], versions["earlier"]) if now != was).items()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
