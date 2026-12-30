"""Break lists that only a style numbers, and make edits that leave them whole.

    python evidence/docx-style-lists/measure.py --corpora DIR --real DIR [--src SRC] > results.json

PROTOCOL.md says what each count may be. --corpora holds the public documents,
--real the files of evidence/real-documents/sources.json. --src takes another
version of the package.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import importlib.util
import io
import json
import multiprocessing
from pathlib import Path
import platform
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
SRC = sys.argv[sys.argv.index("--src") + 1] if "--src" in sys.argv else str(ROOT / "src")
sys.path[:0] = [SRC, str(ROOT)]
from ooxml_integrity import __version__, check, compare  # noqa: E402
from ooxml_integrity import list_markers as lists  # noqa: E402
from ooxml_integrity.paragraphs import paragraph_text  # noqa: E402

spec = importlib.util.spec_from_file_location("real_documents", ROOT / "evidence/real-documents/measure.py")
assert spec and spec.loader
real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)
W, etree = real.W, real.etree
VAL = W + "val"


class Listed(real.Doc):
    """A document with its lists: `items` are the paragraphs with text that show a
    marker only a style gives them, as (paragraph, list, level, style)."""

    def __init__(self, data: bytes):
        super().__init__(data)
        self.names = {k: next((name for _, name in self.related(k) if name in self.parts), None)
                      for k in ("numbering", "styles")}
        self.numbering, self.styles = (etree.fromstring(self.parts[n]) if n else None for n in self.names.values())
        self.reader = lists._Numbering(etree.Element(W + "numbering") if self.numbering is None
                                       else self.numbering, self.styles)
        self.items, self.other = [], []
        for p in self.body.iter(W + "p"):
            if not real.text(p).strip() or not lists.word_reads(p):
                continue
            properties = lists._find(p, "pPr")
            level, (number, index) = self.reader.shown(p)
            own = lists._use(properties).number
            if own is None and level is not None and level.marker:
                self.items.append((p, number, index, lists._value(properties, "pStyle")))
            elif level is None or not level.marker:
                self.other.append(lists._value(properties, "pStyle"))

    def packed(self) -> bytes:
        trees = {self.names["numbering"]: self.numbering, self.names["styles"]: self.styles}
        return self.save(**{n: etree.tostring(t) for n, t in trees.items() if n})

    def one(self):
        """The item a third of the way through that has a style of its own."""
        return real.third([i for i in self.items if i[3] is not None])

    def plain_style(self) -> str | None:
        """The style without a list that most other paragraphs use."""
        free = [name for name, style in self.reader.styles.items() if style.get(W + "type") == "paragraph"
                and self.reader._style_use(name).number in (None, "0")]
        used = Counter(s for s in self.other if s in free)
        return used.most_common(1)[0][0] if used else free[0] if free else None


def style_node(paragraph):
    return paragraph.find(W + "pPr").find(W + "pStyle")


def nodes(root, tag: str) -> list:
    return [] if root is None else list(root.iter(W + tag))


def new_paragraph(after, text: str, properties=None):
    p = etree.Element(W + "p")
    if properties is not None:
        p.append(copy.deepcopy(properties))
    etree.SubElement(etree.SubElement(p, W + "r"), W + "t").text = text
    after.addnext(p)
    return p


def add_word(p) -> None:
    t = next(t for t in p.iter(W + "t") if (t.text or "").strip())
    t.text = "Promptly " + t.text


# --- edits that lose no list ---------------------------------------------------------

def reworded(d):
    add_word(d.one()[0])


def removed(d):
    p = d.one()[0]
    p.getparent().remove(p)


def followed(d):
    p = d.one()[0]
    new_paragraph(p, "A new item someone asked for", p.find(W + "pPr"))


def reworded_and_followed(d):
    p = d.one()[0]
    add_word(p)
    new_paragraph(p, "A plain sentence below the item")


def swapped(d):
    p = d.one()[0]
    follower = p.getnext()
    if follower is None or follower.tag != W + "p":
        return False
    follower.addnext(p)


def renumbered(d):
    for root in (d.root, d.styles, d.numbering):
        for node in nodes(root, "numId"):
            if lists._number(node.get(VAL)) not in (None, "0"):
                node.set(VAL, str(int(node.get(VAL)) + 100))
    for node in nodes(d.numbering, "num"):
        node.set(W + "numId", str(int(node.get(W + "numId")) + 100))


def own_lists(d):
    for p, number, index, _ in d.items:
        properties = p.find(W + "pPr")
        if properties is None:
            properties = etree.Element(W + "pPr")
            p.insert(0, properties)
        for old in properties.findall(W + "numPr"):
            properties.remove(old)
        named = etree.Element(W + "numPr")
        etree.SubElement(named, W + "ilvl").set(VAL, index)
        etree.SubElement(named, W + "numId").set(VAL, number)
        properties.insert(1 if properties.find(W + "pStyle") is not None else 0, named)
    forgotten(d)


def renamed(d):
    old = d.one()[3]
    for root in (d.root, d.styles, d.numbering):
        for tag in ("pStyle", "basedOn", "next", "link"):
            for node in nodes(root, tag):
                if node.get(VAL) == old:
                    node.set(VAL, "Renamed1")
    for node in nodes(d.styles, "style"):
        if node.get(W + "styleId") == old:
            node.set(W + "styleId", "Renamed1")


def restyled_tracked(d):
    p, target = d.one()[0], d.plain_style()
    if target is None:
        return False
    properties = p.find(W + "pPr")
    before = etree.Element(W + "pPr")
    before.extend(copy.deepcopy(e) for e in properties if e.tag not in (W + "rPr", W + "sectPr", W + "pPrChange"))
    change = etree.SubElement(properties, W + "pPrChange", real.REV)
    change.append(before)
    style_node(p).set(VAL, target)


# --- edits that lose one -------------------------------------------------------------

def busiest(d) -> str:
    return Counter(number for _, number, _, _ in d.items).most_common(1)[0][0]


def definition_gone(d):
    number = busiest(d)
    for node in nodes(d.numbering, "num"):
        if lists._number(node.get(W + "numId")) == number:
            node.getparent().remove(node)


def abstract_gone(d):
    target = d.reader.lists[busiest(d)].abstract
    for node in nodes(d.numbering, "abstractNum"):
        if lists._number(node.get(W + "abstractNumId")) == target:
            node.getparent().remove(node)


def part_unrelated(d):
    rels = etree.fromstring(d.parts[d.rels])
    for r in list(rels):
        if r.get("Type").endswith("/numbering"):
            rels.remove(r)
    d.parts[d.rels] = etree.tostring(rels)


def forgotten(d):
    for node in nodes(d.styles, "numPr"):
        node.getparent().remove(node)


def restyled(d):
    if d.plain_style() is None:
        return False
    style_node(d.one()[0]).set(VAL, d.plain_style())


def list_zero(d):
    properties = d.one()[0].find(W + "pPr")
    named = etree.Element(W + "numPr")
    etree.SubElement(named, W + "numId").set(VAL, "0")
    for old in properties.findall(W + "numPr"):
        properties.remove(old)
    style_node(d.one()[0]).addnext(named)


def restyled_and_reworded(d):
    if restyled(d) is False:
        return False
    add_word(d.one()[0])


def another_list(d):
    number = busiest(d)
    others = [n for n, found in d.reader.lists.items()
              if n != number and found.levels and found.abstract != d.reader.lists[number].abstract]
    if not others:
        return False
    for node in nodes(d.styles, "numId"):
        if lists._number(node.get(VAL)) == number:
            node.set(VAL, others[0])


HARMLESS = (reworded, removed, followed, reworded_and_followed, swapped, renumbered, own_lists, renamed, restyled_tracked)
ONE_ITEM = (restyled, list_zero, restyled_and_reworded)
DEFINITION = {definition_gone: "NUM002", abstract_gone: "NUM003", part_unrelated: "NUM001"}


def rules(findings) -> list:
    """The findings of the two rules."""
    return sorted([f.code, f.severity.value, f.extra.get("item", {}).get("style") or "", f.extra.get("item", {}).get("lost", [])]
                  for f in findings if f.code == "FID020" or f.code in DEFINITION.values() and "item" in f.extra)


def document(path: str) -> dict:
    warnings.simplefilter("ignore")
    try:
        data = Path(path).read_bytes()
        d = Listed(data)
        whole = check(data)
        compare(data, data)
    except Exception as e:
        return {"skipped": type(e).__name__}
    row: dict = {"items": len(d.items), "check": rules(whole)}
    try:
        from docx import Document
        out = io.BytesIO()
        Document(io.BytesIO(data)).save(out)
        row["saved"] = rules(compare(data, out.getvalue())) + rules(check(out.getvalue()))
    except Exception:
        pass
    if not d.items:
        return row
    row["edits"] = {}
    for make in (*HARMLESS, *DEFINITION, forgotten, *ONE_ITEM, another_list):
        d = Listed(data)
        needs_one = make in HARMLESS and make not in (renumbered, own_lists) or make in ONE_ITEM
        if needs_one and d.one() is None:
            continue
        item, items = d.one(), len(d.items)
        if make(d) is False:
            continue
        edited = d.packed()
        checked, compared = check(edited), compare(data, edited)
        found = rules(checked) + rules(compared)
        row["edits"][make.__name__] = {
            "found": found, "items": items,
            "loud": any(f.severity.value != "info" for f in (*checked, *compared))}
        if make in ONE_ITEM:
            lost = [text for *_, texts in found for text in texts]
            row["edits"][make.__name__]["names the item"] = lost == [paragraph_text(item[0], "current")]
    return row


def saved_outputs() -> dict:
    from research.anonymize_eval import pairs
    out: Counter = Counter()
    named: list = []
    refused: list = []
    for group, ident, source, edited in pairs():
        source, edited = (x if isinstance(x, bytes) else Path(x).read_bytes() for x in (source, edited))
        out[group] += 1
        found = [r for r in rules(check(edited)) if r not in rules(check(source))]
        try:
            found += rules(compare(source, edited))
        except (ValueError, real.etree.XMLSyntaxError) as e:  # FID000 for the gate
            refused.append([group, ident, str(e)])
        if found:
            named.append([group, ident, found])
    return {"pairs": dict(out), "not compared": refused, "with a finding": named}


def documents(directory: Path) -> dict:
    paths = sorted(str(p) for p in directory.rglob("*") if p.suffix.lower() in (".docx", ".docm", ".dotx"))
    with multiprocessing.Pool(3) as pool:
        rows = dict(zip(paths, pool.imap(document, paths, chunksize=6)))
    read = {Path(p).name: r for p, r in rows.items() if "skipped" not in r}
    kept = [(Path(p).name, r["edits"]) for p, r in rows.items() if r.get("edits")]
    edits: dict = {}
    for make in (*HARMLESS, *DEFINITION, forgotten, *ONE_ITEM, another_list):
        cases = [(name, made[make.__name__]) for name, made in kept if make.__name__ in made]
        row: dict = {"files": len(cases), "any finding above info": sum(c["loud"] for _, c in cases),
                     "found": sum(bool(c["found"]) for _, c in cases)}
        if make in DEFINITION:
            row["found"] = sum(any(f[:2] == [DEFINITION[make], "error"] for f in c["found"]) for _, c in cases)
        if make is forgotten:
            row["every item counted"] = sum(sum(len(f[3]) for f in c["found"]) == c["items"] for _, c in cases)
        if make in ONE_ITEM:
            row["names the item and no other"] = sum(bool(c["names the item"]) for _, c in cases)
        wanted = make not in HARMLESS and make is not another_list
        row["to look at"] = [name for name, c in cases if bool(c["found"]) != wanted
                             or make in ONE_ITEM and not c["names the item"]
                             or make is forgotten and sum(len(f[3]) for f in c["found"]) != c["items"]][:20]
        edits[make.__name__] = row
    return {"files": len(rows), "read": sum("skipped" not in r for r in rows.values()),
            "with such a list": len(kept), "items": sum(r.get("items", 0) for r in rows.values()),
            "check finds a list of a style undefined": [n for n, r in read.items() if r["check"]],
            "saved by python-docx": sum("saved" in r for r in rows.values()),
            "saved by python-docx, with a finding": [n for n, r in read.items() if r.get("saved")],
            "edits": edits}


def speed(directory: Path) -> dict:
    path = max(directory.glob("*.docx"), key=lambda p: len(real.Doc(p.read_bytes()).parts["word/document.xml"]))
    data, times = path.read_bytes(), []
    for _ in range(7):
        started = time.process_time()
        compare(data, data)
        times.append(time.process_time() - started)
    return {"document": path.name, "seconds, best of 7": round(min(times), 3)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path)
    parser.add_argument("--real", type=Path)
    parser.add_argument("--src")
    args = parser.parse_args()
    out: dict = {"checker": __version__, "python": platform.python_version(), "saved outputs": saved_outputs()}
    if args.corpora:
        out["public documents"] = documents(args.corpora.expanduser())
    if args.real:
        out["real documents"] = documents(args.real)
        out["speed"] = speed(args.real)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
