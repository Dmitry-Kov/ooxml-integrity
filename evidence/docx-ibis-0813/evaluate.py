"""Replay the ibisOffice #419 observations on recorded or regenerated files."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from ooxml_integrity import verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXAMPLES = ROOT / "examples"
FILES = EXAMPLES / "docx-ibis-0813"
OLD, NEW = "3eb7355f", "v0.8.13"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MARKS = {
    W + "commentRangeStart": "start",
    W + "commentRangeEnd": "end",
    W + "commentReference": "ref",
}
# Visible split offsets in the source paragraph, then the expected endpoints.
# Paragraph numbers start at one, offsets at zero. Spaces count.
WORKSHOP = {
    "unchanged": ((), (2, 52), (2, 66)),
    "before": ((36,), (3, 16), (3, 30)),
    "inside": ((58,), (2, 52), (3, 8)),
    "after": ((67,), (2, 52), (2, 66)),
    "boundary": ((52,), (3, 0), (3, 14)),
    "twice": ((58, 61), (2, 52), (4, 5)),
}
TRANSFER = ("point", "reference", "span")
CASES = (*WORKSHOP, "first", "second", *TRANSFER, "two")
REIMPORT = ("inside", "second", "point", "reference")
# On the earlier build a prefix of the intended markers survived. Retain these
# losses explicitly, including the untouched control anchor in the first paragraph.
SURVIVED = {
    "before": 0,
    "inside": 1,
    "second": 0,
    "boundary": 0,
    "twice": 1,
    "point": 3,
    "reference": 3,
    "span": 4,
    "two": 0,
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def source(case: str) -> Path | None:
    if case in WORKSHOP:
        return EXAMPLES / "docx-review/source.docx"
    if case in TRANSFER:
        return EXAMPLES / "docx-comment-transfer" / case / "source.docx"
    return None


def anchors(cid: int, start: tuple, end: tuple) -> list:
    return [[*start, "start", cid], [*end, "end", cid], [*end, "ref", cid]]


def expected(case: str) -> dict:
    """Independent expectations for the intended edit, without the checker."""
    title = "Workshop delivery plan"
    if case in WORKSHOP:
        cuts, start, end = WORKSHOP[case]
        line = "We will review the draft on Monday. Please send the final schedule by Friday."
        indices = (0, *cuts, len(line))
        paragraphs = [title] + [line[i:j] for i, j in zip(indices, indices[1:])]
        paragraphs += [
            "The agenda includes a short practice session.",
            "Please send the slides to all facilitators.",
        ]
        comments = [[0, "Reviewer A", "Does this include the room assignments?"]]
        markers = anchors(0, start, end)
    elif case in TRANSFER:
        paragraphs = ["Please confirm Friday."]
        comments = [
            [0, "Reviewer A", "Does Friday work?"],
            [1, "Reviewer B", "Is the room available?"],
        ]
        markers = anchors(0, (1, 15), (1, 21))
        if case == "span":
            paragraphs += ["Book Room 12 for the team.", "Check ", "capacity today."]
            markers += anchors(1, (2, 5), (4, 8))
        else:
            paragraphs += ["Book ", "Room 12 for the team.", "Check capacity today."]
            markers += (
                anchors(1, (3, 7), (3, 7)) if case == "point" else [[3, 7, "ref", 1]]
            )
    elif case in ("first", "second"):
        paragraphs = ([title] if case == "second" else []) + [
            "Please send the schedule. "
        ]
        comments = [[0, "Reviewer A", "Check the room list."]]
        markers = anchors(0, (len(paragraphs), 0), (len(paragraphs), 26))
    elif case == "two":
        paragraphs = ["Plan", "Room 12 Café ☕"]
        comments = [
            [0, "Reviewer A", "Check the room."],
            [1, "Reviewer B", "Bring mugs."],
        ]
        markers = anchors(0, (2, 0), (2, 7)) + anchors(1, (2, 7), (2, 14))
    else:
        raise ValueError(case)
    return {"paragraphs": paragraphs, "comments": comments, "markers": markers}


def xml(path: Path) -> tuple[dict, list]:
    """Read only the simple paragraphs, comments and insertions in this corpus."""
    parts = read_package(path)
    body = fromstring(parts["word/document.xml"]).find(W + "body")
    if body is None:
        raise ValueError(f"Missing document body in {path}")
    paragraphs, markers = [], []
    direct = body.findall(W + "p")
    if list(body.iter(W + "p")) != direct:
        raise ValueError(f"Unexpected nested paragraphs in {path}")
    for index, p in enumerate(direct, 1):
        text = ""
        for node in p.iter():
            if node.tag == W + "t":
                text += node.text or ""
            elif node.tag in MARKS:
                markers.append(
                    [index, len(text), MARKS[node.tag], int(node.attrib[W + "id"])]
                )
        paragraphs.append(text)

    def message(node):
        return [
            node.get(W + "author"),
            "".join(t.text or "" for t in node.iter(W + "t")),
        ]

    comments = [
        [int(c.attrib[W + "id"]), *message(c)]
        for c in fromstring(parts["word/comments.xml"]).findall(W + "comment")
    ]
    insertions = [message(node) for node in body.iter(W + "ins")]
    return {
        "paragraphs": paragraphs,
        "markers": markers,
        "comments": comments,
    }, insertions


def check_model(record: dict, wanted: dict, label: str) -> None:
    """Check CriticMarkup at each reference, including the message and author."""
    if {key: record[key] for key in wanted} != wanted:
        raise ValueError(f"Unexpected editor or reloaded state in {label}")
    lines = wanted["paragraphs"].copy()
    for p, offset, kind, cid in reversed(wanted["markers"]):
        if kind == "ref":
            _, author, text = wanted["comments"][cid]
            token = f"{{>>{author}: {text}<<}}"
            lines[p - 1] = lines[p - 1][:offset] + token + lines[p - 1][offset:]
    body = "\n\n".join(lines).replace("short ", "{++short ++}") + "\n"
    md = record["markdown"]
    if md.startswith("---\n"):
        md = md.partition("\n---\n\n")[2]
    if md != body:
        raise ValueError(f"Unexpected Markdown body in {label}")


def check_docx(case: str, row: dict, path: Path, previous: bool) -> bool:
    intended = expected(case)
    check_model(row["edited"], intended, str(path))
    count = SURVIVED.get(case) if previous else None
    saved = dict(intended, markers=intended["markers"][:count])
    actual, inserted = xml(path)
    if actual != saved or inserted != (
        [["Reviewer A", "short "]] if case in WORKSHOP else []
    ):
        raise ValueError(f"Unexpected XML in {path}")
    check_model(row["reloaded"], saved, str(path))
    if row["identical_resave"] is not True:
        raise ValueError(f"Second engine save changed bytes in {path}")
    return actual == intended


def check_reimport(case: str, path: Path) -> None:
    # An additional Markdown import can change selection and revision attribution.
    wanted = expected(case)
    inserted = []
    if case == "inside":
        wanted["paragraphs"][1] = wanted["paragraphs"][1].rstrip()
        wanted["markers"] = anchors(0, (3, 0), (3, 8))
        inserted = [["Author", "short "]]
    elif case in ("point", "reference"):
        wanted["paragraphs"][1] = "Book"
        wanted["markers"] = anchors(0, (1, 0), (1, 21)) + anchors(1, (3, 0), (3, 7))
    if xml(path) != (wanted, inserted):
        raise ValueError(f"Unexpected extra Markdown import in {path}")


def diagnostics(path: Path, against: Path | None) -> dict:
    report = verify(path, against=against, coverage=False)
    result = {
        "exit": report.exit_code,
        "findings": sorted(f"{f.severity.value}:{f.code}" for f in report.findings),
    }
    lost = [f.extra["tag"] for f in report.findings if f.code == "FID001"]
    if lost:
        result["FID001_tags"] = sorted(lost)
    return result


def measure(directory: Path | None = None) -> dict:
    documents = directory or FILES
    logs = directory or HERE
    results = {}
    for version in (OLD, NEW):
        folder = documents / version
        records = load(logs / version / "model.json")
        if set(records) != set(CASES):
            raise ValueError(f"Unexpected cases for {version}")
        for case in CASES:
            path = folder / (case + ".docx")
            kept = check_docx(case, records[case], path, version == OLD)
            results[f"{version}/{path.name}"] = {
                "markers_preserved": kept,
                **diagnostics(path, source(case)),
            }
    release = documents / NEW
    records = load(logs / NEW / "model.json")
    if (
        records["point"]["reloaded"]["markdown"]
        != records["reference"]["reloaded"]["markdown"]
    ):
        raise ValueError("The two point representations now export differently")
    reimported = release / "reimport"
    if digest(reimported / "point.docx") != digest(reimported / "reference.docx"):
        raise ValueError("The two point reimports now differ")
    if digest(reimported / "second.docx") != digest(release / "second.docx"):
        raise ValueError("The Markdown control changed on reimport")
    for case in REIMPORT:
        path = reimported / (case + ".docx")
        check_reimport(case, path)
        results[f"{NEW}/reimport/{path.name}"] = diagnostics(path, release / path.name)
    return results


def verify_archive() -> None:
    files = {HERE / name for name in ("ibis_419.rs", "results.json", "word.json")}
    for version in (OLD, NEW):
        files.add(HERE / version / "model.json")
        files.update(FILES / version / (case + ".docx") for case in CASES)
    files.update(FILES / NEW / "reimport" / (case + ".docx") for case in REIMPORT)
    for case in CASES:
        original = source(case)
        if original is not None:
            files.add(original)
    for line in (HERE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        sha, name = line.split("  ", 1)
        path = ROOT / name
        if path not in files or digest(path) != sha:
            raise ValueError(f"Unexpected entry or checksum mismatch for {name}")
        files.remove(path)
    if files:
        raise ValueError(f"Missing checksums for {files}")


def check_highlights(path: Path, row: dict) -> None:
    """Compare only observed words, ignoring unmeasured spaces at each edge."""
    snapshot, insertions = xml(path)
    if "insertion" in row:
        [(author, text)] = insertions
        if (
            text.strip() != row["insertion"]
            or row.get("insertion_author", author) != author
        ):
            raise ValueError(f"Unexpected insertion in {path}")
    if "visible_words" not in row:
        return
    words = []
    for cid, _, _ in snapshot["comments"]:
        start, end, _ = [m for m in snapshot["markers"] if m[-1] == cid]
        lines = snapshot["paragraphs"][start[0] - 1 : end[0]]
        lines[-1] = lines[-1][: end[1]]
        if start[:2] == end[:2]:
            if not lines[0].endswith(row["point_after"]):
                raise ValueError(f"Unexpected point location in {path}")
        lines[0] = lines[0][start[1] :]
        words.append("\n".join(line.strip() for line in lines))
    if words != row["visible_words"]:
        raise ValueError(f"Unexpected highlighted words in {path}")


def check_word() -> int:
    """Bind the UI log to the files actually opened. A replay never runs Word."""
    samples = load(HERE / "word.json")["samples"]
    names = {f"{OLD}/{case}.docx" for case in ("before", "inside", "second")}
    names.update(f"{NEW}/{case}.docx" for case in CASES)
    names.update(f"{NEW}/reimport/{case}.docx" for case in ("inside", "point"))
    if set(samples) != names:
        raise ValueError("Unexpected set of Word observations")
    for name, row in samples.items():
        path = FILES / name
        if row["sha256"] != digest(path):
            raise ValueError(f"Word opened a different file for {name}")
        check_highlights(path, row)
        expected_comments = (
            []
            if name.startswith(OLD + "/")
            else [[author, text] for _, author, text in expected(path.stem)["comments"]]
        )
        if (
            row["comments"] != len(expected_comments)
            or sorted(row["messages"]) != expected_comments
        ):
            raise ValueError(f"Unexpected visible messages in {name}")
    return len(samples)


def replay(directory: Path | None = None) -> None:
    verify_archive()
    count = check_word()
    results = measure(directory)
    if results != load(HERE / "results.json"):
        raise ValueError("Unexpected marker or checker results")
    for version in (OLD, NEW):
        kept = sum(
            results[f"{version}/{case}.docx"]["markers_preserved"] for case in CASES
        )
        print(f"{version} kept the expected markers in {kept}/{len(CASES)} files.")
    print(
        f"Matched {len(REIMPORT)} extra Markdown imports and {count} stored Word observations."
    )
    print("This replay does not run Word.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replay",
        metavar="DIR",
        type=Path,
        help="Root of a new capture containing both builds",
    )
    replay(parser.parse_args().replay)
