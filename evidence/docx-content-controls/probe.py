"""Generate one synthetic document with matched runs, blocks, table rows and cells."""

from __future__ import annotations

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from lxml import etree

from ooxml_integrity import check
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAIN = "word/document.xml"
CASES = ("complete", "no-properties", "no-content", "empty-content", "neither")
PLACES = ("run", "block", "cell", "row")


def generate(path: Path) -> None:
    doc = Document()
    for i in range(len(CASES)):
        doc.add_paragraph(f"Run{i}Start ").add_run(f"Run{i}Text")
        doc.paragraphs[-1].add_run(f" Run{i}End")
        doc.add_paragraph(f"Block{i}Text")
        for kind in ("Cell", "Row"):
            table = doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = f"{kind}{i}Start"
            table.cell(0, 1).text = f"{kind}{i}Text"
            table.cell(1, 0).text = f"{kind}{i}End"
            table.cell(1, 1).text = "tail"
    doc.add_paragraph("End of controls")
    buf = BytesIO()
    doc.save(buf)
    parts = read_package(buf.getvalue())
    body = fromstring(parts[MAIN]).find(W + "body")
    blocks = list(body)
    for i, case in enumerate(CASES):
        run, block, cell, row = blocks[4 * i : 4 * i + 4]
        nodes = [
            run.findall(W + "r")[1],
            block,
            cell.find(W + "tr").findall(W + "tc")[1],
            row.find(W + "tr"),
        ]
        for j, node in enumerate(nodes):
            parent = node.getparent()
            sdt = etree.Element(W + "sdt")
            parent.replace(node, sdt)
            if case not in ("no-properties", "neither"):
                pr = etree.SubElement(sdt, W + "sdtPr")
                etree.SubElement(pr, W + "alias", {W + "val": f"{PLACES[j]}-{case}"})
                etree.SubElement(pr, W + "id", {W + "val": str(100 + 4 * i + j)})
            if case not in ("no-content", "neither"):
                inner = etree.SubElement(sdt, W + "sdtContent")
                if case != "empty-content":
                    inner.append(node)
    parts[MAIN] = etree.tostring(body.getroottree(), encoding="UTF-8", xml_declaration=True)
    with ZipFile(path, "x", ZIP_DEFLATED) as out:
        for name, raw in parts.items():
            out.writestr(name, raw)


def inspect(path: Path) -> None:
    root = fromstring(read_package(path)[MAIN])
    text = [node.text for node in root.iter(W + "t")]
    print("w:t", len(text), "sha256", hashlib.sha256(json.dumps(text).encode()).hexdigest())
    for tag in ("sdt", "sdtPr", "sdtContent", "tbl", "tr", "tc"):
        print(tag, sum(1 for _ in root.iter(W + tag)))
    for finding in check(path):
        print(finding.code, finding.severity.value, finding.where)
    print("index", "parent", "properties", "alias", "contents", "text", sep="\t")
    for index, node in enumerate(root.iter(W + "sdt"), 1):
        pr = node.find(W + "sdtPr")
        alias = node.find(W + "sdtPr/" + W + "alias")
        content = node.find(W + "sdtContent")
        children = "missing"
        if content is not None:
            children = ",".join(etree.QName(child).localname for child in content) or "empty"
        print(
            index,
            etree.QName(node.getparent()).localname,
            "yes" if pr is not None else "no",
            alias.get(W + "val") if alias is not None else "-",
            children,
            " ".join(t.text or "" for t in node.iter(W + "t")) or "-",
            sep="\t",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "inspect"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        generate(args.path)
    else:
        inspect(args.path)
