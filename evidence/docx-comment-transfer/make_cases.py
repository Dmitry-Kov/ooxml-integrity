"""Reproduce the comment-preservation experiment on fictional DOCX files."""
from __future__ import annotations

import argparse
import os
import subprocess
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx_editor import Document as Editor
from lxml import etree

from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
DOC = "word/document.xml"
COMMENTS = "word/comments.xml"
CASES = ("range", "point", "reference", "span")
PINS = {"python-docx": "1.2.0", "docx-editor": "0.9.0", "docxcompose": "2.2.0",
        "lxml": "6.2.1", "ooxml-integrity": "0.15.0"}


def synthetic(path: Path, case: str) -> None:
    d = Document()
    props = d.core_properties
    props.author = props.last_modified_by = "Workshop team"
    props.comments = ""
    if "Comment Reference" not in d.styles:
        d.styles.add_style("Comment Reference", WD_STYLE_TYPE.CHARACTER)
    if case == "cover":
        d.add_paragraph("Workshop plan.")
    else:
        first = d.add_paragraph("Please confirm ")
        date = first.add_run("Friday")
        first.add_run(".")
        second = d.add_paragraph("Book ")
        room = second.add_run("Room 12")
        second.add_run(" for the team.")
        third = d.add_paragraph()
        extra = third.add_run("Check capacity")
        third.add_run(" today.")
        d.add_comment(date, "Does Friday work?", author="Reviewer A", initials="A")
        d.add_comment([room, extra] if case == "span" else room,
                      "Is the room available?", author="Reviewer B", initials="B")

    buf = BytesIO()
    d.save(buf)
    parts = read_package(buf.getvalue())
    if case != "cover":
        comments = fromstring(parts[COMMENTS])
        for comment in comments.iter(W + "comment"):
            comment.set(W + "date", "2026-12-01T10:00:00Z")
        parts[COMMENTS] = etree.tostring(comments, encoding="UTF-8", xml_declaration=True)
    if case in ("point", "reference"):
        root = fromstring(parts[DOC])
        start = root.find(f".//{W}commentRangeStart[@{W}id='1']")
        end = root.find(f".//{W}commentRangeEnd[@{W}id='1']")
        if case == "point":
            end.addprevious(start)
        else:
            # Leave the reference run in exactly the position of the point control.
            start.getparent().remove(start)
            end.getparent().remove(end)
        parts[DOC] = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
    with ZipFile(path, "x") as z:
        for name, data in sorted(parts.items()):
            entry = ZipInfo(name, date_time=(2026, 12, 1, 10, 0, 0))
            entry.create_system = 3
            z.writestr(entry, data, compress_type=ZIP_DEFLATED)


def convert(directory: Path, path: Path, pandoc: str) -> None:
    def run(*args: str) -> None:
        subprocess.run([pandoc, *args], cwd=directory, check=True, timeout=60,
                       env={**os.environ, "SOURCE_DATE_EPOCH": "1796119200"})

    run(path.name, "--track-changes=all", "-o", "pandoc-direct.docx")
    run(path.name, "--track-changes=all", "--wrap=none", "-o", "intermediate.md")
    run("intermediate.md", "-o", "pandoc-markdown.docx")


def save_and_edit(directory: Path, path: Path) -> None:
    for method in ("save", "run", "paragraph"):
        doc = Document(path)
        paragraph = doc.paragraphs[1]
        if method == "run":
            run = paragraph.runs[0]
            run.text = run.text.replace("Book", "Reserve")
        elif method == "paragraph":
            paragraph.text = paragraph.text.replace("Book", "Reserve")
        doc.save(directory / f"python-{method}.docx")

    for method in ("save", "replace", "rewrite"):
        with TemporaryDirectory() as temp:
            editor = Editor.open(path, author="Reviewer C", workspace_dir=temp)
            try:
                paragraph = editor.list_paragraphs_structured(limit=None)[1]
                if method == "replace":
                    editor.replace("Book", "Reserve", paragraph=paragraph.ref)
                elif method == "rewrite":
                    editor.rewrite_paragraph(paragraph.ref, paragraph.text.replace("Book", "Reserve"))
                editor.save(directory / f"editor-{method}.docx")
            finally:
                editor.close()


def combine(directory: Path, source: Path, cover: Path) -> None:
    # Import after creating every source. Importing Composer changes
    # python-docx namespace bindings for core properties in this process.
    from docxcompose.composer import Composer

    for name, first, second in [("master", source, cover), ("append", cover, source)]:
        composer = Composer(Document(first))
        composer.append(Document(second))
        composer.save(directory / f"compose-{name}.docx")


def main(output: Path, pandoc: str) -> None:
    for name, pin in PINS.items():
        if version(name) != pin:
            raise ValueError(f"Need {name}=={pin}, found {version(name)}")
    if Path(pandoc).is_file():
        pandoc = str(Path(pandoc).resolve())
    banner = subprocess.check_output([pandoc, "--version"], text=True, timeout=10).splitlines()[0]
    if banner != "pandoc 3.14":
        raise ValueError(f"Need pandoc 3.14, found {banner}")
    output.mkdir(parents=True)
    cover = output / "cover.docx"
    synthetic(cover, "cover")
    for case in CASES:
        folder = output / case
        folder.mkdir()
        source = folder / "source.docx"
        synthetic(source, case)
        convert(folder, source, pandoc)
        save_and_edit(folder, source)
    for case in CASES:
        folder = output / case
        combine(folder, folder / "source.docx", cover)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pandoc", default="pandoc")
    args = parser.parse_args()
    main(args.output.resolve(), args.pandoc)
    print(f"Created samples in {args.output}")
