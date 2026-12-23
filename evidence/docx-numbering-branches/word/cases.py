"""Write the synthetic files of this check.

    python evidence/docx-numbering-branches/word/cases.py NEW_DIRECTORY > CASES.json

Every file is corpus/base.docx with one list item and another numbering part, in
which one element stands in mc:AlternateContent. The directory must not exist.
See PROTOCOL.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_numbering_ids import (  # noqa: E402
    HOUSE, LINK, LINKED, WHOLE, _abstract, _both, _branches, _document, _house, _level, _num, _override)

BASE = ROOT / "corpus/base.docx"
ITEM = "Invoices are payable within 30 days."
STYLED = _abstract("1", link=LINK) + _abstract("3", "0", link=HOUSE) + _num("2", "1") + _num("4", "3")
TARGET = '<w:abstractNumId w:val="1"/>'
TWICE = _abstract("1", "0") + _num("2", "1") + _num("02", "1")


def _inside(definitions: str, part: str, wrap=_both) -> str:
    if definitions.count(part) != 1:
        raise ValueError(part)
    return definitions.replace(part, wrap(part))


def _nothing(part: str) -> str:
    """Branches of which Word reads an empty one, and skips the one with the part."""
    return _branches("", part)


#: name -> (numbering definitions, arguments of _document, whether Word should show the marker)
CASES = {
    "plain": (WHOLE, {}, True),
    "target": (_inside(WHOLE, TARGET), {}, True),
    "level": (_inside(WHOLE, _level("0")), {}, True),
    "num": (_inside(WHOLE, _num("2", "1", _override("3"))), {}, True),
    "abstract": (_inside(WHOLE, _abstract("1", "0")), {}, True),
    "override": (_inside(WHOLE, _override("3")), {"level": "3"}, True),
    "level-of-override": (_inside(WHOLE, _level("3")), {"level": "3"}, True),
    "style-use": (_inside(LINKED, LINK), {}, True),
    "style-link": (_inside(LINKED, HOUSE), {}, True),
    "list-style": (STYLED, {"style": _house("4").replace('<w:numId w:val="4"/>', _both('<w:numId w:val="4"/>'))}, True),
    "twice": (TWICE, {}, True),
    "twice-target": (_inside(TWICE, _num("02", "1"), lambda _: _num("02", "1").replace(TARGET, _both(TARGET))), {}, True),
    "target-skipped": (_inside(WHOLE, TARGET, _nothing), {}, False),
    "level-skipped": (_inside(WHOLE, _level("0"), _nothing), {}, False),
    "num-skipped": (_inside(WHOLE, _num("2", "1", _override("3")), _nothing), {}, False),
    "abstract-skipped": (_inside(WHOLE, _abstract("1", "0"), _nothing), {}, False),
    "override-skipped": (_inside(WHOLE, _override("3"), _nothing), {"level": "3"}, False),
}


def write(directory: Path, name: str) -> Path:
    definitions, use, _ = CASES[name]
    return _document(BASE, directory / f"OOBranches-{name}.docx", definitions, **use)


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
    for name, (_, _, shown) in CASES.items():
        path = write(directory, name)
        out[path.name] = {"expected": {ITEM: "-" if shown else ""},
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "content_sha256": content_sha256(path)}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
