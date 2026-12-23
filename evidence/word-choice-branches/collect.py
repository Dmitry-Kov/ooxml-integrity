"""Which branch of mc:AlternateContent Word read, for each namespace it was asked about.

    python evidence/word-choice-branches/collect.py THIRD_REVIEW FOURTH_REVIEW > NEW_PATH.json
    python evidence/word-choice-branches/collect.py --count CORPORA > NEW_PATH.json

The first form reads the documents and the answers of Word that two independent
reviews kept. Each document has two list items. Their list is a valid one in
mc:Choice, which requires one namespace, and one that does not exist in mc:Fallback.
Word shows the bullets if it reads the choice, and makes up "1." and "2." if it
reads the fallback. The script checks that every file is the one Word read and
holds what is said here. The second form counts how often public Word files
require a namespace: how many times, and in how many files.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ooxml_integrity.archive import read_package  # noqa: E402
from ooxml_integrity.xmlutil import ALTERNATE_CONTENT, fromstring  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CHOICE = ALTERNATE_CONTENT.replace("AlternateContent", "Choice")
BRANCHES = {("\uf0b7", "\uf0b7"): "choice", ("1.", "2."): "fallback"}


def digest(parts: dict[str, bytes]) -> str:
    """Of the unpacked parts. The file's own changes with the time in its ZIP entries."""
    out = hashlib.sha256()
    for name in sorted(parts):
        out.update(name.encode() + b"\0" + hashlib.sha256(parts[name]).digest())
    return out.hexdigest()


def readings(review: Path, name: str, seen: dict) -> tuple[str, dict]:
    path = review / "pairs" / f"{name}.docx"
    parts = read_package(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != seen["sha256"]:
        raise ValueError(f"{path} is not the document Word read")
    required = set()
    for group in fromstring(parts["word/document.xml"]).iter(ALTERNATE_CONTENT):
        choice, fallback = group
        required.add(choice.nsmap[choice.get("Requires")])
        if [next(b.iter(W + "numId")).get(W + "val") for b in (choice, fallback)] != ["2", "99"]:
            raise ValueError(f"{path} has other lists")
    uri, = required
    markers = [marker for marker, _ in seen["items"]]
    return uri, {"branch": BRANCHES[tuple(markers)], "shown": markers, "content_sha256": digest(parts), "word": seen["word"]}


def collect(third: Path, fourth: Path) -> dict:
    out: dict[str, dict] = {}
    for review, source, prefix in ((third, "word-round3.json", "uri-"), (fourth, "word.json", "ns-")):
        for name, seen in json.loads((review / source).read_text(encoding="utf-8")).items():
            if not name.startswith(prefix):
                continue
            uri, reading = readings(review, name, {**seen, "word": seen.get("word") or seen["version"]})
            row = out.setdefault(uri, {"branch": reading["branch"], "readings": []})
            if row["branch"] != reading["branch"]:
                raise ValueError(f"Word read both branches for {uri}")
            row["readings"].append({key: value for key, value in reading.items() if key != "branch"})
    return dict(sorted(out.items()))


def count(corpora: Path) -> dict:
    times: Counter = Counter()
    files: Counter = Counter()
    read = unreadable = 0
    for path in sorted(p for p in corpora.rglob("*") if p.is_file()
                       and p.suffix.lower() in (".docx", ".docm", ".dotx", ".dotm")):
        found: Counter = Counter()
        try:
            parts = read_package(path)
        except Exception:
            unreadable += 1
            continue
        read += 1
        for name, data in parts.items():
            if not name.lower().endswith(".xml") or b"Requires" not in data:
                continue
            try:
                root = fromstring(data)
            except Exception:
                continue
            for choice in root.iter(CHOICE):
                found.update(choice.nsmap.get(prefix, prefix) for prefix in (choice.get("Requires") or "").split())
        times.update(found)
        files.update(found.keys())
    return {"files": read, "packages_that_cannot_be_read": unreadable,
            "required": {uri: {"choices": times[uri], "files": files[uri]} for uri in sorted(times)}}


def main() -> int:
    if sys.argv[1] == "--count":
        out = count(Path(sys.argv[2]))
    else:
        out = collect(*map(Path, sys.argv[1:]))
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
