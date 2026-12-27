"""Measure FID005-FID007 and FID018 after visible text and pending revisions are read apart.

    python evidence/docx-rewording-history/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Repeats the measurements of ../docx-story-rewording with this
checkout's checker. With --corpora it also replaces one character in every
pending insertion and deletion of the headers, footers and notes of the public
documents, and makes three changes that keep each revision.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import re
import sys

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from ooxml_integrity import __version__, compare  # noqa: E402
from ooxml_integrity.archive import DEFAULT_ARCHIVE_LIMITS  # noqa: E402
from ooxml_integrity.fidelity import W, _effective_story_references, _snapshot  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402
from ooxml_integrity.xmlutil import alternative_branch, fromstring  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "story_rewording", ROOT / "evidence/docx-story-rewording/measure.py")
earlier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(earlier)

CODES = ("FID005", "FID006", "FID007", "FID008", "FID010", "FID018")
INSERTED = ("ins", "moveTo")
DELETED = ("del", "moveFrom")


def _parts(package: LoadedPackage) -> list[str]:
    snapshot = _snapshot(package, DEFAULT_ARCHIVE_LIMITS)
    stories = _effective_story_references(package.parts, package.split_tree(package.main)[0],
                                          main=package.main, names=set(package.names))
    notes = [snapshot.body_locations.get(p, p) for p in ("word/footnotes.xml", "word/endnotes.xml")]
    return [p for p in dict.fromkeys([part for _, _, part in stories] + notes) if p in package.parts]


def _pending(root):
    """(kind, text element) for each text element inside a pending revision."""
    for node in root.iter(W + "t", W + "delText"):
        if alternative_branch(node) or not re.search(r"[^\W_]", node.text or ""):
            continue
        tags = {a.tag for a in node.iterancestors()}
        if any(W + tag in tags for tag in DELETED):
            yield "deletion", node
        elif any(W + tag in tags for tag in INSERTED):
            yield "insertion", node


def _split(node) -> None:
    """Cut the run of a text element in two after its first character."""
    run = node.getparent()
    second = copy.deepcopy(run)
    run.addnext(second)
    at = run.index(node)
    twin = second[at]
    # A tab or a note mark in the same run must not appear twice.
    for extra in [c for c in second[:at] if c.tag != W + "rPr"] + run[at + 1:]:
        extra.getparent().remove(extra)
    node.text, twin.text = node.text[:1], node.text[1:]
    for element in (node, twin):
        element.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _outcome(data: bytes, part: str, root) -> str:
    found = {f"{f.code} {f.severity.value}" for f in compare(data, earlier._written(data, part, root))
             if f.code in CODES}
    return ", ".join(sorted(found)) or "none"


def pending(root: Path):
    seen, counts, files = set(), Counter(), []
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() == ".docx" and p.is_file()):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            package = LoadedPackage.open(data)
            parts = _parts(package)
        except Exception:
            continue
        found = False
        for part in parts:
            total = len(list(_pending(package.trees[part])))
            for index in range(total):
                found = True
                for edit in ("one character replaced", "run split", "revisions renumbered", "rewritten"):
                    tree = fromstring(package.parts[part])
                    kind, node = list(_pending(tree))[index]
                    if edit == "one character replaced":
                        at = re.search(r"[^\W_]", node.text).start()
                        new = "X" if node.text[at] != "X" else "Y"
                        node.text = node.text[:at] + new + node.text[at + 1:]
                    elif edit == "run split":
                        _split(node)
                    elif edit == "revisions renumbered":
                        for n, element in enumerate(tree.iter(*(W + t for t in INSERTED + DELETED)), 9000):
                            element.set(W + "id", str(n))
                    counts[f"{kind}: {edit}: {_outcome(data, part, tree)}"] += 1
        if found:
            files.append({"path": path.relative_to(root).as_posix(), "sha256": digest})
    return {"files": files, "outcomes": dict(sorted(counts.items()))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path,
                        help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "review_history": earlier.benchmark(), "labelled_corpus": earlier.labelled()}
    if args.corpora:
        result["public_corpora"] = earlier.public(args.corpora)
        result["public_pending_revisions"] = pending(args.corpora)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
