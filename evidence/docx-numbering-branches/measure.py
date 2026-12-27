"""Measure NUM001-NUM004 on public documents, as they are and with list parts in branches.

    python evidence/docx-numbering-branches/measure.py CORPORA > NEW_PATH.json

Prints JSON. Counts the structural findings of every public Word file. Then puts
each kind of element that defines or names a list into both branches of
mc:AlternateContent, one kind at a time. Word reads such a file like the original
(see word/), so the NUM findings must be the same.
"""
from __future__ import annotations

from collections import Counter
import copy
import hashlib
import io
import json
from pathlib import Path
import platform
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src")]
from ooxml_integrity import __version__, check  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402
from ooxml_integrity.xmlutil import fromstring  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
NUMBERING, STYLES = "word/numbering.xml", "word/styles.xml"
#: kind -> (parts, elements)
KINDS = {
    "num": ("numbering", ("num",)), "abstractNum": ("numbering", ("abstractNum",)),
    "abstractNumId": ("numbering", ("abstractNumId",)), "lvl": ("numbering", ("lvl",)),
    "lvlOverride": ("numbering", ("lvlOverride",)), "styleLink": ("numbering", ("styleLink", "numStyleLink")),
    "numPr of the text": ("document", ("numPr",)), "numId and ilvl of the text": ("document", ("numId", "ilvl")),
    "numPr of styles": ("styles", ("numPr",)),
}


def _findings(source) -> list[tuple[str, str]]:
    return sorted((f.code, f.message) for f in check(source) if f.code.startswith("NUM"))


def _in_branches(root, tags) -> int:
    nodes = [node for node in root.iter(*(W + tag for tag in tags))]
    for node in nodes:
        group = etree.Element(MC + "AlternateContent", nsmap={"mc": MC[1:-1], "w14": W14})
        choice = etree.SubElement(group, MC + "Choice", Requires="w14")
        fallback = etree.SubElement(group, MC + "Fallback")
        group.tail, node.tail = node.tail, None
        node.getparent().replace(node, group)
        fallback.append(copy.deepcopy(node))
        choice.append(node)
    return len(nodes)


def _written(parts: dict[str, bytes], names, data: bytes, part: str, root) -> bytes:
    out = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info.filename, etree.tostring(root) if info.filename == part else source.read(info))
    return out.getvalue()


def main() -> int:
    root = Path(sys.argv[1])
    codes, counts, changed = Counter(), Counter(), []
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()
                       and p.suffix.lower() in (".docx", ".docm", ".dotx", ".dotm")):
        findings = [f.as_dict() for f in check(path)]
        codes.update(f["code"] for f in findings)
        name = path.relative_to(root).as_posix()
        digest.update(json.dumps([name, findings], sort_keys=True, ensure_ascii=False).encode())
        counts["files"] += 1
        data = path.read_bytes()
        try:
            package = LoadedPackage.open(data)
        except Exception:
            continue
        if package.trees.get(NUMBERING) is None or package.is_deck:
            continue
        original = _findings(data)
        counts["files with a numbering part"] += 1
        for kind, (where, tags) in KINDS.items():
            part = {"numbering": NUMBERING, "styles": STYLES}.get(where, package.main)
            if package.trees.get(part) is None:
                continue
            tree = fromstring(package.parts[part])
            if not _in_branches(tree, tags):
                continue
            counts[f"{kind}: files"] += 1
            if _findings(_written(package.parts, package.names, data, part, tree)) != original:
                counts[f"{kind}: other NUM findings"] += 1
                changed.append(f"{name}: {kind}")
    print(json.dumps({
        "environment": {"checker": f"{__version__} development checkout", "python": platform.python_version(),
                        "lxml": etree.__version__},
        "structural_findings": {"total": sum(codes.values()), "sha256": digest.hexdigest(),
                                "codes": dict(sorted(codes.items()))},
        "branches": dict(sorted(counts.items())), "changed": changed[:20]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
