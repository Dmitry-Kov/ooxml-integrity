"""Write the synthetic pairs of this check and what Word is expected to read.

    python evidence/docx-rewording-history/word/cases.py NEW_DIRECTORY

Every pair comes from corpus/base.docx. The directory must not exist.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from conftest import read_part, repack  # noqa: E402
from test_rewording_review_history import deleted, ins, package, run  # noqa: E402

OLD = deleted("ity agreement", number=901)
EDITOR = dict(number=950, author="Editor", date="2026-12-01T00:00:00Z")
PENDING = run("Payment of the ") + ins("milestone fee 40", number=11) + run(" is due in ") + (
    deleted("March 31", number=12)) + run("April")

#: name -> (story, before, after, what is done before reading, text before, text after)
CASES = {
    "gone-header": ("header", run("Confidential") + OLD, OLD, "accept", "Confidential", ""),
    "gone-footnote": ("footnote", run("Confidential") + OLD, OLD, "accept", "Confidential", ""),
    "gone-endnote": ("endnote", run("Confidential") + OLD, OLD, "accept", "Confidential", ""),
    "tracked-deletion": ("header", run("Confidential") + OLD, deleted("Confidential", **EDITOR) + OLD,
                         "reject", "Confidentiality agreement", "Confidentiality agreement"),
    "changed-insertion": ("header", PENDING, PENDING.replace("fee 40", "fee 90").replace("of the", "of a"),
                          "accept", "Payment of the milestone fee 40 is due in April",
                          "Payment of a milestone fee 90 is due in April"),
    "changed-deletion": ("header", PENDING, PENDING.replace("March 31", "March 13"), "reject",
                         "Payment of the  is due in March 31April", "Payment of the  is due in March 13April"),
    "kept-revisions": ("header", PENDING, PENDING.replace("of the", "of a"), "reject",
                       "Payment of the  is due in March 31April", "Payment of a  is due in March 31April"),
}


def written(path: Path, story: str, item: str) -> Path:
    base = ROOT / "corpus/base.docx"
    if story == "footnote":
        # Keep the other note and the separators, so that every reference resolves.
        old = run(" Measured across the reference corpus, Q2 2026.")
        xml = read_part(base, "word/footnotes.xml")
        assert xml.count(old) == 1
        return repack(base, path, {"word/footnotes.xml": xml.replace(old, item).encode()})
    package(base, path, story, item)
    if story == "endnote":
        document = read_part(path, "word/document.xml")
        anchor = "</w:p>"
        shown = '<w:r><w:endnoteReference w:id="1"/></w:r>' + anchor
        repack(path, path.with_suffix(".tmp"), {"word/document.xml": document.replace(anchor, shown, 1).encode()})
        path.with_suffix(".tmp").replace(path)
    return path


def main() -> int:
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True)
    out = {}
    for name, (story, before, after, action, *expected) in CASES.items():
        for side, item, text in zip(("before", "after"), (before, after), expected):
            path = written(directory / f"OOHistory-{name}-{side}.docx", story, item)
            out[path.name] = {"story": story, "action": action, "expected": text,
                              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
