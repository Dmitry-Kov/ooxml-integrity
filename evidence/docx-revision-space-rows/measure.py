#!/usr/bin/env python3
"""Every short text with pending spaces, and sentences from contracts, after an edit whose history is known.

A text is a row of parts between two words that stay: words, ordinary spaces, spaces that
one author inserted or deleted, and words of the same author. Every letter occurs once, so
there is no doubt which part is which. The other words are kept or all replaced, one of the
spaces that stand alone is taken out or none, and one more change is made.

- A space that is gone has to be an ERROR when two words touch where it stood, for a reader
  who accepts all or who rejects all. The one exception is a text whose other spaces could
  hold it as well: those files are counted apart.
- An edit that takes no pending space has to be a WARN when no reader finds two old words
  joined, or parted, that were not.

The sentences get another form of one word, or another word, with every pending space in its
place, or with one of them taken out. Or a sum, a bracket or a sentence is typed beside a
pending phrase, which keeps its own space there or loses it.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import json
from pathlib import Path
import platform
import re
import sys
from typing import NamedTuple

LONGEST = 5
KINDS = ("ins", "del")
LETTERS = [chr(code) for code in range(0x100, 0x240)]
WORDS = ["".join(LETTERS[n:n + 3]) for n in range(0, 300, 3)]
CONTRACT = (
    "The Supplier shall deliver the <printed >manuals[ and spare parts] to the office< in Riga>.",
    "Please pay the[ total] amount< due> within[ ]thirty< business> days of the invoice.",
    "Either party may [also ]terminate this agreement< at will> by written[ ]notice.",
    "All< paper> records are kept for seven[ full] years [and ]then destroyed.",
    "The <annual >fee is payable[ ]in advance on the first< working> day of the quarter.",
    "Both parties keep the deposit< of 500 euros>, the[ yearly] rent< in advance> and the keys< and cards>.",
    "The[ total] price is fixed. The[ final] invoice names the<\u20ac 50 >fee and the <net >weight.",
    "Sign the contract< twice>, return one copy< by post> and send the invoice[ ]to the seller< at once>.",
)
TYPED = ("\u20ac 20", "(in ink)", "Note this.", "\u00a7 4")
FORMS = {"ending": lambda word: word + "s", "prefix": lambda word: "re" + word, "a letter less": lambda word: word[:-1],
         "another word": lambda word: "budget"}


class Part(NamedTuple):
    name: str
    kind: str  # w a word, s an ordinary space, g a pending space, p a pending word, "" a pending space that is gone
    text: str


def seen(parts, revision, rejecting):
    """What one reader sees: [(part, whether whitespace stands before it)]"""
    out, apart = [], False
    for part in parts:
        if part.kind in ("w", "s") or part.kind and (revision == "del") is rejecting:
            if part.kind in "sg":
                apart = True
            else:
                out.append((part.name, apart))
                apart = False
    return out


def touch(parts):
    """Whether two words touch where a pending space was taken out. Who sees that space sees
    the other pending parts as well."""
    where = next(n for n, part in enumerate(parts) if not part.kind)
    return not {parts[where - 1].kind, parts[where + 1].kind} & {"s", "g"}


def misread(before, after, revision):
    """Whether a reader finds two old words joined or parted that were not, or a new word that touches one."""
    for rejecting in (False, True):
        old, new = (seen(parts, revision, rejecting) for parts in (before, after))
        place = {name: n for n, (name, _) in enumerate(old)}
        last, gaps = None, []
        for name, apart in new:
            gaps.append(apart)
            if name not in place:
                continue
            if last is not None:
                was = any(old[n][1] for n in range(place[last] + 1, place[name] + 1))
                if len(gaps) == 1 and was != gaps[0] or len(gaps) > 1 and not all((gaps[0], gaps[-1])):
                    return True
            last, gaps = name, []
        if not all(gaps):
            return True
    return False


def places(parts):
    """The pending whitespace: [(width, whether a pending word stands beside it)]"""
    out, row, left = [], [], "w"
    for part in (*parts, Part("", "w", "")):
        if part.kind in ("g", "s", ""):
            row.append(part)
            continue
        width = sum(len(space.text) for space in row if space.kind == "g")
        if width:
            out.append([width, "p" in (left, part.kind)])
        row, left = [], part.kind
    return out


def fits(old, new):
    """Whether what is left can hold every space, in the same order: one alone in a place can be
    narrower, several need all their whitespace."""
    if not old:
        return True
    if not new:
        return False
    return fits(old, new[1:]) or any(
        (count == 1 and new[0][1] is old[0][1] or sum(width for width, _ in old[:count]) <= new[0][0]) and
        fits(old[count:], new[1:]) for count in range(1, len(old) + 1))


def changes(parts):
    """(what is done as well, the parts after it)"""
    yield "nothing else", parts
    for n, part in enumerate(parts):
        if part.kind == "w" and 0 < n < len(parts) - 1:
            yield "a word is taken out", [*parts[:n], *parts[n + 1:]]
        if part.kind == "g" and len(part.text) > 1:
            yield "a wide space is divided", [*parts[:n], part._replace(text=" "), Part("typed", "w", WORDS[90]),
                                              part._replace(name="rest", text=part.text[1:]), *parts[n + 1:]]
        if n:
            for left, right in product(("", " "), repeat=2):
                typed = [Part("before", "s", " ")] * bool(left) + [Part("typed", "w", WORDS[90])] + [Part("behind", "s", " ")] * bool(right)
                yield "a word is typed", [*parts[:n], *typed, *parts[n:]]


def short_texts(revision, ask):
    out = Counter()
    for length in range(1, LONGEST + 1):
        for shape in product("wsgGp", repeat=length):
            row = "".join(shape)
            if not re.search("[gG]", row) or re.search("^w|w$|ww|ss|pp|[gG]{2}", row):
                continue
            inner = [Part(str(n), sign.lower(), {"s": " ", "g": " ", "G": "  "}.get(sign, WORDS[n])) for n, sign in enumerate(shape)]
            before = [Part("first", "w", WORDS[98]), *inner, Part("last", "w", WORDS[99])]
            # A space stands alone when no pending word is next to it, or behind an ordinary space.
            alone = [n for n, part in enumerate(before) if part.kind == "g" and "p" not in (
                before[n - 1 - (before[n - 1].kind == "s")].kind, before[n + 1 + (before[n + 1].kind == "s")].kind)]
            texts = [before]
            if "w" in row:
                texts.append([part._replace(text=WORDS[30 + n]) if part.kind == "w" and 0 < n <= length else part
                              for n, part in enumerate(before)])
            for text in texts:
                for gone in (None, *alone):
                    left = [part._replace(kind="", text="") if n == gone else part for n, part in enumerate(text)]
                    for what, after in changes(left):
                        if after == before:
                            continue
                        if gone is None:
                            if misread(before, after, revision):
                                continue
                            sort = "no pending space is gone"
                        elif not touch(after):
                            continue
                        else:
                            sort = "one is gone, and the others could hold it" if fits(places(before), places(after)) else "one is gone"
                        error = ask([(part.kind in "gp" and part.kind, part.text) for part in before],
                                    [(part.kind in "gp" and part.kind, part.text) for part in after], revision)
                        out[f"{sort} | {what}", "ERROR" if error else "WARN"] += 1
    return out


def sentences(ask):
    out = Counter()
    for line in CONTRACT:
        pieces = [(piece[0] if piece[0] in "[<" else "", piece.strip("[]<>")) for piece in re.findall(r"\[[^]]*\]|<[^>]*>|[^[<]+", line)]
        spaces = [(n, side) for n, (kind, text) in enumerate(pieces) if kind for side in ("left", "right")
                  if (text[0] if side == "left" else text[-1]) == " " and (side == "left" or text.strip())]
        for n, (kind, text) in enumerate(pieces):
            for match in () if kind else re.finditer(r"[a-z]{4,}", text):
                for form, change in FORMS.items():
                    for gone in (None, *spaces):
                        after = list(pieces)
                        after[n] = "", text[:match.start()] + change(match[0]) + text[match.end():]
                        if gone is not None:
                            sort, held = after[gone[0]]
                            after[gone[0]] = sort, held[1:] if gone[1] == "left" else held[:-1]
                        error = ask(pieces, after, None)
                        out[f"{'one pending space is gone' if gone else 'every pending space is there'} | {form}",
                            "ERROR" if error else "WARN"] += 1
        for n, side in spaces:
            kind, text = pieces[n]
            beside = n - 1 if side == "left" else n + 1
            if not (0 <= beside < len(pieces)) or pieces[beside][0] or pieces[beside][1][-1 if side == "left" else 0].isspace():
                continue  # an ordinary space stands there as well
            word = re.search(r"\w+$", pieces[beside][1]) if side == "left" else None
            sorts = [("typed beside a deletion", typed) for typed in TYPED if kind == "<"]
            sorts += [("the word before it is typed again", f"{word[0]} seller agrees. {word[0]}")] if word and kind == "[" else []
            for sort, typed in sorts:
                for gone in (False, True):
                    after = list(pieces)
                    if side == "left":
                        after[beside] = "", pieces[beside][1] + f" {typed}" if kind == "<" else pieces[beside][1][:word.start()] + typed
                    else:
                        after[beside] = "", f"{typed} " + pieces[beside][1]
                    after[n] = kind, (text[1:] if side == "left" else text[:-1]) if gone else text
                    out[f"{'one pending space is gone' if gone else 'every pending space is there'} | {sort}",
                        "ERROR" if ask(pieces, after, None) else "WARN"] += 1
    return out


def measure(source, part):
    sys.path.insert(0, source)
    from ooxml_integrity import fidelity, revision_borders

    holders = {kind: frozenset({(fidelity.W + kind, "A", "2026-12-01T00:00:00Z")}) for kind in KINDS}
    holders.update({"[": holders["ins"], "<": holders["del"]})

    def text(pieces, revision):
        return revision_borders.read(((char, (holders[revision or kind] if kind else frozenset())) for kind, string in pieces
                                      for char in string), mark=fidelity._MARK, accepting=fidelity._accepting)

    def ask(before, after, revision):
        return revision_borders.changed(text(before, revision), text(after, revision), mark=fidelity._MARK,
                                        accepting=fidelity._accepting, rejecting=fidelity._rejecting)

    found = sentences(ask) if part == "sentences" else short_texts(part, ask)
    lines: dict = {}
    for (line, answer), count in sorted(found.items()):
        lines.setdefault(line, {})[answer] = count
    return part, lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    args = parser.parse_args()
    parts = (*KINDS, "sentences")
    with ProcessPoolExecutor(3) as pool:
        lines = dict(pool.map(measure, [args.source] * len(parts), parts))
    print(json.dumps({"python": platform.python_version(), "longest": LONGEST, "lines": lines}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
