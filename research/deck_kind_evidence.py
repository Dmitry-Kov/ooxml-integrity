"""Build and evaluate PowerPoint template and slide-show variants of the corpus decks."""
from __future__ import annotations

import argparse
import json
import platform
import struct
import subprocess
import sys
import zipfile
from binascii import crc32
from collections import Counter
from copy import copy
from importlib.metadata import version
from pathlib import Path

from lxml import etree

import ooxml_integrity
from ooxml_integrity import check_pptx, coverage_for
from ooxml_integrity.archive import read_package
from ooxml_integrity.comments import office_documents
from ooxml_integrity.repack import read_entries
from ooxml_integrity.xmlutil import fromstring

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research import docx_benchmark as b  # noqa: E402
from research.realworld_scan import documents  # noqa: E402

EVIDENCE = ROOT / "evidence/pptx-deck-kinds"
MANIFEST = EVIDENCE / "manifest.json"
SOURCES = (
    "deck", "pptx-empty-lines", "pptx-font-collections", "pptx-long-tokens",
    "pptx-master-themes", "pptx-slide-order", "pptx-thin-boxes",
)
TYPES = "[Content_Types].xml"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
MIME_PREFIX = "application/vnd.openxmlformats-officedocument.presentationml."
PRESENTATION = MIME_PREFIX + "presentation.main+xml"
KINDS = {"potx": MIME_PREFIX + "template.main+xml",
         "ppsx": MIME_PREFIX + "slideshow.main+xml"}


def _main_override(parts: dict[str, bytes]) -> str:
    """Identify the main part and the single literal to replace in the source XML."""
    main, = office_documents(parts)
    if main not in parts:
        raise ValueError(f"Missing main presentation part: {main}")
    blob = parts[TYPES]
    overrides = [node for node in fromstring(blob).findall(CT + "Override")
                 if node.get("PartName") == "/" + main]
    if (len(overrides) != 1 or overrides[0].get("ContentType") != PRESENTATION
            or blob.count(PRESENTATION.encode("ascii")) != 1):
        raise ValueError(f"Expected a unique presentation content type for /{main}")
    return "/" + main


def _types_record(info: zipfile.ZipInfo, types: bytes) -> bytes:
    """Keep the original ZIP method, with compressor-independent bytes for these small manifests."""
    if info.flag_bits & 0x08:
        raise ValueError("The corpus content-types records must have sizes in their local headers")
    payload = types
    if info.compress_type == zipfile.ZIP_DEFLATED:
        # One final uncompressed DEFLATE block (RFC 1951): LEN, one's complement of LEN, data.
        size = len(types)
        if size > 0xffff:
            raise ValueError("Content-types XML is too large for one stored DEFLATE block")
        payload = struct.pack("<BHH", 1, size, 0xffff - size) + types
    elif info.compress_type != zipfile.ZIP_STORED:
        raise ValueError(f"Unexpected corpus compression method {info.compress_type}")
    info.CRC = crc32(types)
    info.file_size = len(types)
    info.compress_size = len(payload)
    return info.FileHeader() + payload


def _write_variant(source: Path, target: Path, types: bytes) -> None:
    """Preserve the original ZIP methods, raw unchanged members and both member orders."""
    entries = read_entries(source)
    with source.open("rb") as original, zipfile.ZipFile(original) as before, target.open("xb") as raw:
        with zipfile.ZipFile(raw, "w") as after:
            after.comment = before.comment
            for entry in sorted(entries, key=lambda item: item.offset):
                info = copy(before.getinfo(entry.name))
                info.header_offset = raw.tell()
                if entry.name == TYPES:
                    raw.write(_types_record(info, types))
                else:
                    original.seek(entry.offset)
                    raw.write(original.read(entry.length))
                # ZipFile has no verbatim member-copy operation. Register the
                # local record so close() writes its central directory entry.
                after.start_dir = raw.tell()
                after.filelist.append(info)
                after.NameToInfo[info.filename] = info
            # close() writes the central directory in this order, independently
            # of the order in which the local records were stored.
            after.filelist[:] = [after.getinfo(entry.name) for entry in entries]


def build(directory: Path = EVIDENCE) -> dict:
    """Write a new set of outputs and its construction labels."""
    outputs = directory / "outputs"
    manifest_path = directory / "manifest.json"
    if outputs.exists() or manifest_path.exists():
        raise FileExistsError(f"Deck-kind evidence already exists in {directory}")
    outputs.mkdir(parents=True)
    sources, pairs = [], []
    for stem in SOURCES:
        source = ROOT / "corpus" / (stem + ".pptx")
        parts = read_package(source)
        main = _main_override(parts)
        sources.append({"id": stem, "path": source.relative_to(ROOT).as_posix(),
                        "sha256": b.digest(source)})
        for kind, content_type in KINDS.items():
            target = outputs / f"{stem}.{kind}"
            xml = parts[TYPES].replace(PRESENTATION.encode("ascii"), content_type.encode("ascii"))
            _write_variant(source, target, xml)
            pairs.append({
                "id": f"{stem}-{kind}", "source": stem, "kind": kind,
                "output_path": target.relative_to(directory).as_posix(),
                "output_sha256": b.digest(target),
                "mutation": {"part": TYPES, "override_part_name": main,
                             "attribute": "ContentType", "before": PRESENTATION, "after": content_type},
            })
    manifest = {
        "schema_version": 1, "sources": sources, "pairs": pairs,
        "construction": "The filename extension and the main part's content type change. "
                        "ZIP methods and member order are preserved. Every other ZIP member "
                        "retains its original local header and stored bytes.",
        "expectation": {
            "findings": "check_pptx() returns the source's complete ordered list of Finding.as_dict() values.",
            "coverage": "The complete coverage_for() report equals the source report.",
            "cli_exit": "CLI check with --no-config returns the source exit code at the default threshold.",
        },
    }
    b.save_json(manifest_path, manifest)
    return manifest


def _cli_exit(path: Path) -> int:
    cli = subprocess.run([sys.executable, "-m", "ooxml_integrity", "check", str(path), "--no-config"],
                         cwd=ROOT, capture_output=True, text=True)
    if cli.returncode not in (0, 1):
        raise RuntimeError(f"CLI check failed for {path} (exit {cli.returncode}): {cli.stderr}")
    return cli.returncode


def _measure(path: Path) -> dict:
    findings = check_pptx(path)
    return {"findings": [f.as_dict() for f in findings],
            "coverage": coverage_for(path, findings).as_dict(), "cli_exit": _cli_exit(path)}


def _public_survey(corpora: Path) -> dict:
    """Read the public inputs in place and verify their Git provenance."""
    pins_file = ROOT / "evidence/releases/0.14.0/public-corpora.json"
    pins = json.loads(pins_file.read_bytes())["corpora_commits"]
    corpora = corpora.resolve()
    for name, commit in pins.items():
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=corpora / name, text=True)
        if head.strip() != commit:
            raise ValueError(f"Public corpus {name} is not at {commit}")

    paths = documents(corpora, (".potx", ".ppsx"))
    if len(paths) != 5:
        raise ValueError(f"Expected five POTX/PPSX files in the pinned checkouts, found {len(paths)}")
    rows = []
    for path in paths:
        relative = path.relative_to(corpora)
        name = relative.parts[0]
        repo = corpora / name
        blob = subprocess.check_output(["git", "rev-parse", f"{pins[name]}:{path.relative_to(repo).as_posix()}"],
                                       cwd=repo, text=True).strip()
        actual_blob = subprocess.check_output(["git", "hash-object", "--no-filters", str(path)], cwd=repo, text=True)
        if actual_blob.strip() != blob:
            raise ValueError(f"Public file differs from its pinned Git blob: {relative}")
        findings = check_pptx(path)
        rows.append({"path": relative.as_posix(), "corpus_commit": pins[name], "sha256": b.digest(path),
                     "is_zip": zipfile.is_zipfile(path), "cli_exit": _cli_exit(path),
                     "findings_by_code": dict(Counter(f.code for f in findings)),
                     "findings_by_severity": dict(Counter(f.severity.value for f in findings))})
    return {"pins": pins_file.relative_to(ROOT).as_posix(), "files": rows}


def evaluate(manifest_path: Path = MANIFEST, *, corpora: Path | None = None) -> dict:
    """Compare ordered findings, full coverage reports and real CLI exits with the source."""
    manifest = json.loads(manifest_path.read_bytes())
    sources = {}
    for source in manifest["sources"]:
        path = ROOT / source["path"]
        if b.digest(path) != source["sha256"]:
            raise ValueError(f"Source drift: {source['path']}")
        sources[source["id"]] = _measure(path)

    cases = []
    for pair in manifest["pairs"]:
        path = manifest_path.parent / pair["output_path"]
        if b.digest(path) != pair["output_sha256"]:
            raise ValueError(f"Output drift: {pair['output_path']}")
        source = sources[pair["source"]]
        output = _measure(path)
        differences = {field: {"source": value, "output": output[field]}
                       for field, value in source.items() if value != output[field]}
        case = {
            "id": pair["id"], "findings_equal": "findings" not in differences,
            "coverage_equal": "coverage" not in differences, "cli_exit_equal": "cli_exit" not in differences,
            "source_exit": source["cli_exit"], "output_exit": output["cli_exit"],
            "findings_by_code": dict(Counter(f["code"] for f in output["findings"])),
            "matches_label": not differences,
        }
        if differences:
            case["differences"] = differences
        cases.append(case)

    matches = sum(case["matches_label"] for case in cases)
    imported = Path(ooxml_integrity.__file__).resolve().parent
    result = {
        "checker_version": ooxml_integrity.__version__,
        "checker_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "checker_files_sha256": {p.relative_to(imported).as_posix(): b.digest(p) for p in sorted(imported.rglob("*.py"))},
        "checker_source_sha256": b.tree_hash(imported),
        "python": platform.python_version(), "platform": platform.platform(),
        "lxml": list(etree.LXML_VERSION), "fonttools": version("fonttools"),
        "script_sha256": b.digest(__file__), "manifest_sha256": b.digest(manifest_path),
        "cases": cases, "totals": {"pairs": len(cases), "matches": matches, "mismatches": len(cases) - matches},
    }
    if corpora is not None:
        result["public_corpora"] = _public_survey(corpora)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="write variants and their construction labels")
    builder.add_argument("--directory", type=Path, default=EVIDENCE)
    evaluator = commands.add_parser("evaluate", help="compare every variant with its source")
    evaluator.add_argument("--manifest", type=Path, default=MANIFEST)
    evaluator.add_argument("--corpora", type=Path, help="also check local copies of the pinned public corpora")
    evaluator.add_argument("--output", type=Path, help="save the receipt to a new file")
    args = parser.parse_args(argv)
    if args.command == "build":
        manifest = build(args.directory)
        print(f"Wrote {len(manifest['pairs'])} variants and manifest.json in {args.directory}")
        return 0
    if args.output and args.output.exists():
        parser.error(f"{args.output} already exists")
    result = evaluate(args.manifest, corpora=args.corpora)
    if args.output:
        b.save_json(args.output, result)
    print(json.dumps(result["totals"], sort_keys=True))
    for case in result["cases"]:
        if not case["matches_label"]:
            print(case["id"], json.dumps(case["differences"], sort_keys=True))
    return int(result["totals"]["mismatches"] != 0)


if __name__ == "__main__":
    sys.exit(main())
