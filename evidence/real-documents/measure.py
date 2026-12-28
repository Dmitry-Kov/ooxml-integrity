"""Edit real documents in fixed ways and compare the gate with the protocol.

    python evidence/real-documents/measure.py DIRECTORY > results.json

DIRECTORY holds the files of sources.json. Each case makes one change at a place
chosen by a fixed rule, never by its result. PROTOCOL.md says what is expected.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import platform
import posixpath
import re
import sys
import tempfile
import time
import warnings
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ooxml_integrity import __version__, verify  # noqa: E402
from ooxml_integrity.anonymize import anonymize  # noqa: E402

NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{NS}}}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
REV = {W + "id": "990001", W + "author": "Editor", W + "date": "2026-12-28T10:00:00Z"}


class Doc:
    """A package with its main document parsed; `save` writes a changed copy."""

    def __init__(self, data: bytes):
        with ZipFile(io.BytesIO(data)) as z:
            self.parts = {n: z.read(n) for n in z.namelist()}
        rels = etree.fromstring(self.parts["_rels/.rels"])
        self.main = next(r.get("Target").lstrip("/") for r in rels
                         if r.get("Type").endswith("/officeDocument"))
        folder, name = posixpath.split(self.main)
        self.folder, self.rels = folder, f"{folder}/_rels/{name}.rels"
        self.root = etree.fromstring(self.parts[self.main])
        self.body = self.root.find(W + "body")

    def related(self, kind: str) -> list[tuple[str, str]]:
        return [(r.get("Id"), posixpath.normpath(posixpath.join(self.folder, r.get("Target"))))
                for r in etree.fromstring(self.parts[self.rels]) if r.get("Type").endswith("/" + kind)]

    def save(self, **parts: bytes) -> bytes:
        out = io.BytesIO()
        with ZipFile(out, "w", ZIP_DEFLATED) as z:
            for name, data in {**self.parts, self.main: etree.tostring(self.root), **parts}.items():
                z.writestr(name, data)
        return out.getvalue()


def text(node) -> str:
    return "".join(t.text or "" for t in node.iter(W + "t"))


def third(items: list):
    """The item a third of the way in: inside the text, not on the cover page."""
    return items[len(items) // 3] if items else None


def plain(doc: Doc, shortest: int) -> list:
    """Body paragraphs of running text that hold nothing but runs."""
    return [p for p in doc.body.iterchildren(W + "p") if len(text(p)) >= shortest
            and all(e.tag in (W + "pPr", W + "r", W + "proofErr") for e in p)
            and next(p.iter(W + "sectPr", W + "drawing", W + "pict", W + "fldChar", W + "footnoteReference"), None) is None]


def word_run(p, length: int = 5):
    """The first run of `p` with one text and a word of some length."""
    for r in p.iterchildren(W + "r"):
        t = [e for e in r if e.tag != W + "rPr"]
        if len(t) == 1 and t[0].tag == W + "t" and (m := re.search(rf"\b[A-Za-z]{{{length},}}\b", t[0].text or "")):
            return r, t[0], m
    return None


def reword(root, shortest: int = 1) -> bool:
    for p in root.iter(W + "p"):
        if len(text(p).split()) >= shortest and (found := word_run(p, 4)):
            _, t, m = found
            t.text = t.text[:m.start()] + "Changedword" + t.text[m.end():]
            return True
    return False


# --- edits someone asked for ---------------------------------------------------------

def one_word(doc: Doc):
    p = third([p for p in plain(doc, 60) if word_run(p)])
    if p is None:
        return None
    _, t, m = word_run(p)
    t.text = t.text[:m.start()] + "changed" + t.text[m.end():]
    return doc.save()


def one_word_tracked(doc: Doc):
    p = third([p for p in plain(doc, 60) if word_run(p)])
    if p is None:
        return None
    r, t, m = word_run(p)
    before, word, after = t.text[:m.start()], m[0], t.text[m.end():]

    def run(value, tag="t"):
        new = copy.deepcopy(r)
        e = new.find(W + "t")
        e.tag, e.text = W + tag, value
        e.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        return new
    deleted, inserted = etree.Element(W + "del", REV), etree.Element(W + "ins", {**REV, W + "id": "990002"})
    deleted.append(run(word, "delText"))
    inserted.append(run("changed"))
    at = p.index(r)
    p[at:at + 1] = [*([run(before)] if before else []), deleted, inserted, *([run(after)] if after else [])]
    return doc.save()


def paragraph_added(doc: Doc):
    p = third(plain(doc, 60))
    if p is None:
        return None
    new = copy.deepcopy(p)
    runs = new.findall(W + "r")
    for r in runs[1:]:
        new.remove(r)
    for e in [e for e in runs[0] if e.tag != W + "rPr"]:
        runs[0].remove(e)
    etree.SubElement(runs[0], W + "t").text = "A sentence that was added on request."
    p.addnext(new)
    return doc.save()


def heading_reworded(doc: Doc):
    for p in doc.body.iterchildren(W + "p"):
        style = p.find(f"{W}pPr/{W}pStyle")
        if style is not None and "eading" in style.get(W + "val") and word_run(p, 4):
            return doc.save() if reword(p) else None
    return None


def control_filled(doc: Doc):
    for sdt in doc.root.iter(W + "sdt"):
        if sdt.find(f"{W}sdtPr/{W}text") is not None and (t := next(sdt.iter(W + "t"), None)) is not None:
            t.text = "Example Organisation"
            return doc.save()
    return None


def header_reworded(doc: Doc):
    for kind in ("header", "footer"):
        for _, part in doc.related(kind):
            root = etree.fromstring(doc.parts[part])
            if reword(root, 4):
                return doc.save(**{part: etree.tostring(root)})
    return None


def saved_by_python_docx(doc: Doc):
    from docx import Document
    out = io.BytesIO()
    Document(io.BytesIO(doc.save())).save(out)
    return out.getvalue()


# --- losses nobody asked for -----------------------------------------------------------

def without(tag: str, unwrap: str | None = None):
    def case(doc: Doc):
        node = third([n for n in doc.body.iter(W + tag) if not any(
            a.tag.endswith("}Fallback") for a in n.iterancestors())])
        if node is None:
            return None
        parent, at = node.getparent(), node.getparent().index(node)
        content = node if unwrap == "" else node.find(W + unwrap) if unwrap else ()
        parent[at:at + 1] = list(content if content is not None else ())
        return doc.save()
    return case


def bookmark_of_a_field(doc: Doc):
    names = re.findall(r"\b(?:PAGEREF|REF)\s+(\w+)", "".join(e.text or "" for e in doc.root.iter(W + "instrText")))
    for name in names:
        starts = [b for b in doc.root.iter(W + "bookmarkStart") if b.get(W + "name") == name]
        if len(starts) == 1:
            ident = starts[0].get(W + "id")
            for b in [*starts, *(e for e in doc.root.iter(W + "bookmarkEnd") if e.get(W + "id") == ident)]:
                b.getparent().remove(b)
            return doc.save()
    return None


def header_dropped(doc: Doc):
    targets = dict(doc.related("header"))
    for ref in list(doc.root.iter(W + "headerReference")):
        part = targets.get(ref.get(RID))
        if part and text(etree.fromstring(doc.parts[part])).strip():
            ref.getparent().remove(ref)
            return doc.save()
    return None


def list_definition(doc: Doc):
    used = next((n.get(W + "val") for n in doc.body.iter(W + "numId") if n.get(W + "val") != "0"), None)
    for _, part in doc.related("numbering"):
        root = etree.fromstring(doc.parts[part])
        for num in root.findall(W + "num"):
            if num.get(W + "numId") == used:
                root.remove(num)
                return doc.save(**{part: etree.tostring(root)})
    return None


def clause_dropped(doc: Doc):
    p = third(plain(doc, 200))
    if p is None:
        return None
    p.getparent().remove(p)
    return doc.save()


REQUESTED = {"one word": one_word, "one word, tracked": one_word_tracked, "paragraph added": paragraph_added,
             "heading reworded": heading_reworded, "text control filled": control_filled,
             "header or footer reworded": header_reworded, "opened and saved by python-docx": saved_by_python_docx}
LOSSES = {"footnote reference": without("footnoteReference"), "content control unwrapped": without("sdt", "sdtContent"),
          "picture": without("drawing"), "table": without("tbl"), "hyperlink unwrapped": without("hyperlink", ""),
          "bookmark a field points at": bookmark_of_a_field, "header of a section": header_dropped,
          "list definition": list_definition, "clause of 200 characters or more": clause_dropped}


def look(source: Path, edited: bytes, scratch: Path) -> dict:
    path = scratch / "edited.docx"
    path.write_bytes(edited)
    started = time.process_time()
    report = verify(path, against=source, introduced=True, fail_on="error", coverage=False)
    seconds = time.process_time() - started
    found = [f"{f.code} {f.severity.value}" for f in report.findings if f.severity.value != "info"]
    return {"error": any(f.endswith("error") for f in found), "warn": bool(found),
            "findings": sorted(set(found)), "info": sorted({f.code for f in report.findings if f.severity.value == "info"}),
            "seconds": round(seconds, 2)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    warnings.simplefilter("ignore")
    rows = []
    for path in sorted(p for p in args.directory.iterdir() if p.suffix.lower() in (".docx", ".dotx")):
        data = path.read_bytes()
        doc = Doc(data)
        alone = verify(path, fail_on="error", coverage=False)
        row = {"file": path.name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
               "paragraphs": sum(1 for _ in doc.root.iter(W + "p")), "characters": len(text(doc.body)),
               "by itself": sorted({f"{f.code} {f.severity.value}" for f in alone.findings if f.severity.value != "info"}),
               "requested": {}, "losses": {}}
        with tempfile.TemporaryDirectory() as scratch:
            for group, cases in (("requested", REQUESTED), ("losses", LOSSES)):
                for name, make in cases.items():
                    try:
                        edited = make(Doc(data))
                    except Exception as e:  # python-docx refuses a template, for one
                        row[group][name] = {"not made": type(e).__name__}
                        continue
                    if edited is not None:
                        row[group][name] = look(path, edited, Path(scratch))
            try:
                report = anonymize([path], Path(scratch) / "copy")
                row["anonymize"] = {"passed": report.passed, "findings reproduced": report.reproduced,
                                    "reports": sorted({leak["where"] for leak in report.leaks})}
            except ValueError as e:
                row["anonymize"] = {"refused": str(e).replace(str(path.parent), "")[:200]}
        rows.append(row)
    summary = {}
    for group, cases in (("requested", REQUESTED), ("losses", LOSSES)):
        for name in cases:
            made = [r[group][name] for r in rows if "error" in r[group].get(name, {})]
            summary[f"{group}: {name}"] = {"documents": len(made), "error": sum(m["error"] for m in made),
                                           "warn or error": sum(m["warn"] for m in made)}
    print(json.dumps({"checker": __version__, "python": platform.python_version(), "summary": summary,
                      "documents": rows}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
