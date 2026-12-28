"""Measure the comparison on saved captures and on public documents.

    python evidence/docx-quiet-passes/measure.py [--corpora DIR] [--source SRC] > NEW_PATH.json

Prints JSON. Replays the review-history captures at both thresholds. With
--corpora, compares every public DOCX with itself, with a python-docx
open-and-save copy, with one word changed in a header or footer, with its
tracked moves accepted and rejected, and with one section's header shown in
every section. --source names another checkout's src/ directory.
"""
from __future__ import annotations

import argparse
from collections import Counter
import io
import json
import multiprocessing
from pathlib import Path
import posixpath
import re
import sys
import warnings
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
DOC, RELS = "word/document.xml", "word/_rels/document.xml.rels"


def rewrite(parts: dict[str, bytes], edits: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
        for name, data in {**parts, **edits}.items():
            z.writestr(name, data)
    return buffer.getvalue()


def resolved_move(document: bytes, accept: bool) -> bytes | None:
    """The document with its tracked moves accepted or rejected."""
    root = etree.fromstring(document)
    if root.find(f".//{W}moveFromRangeStart") is None:
        return None
    gone, stays = ("moveFrom", "moveTo") if accept else ("moveTo", "moveFrom")
    for side in ("moveFrom", "moveTo"):
        for mark in ("RangeStart", "RangeEnd"):
            for node in list(root.iter(W + side + mark)):
                node.getparent().remove(node)
    for node in list(root.iter(W + gone)):
        if node.getparent() is not None:
            node.getparent().remove(node)
    for node in list(root.iter(W + stays)):
        parent, at = node.getparent(), node.getparent().index(node)
        parent[at:at + 1] = list(node)
    return etree.tostring(root)


def reworded_story(parts: dict[str, bytes]) -> dict[str, bytes] | None:
    """One word of the first header or footer with three words changed."""
    for name in sorted(parts):
        if not re.fullmatch(r"word/(header|footer)\d*\.xml", name):
            continue
        root = etree.fromstring(parts[name])
        for node in root.iter(W + "t"):
            words = re.findall(r"[^\W\d_]{4,}", node.text or "")
            if len((node.text or "").split()) >= 3 and words:
                node.text = node.text.replace(words[0], "Changedword", 1)
                return {name: etree.tostring(root)}
    return None


def one_header_everywhere(parts: dict[str, bytes]) -> bytes | None:
    """Every section shows the default header of the first one, when another
    section had a header with other text."""
    root = etree.fromstring(parts[DOC])
    target = {r.get("Id"): posixpath.normpath(posixpath.join("word", r.get("Target") or ""))
              for r in etree.fromstring(parts.get(RELS, b"<x/>"))}
    references = [r for r in root.iter(W + "headerReference") if r.get(W + "type", "default") == "default"]

    def text(reference):
        part = parts.get(target.get(reference.get(RID), ""))
        return "" if part is None else " ".join("".join(etree.fromstring(part).itertext(W + "t")).split())
    texts = [text(r) for r in references]
    if not texts or not texts[0] or not {t for t in texts if t} - {texts[0]}:
        return None
    for reference in references:
        reference.set(RID, references[0].get(RID))
    return etree.tostring(root)


def measure(path: str) -> dict:
    from docx import Document
    from ooxml_integrity import compare
    warnings.simplefilter("ignore")
    data = Path(path).read_bytes()

    def codes(edited: bytes) -> list[str]:
        return sorted({f"{f.code} {f.severity.value}" for f in compare(data, edited)
                       if f.severity.value != "info"})
    try:
        with ZipFile(io.BytesIO(data)) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        out = {"itself": codes(data)}
        cases = {"moves accepted": resolved_move(parts[DOC], True),
                 "moves rejected": resolved_move(parts[DOC], False),
                 "one header in every section": one_header_everywhere(parts)}
        for name, document in cases.items():
            if document is not None:
                out[name] = codes(rewrite(parts, {DOC: document}))
        story = reworded_story(parts)
        if story:
            out["a word changed in a header or footer"] = codes(rewrite(parts, story))
    except Exception as e:  # not a package, or one the checker refuses
        return {"id": path, "unreadable": type(e).__name__}
    try:
        saved = io.BytesIO()
        Document(io.BytesIO(data)).save(saved)
        out["saved by python-docx"] = codes(saved.getvalue())
    except Exception:  # python-docx cannot open it
        pass
    return {"id": path, **out}


def use(source: Path) -> None:
    """Import the checker of `source`, in this process or a worker, or stop."""
    sys.path.insert(0, str(source))
    import ooxml_integrity
    if source not in Path(ooxml_integrity.__file__).resolve().parents:
        raise SystemExit(f"{ooxml_integrity.__file__} was imported, not {source}")


def public(corpora: Path, source: Path) -> dict:
    paths = sorted(str(p) for p in corpora.rglob("*.docx"))
    with multiprocessing.Pool(3, use, (source,)) as pool:
        rows = pool.map(measure, paths, 8)
    cases: dict[str, Counter] = {}
    for row in rows:
        for case, found in row.items():
            if case not in ("id", "unreadable"):
                counts = cases.setdefault(case, Counter())
                counts["documents"] += 1
                counts["with an error"] += any(f.endswith("error") for f in found)
                counts.update(found)
    return {"documents": len(rows), "unreadable": sum("unreadable" in r for r in rows),
            "cases": {c: dict(sorted(n.items())) for c, n in sorted(cases.items())},
            "moves": {Path(r["id"]).name: {c: r[c] for c in r if c.startswith("moves")}
                      for r in rows if "moves accepted" in r}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "src")
    args = parser.parse_args()
    source = args.source.resolve()
    sys.path.insert(0, str(ROOT))
    use(source)  # before the replay, which would import this checkout's
    from research import review_history_thresholds as thresholds
    from ooxml_integrity import __version__
    out = {"checker": __version__, "captures": thresholds.replay()["groups"]}
    if args.corpora:
        out["public"] = public(args.corpora.expanduser(), source)
    print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
