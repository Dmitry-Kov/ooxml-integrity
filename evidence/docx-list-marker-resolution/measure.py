"""Measure FID019 with list markers resolved as Word resolves them.

    python evidence/docx-list-marker-resolution/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Compares the checker with the markers Word showed (word/observed.json)
and repeats the measurements of ../docx-list-markers. With --corpora it also
compares every public DOCX with itself for incomplete comparisons, and counts the
documents whose markers the first version of the rule read differently. That
version is taken from Git.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import types

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(Path(__file__).parent / "word")]
import cases  # noqa: E402
import ooxml_integrity  # noqa: E402
from ooxml_integrity import __version__, compare, list_markers  # noqa: E402
from ooxml_integrity.archive import DEFAULT_ARCHIVE_LIMITS  # noqa: E402
from ooxml_integrity.fidelity import _snapshot  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402

FIRST_VERSION = "8e8964082f756b59ad50107586cac6181a4a0c1f"
_spec = importlib.util.spec_from_file_location("list_markers_measure", ROOT / "evidence/docx-list-markers/measure.py")
earlier = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(earlier)


def first_version():
    source = subprocess.check_output(
        ["git", "show", f"{FIRST_VERSION}:src/ooxml_integrity/list_markers.py"], cwd=ROOT, text=True)
    module = types.ModuleType("ooxml_integrity.first_list_markers")
    module.__package__ = ooxml_integrity.__name__
    sys.modules[module.__name__] = module
    exec(compile(source, "first_list_markers.py", "exec"), module.__dict__)
    return module


def word(first):
    observed = json.loads((Path(__file__).parent / "word/observed.json").read_text(encoding="utf-8"))
    counts, different = Counter(), []
    with tempfile.TemporaryDirectory() as directory:
        for name in cases.DOCUMENTS:
            path, _ = cases.write(Path(directory), name)
            row = observed["files"][path.name]
            if cases.content_sha256(path) != row["content_sha256"]:
                raise ValueError(f"{path.name} is not the document Word read")
            package = LoadedPackage.open(path)
            readers = {label: module._Numbering(package.trees["word/numbering.xml"], package.trees["word/styles.xml"])
                       for label, module in (("now", list_markers), ("first version", first))}
            for paragraph in package.trees["word/document.xml"].iter(list_markers.W + "p"):
                label = "".join(t.text for t in paragraph.iter(list_markers.W + "t"))
                if not label:
                    continue
                counts["paragraphs"] += 1
                for reader, numbering in readers.items():
                    same = (numbering.marker(paragraph) or "") == row["word"][label]
                    counts[f"{reader}: as Word"] += same
                    if reader == "now" and not same:
                        different.append(f"{name}: {label}")
    return {"word": observed["word"], "documents": len(cases.DOCUMENTS), **counts, "different_now": different}


def public_word(root: Path, first):
    """Where Word shows a marker in the two public documents it was asked about."""
    observed = json.loads((Path(__file__).parent / "word/observed.json").read_text(encoding="utf-8"))
    out = {}
    for name, row in observed["public"].items():
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"{name} is not the document Word read")
        package = LoadedPackage.open(data)
        out[name] = {"paragraphs": len(row["markers"])}
        for label, module in (("now", list_markers), ("first version", first)):
            numbering = module._Numbering(package.trees["word/numbering.xml"], package.trees["word/styles.xml"])
            read = [bool(numbering.marker(p)) for p in package.trees[package.main].iter(list_markers.W + "p")]
            out[name][f"{label}: as Word"] = sum(a == bool(b) for a, b in zip(read, row["markers"], strict=True))
    return out


def public(root: Path, first):
    seen, counts, changed = set(), Counter(), []
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() == ".docx" and p.is_file()):
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            package = LoadedPackage.open(data)
            findings = compare(package, package)
        except Exception:
            counts["not comparable"] += 1
            continue
        counts["compared with itself"] += 1
        counts["compared with itself, FID000 or FID019"] += any(f.code in ("FID000", "FID019") for f in findings)
        now = _snapshot(package, DEFAULT_ARCHIVE_LIMITS).markers
        counts["shows a list marker"] += bool(now.shown)
        body = package.split_tree(package.main)[0]
        arguments = dict(names=set(package.names), main=package.main, stories=[body])
        before = first.read(package.parts, package.trees, **arguments).shown
        after = list_markers.read(package.parts, package.trees, **{**arguments, "stories": [package.trees[package.main]]}).shown
        if before != after:
            changed.append({"path": path.relative_to(root).as_posix(),
                            "paragraphs_before": sum(before.values()), "paragraphs_now": sum(after.values())})
    return {**counts, "main_text_read_differently": changed}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path, help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    first = first_version()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "word": word(first), "review_history": earlier.captures()}
    if args.corpora:
        result["public_corpora"] = earlier.public(args.corpora)
        result["public_resolution"] = public(args.corpora, first)
        result["public_word"] = public_word(args.corpora, first)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
