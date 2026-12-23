"""Write the synthetic files of this check.

    python evidence/docx-revision-places/word/cases.py NEW_DIRECTORY > CASES.json

Every file is corpus/base.docx with another header, second footnote or both
footnotes. The directory must not exist. See PROTOCOL.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from conftest import read_part, repack  # noqa: E402
from test_rewording_review_history import BOX, HEADER_RUN, deleted, ins, run, three  # noqa: E402

BASE = ROOT / "corpus/base.docx"
FOOTNOTES, HEADER = "word/footnotes.xml", "word/header1.xml"
FIRST, SECOND = run(" ECMA-376 Part 1, 5th edition, section 17.3.1."), run(" Measured across the reference corpus, Q2 2026.")


def places(first, second):
    return run("From ") + first + run(" to ") + second + run(" days")


def two(a, b, authors="AA"):
    return places(deleted(a, number=1, author=authors[0]), deleted(b, number=2, author=authors[1]))


TAX = run("Payment must include tax")
ALL = run("Payment must include ") + ins("all ", number=911, author="A")
TODAY = ins(" today", number=912, author="B")
OLD = deleted("previous version", number=908)

#: name -> (where, before, after, action, expected text before, expected text after)
PAIRS = {
    "shifted": ("header", two("12", "3"), two("1", "23"), "reject", "From 12 to 3 days", "From 1 to 23 days"),
    "swapped": ("header", two("12", "3", "AB"), places(deleted("3", number=2, author="B"), deleted("12", number=1, author="A")),
                "reject", "From 12 to 3 days", "From 3 to 12 days"),
    "moved": ("header", two("12", "3"), run("From to ") + deleted("12", number=1, author="A") + run(" ") + (
        deleted("3", number=2, author="A")) + run(" days"), "reject", "From 12 to 3 days", "From to 12 3 days"),
    "space": ("header", run("The goods are ") + deleted("now here") + run(" today"),
              run("The goods are ") + deleted("nowhere") + run(" today"), "reject",
              "The goods are now here today", "The goods are nowhere today"),
    "whole-insertions": ("header", three(run("service "), "", "AAA"), three("", run("is "), "AAA"), "accept",
                         "Net service fee due in May", "Net fee is due in May"),
    "touching-insertions": ("header", three("", run("is "), "AAA"), three("", run("is "), "AAA", ("Net f", "ee ", "due ")),
                            "reject", "is in May", "is in May"),
    "replacement-order": ("header", run("Due in ") + deleted("March") + ins("April", number=2) + run(" 2027"),
                          run("Due in ") + ins("April", number=2) + deleted("March") + run(" 2027"), "reject",
                          "Due in March 2027", "Due in March 2027"),
    "text-box": ("header", run("March") + BOX.format(run("Invoice")) + OLD, run("April") + BOX.format(run("Invoice")) + OLD,
                 "accept", "March", "April"),
    "mixed-notes": ("notes", (TAX, ALL + run("fees")), (TAX + TODAY, ALL + run("tax")), "accept",
                    "Payment must include tax | Payment must include all fees",
                    "Payment must include tax today | Payment must include all tax"),
}

#: The second round.
GOOD, VERY = deleted("good ", number=1, author="A"), deleted("very ", number=2, author="B")
SECOND_ROUND = {
    "neighbours": ("header", run("A ") + GOOD + VERY + run("offer"), run("A ") + VERY + GOOD + run("offer"), "reject",
                   "A good very offer", "A very good offer"),
    "space-before": ("header", run("The old") + deleted(" fees") + run(" are due"),
                     run("The old") + deleted("fees") + run(" are due"), "reject",
                     "The old fees are due", "The oldfees are due"),
    "space-after": ("header", run("The old ") + deleted("fees ") + run("are due"),
                    run("The old ") + deleted("fees") + run("are due"), "reject",
                    "The old fees are due", "The old feesare due"),
    "space-outside": ("header", run("The old") + deleted(" fees") + run(" are due"),
                      run("The old ") + deleted("fees") + run(" are due"), "reject",
                      "The old fees are due", "The old fees are due"),
}
PAIRS.update(SECOND_ROUND)


def write(directory: Path, name: str, side: str) -> Path:
    where, before, after, *_ = PAIRS[name]
    item = before if side == "before" else after
    path = directory / f"OOPlaces-{name}-{side}.docx"
    if where == "header":
        xml = read_part(BASE, HEADER)
        assert xml.count(HEADER_RUN) == 1
        return repack(BASE, path, {HEADER: xml.replace(HEADER_RUN, item).encode()})
    xml = read_part(BASE, FOOTNOTES)
    for old, new in zip((FIRST, SECOND), item):
        assert xml.count(old) == 1
        xml = xml.replace(old, new)
    return repack(BASE, path, {FOOTNOTES: xml.encode()})


def content_sha256(path: Path) -> str:
    """A digest of the parts. The file's own changes with the time in its ZIP entries."""
    digest = hashlib.sha256()
    with ZipFile(path) as package:
        for name in sorted(package.namelist()):
            digest.update(name.encode() + b"\0" + hashlib.sha256(package.read(name)).digest())
    return digest.hexdigest()


def main() -> int:
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True)
    out = {}
    for name, (where, _, _, action, *expected) in PAIRS.items():
        for side, text in zip(("before", "after"), expected):
            path = write(directory, name, side)
            out[path.name] = {"where": where, "action": action, "expected": text,
                              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                              "content_sha256": content_sha256(path)}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
