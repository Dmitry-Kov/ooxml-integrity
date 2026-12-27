"""Collect which namespaces Word knows from files and readings it made.

    python evidence/word-choice-namespaces/collect.py SAVED_DIRECTORY READINGS > NEW_PATH.json

SAVED_DIRECTORY holds documents Word saved. Every namespace declared in their
parts under word/ is one Word writes itself. READINGS is a directory with
choice-uris.json, word-round3.json and pairs/uri-NN/before.docx: one document per
namespace, whose two list items have a valid list in mc:Choice and a list that
does not exist in mc:Fallback. Word shows the bullets if it reads the choice, and
makes up "1." and "2." if it reads the fallback.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ooxml_integrity.archive import read_package  # noqa: E402
from ooxml_integrity.xmlutil import ALTERNATE_CONTENT, fromstring  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def digest(parts: dict[str, bytes]) -> str:
    """Of the unpacked parts. The file's own changes with the time in its ZIP entries."""
    out = hashlib.sha256()
    for name in sorted(parts):
        out.update(name.encode() + b"\0" + hashlib.sha256(parts[name]).digest())
    return out.hexdigest()


def written(directory: Path) -> dict:
    found, files = None, sorted(directory.glob("*.docx"))
    for path in files:
        names = {uri for name, data in read_package(path).items()
                 if name.startswith("word/") and name.endswith(".xml")
                 for node in fromstring(data).iter() if isinstance(node.tag, str) for uri in node.nsmap.values()}
        found = names if found is None else found & names
    return {"files": len(files), "in_every_file": sorted(found or ())}


def read(directory: Path) -> dict:
    uris = json.loads((directory / "choice-uris.json").read_text(encoding="utf-8"))
    shown = json.loads((directory / "word-round3.json").read_text(encoding="utf-8"))
    out = {}
    for n, uri in enumerate(uris):
        name = f"uri-{n:02d}/before"
        path = directory / "pairs" / f"{name}.docx"
        parts, seen = read_package(path), shown[name]
        if hashlib.sha256(path.read_bytes()).hexdigest() != seen["sha256"]:
            raise ValueError(f"{name} is not the document Word read")
        groups = list(fromstring(parts["word/document.xml"]).iter(ALTERNATE_CONTENT))
        for group in groups:
            choice, fallback = group
            if choice.nsmap[choice.get("Requires")] != uri:
                raise ValueError(f"{name} asks for another namespace")
            if [next(b.iter(W + "numId")).get(W + "val") for b in (choice, fallback)] != ["2", "99"]:
                raise ValueError(f"{name} has other lists")
        markers = [marker for marker, _ in seen["items"]]
        branch = {("\uf0b7", "\uf0b7"): "choice", ("1.", "2."): "fallback"}[tuple(markers)]
        out[uri] = {"branch": branch, "shown": markers, "content_sha256": digest(parts), "word": seen["version"],
                    "public_documents_mc_choice": uris[uri]}
    return out


def main() -> int:
    saved, readings = map(Path, sys.argv[1:])
    print(json.dumps({"read": read(readings), "written": written(saved)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
