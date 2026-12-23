"""Measure FID019 when the source also defines a marker that is spelled out.

    python evidence/docx-list-marker-matching/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Compares the checker with the pairs of word/cases.py, counts damaged
items in random synthetic documents where the damage is known, and repeats the
measurements of ../docx-list-marker-resolution. With --corpora it also escapes
the shown and the unused levels of public documents separately.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import platform
import random
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "tests")]
from ooxml_integrity import __version__, compare  # noqa: E402
from ooxml_integrity.archive import DEFAULT_ARCHIVE_LIMITS  # noqa: E402
from ooxml_integrity.fidelity import _snapshot  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402
from ooxml_integrity.xmlutil import fromstring  # noqa: E402
import test_list_marker_resolution as synthetic  # noqa: E402


def _module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "evidence" / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


resolution = _module("list_marker_resolution_measure", "docx-list-marker-resolution/measure.py")
pairs = _module("list_marker_matching_cases", "docx-list-marker-matching/word/cases.py")
W, NUMBERING = resolution.earlier.W, resolution.earlier.NUMBERING
SEED, DOCUMENTS = 195, 5_000


def _found(source, edited) -> dict[str, int]:
    return {f.extra["after"]: f.extra["paragraphs"] for f in compare(source, edited) if f.code == "FID019"}


def word_pairs():
    observed = json.loads((Path(__file__).parent / "word/observed.json").read_text(encoding="utf-8"))
    right = 0
    with tempfile.TemporaryDirectory() as directory:
        for name, (*_, count) in pairs.PAIRS.items():
            paths = [pairs.write(Path(directory), name, side) for side in ("before", "after")]
            for path in paths:
                if pairs.content_sha256(path) != observed["files"][path.name]["content_sha256"]:
                    raise ValueError(f"{path.name} is not the document Word read")
            right += sum(_found(*paths).values()) == count
    return {"word": observed["word"], "pairs": len(pairs.PAIRS), "counted as protocol": right}


def random_documents():
    """Lists whose levels may already be spelled out. The edit escapes some of the
    others, renumbers the lists, and adds, removes and edits items."""
    rng = random.Random(SEED)
    counts: Counter = Counter()
    characters = ("&#8226;", "&#9642;")
    with tempfile.TemporaryDirectory() as directory:
        for _ in range(DOCUMENTS):
            lists = {n + 2: [(rng.choice(characters), rng.random() < 0.35) for _ in range(rng.randint(1, 2))]
                     for n in range(rng.randint(1, 4))}
            items = []
            for n in range(rng.randint(1, 7)):
                number = rng.choice(list(lists))
                items.append((f"text {n}", number, rng.randrange(len(lists[number]))))
            escaped = {(number, level) for number, levels in lists.items()
                       for level, (_, literal) in enumerate(levels) if not literal and rng.random() < 0.4}
            order = rng.sample(list(lists), len(lists))
            new = dict(zip(order, rng.sample(range(2, 30), len(lists)))) if rng.random() < 0.6 else {n: n for n in lists}
            after = []
            for text, number, level in items:
                chance = rng.random()
                if chance >= 0.12:
                    after.append((text + (" edited" if chance < 0.2 else ""), number, level))
                    if rng.random() < 0.2:
                        after.append((f"new {rng.random():.6f}", number, level))
            spelled = {c: "&amp;" + c[1:] for c in characters}
            source = synthetic.lists(resolution.earlier.ROOT / "corpus/base.docx", Path(directory) / "a.docx", {
                number: [spelled[c] if literal else c for c, literal in levels] for number, levels in lists.items()},
                *(synthetic.listed(*item) for item in items))
            edited = synthetic.lists(resolution.earlier.ROOT / "corpus/base.docx", Path(directory) / "b.docx", {
                new[number]: [spelled[c] if literal or (number, level) in escaped else c
                              for level, (c, literal) in enumerate(lists[number])] for number in order},
                *(synthetic.listed(text, new[number], level) for text, number, level in after))
            want = Counter(lists[number][level][0] for _, number, level in after if (number, level) in escaped)
            kept = {item for item in after if item in items}
            certain = all(any(other[1:] == item[1:] for other in kept) for item in after)
            exact = _found(source, edited) == dict(want)
            counts[("each list shown keeps an item" if certain else "a list shown keeps no item")
                   + (": right count" if exact else ": wrong count")] += 1
    return {"seed": SEED, "documents": DOCUMENTS, "outcomes": dict(sorted(counts.items()))}


def _written(data: bytes, root) -> bytes:
    out = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info.filename, etree.tostring(root) if info.filename == NUMBERING else source.read(info))
    return out.getvalue()


def _variant(data: bytes, xml: bytes, change) -> bytes:
    root = fromstring(xml)
    for n, level in enumerate(root.iter(W + "lvlText")):
        level.set(W + "val", change(n, level.get(W + "val") or ""))
    return _written(data, root)


def _escape(marker: str) -> str:
    return "".join(f"&#{ord(c)};" if ord(c) > 126 else c for c in marker)


def public(root: Path):
    """Four versions of each public document with symbol markers: as it is, and with
    the shown, the unused or all levels escaped."""
    seen, counts = set(), Counter()
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() == ".docx" and p.is_file()):
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            package = LoadedPackage.open(data)
            compare(package, package)
        except Exception:
            continue
        numbering = package.trees.get(NUMBERING)
        if numbering is None or not any(resolution.earlier._symbols(v.get(W + "val") or "")
                                        for v in numbering.iter(W + "lvlText")):
            continue
        xml = package.parts[NUMBERING]
        # Number the levels in their own markers to see which ones are shown.
        numbered = _variant(data, xml, lambda n, text: f"level {n}" if text else text)
        shown = {int(marker.split()[1]) for marker in _snapshot(numbered, DEFAULT_ARCHIVE_LIMITS).markers.shown}
        as_shown = _variant(data, xml, lambda n, text: _escape(text) if n in shown else text)
        unused = _variant(data, xml, lambda n, text: text if n in shown else _escape(text))
        every = _variant(data, xml, lambda n, text: _escape(text))
        texts = [level.get(W + "val") or "" for level in numbering.iter(W + "lvlText")]
        damage = any(resolution.earlier._symbols(texts[n]) for n in shown)
        counts["documents"] += 1
        counts["documents that show a symbol marker"] += damage
        for name, source, edited, expected in (
                ("nothing to all", data, every, damage), ("nothing to shown", data, as_shown, damage),
                ("nothing to unused", data, unused, False), ("unused to all", unused, every, damage),
                ("shown to all", as_shown, every, False), ("unused to shown", unused, as_shown, damage),
                ("shown to unused", as_shown, unused, False), ("all to all", every, every, False)):
            found = bool(_found(source, edited))
            counts[f"{name}: FID019"] += found
            if found != expected:
                counts[f"{name}: unexpected"] += 1
    return dict(sorted(counts.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path, help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    first = resolution.first_version()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "word_pairs": word_pairs(), "random_documents": random_documents(),
              "word_resolution": resolution.word(first), "review_history": resolution.earlier.captures()}
    if args.corpora:
        result["public_corpora"] = resolution.earlier.public(args.corpora)
        result["public_resolution"] = resolution.public(args.corpora, first)
        result["public_levels"] = public(args.corpora)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
