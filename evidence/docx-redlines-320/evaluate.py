"""Inspect the synthetic Redlines examples or check a fresh capture offline."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from ooxml_integrity import verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = ROOT / "examples/docx-redlines-320"
SOURCES = ROOT / "evidence/review-history-benchmark/sources"
BASE = ROOT / "corpus/base.docx"
WORD = SOURCES / "word-review.docx"
CLEAN = SOURCES / "review-base.docx"
MAIN = "word/document.xml"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
UTC = "{http://schemas.microsoft.com/office/word/2023/wordml/word16du}dateUtc"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
STORIES = re.compile(r"word/(document|header\d+|footer\d+|endnotes|footnotes)\.xml")
EDITOR = "Benchmark Editor"
TEXT = ("ins", "del")
FORMAT = ("rPrChange", "pPrChange")
MOVES = ("moveTo", "moveFrom")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def parts_digest(parts):
    # ZIP timestamps, compression and the ordering of members can vary.
    entries = "".join(
        f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(parts.items())
    )
    return sha256(entries.encode("utf-8")).hexdigest()


def original(key):
    first = key.split("-")[0]
    if first in ("ins", "del"):
        return FILES / "inputs" / ("-".join(key.split("-")[:2]) + ".docx")
    if key in ("move-edit", "move-spacer-edit", "pay-comment"):
        return FILES / "inputs" / (key.rsplit("-", 1)[0] + ".docx")
    return {"base": BASE, "clean": CLEAN}.get(first, WORD)


def kind(node):
    return (
        node.tag[len(W) :]
        if isinstance(node.tag, str) and node.tag.startswith(W)
        else ""
    )


def raw(nodes):
    # Keep the text in nested revisions and all boundary spaces.
    return "".join(n.text or "" for n in nodes if kind(n) in ("t", "delText"))


def ranges(part, root, positions):
    """Pair within part, direction and ID. One move per direction in this corpus."""
    nodes = list(root.iter())
    for direction in MOVES:
        starts = [n for n in nodes if kind(n) == direction + "RangeStart"]
        ends = [n for n in nodes if kind(n) == direction + "RangeEnd"]
        if not starts and not ends:
            continue
        (start,) = starts
        rid = start.attrib[W + "id"]
        paragraph = next(start.iterancestors(W + "p"))
        row = {
            "part": part,
            "kind": direction,
            "id": rid,
            "name": start.attrib[W + "name"],
            "author": start.attrib[W + "author"],
            "date": start.get(W + "date"),
            "p": positions[paragraph],
            "end": "missing",
        }
        if ends:
            (end,) = ends
            if end.get(W + "id") != rid or nodes.index(start) >= nodes.index(end):
                raise ValueError(f"Invalid {direction} range in {part}")
            between = nodes[nodes.index(start) + 1 : nodes.index(end)]
            row.update(
                {
                    "end": "after"
                    if paragraph.getnext() == end and kind(end.getparent()) == "body"
                    else "other",
                    "text": raw(between),
                    "wrappers": [
                        [n.get(W + "author"), raw(n.iter())]
                        for n in between
                        if kind(n) == direction
                    ],
                }
            )
        yield row


def inspect(path):
    result: dict[str, list] = {"revisions": [], "ranges": [], "unprotected": []}
    for part, data in sorted(read_package(path).items()):
        if not STORIES.fullmatch(part):
            continue
        root = fromstring(data)
        positions = {p: i for i, p in enumerate(root.iter(W + "p"), 1)}
        result["ranges"].extend(ranges(part, root, positions))
        for p, i in positions.items():
            offset = 0
            for node in p.iter():
                tag = kind(node)
                if tag in ("delText", "t"):
                    text = node.text or ""
                    if (
                        tag == "delText"
                        and text != text.strip()
                        and node.get(SPACE) != "preserve"
                    ):
                        result["unprotected"].append([part, i, offset, text])
                    offset += len(text)
                elif tag in TEXT + MOVES + FORMAT:
                    parents = [
                        [kind(n), n.get(W + "author")]
                        for n in node.iterancestors()
                        if kind(n) in TEXT + MOVES
                    ]
                    result["revisions"].append(
                        {
                            "part": part,
                            "p": i,
                            "offset": offset,
                            "kind": tag,
                            "author": node.get(W + "author"),
                            "id": node.get(W + "id"),
                            "date": node.get(W + "date"),
                            "utc": node.get(UTC),
                            "text": raw(node.iter()),
                            "parents": parents,
                        }
                    )
    return result


def signature(row, extra=()):
    return (
        row["part"],
        row["kind"],
        row["author"],
        row["date"],
        row["text"],
        tuple(map(tuple, row["parents"])),
        *(row[k] for k in extra),
    )


def measure(left, output):
    before, after = inspect(left), inspect(output)
    old = [r for r in before["revisions"] if r["kind"] in TEXT]
    kept = [
        r for r in after["revisions"] if r["kind"] in TEXT and r["author"] != EDITOR
    ]

    def common(extra=(), require_utc=False):
        def count(rows):
            return Counter(
                signature(r, extra) for r in rows if not require_utc or r["utc"]
            )

        return count(old) & count(kept)

    matched = common()
    by_part: Counter[str] = Counter()
    for sig, count in matched.items():
        by_part[sig[0]] += count
    changes = after["revisions"]
    # Track attribution separately from the old text count. Include paragraph
    # marks, move text, run and paragraph properties even without visible text.
    expected = Counter(signature(r) for r in before["revisions"])
    present = Counter(signature(r) for r in changes if r["author"] != EDITOR)
    if present - expected:
        raise ValueError(f"Changed original authorship, date or content in {output}")
    edits = [
        [r["part"][5:-4], r["kind"], r["text"]]
        for r in changes
        if r["kind"] in TEXT and r["author"] == EDITOR
    ]
    move_status = {}
    for r in after["ranges"]:
        direction = r["kind"]
        move_status[direction] = r["id"] + "-" + r["end"]
        if r["end"] == "after" and r not in before["ranges"]:
            raise ValueError(
                f"Moved content, attribution or location changed in {output}"
            )
    report = verify(output, against=left, coverage=False)
    return {
        "before": len(old),
        "kept": len(kept),
        "body": by_part[MAIN],
        "header": by_part["word/header1.xml"],
        "endnotes": by_part["word/endnotes.xml"],
        "same_position": sum(common(("p", "offset")).values()),
        "same_id": sum(common(("id",)).values()),
        "same_utc": sum(common(("utc",), True).values()),
        "bare_del": len(after["unprotected"]),
        "moveTo": move_status.get("moveTo", ""),
        "moveFrom": move_status.get("moveFrom", ""),
        "move_nodes": sum(r["kind"] in MOVES for r in changes),
        "format": sum(r["kind"] in FORMAT for r in changes),
        "new_edits": json.dumps(edits, separators=(",", ":")),
        "copy": int(left.read_bytes() == output.read_bytes()),
        "exit": report.exit_code,
        "findings": " ".join(
            sorted(f"{f.code}/{f.severity.value}" for f in report.findings)
        ),
        "parts_sha256": parts_digest(read_package(output)),
    }


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(directory):
    run = read_json(directory / "run.json")
    for key, info in run["cases"].items():
        flags = info["flags"]
        options = [k if value else "no_" + k for k, value in flags.items()]
        yield {
            "engine": run["engine"],
            "case": key,
            "options": " ".join(options) or "default",
            "warnings": " ".join(w[0] for w in info["warnings"]),
            "notes": len(info["stderr"].splitlines()),
            **measure(original(key), directory / (key + ".docx")),
        }


def check_row(expected, actual):
    for k, value in actual.items():
        if expected[k] != str(value):
            raise ValueError(
                f"{expected['engine']} / {expected['case']} / {k}: {value!r} != {expected[k]!r}"
            )


def check_controls():
    def parts(name):
        return read_package(FILES / (name + ".docx"))

    def only(before, after, edits):
        src = read_package(before)
        for old, new in edits:
            if src[MAIN].count(old) != 1:
                raise ValueError(f"Ambiguous control in {before}")
            src[MAIN] = src[MAIN].replace(old, new)
        if src != parts(after):
            raise ValueError(f"Unexpected differences in {after}")

    for kind_ in ("ins", "del"):
        only(
            FILES / f"inputs/{kind_}-lf.docx",
            f"inputs/{kind_}-compact",
            [(b">\n<w:r>", b"><w:r>")],
        )
    only(WORD, "inputs/heading", [(b"3. Reporting", b"3. Reporting!")])
    for name in ("move", "move-spacer"):
        only(
            FILES / f"inputs/{name}.docx",
            f"inputs/{name}-edit",
            [(b"Send reports.", b"Send reports!")],
        )
    for suffix in ("", "-edit"):
        only(
            FILES / f"inputs/move{suffix}.docx",
            f"inputs/move-spacer{suffix}",
            [
                (
                    b"<w:p><w:r><w:t>Send reports",
                    b"<w:p><w:r><w:t>Spacer.</w:t></w:r></w:p><w:p><w:r><w:t>Send reports",
                )
            ],
        )
    if parts("inputs/pay") != parts("inputs/pay-comment"):
        raise ValueError("ZIP comment control changed package parts")
    pay = (FILES / "inputs/pay.docx").read_bytes()
    modified = (FILES / "inputs/pay-comment.docx").read_bytes()
    if pay[-2:] != b"\0\0" or modified != pay[:-2] + b"\x01\x001":
        raise ValueError("Expected only a one-byte ZIP comment")
    only(
        FILES / "api-3.2.0/pay-comment.docx",
        "controls/pay-space",
        [(b"<w:delText>old ", b'<w:delText xml:space="preserve">old ')],
    )
    for name, text in (("base", b"EUR 40,000 "), ("word", b"any ")):
        only(
            FILES / f"api-3.2.0/{name}-body.docx",
            f"controls/{name}-space",
            [(b"<w:delText>" + text, b'<w:delText xml:space="preserve">' + text)],
        )
    edits = []
    for tag, rid in ((b"moveTo", b"5"), (b"moveFrom", b"8")):
        anchor = b"</w:" + tag + b"></w:p>"
        edits.append(
            (anchor, anchor + b"<w:" + tag + b'RangeEnd w:id="' + rid + b'"/>')
        )
    only(FILES / "cli-17.2.0/word-body.docx", "controls/word-ends", edits)


def read_csv(name):
    with (HERE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def check_word():
    """Bind the UI observations to their packages without inferring UI counts from XML."""
    inputs = read_csv("word.csv")
    samples = {r["sample"]: r for r in inputs}
    if len(samples) != len(inputs):
        raise ValueError("Duplicate Word sample")
    for r in inputs:
        if digest(ROOT / r["input"]) != r["sha256"]:
            raise ValueError(f"Unexpected Word input {r['input']}")
    files = set((FILES / "word").glob("*.docx"))
    saves = read_csv("word-saves.csv")
    for r in saves:
        path = FILES / "word" / r["file"]
        files.remove(path)
        source = samples[r["sample"]]
        parts = read_package(path)
        core = parts.pop("docProps/core.xml")
        if (
            b"<cp:lastModifiedBy>Test Operator</cp:lastModifiedBy>" not in core
            or parts_digest(parts) != r["noncore_sha256"]
        ):
            raise ValueError(f"Unexpected Word parts in {path}")
        if source["comments"] != r["comments"]:
            raise ValueError(f"Changed Word comment count in {path}")
        fields = ("insertions", "deletions", "moves", "formatting")
        expected = [int(source[f]) for f in fields]
        if r["operation"] in ("accept", "reject"):
            expected = [0, 0, 0, 0]
            state = inspect(path)
            if state["revisions"] or state["ranges"]:
                raise ValueError(f"Remaining revisions in {path}")
        elif r["operation"] == "reject-any":
            expected[1] -= 1
        elif r["operation"] != "resave":
            raise ValueError(r["operation"])
        if expected != [int(r[f]) for f in fields]:
            raise ValueError(f"Unexpected Reviewing Pane counts for {path}")
    if files:
        raise ValueError(f"Unrecorded Word outputs {files}")
    print(f"Matched {len(inputs)} Word observations and {len(saves)} saved copies.")


def check_archive():
    files = {BASE, WORD, CLEAN, *FILES.rglob("*.docx")}
    files.update(HERE.glob("*.csv"))
    files.update(HERE.glob("*.json"))
    files.update((HERE / "capture.py", HERE / "evaluate.py"))
    for line in (HERE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        checksum, name = line.split("  ", 1)
        path = ROOT / name
        if path not in files or digest(path) != checksum:
            raise ValueError(f"Unexpected entry or digest mismatch for {path}")
        files.remove(path)
    if files:
        raise ValueError(f"Missing digests for {files}")


def replay(directories):
    check_archive()
    check_controls()
    check_word()
    entries = read_csv("observations.csv")
    expected = {(r["engine"], r["case"]): r for r in entries}
    if len(expected) != len(entries):
        raise ValueError("Duplicate observation")
    saved = [
        p
        for name in read_json(HERE / "engines.json")
        for p in (FILES / name).glob("*.docx")
    ]
    for path in saved:
        check_row(
            expected[path.parent.name, path.stem], measure(original(path.stem), path)
        )
    print(f"Checked {len(saved)} archived engine outputs and the controls.")
    for directory in directories:
        run = read_json(directory / "run.json")
        sample = read_json(HERE / "notices.json")[run["engine"]]
        for field, expected_value in sample.items():
            if field == "cases":
                if any(run[field][k] != v for k, v in expected_value.items()):
                    raise ValueError(f"Unexpected warning or note for {directory}")
            elif run.get(field) != expected_value:
                raise ValueError(f"Unexpected {field} for {directory}")
        results = list(rows(directory))
        name = results[0]["engine"]
        if {r["case"] for r in results} != {
            key for engine, key in expected if engine == name
        }:
            raise ValueError(f"Unexpected case list for {name}")
        for r in results:
            check_row(expected[name, r["case"]], r)
        print(f"Matched all {len(results)} cases for {name}.")
    print("Matching recorded losses is expected. This script does not run Word.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "captures",
        nargs="*",
        type=Path,
        help="Optional output directories from capture.py",
    )
    replay(parser.parse_args().captures)
