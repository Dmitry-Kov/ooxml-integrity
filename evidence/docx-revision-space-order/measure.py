"""Measure FID005-FID007 where several pending spaces stand in a row of new words.

    python evidence/docx-revision-space-order/measure.py [--earlier SRC] > NEW_PATH.json

Prints JSON. First every row of two to four spaces that are one to three wide, with each
word between them replaced or not, and with one space gone or none. Then random rows of
two to six spaces with ordinary spaces beside some: most words are replaced, and in some
rows a word between two spaces is taken out, one space is narrower, or both. --earlier
names the src directory of another version, for its answers to the same texts.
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
SEED, TEXTS = 194101, 16_000
WORDS = ("item entry product service period unit category name file option account invoice contract vendor client report "
         "number change record section payment notice market region branch office letter manager order price update review "
         "budget season quarter supply demand growth margin partner agency tenant landlord deposit premium renewal").split()


def rows():
    """(line, before, after, whether a space is gone); a text is (string, kind or "") pieces"""
    for kind, size in itertools.product(("ins", "del"), (2, 3, 4)):
        words = [[f"{name}{n}" for n in "abcde"[:size + 1]] for name in ("old", "new")]
        for widths in itertools.product((1, 2, 3), repeat=size):
            def text(some, gone=None):
                out = [(some[0], "")]
                for n, width in enumerate(widths):
                    out += [(" " * width, f"{kind}A")] * (n != gone) + [(some[n + 1], "")]
                return [*out, (" at the end", "")]

            before = text(words[0])
            for replaced in itertools.product((0, 1), repeat=size + 1):
                if any(replaced):
                    now = [words[new][n] for n, new in enumerate(replaced)]
                    for gone in (None, *range(size)):
                        yield f"{size} spaces, every row", before, text(now, gone), gone is not None


def random_rows():
    rng = random.Random(SEED)
    for _ in range(TEXTS):
        size, pool = rng.randint(2, 6), rng.sample(WORDS, 20)
        words = [pool.pop() for _ in range(size + 1)]
        kinds = [rng.choice(("ins", "ins", "ins", "del")) + rng.choice("AAAAB") for _ in range(size)]
        if rng.random() < 0.6:
            kinds = kinds[:1] * size
        widths = [rng.choice((1, 1, 2, 3)) for _ in range(size)]
        beside = [rng.choice(("", "", "", "before", "behind")) for _ in range(size)]

        def text(some, sizes, gone=None, split=False):
            out = [(some[0], "")]
            for n, width in enumerate(sizes):
                parts = [" ", " " * (width - 1)] if split and width > 1 else [" " * width]
                held = [(part, kinds[n]) for part in parts] if n != gone else []
                out += [(" ", "")] * (beside[n] == "before") + held + [(" ", "")] * (beside[n] == "behind")
                out += [(some[n + 1], "")] * bool(some[n + 1])
            return [*out, (" at the end", "")]

        before, now, sizes, what = text(words, widths), [pool.pop() if rng.random() < 0.75 else w for w in words], [*widths], []
        if size > 2 and rng.random() < 0.3:
            now[rng.randrange(1, size)] = ""
            what.append("a word between two is taken out")
        n = rng.randrange(size)
        if sizes[n] > 1 and rng.random() < 0.3:
            sizes[n] -= 1
            what.append("one is narrower")
        gone = rng.randrange(size) if rng.random() < 0.5 else None
        yield f"random, {' and '.join(what) or 'words replaced'}", before, text(now, sizes, gone, rng.random() < 0.3), gone is not None


def answers() -> list[tuple[str, bool, bool]]:
    from ooxml_integrity import fidelity, revision_borders

    def read(pieces):
        return revision_borders.read(
            ((character, frozenset({(fidelity.W + kind[:3], kind[3:], "2026-12-01T00:00:00Z")}) if kind else frozenset())
             for string, kind in pieces for character in string), mark=fidelity._MARK, accepting=fidelity._accepting)

    return [(line, gone, revision_borders.changed(read(before), read(after), mark=fidelity._MARK, accepting=fidelity._accepting,
                                                   rejecting=fidelity._rejecting))
            for line, before, after, gone in itertools.chain(rows(), random_rows())]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--earlier")
    parser.add_argument("--answers", help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, args.answers or str(ROOT / "src"))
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
        for line, gone, changed in found:
            counts = lines.setdefault(f"{line} | {'one is gone' if gone else 'all are there'}", {})
            counts.setdefault(name, Counter())["ERROR" if changed else "WARN"] += 1
    result = {"environment": {"checker": f"{__version__} development checkout", "python": platform.python_version()},
              "seed": SEED, "lines": lines}
    if args.earlier:
        result["changed"] = dict(sorted(Counter(
            f"{line} | {'one is gone' if gone else 'all are there'} | {'ERROR' if was else 'WARN'} -> {'ERROR' if now else 'WARN'}"
            for (line, gone, now), (*_, was) in zip(versions["now"], versions["earlier"]) if now != was).items()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
