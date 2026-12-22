"""Read the fixed DOCX snapshot. Count files once per path and once per ZIP digest."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha1, sha256
import json
from pathlib import Path
import subprocess

from ooxml_integrity import CoverageStatus, LoadedPackage, check, coverage_for

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = "19d4c8ce55cb2f13301eec19b6f084cfc026f16d"
CODES = ("TXT003", "REV005", "REV006", "REV007")
REDLINES = "examples/docx-redlines-320/"


def documents():
    tree = subprocess.check_output(["git", "ls-tree", "-rz", SNAPSHOT], cwd=ROOT)
    for entry in tree.decode().split("\0"):
        if entry.lower().endswith(".docx"):
            meta, path = entry.split("\t", 1)
            data = (ROOT / path).read_bytes()
            if sha1(b"blob %d\0" % len(data) + data).hexdigest() != meta.split()[-1]:
                raise ValueError(f"Changed DOCX at {path}")
            yield path, data


def summarize(rows):
    rows = list(rows)
    return {
        "files": len(rows),
        "with_deleted_text": sum(row[0] for row in rows),
        "with_move_markup": sum(row[1] for row in rows),
        "any_new_rule": sum(bool(row[2]) for row in rows),
        **{code: sum(code in row[2] for row in rows) for code in CODES},
    }


def measure(previous=False):
    cache = {}
    paths = []
    other = {}
    flagged = {}
    prior = sha256()
    for path, data in documents():
        digest = sha256(data).hexdigest()
        if digest not in cache:
            package = LoadedPackage.open(data)
            findings = check(package)
            if any(f.code == "INT001" for f in findings):
                raise ValueError(f"Incomplete check of {path}")
            old = [f.as_dict() for f in findings if f.code not in CODES]
            prior.update(json.dumps([digest, old], sort_keys=True).encode() + b"\n")
            if previous:
                cache[digest] = None
                continue
            items = {c.id: c for c in coverage_for(package, findings).items}
            presence = []
            for name in ("docx.deleted-whitespace", "docx.move-ranges"):
                if items[name].status not in (CoverageStatus.CHECKED, CoverageStatus.NOT_PRESENT):
                    raise ValueError(f"Incomplete {name} for {path}")
                presence.append(items[name].status == CoverageStatus.CHECKED)
            counts = Counter(f.code for f in findings if f.code in CODES)
            cache[digest] = (*presence, counts)
        if previous:
            continue
        row = cache[digest]
        paths.append(row)
        if not path.startswith(REDLINES):
            other[digest] = row
        if row[2]:
            flagged[path] = row[2]
    if previous:
        return prior.hexdigest()
    return {
        "snapshot": SNAPSHOT,
        "prior_findings_sha256": prior.hexdigest(),
        "paths": summarize(paths),
        "distinct": summarize(cache.values()),
        "distinct_outside_redlines": summarize(other.values()),
        "findings_per_path": flagged,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", action="store_true", help="Digest pre-existing findings only")
    previous = parser.parse_args().previous
    result = measure(previous)
    print(result if previous else json.dumps(result, sort_keys=True, indent=2))
