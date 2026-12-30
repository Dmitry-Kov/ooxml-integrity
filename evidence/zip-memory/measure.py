"""Measure ZIP admission and peak RSS separately. Run from the repository root.

    python evidence/zip-memory/measure.py > /tmp/zip-memory.csv

Generated packages stay in a temporary directory. Each sample runs in a
fresh interpreter, without fixture generation or earlier loads in its peak.
"""
from __future__ import annotations

import csv
import gc
import json
import math
import platform
import random
import subprocess
import sys
import tempfile
import tracemalloc
import zipfile
import zlib
from dataclasses import asdict, replace
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ooxml_integrity import ArchiveLimits, LoadedPackage, PackageIssue, verify
from ooxml_integrity.archive import MIB, read_package

# Extra data per package in MiB. Both formats get the same loading probes.
CASES = (
    ("control", 0, ("open", "read", "reject")),
    ("text", 1, ("open",)),
    ("text", 4, ("open", "read")),
    ("dense", 1, ("open",)),
    ("dense", 4, ("open", "read", "reject")),
    ("deflated", 4, ("open",)),
    ("deflated", 8, ("open", "read", "retain", "reject")),
    ("stored", 8, ("open", "read", "retain")),
)


def paragraphs(prefix: str, size: int, width: int) -> bytes:
    """Keep the byte count fixed while varying the number of XML elements."""
    start = f"<{prefix}:p><{prefix}:r><{prefix}:t>".encode()
    end = f"</{prefix}:t></{prefix}:r></{prefix}:p>".encode()
    text = b" Report on deliveries and payments." * (width // 32 + 1)
    length = width - len(start) - len(end)
    return b"".join(start + (b"%08d" % i + text)[:length] + end
                    for i in range(size // width))


def fixture(path: Path, kind: str, size: int) -> dict:
    from unittest.mock import patch

    word = path.suffix == ".docx"
    parts = read_package(ROOT / "corpus" / ("base.docx" if word else "deck.pptx"))
    binary = ("word" if word else "ppt") + "/media/sample.dat"
    if kind in ("stored", "deflated"):
        # Identical, moderately compressible binary input in both containers.
        rng = random.Random(42)
        parts[binary] = b"".join(rng.randbytes(8192) * 2 for _ in range(size // 16384))
        override = f'<Override PartName="/{binary}" ContentType="application/octet-stream"/>'
        parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
            b"</Types>", override.encode() + b"</Types>")
    elif kind in ("text", "dense"):
        part = "word/document.xml" if word else "ppt/slides/slide1.xml"
        marker = b"<w:sectPr>" if word else b"</p:txBody>"
        extra = paragraphs("w" if word else "a", size, 4096 if kind == "text" else 64)
        if marker not in parts[part] or len(extra) != size:
            raise ValueError("unexpected template or paragraph size")
        parts[part] = parts[part].replace(marker, extra + marker, 1)

    with zipfile.ZipFile(path, "x") as out:
        for name, data in parts.items():
            stored = name == binary and kind == "stored"
            method = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
            out.writestr(zipfile.ZipInfo(name), data, compress_type=method)
        members = out.infolist()
    # The writer emits a small ordinary directory and a comment-free end record.
    limits = ArchiveLimits(
        max_archive_bytes=path.stat().st_size,
        max_directory_bytes=path.stat().st_size - out.start_dir - 22,
        max_entries=len(parts),
        max_entry_expanded_bytes=max(map(len, parts.values())),
        max_total_expanded_bytes=sum(map(len, parts.values())),
        max_compression_ratio=max(m.file_size / m.compress_size for m in members if m.file_size),
    )
    package = LoadedPackage.open(path, limits=limits)
    expected = {name for name in parts if name.endswith((".xml", ".rels"))}
    if (package.xml_errors or set(package.names) != set(parts)
            or set(package.trees) != expected or set(package.parts) != expected):
        raise ValueError(f"unexpected load of {path.name}: {package.xml_errors}")
    # Test the boundary independently of RSS. Even the first member must
    # remain unopened on rejection, including for limits reached late.
    for key, bound in asdict(limits).items():
        lower = math.nextafter(bound, 1.0) if key == "max_compression_ratio" else bound - 1
        with patch.object(zipfile.ZipFile, "open", side_effect=AssertionError("member opened")):
            try:
                LoadedPackage.open(path, limits=replace(limits, **{key: lower}))
            except PackageIssue as exc:
                if exc.code != "PKG007" or key.replace("_", "-") not in str(exc):
                    raise
            else:
                raise AssertionError(f"{path.name}: {key} not enforced")
    return asdict(limits)


def prepare(directory: Path) -> dict:
    cases = {}
    for suffix in ("docx", "pptx"):
        for kind, mib, modes in CASES:
            path = directory / f"{kind}-{mib}.{suffix}"
            if suffix == "docx" and (kind, mib) in (("control", 0), ("text", 1)):
                modes += ("verify", "pair")
            cases[path.name] = (fixture(path, kind, mib * MIB), modes)
    return cases


def sample(path: Path, mode: str, largest: int, trace: bool) -> dict:
    """One read, with the result kept alive until the peak has been taken."""
    import resource

    limits = (ArchiveLimits(max_entry_expanded_bytes=largest - 1)
              if mode == "reject" else ArchiveLimits())
    gc.collect()
    if trace:
        tracemalloc.start()
    try:
        if mode == "read":
            result = read_package(path)
        elif mode in ("verify", "pair"):
            result = verify(path, against=path if mode == "pair" else None)
        elif mode in ("open", "retain", "reject"):
            result = LoadedPackage.open(path, limits=limits, include_media=mode == "retain")
        else:
            raise ValueError(mode)
    except PackageIssue as exc:
        if mode != "reject" or exc.code != "PKG007" or "max-entry-expanded-bytes" not in str(exc):
            raise
        result = None
    if trace:
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    else:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "linux":
            peak *= 1024
    if mode == "reject" and result is not None:
        raise AssertionError("expected PKG007")
    if mode in ("verify", "pair"):
        if result.findings or result.exit_code:
            raise ValueError(f"unexpected findings for {path.name}")
        retained = ""
    else:
        parts = result.parts if isinstance(result, LoadedPackage) else result or {}
        retained = sum(map(len, parts.values()))
    return {"peak": peak, "retained": retained, "outcome": "PKG007" if result is None else "ok"}


def child(*args: object) -> dict:
    cmd = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), *map(str, args)]
    return json.loads(subprocess.check_output(cmd, timeout=60))


def measure(directory: Path) -> None:
    cases = child("prepare", directory)
    print(platform.platform(), platform.python_version(), "lxml", etree.LXML_VERSION,
          "libxml2", etree.LIBXML_VERSION, "zlib", zlib.ZLIB_RUNTIME_VERSION, file=sys.stderr)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["input", "mode", "outcome", "archive_bytes", "directory_bytes", "entries",
                     "expanded_bytes", "largest_bytes", "max_ratio", "retained_bytes",
                     "rss_1_bytes", "rss_2_bytes", "rss_3_bytes", "python_peak_bytes"])
    for name, (sizes, modes) in cases.items():
        path = directory / name
        largest = sizes["max_entry_expanded_bytes"]
        for mode in modes:
            runs = [child("sample", path, mode, largest, metric)
                    for metric in ("rss", "rss", "rss", "trace")]
            outcome, retained = runs[0]["outcome"], runs[0]["retained"]
            if any((r["outcome"], r["retained"]) != (outcome, retained) for r in runs):
                raise ValueError(f"inconsistent samples for {name} {mode}")
            if mode in ("read", "retain") and retained != sizes["max_total_expanded_bytes"]:
                raise ValueError(f"incomplete read of {name}")
            writer.writerow([name, mode, outcome, sizes["max_archive_bytes"], sizes["max_directory_bytes"],
                             sizes["max_entries"], sizes["max_total_expanded_bytes"], largest,
                             sizes["max_compression_ratio"], retained, *(r["peak"] for r in runs)])
            sys.stdout.flush()


if __name__ == "__main__":
    if sys.platform not in ("darwin", "linux"):
        raise SystemExit("RSS units supported on macOS and Linux")
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory(prefix="zip-memory-") as tmp:
            measure(Path(tmp))
    elif sys.argv[1] == "prepare" and len(sys.argv) == 3:
        print(json.dumps(prepare(Path(sys.argv[2]))))
    elif sys.argv[1] == "sample" and len(sys.argv) == 6 and sys.argv[5] in ("trace", "rss"):
        print(json.dumps(sample(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5] == "trace")))
    else:
        raise SystemExit(__doc__)
