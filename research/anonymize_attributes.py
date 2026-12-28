#!/usr/bin/env python3
"""Look at anonymized copies without the anonymizer's own rules.

`copies` anonymizes every DOCX of the public corpora (research/realworld_scan.py)
and compares each copy with its original: the same parts, elements and
attributes, except for the attributes that are meant to be taken out. It also
counts the originals that hold those attributes and what is inside them.

`schemas` puts two marker words into every string attribute that a directory of
OOXML schemas defines (not in this repository), anonymizes one document that
has them all, and lists the attributes whose words are still there: reported
by the leak scan, or silently.

    python research/anonymize_attributes.py copies [--corpora ~/ooxml-corpora] --output FILE
    python research/anonymize_attributes.py schemas --schemas DIR --output FILE

--source names another checkout's src/ directory, to compare versions.
"""
from __future__ import annotations

import argparse
import base64
import collections
import io
import json
import multiprocessing
import random
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
TAKEN_OUT = re.compile(
    r"^(gfxdata|equationxml|hash|salt|hashValue|saltValue|algorithmName|spinCount|crypt\w+|algId\w+)$")
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)


def local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def run(source: Path, out: Path, seed: str):
    from ooxml_integrity.anonymize import anonymize  # of the checkout --source names
    return anonymize([source], out, rng=random.Random(seed))


def elements(data: bytes) -> list | None:
    try:
        return [e for e in etree.fromstring(data, PARSER).iter() if isinstance(e.tag, str)]
    except etree.XMLSyntaxError:
        return None


# --- copies ---------------------------------------------------------------------------

def inside(value: str) -> set[str]:
    """What a shape's encoded copy (o:gfxdata) holds besides its geometry."""
    try:
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(value))) as z:
            names = z.namelist()
            text = "".join(z.read(n).decode("utf-8", "replace") for n in names if n.endswith(".xml"))
    except (ValueError, zipfile.BadZipFile):
        return {"unreadable"}
    found = {kind for kind, part in (("workbook", "embeddings/"), ("picture", "media/"),
                                     ("chart", "charts/chart")) if any(part in n for n in names)}
    return found | ({"alternative text"} if re.search(r'\bdescr="[^"]', text) else set())


def compare(task: tuple[str, str]) -> dict:
    root, name = task
    row: dict = {"id": name}
    with tempfile.TemporaryDirectory() as scratch:
        try:
            report = run(Path(root, name), Path(scratch), name)
        except Exception as e:  # what anonymize refuses or cannot read
            return {**row, "not anonymized": type(e).__name__}
        with zipfile.ZipFile(Path(root, name)) as a, zipfile.ZipFile(report.outputs[0]) as b:
            names = a.namelist()
            held, gone = set(), collections.Counter()
            changed = [] if names == b.namelist() else ["part names"]
            if any(n.lower().endswith(".svg") for n in names):
                held.add("SVG picture")
            for part in dict.fromkeys(names):
                if not part.lower().endswith((".xml", ".rels", ".vml")):
                    continue
                before, after = elements(a.read(part)), elements(b.read(part))
                if before is None or after is None or len(before) != len(after):
                    if (before is None) != (after is None) or before is not None:
                        changed.append(f"{part}: elements")
                    continue
                for old, new in zip(before, after):
                    if local(old.tag) == "signatureline":
                        held.add("signature line")
                    for key, value in old.attrib.items():
                        if local(key) == "gfxdata":
                            held |= {"shape copy"} | {f"shape copy with {k}" for k in inside(value)}
                    if len(old.attrib) != len(new.attrib):
                        lost = [local(k) for k in old.attrib if k not in new.attrib]
                        gone.update(lost)
                        if not all(TAKEN_OUT.match(k) for k in lost):
                            changed.append(f"{part}: attributes of {local(old.tag)}")
    if gone["hash"] or gone["hashValue"]:
        held.add("protection password")
    return {**row, "reproduced": report.reproduced, "leak reports": len(report.leaks),
            "raw text parts": bool(report.files[0].lexical), "holds": sorted(held),
            "taken out": dict(gone), "other changes": changed}


def copies(args) -> dict:
    root = args.corpora.expanduser().resolve()
    tasks = [(str(root), str(p.relative_to(root))) for p in sorted(root.rglob("*.docx"))]
    with multiprocessing.Pool(args.processes, sys.path.insert, (0, sys.path[0])) as pool:
        rows = sorted(pool.imap_unordered(compare, tasks, 8), key=lambda r: r["id"])
    done = [r for r in rows if "not anonymized" not in r]
    taken: collections.Counter = collections.Counter()
    for r in done:
        taken.update(r["taken out"])
    summary = {
        "documents": len(rows), "anonymized": len(done),
        "findings reproduced": sum(r["reproduced"] for r in done),
        "with leak reports": sum(bool(r["leak reports"]) for r in done),
        "with leak reports and no raw-text part":
            sum(bool(r["leak reports"]) and not r["raw text parts"] for r in done),
        "with other changes of structure": sum(bool(r["other changes"]) for r in done),
        "originals that hold": dict(sorted(collections.Counter(
            k for r in done for k in r["holds"]).items())),
        "attributes taken out": dict(sorted(taken.items())),
    }
    return {"summary": summary, "documents": [
        r for r in rows if r.get("holds") or r.get("other changes") or r.get("leak reports")]}


# --- schemas ---------------------------------------------------------------------------

XSD = "{http://www.w3.org/2001/XMLSchema}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
STRINGS = ("string", "base64Binary", "anyURI", "token", "normalizedString", "NCName", "ID",
           "anySimpleType")


class Schemas:
    """The (element, attribute) pairs of a directory of schemas whose value is
    a string that is neither an enumeration nor a pattern."""

    def __init__(self, directory: Path):
        self.named: dict = {}
        self.roots = []
        for path in sorted(directory.rglob("*.xsd")):
            # the schemas of the other formats, and an older copy of the package's
            if path.name in ("sml.xsd", "pml.xsd", "xml.xsd") or "ecma" in path.parts:
                continue
            root = etree.parse(str(path), PARSER).getroot()
            self.roots.append(root)
            for node in root:
                self.named[local(str(node.tag)), root.get("targetNamespace"), node.get("name")] = node

    def look_up(self, kind: str, node, name: str):
        prefix, _, tail = name.rpartition(":")
        root = node.getroottree().getroot()
        return self.named.get((kind, node.nsmap.get(prefix or None) or root.get("targetNamespace"), tail))

    def is_string(self, node, name: str | None) -> bool:
        if name is None:
            return True
        prefix, _, tail = name.rpartition(":")
        if node.nsmap.get(prefix or None) == XSD.strip("{}"):
            return tail in STRINGS
        simple = self.look_up("simpleType", node, name)
        if simple is None:
            return True
        if next(simple.iter(XSD + "enumeration", XSD + "pattern", XSD + "union"), None) is not None:
            return False
        base = simple.find(XSD + "restriction")
        return base is None or self.is_string(base, base.get("base"))

    def attributes(self, node, seen: tuple = ()):
        root = node.getroottree().getroot()
        for attribute in node.iter(XSD + "attribute"):
            if attribute.get("ref"):
                target = self.look_up("attribute", attribute, attribute.get("ref"))
                if target is not None and self.is_string(target, target.get("type")):
                    space = target.getroottree().getroot().get("targetNamespace")
                    yield "{%s}%s" % (space, target.get("name"))
            elif self.is_string(attribute, attribute.get("type")):
                form = attribute.get("form") or root.get("attributeFormDefault")
                yield ("{%s}%s" % (root.get("targetNamespace"), attribute.get("name"))
                       if form == "qualified" else attribute.get("name"))
        for kind, tag, key in (("attributeGroup", "attributeGroup", "ref"),
                               ("complexType", "extension", "base")):
            for use in node.iter(XSD + tag):
                target = self.look_up(kind, use, use.get(key)) if use.get(key) else None
                if target is not None and target not in seen:
                    yield from self.attributes(target, (*seen, target))

    def pairs(self) -> list[tuple[str, str]]:
        out = set()
        for root in self.roots:
            for element in root.iter(XSD + "element"):
                kind = element.find(XSD + "complexType")
                if kind is None and element.get("type"):
                    kind = self.look_up("complexType", element, element.get("type"))
                if element.get("name") and kind is not None:
                    tag = "{%s}%s" % (root.get("targetNamespace"), element.get("name"))
                    out |= {(tag, name) for name in self.attributes(kind)}
        # a data binding path must be XPath, or the run is refused
        return sorted(p for p in out if local(p[0]) != "dataBinding")


def marker(i: int) -> str:
    letters = "".join(chr(97 + i // 26 ** k % 26) for k in range(4))
    return f"Zq{letters}x"


def schemas(args) -> dict:
    sys.path.insert(1, str(ROOT / "tests"))
    from test_anonymize import package
    pairs = Schemas(args.schemas.expanduser()).pairs()
    body = etree.Element(W + "body")
    marks = {}
    for i, (tag, name) in enumerate(pairs):
        word = marker(i)
        marks[word] = (tag, name)
        node = etree.SubElement(etree.SubElement(body, W + "p"), tag)
        node.set(name, f"{word} {word[::-1]}")
    with tempfile.TemporaryDirectory() as scratch:
        source = package(Path(scratch, "a.docx"), "".join(
            etree.tostring(p, encoding="unicode") for p in body))
        report = run(source, Path(scratch, "out"), "schemas")
        copy = zipfile.ZipFile(report.outputs[0]).read("word/document.xml").decode()
    reported = {leak["where"].split(" ")[0] for leak in report.leaks}
    kept = [v for word, v in marks.items() if word in copy]
    silent = [v for v in kept if f"{local(v[0])}/@{local(v[1])}" not in reported]
    where = collections.defaultdict(list)
    for tag, name in silent:
        where[local(name)].append(local(tag))
    return {"summary": {"string attributes": len(pairs), "replaced or taken out": len(pairs) - len(kept),
                        "kept and reported": len(kept) - len(silent), "kept silently": len(silent)},
            "kept silently": {k: sorted(v) for k, v in sorted(where.items())}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("copies", "schemas"))
    parser.add_argument("--corpora", type=Path, default=Path.home() / "ooxml-corpora")
    parser.add_argument("--schemas", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.what == "schemas" and args.schemas is None:
        parser.error("schemas needs --schemas")
    sys.path.insert(0, str(args.source.resolve()))
    from ooxml_integrity import __version__
    result = {"checker": f"ooxml-integrity {__version__}",
              **(copies if args.what == "copies" else schemas)(args)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
