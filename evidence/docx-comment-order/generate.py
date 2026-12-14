"""Create synthetic DOCX copies for the comment order check."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from lxml import etree

from ooxml_integrity.archive import read_package
from ooxml_integrity.repack import repack
from ooxml_integrity.xmlutil import fromstring

SOURCE = Path(__file__).resolve().parents[2] / "examples" / "docx-review" / "source.docx"
DOC = "word/document.xml"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CASES = ("range", "point", "end-start-ref", "end-ref-start", "swap", "early-reference")


def generate(out: Path) -> None:
    out.mkdir(exist_ok=True, parents=True)
    original = read_package(SOURCE)
    for case in CASES:
        tree = fromstring(original[DOC])
        start = tree.find(".//" + W + "commentRangeStart")
        end = tree.find(".//" + W + "commentRangeEnd")
        ref = tree.find(".//" + W + "commentReference").getparent()
        if case == "point":
            end.addprevious(start)
        elif case == "end-start-ref":
            end.addnext(start)
        elif case == "end-ref-start":
            ref.addnext(start)
        elif case == "swap":
            # Exchange the two boundaries around the same unchanged words.
            text = start.getnext()
            start.addprevious(end)
            text.addnext(start)
        elif case == "early-reference":
            start.addprevious(ref)
        path = out / f"oi-lab-{case}.docx"
        with path.open("xb") as f:
            repack(SOURCE, f, {DOC: etree.tostring(tree, encoding="UTF-8", xml_declaration=True)})
        parts = read_package(path)
        if (parts.keys() != original.keys()
                or any(parts[p] != original[p] for p in parts if p != DOC)
                or list(fromstring(parts[DOC]).itertext()) != list(fromstring(original[DOC]).itertext())):
            raise RuntimeError(f"Unexpected change in {case}")
        print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name, sep="  ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    generate(parser.parse_args().directory)
