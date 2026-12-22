"""Measure FID019 on the review-history captures and on public documents.

    python evidence/docx-list-markers/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Replays the captures with this checkout's checker. With --corpora,
compares every public DOCX with itself, with a python-docx open-and-save copy,
and with a copy whose symbol list markers were escaped a second time.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import platform
import sys
import warnings
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from ooxml_integrity import __version__, check, compare, verify  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402
from ooxml_integrity.xmlutil import fromstring  # noqa: E402
from research import review_history_thresholds as thresholds  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NUMBERING = "word/numbering.xml"


def captures():
    replay = thresholds.replay()
    bench = thresholds.plans.bench
    tasks = {t["id"]: t for t in json.loads(bench.TASKS.read_text(encoding="utf-8"))["tasks"]}
    flagged, only = Counter(), Counter()
    for row in json.loads(bench.EVALUATION.read_text(encoding="utf-8"))["results"]:
        if row["status"] != "ok":
            continue
        output = bench.CAPTURES / f"{row['adapter']}-{row['repeat']}" / f"{row['task']}.docx"
        report = verify(output, against=ROOT / tasks[row["task"]]["source_path"],
                        fail_on="error", coverage=False)
        errors = {f.code for f in report.findings if f.severity.value == "error"}
        if "FID019" in errors:
            key = f"{thresholds.group(row)}: {row['adapter']}"
            flagged[key] += 1
            only[key] += errors == {"FID019"}
    return {"groups": replay["groups"], "sha256": replay["code_and_inputs_sha256"],
            "FID019": dict(flagged), "FID019 is the only error": dict(only)}


def _symbols(marker: str) -> bool:
    return any(ord(char) > 126 for char in marker)


def _escaped(data: bytes) -> bytes:
    """Every non-ASCII marker character as the text of its decimal reference."""
    out = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            blob = source.read(info)
            if info.filename == NUMBERING:
                root = fromstring(blob)
                for level in root.iter(W + "lvlText"):
                    level.set(W + "val", "".join(
                        f"&#{ord(c)};" if ord(c) > 126 else c for c in level.get(W + "val") or ""))
                blob = etree.tostring(root)
            target.writestr(info.filename, blob)
    return out.getvalue()


def _named_directly(package: LoadedPackage) -> bool:
    """Whether a body paragraph names a symbol level itself, read without the rule's code."""
    root = package.trees[NUMBERING]
    symbols = {(a.get(W + "abstractNumId"), v.get(W + "ilvl"))
               for a in root.findall(W + "abstractNum") for v in a.findall(W + "lvl")
               for text in v.findall(W + "lvlText") if _symbols(text.get(W + "val") or "")}
    numbers = {n.get(W + "numId"): n.find(W + "abstractNumId").get(W + "val")
               for n in root.findall(W + "num")
               if n.find(W + "abstractNumId") is not None and n.find(W + "lvlOverride") is None}
    body = package.trees[package.main].find(W + "body")
    for properties in body.findall(f"{W}p/{W}pPr/{W}numPr") if body is not None else ():
        number, level = properties.find(W + "numId"), properties.find(W + "ilvl")
        if number is not None and level is not None and (
                numbers.get(number.get(W + "val")), level.get(W + "val")) in symbols:
            return True
    return False


def public(root: Path):
    import docx
    warnings.filterwarnings("ignore")
    seen, counts = set(), Counter()
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() == ".docx" and p.is_file()):
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            package = LoadedPackage.open(data)
            unchanged = compare(data, data)
        except Exception:
            counts["not comparable"] += 1
            continue
        counts["compared with itself"] += 1
        counts["compared with itself, FID019"] += any(f.code == "FID019" for f in unchanged)
        try:
            saved = io.BytesIO()
            docx.Document(io.BytesIO(data)).save(saved)
            resaved = compare(data, saved.getvalue())
        except Exception:
            counts["not saved by python-docx or not comparable afterwards"] += 1
        else:
            counts["python-docx copy"] += 1
            counts["python-docx copy, FID019"] += any(f.code == "FID019" for f in resaved)
        numbering = package.trees.get(NUMBERING)
        if numbering is None or not any(
                _symbols(v.get(W + "val") or "") for v in numbering.iter(W + "lvlText")):
            continue
        edited = _escaped(data)
        found = any(f.code == "FID019" for f in compare(data, edited))
        named = _named_directly(package)
        warned = any(f.code == "TXT002" and f.part == NUMBERING for f in check(edited))
        counts["escaped copy"] += 1
        counts["escaped copy, FID019"] += found
        counts["escaped copy, a body paragraph names the marker"] += named
        counts["escaped copy, a body paragraph names the marker, no FID019"] += named and not found
        counts["escaped copy, FID019 without TXT002"] += found and not warned
    return dict(sorted(counts.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path,
                        help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "review_history": captures()}
    if args.corpora:
        import docx
        result["environment"]["python-docx"] = docx.__version__
        result["public_corpora"] = public(args.corpora)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
