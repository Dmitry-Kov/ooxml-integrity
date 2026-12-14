"""Check the captured Word observations and replay the two CLI invocations."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = ROOT / "examples" / "docx-comment-transfer"
CASES = ("range", "point", "reference", "span")
ROUTES = (
    "python-save", "editor-save", "pandoc-direct", "pandoc-markdown",
    "python-run", "python-paragraph", "editor-replace", "editor-rewrite",
    "compose-master", "compose-append",
)
EDITS = {"python-run", "python-paragraph", "editor-replace", "editor-rewrite"}
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CHECKER = "0.15.0"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paragraphs(route: str) -> list[str]:
    verb = "Reserve" if route in EDITS else "Book"
    lines = ["Please confirm Friday.", f"{verb} Room 12 for the team.", "Check capacity today."]
    cover = ["Workshop plan."]
    if route == "compose-master":
        return lines + cover
    if route == "compose-append":
        return cover + lines
    return lines


def expected(case: str, route: str) -> list[tuple[str, str, str, str]]:
    """Word's visible text before the scope disambiguates zero-length anchors."""
    body = "\n".join(paragraphs(route))
    room = body.index("Room 12")
    if case in {"point", "reference"}:
        room += len("Room 12")
        selected = ""
    elif case == "range":
        selected = "Room 12"
    elif case == "span":
        selected = "Room 12 for the team.\nCheck capacity"
    else:
        raise ValueError(case)
    return [
        ("Reviewer A", "Does Friday work?", body[:body.index("Friday")], "Friday"),
        ("Reviewer B", "Is the room available?", body[:room], selected),
    ]


def outcome(sample: dict, case: str, route: str) -> str:
    """Classify only observed outcomes. Unexpected edits require human review."""
    if sample["opened"] == "recovery-declined" and "comments" not in sample:
        return "recovery"
    if sample["opened"] != "normal":
        raise ValueError("No reader observation")
    observed = []
    for note in sample["comments"]:
        if note["start"] < 0 or note["end"] - note["start"] != len(note["selection"]):
            raise ValueError("Inconsistent range length")
        observed.append(tuple(note[k] for k in ("author", "message", "before", "selection")))
    first, second = expected(case, route)
    if sorted(observed) == [first, second]:
        return "kept"
    if observed == [first]:
        return "missing"
    author, message, before, selection = second
    if selection and sorted(observed) == [first, (author, message, before + selection, "")]:
        return "collapsed"
    raise ValueError(f"Unclassified comment change in {case}/{route}")


def snapshot(path: Path) -> tuple:
    """Compare the relevant XML in these simple fixtures, independently of CLI findings."""
    parts = read_package(path)
    body = fromstring(parts["word/document.xml"]).find(W + "body")
    lines, events = [], []
    tags = {W + tag: tag for tag in ("commentRangeStart", "commentRangeEnd", "commentReference")}
    for index, p in enumerate(body.findall(W + "p")):
        text = ""
        for node in p.iter():
            if node.tag == W + "t":
                text += node.text or ""
            elif node.tag in tags:
                events.append((index, len(text), tags[node.tag], node.get(W + "id")))
        lines.append(text)
    messages = []
    if "word/comments.xml" in parts:
        for comment in fromstring(parts["word/comments.xml"]).findall(W + "comment"):
            text = "".join(node.text or "" for node in comment.iter(W + "t"))
            messages.append((comment.get(W + "id"), comment.get(W + "author"), text))
    return lines, events, messages


def observations() -> dict[str, dict]:
    samples = json.loads((HERE / "word.json").read_text(encoding="utf-8"))["samples"]
    names = {f"{case}/{route}.docx" for case in CASES for route in ("source", *ROUTES)}
    if samples.keys() != names:
        raise ValueError("Unexpected set of Word observations")
    results = {}
    for name in sorted(names):
        sample = samples[name]
        path = FILES / name
        case, route = path.parent.name, path.stem
        if digest(path) != sample["sha256"]:
            raise ValueError(f"Word read different bytes for {name}")
        if snapshot(path)[0] != paragraphs(route):
            raise ValueError(f"Unexpected document text in {name}")
        label = outcome(sample, case, route)
        if route == "source":
            if label != "kept":
                raise ValueError(f"Invalid source control for {case}")
        else:
            results[name] = {"word": label}
    return results


def run_cli(path: Path, *, against: bool) -> dict:
    args = [sys.executable, "-m", "ooxml_integrity", "check", str(path), "--no-config", "--json"]
    if against:
        args.extend(["--against", str(path.parent / "source.docx")])
    run = subprocess.run(args, capture_output=True, text=True, timeout=30)
    if run.returncode not in (0, 1):
        raise RuntimeError(run.stderr or run.stdout)
    report = json.loads(run.stdout)
    if report["version"] != CHECKER or report["fail_on"] != "error":
        raise ValueError(f"Use the published {CHECKER} and the default error threshold")
    [entry] = report["files"]
    findings = sorted(f["severity"] + ":" + f["code"] for f in entry["findings"])
    if run.returncode != int(any(f.startswith("error:") for f in findings)):
        raise ValueError(f"Exit status and diagnostics disagree on {path.name}")
    return {"exit": run.returncode, "findings": findings}


def measure(directory: Path) -> dict:
    results = observations()
    if snapshot(directory / "cover.docx") != (["Workshop plan."], [], []):
        raise ValueError("Invalid cover")
    for case in CASES:
        intermediate = Path(case) / "intermediate.md"
        if (directory / intermediate).read_text(encoding="utf-8") != (FILES / intermediate).read_text(encoding="utf-8"):
            raise ValueError(f"Markdown changed in {case}")
        for route in ("source", *ROUTES):
            name = f"{case}/{route}.docx"
            path = directory / name
            if directory != FILES and snapshot(path) != snapshot(FILES / name):
                raise ValueError(f"Document text, marker positions or comment definitions changed in {name}")
            check = run_cli(path, against=False)
            if route == "source":
                if check["findings"]:
                    raise ValueError(f"Unexpected source findings for {case}")
                continue
            results[name].update(check=check, against=run_cli(path, against=True))
    return {"checker": CHECKER, "results": results}


def verify(directory: Path) -> None:
    for line in (HERE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        sha, name = line.split("  ", 1)
        if digest(ROOT / name) != sha:
            raise ValueError(f"Checksum mismatch for {name}")
    recorded = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    actual = measure(directory)
    if actual != recorded:
        differences = [name for name, row in actual["results"].items()
                       if recorded["results"].get(name) != row]
        raise ValueError(f"Different results for {differences}")
    rows = list(actual["results"].values())
    print(f"Matched records for {len(rows)} outputs and {len(CASES)} sources.")
    print("Recorded Word observations:", dict(Counter(row["word"] for row in rows)))
    for key in ("check", "against"):
        print(key, "with exit 1:", sum(row[key]["exit"] for row in rows))
    print("Reader results apply only to the recorded hashes. This replay does not run Word.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, default=FILES, help="New output directory from make_cases.py")
    verify(parser.parse_args().replay.resolve())
