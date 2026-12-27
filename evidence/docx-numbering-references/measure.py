"""Break list references in one branch of mc:AlternateContent, for nine namespaces.

    python evidence/docx-numbering-references/measure.py CORPORA [--source SRC] > NEW_PATH.json

Prints JSON. As ../docx-numbering-namespaces/measure.py, with every namespace on
which Word and an earlier list of known namespaces disagreed, and two controls.
Which branch Word reads comes from ../word-choice-branches. Also counts the list
references in coverage of every public Word file and those that name a list.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import platform

ROOT = Path(__file__).resolve().parents[2]
CHARTS = "http://schemas.microsoft.com/office/drawing/2016/5/{}/chartex"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/{}"
NAMES = ["http://schemas.microsoft.com/office/drawing/2010/main", *map(DRAWING.format, (
    "chart", "chartDrawing", "diagram", "spreadsheetDrawing")), *map(CHARTS.format, (11, 14, 10)),
    "http://schemas.microsoft.com/office/mac/drawingml/2008/main"]


def _earlier():
    spec = importlib.util.spec_from_file_location(
        "numbering_namespaces", ROOT / "evidence/docx-numbering-namespaces/measure.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    seen = json.loads((ROOT / "evidence/word-choice-branches/observed.json").read_text(encoding="utf-8"))
    module.NAMESPACES = {uri: seen[uri]["branch"] for uri in NAMES}
    return module


def one(source: str, corpora: str, path: str) -> dict:
    earlier = _earlier()
    rows = {}
    row: dict = {}
    for uri, read in earlier.NAMESPACES.items():
        earlier.NAMESPACES, every = {uri: read}, earlier.NAMESPACES
        row = earlier.one(source, corpora, path)
        rows.update({f"{uri}: {name}": right for name, right in row["branches"].items()})
        earlier.NAMESPACES = every
        if not row["branches"]:
            break
    from lxml import etree
    from ooxml_integrity.package import LoadedPackage

    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    ids: Counter = Counter()
    try:
        package = LoadedPackage.open((Path(corpora) / path).read_bytes())
        for node in package.trees[package.main].iter(W + "numId"):
            if isinstance(node, etree._Element) and node.getparent().tag == W + "numPr":
                ids["zero" if not node.get(W + "val", "").strip("+-0") else "a list"] += 1
    except Exception:
        pass
    return {"findings": row["findings"], "references": row["references"], "branches": rows, "ids": dict(ids)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("corpora", type=Path)
    parser.add_argument("--source", default=str(ROOT / "src"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    paths = [p.relative_to(args.corpora).as_posix() for p in sorted(args.corpora.rglob("*"))
             if p.is_file() and p.suffix.lower() in (".docx", ".docm", ".dotx", ".dotm")]
    outcomes: dict[str, Counter] = {}
    digest, findings, files, total, with_references = hashlib.sha256(), 0, 0, 0, 0
    ids: Counter = Counter()
    with ProcessPoolExecutor(args.workers) as pool:
        for path, row in zip(paths, pool.map(one, [args.source] * len(paths), [str(args.corpora)] * len(paths),
                                             paths, chunksize=16)):
            digest.update((path + json.dumps(row["findings"], sort_keys=True, ensure_ascii=False)).encode())
            findings += len(row["findings"])
            files += bool(row["branches"])
            total += row["references"] or 0
            with_references += bool(row["references"])
            ids.update(row["ids"])
            for name, right in row["branches"].items():
                outcomes.setdefault(name, Counter())["right" if right else "wrong"] += 1
    print(json.dumps({"python": platform.python_version(), "files": len(paths), "findings": findings,
                      "findings_sha256": digest.hexdigest(), "files_with_a_broken_branch": files,
                      "outcomes": {name: dict(row) for name, row in sorted(outcomes.items())},
                      "coverage": {"references": total, "files": with_references},
                      "w:numId in w:numPr, in any branch": dict(sorted(ids.items()))}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
