"""Break a list in one branch of mc:AlternateContent in public documents.

    python evidence/docx-numbering-namespaces/measure.py CORPORA [--source SRC] > NEW_PATH.json

Prints JSON. Every w:numPr of the text goes into both branches of an
mc:AlternateContent, and one branch gets a list that does not exist. The choice
requires the word processing shapes of 2010, which Word reads, or a namespace of
2008, which it skips (../word-choice-namespaces). NUM002 is right when Word reads
the broken branch. Also counts the structural findings and the list references in
coverage of every public Word file. --source names the src directory of another
version of the checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import copy
import hashlib
import io
import json
from pathlib import Path
import platform
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
NAMESPACES = {"http://schemas.microsoft.com/office/word/2010/wordprocessingShape": "choice",
              "http://schemas.microsoft.com/office/word/2008/6/28/wordprocessingShape": "fallback",
              "http://schemas.microsoft.com/office/mac/drawingml/2008/main": "fallback"}
MISSING = "987654"


def _written(data: bytes, part: str, root) -> bytes:
    out = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info.filename, etree.tostring(root) if info.filename == part else source.read(info))
    return out.getvalue()


def _break(root, namespace: str, broken: str) -> int:
    nodes = [node for node in root.iter(W + "numPr") if node.find(W + "numId") is not None
             and node.find(W + "numId").get(W + "val", "").strip("+0")]
    for node in nodes:
        # lxml drops a second declaration of a namespace, so use the one there is.
        prefix = next((p for p, uri in node.nsmap.items() if p and uri == namespace), "x")
        group = etree.Element(MC + "AlternateContent", nsmap={"mc": MC[1:-1], prefix: namespace})
        branches = {"choice": etree.SubElement(group, MC + "Choice", Requires=prefix),
                    "fallback": etree.SubElement(group, MC + "Fallback")}
        group.tail, node.tail = node.tail, None
        node.getparent().replace(node, group)
        for name, branch in branches.items():
            item = copy.deepcopy(node)
            branch.append(item)
            if name == broken:
                item.find(W + "numId").set(W + "val", MISSING)
    return len(nodes)


def one(source: str, root: str, path: str) -> dict:
    if source not in sys.path:
        sys.path.insert(0, source)
    from ooxml_integrity import check, coverage_for
    from ooxml_integrity.package import LoadedPackage
    from ooxml_integrity.xmlutil import fromstring

    data = (Path(root) / path).read_bytes()
    findings = check(data)
    row: dict = {"findings": [f.as_dict() for f in findings], "references": None, "branches": {}}
    row["references"] = next((i.count for i in coverage_for(data, list(findings)).items if i.id == "docx.numbering"), None)
    try:
        package = LoadedPackage.open(data)
        xml = package.parts[package.main]
    except Exception:
        return row
    if b"numPr" not in xml or package.main != "word/document.xml":
        return row
    before = Counter(f.code for f in findings)["NUM002"]
    for namespace, read in NAMESPACES.items():
        for broken in ("choice", "fallback"):
            tree = fromstring(xml)
            total = _break(tree, namespace, broken)
            if not total:
                return row
            messages = [f.message for f in check(_written(data, package.main, tree)) if f.code == "NUM002"]
            named = sum(MISSING in message for message in messages)
            right = named > 0 if broken == read else named == 0 and len(messages) == before
            row["branches"][f"{read} is read, {broken} is broken"] = row["branches"].get(
                f"{read} is read, {broken} is broken", True) and right
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpora", type=Path)
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[2] / "src"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    paths = [p.relative_to(args.corpora).as_posix() for p in sorted(args.corpora.rglob("*"))
             if p.is_file() and p.suffix.lower() in (".docx", ".docm", ".dotx", ".dotm")]
    outcomes: Counter = Counter()
    digest, codes, references, files = hashlib.sha256(), Counter(), {}, 0
    with ProcessPoolExecutor(args.workers) as pool:
        for path, row in zip(paths, pool.map(one, [args.source] * len(paths), [str(args.corpora)] * len(paths),
                                             paths, chunksize=16)):
            digest.update((path + json.dumps(row["findings"], sort_keys=True, ensure_ascii=False)).encode())
            codes.update(f["code"] for f in row["findings"])
            if row["references"]:
                references[path] = row["references"]
            files += bool(row["branches"])
            for name, right in row["branches"].items():
                outcomes[f"{name}: {'right' if right else 'WRONG'}"] += 1
    print(json.dumps({"python": platform.python_version(), "files": len(paths), "findings": sum(codes.values()),
                      "findings_sha256": digest.hexdigest(), "files_with_a_broken_branch": files,
                      "outcomes": dict(sorted(outcomes.items())),
                      "coverage_references": {"files": len(references), "total": sum(references.values())}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
