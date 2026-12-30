"""Generate every placement of up to four comments on four clauses in memory."""
from __future__ import annotations

from collections import Counter
from io import BytesIO
from itertools import product

from docx import Document
from docx.enum.style import WD_STYLE_TYPE

from ooxml_integrity import ERROR, verify

CLAUSES = ("Fee", "Renewal", "Notice", "Delivery")
AUTHORS = ("Ann", "Ben", "Cal", "Dee")


def document(positions: tuple[int, ...]) -> bytes:
    doc = Document()
    if "Comment Reference" not in doc.styles:
        doc.styles.add_style("Comment Reference", WD_STYLE_TYPE.CHARACTER)
    runs = []
    for clause in CLAUSES:
        paragraph = doc.add_paragraph("Please confirm ")
        runs.append(paragraph.add_run(clause))
        paragraph.add_run(" conditions.")
    for author, position in zip(AUTHORS, positions):
        doc.add_comment(runs[position], text="Note by " + author, author=author)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def measure() -> None:
    totals: Counter[str] = Counter()
    for size in range(1, len(AUTHORS) + 1):
        source = document(tuple(range(size)))
        for positions in product(range(len(CLAUSES)), repeat=size):
            # Start with the requested placements, independently of the XML reader.
            changed = {i for i, j in enumerate(positions) if i != j}
            pairs = {(i, j) for i, j in enumerate(positions)
                     if i < j < size and positions[j] == i
                     and positions.count(i) == positions.count(j) == 1}
            unpaired = changed - {i for pair in pairs for i in pair}
            expected = {(AUTHORS[i], CLAUSES[i], CLAUSES[positions[i]]) for i in unpaired}
            report = verify(document(positions), against=source, coverage=False)
            actual = {(f.extra["author"], f.extra["before"], f.extra["after"])
                      for f in report.findings if f.code == "FID021"}
            codes = Counter(f.code for f in report.findings)
            assert actual == expected, (positions, actual, expected)
            assert codes["FID017"] == len(pairs) and codes["FID021"] == len(expected), positions
            assert len(report.findings) == len(pairs) + len(expected), positions
            assert all(f.severity == ERROR for f in report.findings), positions
            assert report.exit_code == int(bool(changed)), positions
            totals["cases"] += 1
            totals["unchanged"] += int(not changed)
            totals.update(codes)
    print(dict(totals))


if __name__ == "__main__":
    measure()
