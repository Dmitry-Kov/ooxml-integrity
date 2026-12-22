"""Write the synthetic pairs of this check.

    python evidence/docx-list-marker-matching/word/cases.py NEW_DIRECTORY > CASES.json

Every file is corpus/base.docx with other list items and another numbering part.
The directory must not exist. See PROTOCOL.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_list_marker_resolution import BAD, GOOD, items, lists  # noqa: E402

BASE = ROOT / "corpus/base.docx"
#: What Word is expected to show for the two markers.
BULLET, TEXT = "\u2022", "&#8226;"

#: name -> ((lists, items) before, (lists, items) after, markers before, markers after, paragraphs FID019 counts)
PAIRS = {
    "inactive-only": (({2: [BAD, GOOD]}, items(2, "one", "two")), ({2: [BAD, BAD]}, items(2, "one", "two")),
                      [TEXT, TEXT], [TEXT, TEXT], 0),
    "switched": (({2: [GOOD, BAD]}, items(2, "one", "two")), ({2: [BAD, GOOD]}, items(2, "one", "two")),
                 [BULLET, BULLET], [TEXT, TEXT], 2),
    "repaired": (({2: [BAD, GOOD]}, items(2, "one", "two")), ({2: [GOOD, BAD]}, items(2, "one", "two")),
                 [TEXT, TEXT], [BULLET, BULLET], 0),
    "renumbered": (({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two")),
                   ({3: [GOOD], 2: [BAD]}, items(3, "one") + items(2, "two")),
                   [BULLET, TEXT], [BULLET, TEXT], 0),
    "renumbered-escaped": (({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two")),
                           ({3: [BAD], 2: [BAD]}, items(3, "one") + items(2, "two")),
                           [BULLET, TEXT], [TEXT, TEXT], 1),
    "items-added": (({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two")),
                    ({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "new", "two", "newer")),
                    [BULLET, TEXT], [BULLET, TEXT, TEXT, TEXT], 0),
    "items-added-escaped": (({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two")),
                            ({2: [BAD], 3: [BAD]}, items(2, "one", "new") + items(3, "two")),
                            [BULLET, TEXT], [TEXT, TEXT, TEXT], 2),
    "item-restyled": (({2: [GOOD], 3: [BAD]}, items(2, "one", "two") + items(3, "three")),
                      ({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two", "three")),
                      [BULLET, BULLET, TEXT], [BULLET, TEXT, TEXT], 1),
}


def write(directory: Path, name: str, side: str) -> Path:
    definitions, paragraphs = PAIRS[name][0 if side == "before" else 1]
    return lists(BASE, directory / f"OOMatching-{name}-{side}.docx", definitions, *paragraphs)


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
    for name, (_, _, *expected, _) in PAIRS.items():
        for side, markers in zip(("before", "after"), expected):
            path = write(directory, name, side)
            out[path.name] = {"expected": markers, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                              "content_sha256": content_sha256(path)}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
