"""Make the originals and anonymized copies for the Word check.

    python prepare.py --corpora CORPORA --out NEW_DIRECTORY > inputs.json

Writes OOWord-NN-original.docx and OOWord-NN-copy.docx for each case and the
broken control, and prints their SHA-256. Each copy has a fixed seed.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
from ooxml_integrity.anonymize import anonymize  # noqa: E402

LO = "libreoffice/sw/qa/extras/"
OXS = "open-xml-sdk/test/DocumentFormat.OpenXml.Tests.Assets/assets/TestFiles/"
# What the new rules take out or replace in each document.
PUBLIC = [
    ("tdf124398.docx", "a chart and its Excel workbook only in a shape's second copy"),
    ("tdf124398_groupshapeChart.docx", "a chart in a group of shapes, and its second copy"),
    ("groupshape-picture.docx", "a picture and alternative text in a group's second copy"),
    ("60316.docx", "alternative text in a shape's second copy, written by Word 16"),
    ("protected_sample.docx", "a protection password"),
    ("tdf66398_permissions.docx", "a protection password beside editable ranges"),
    ("signature-line-all-props-set.docx", "a signature line"),
    ("svg.docx", "an SVG picture with its PNG"),
    ("tdf89731.docx", "a style id in the settings and a former list number"),
    ("tdf117504_numberingIndent.docx", "list names"),
    ("fdo78432.docx", "linked text boxes that name each other"),
    ("chart-prop.docx", "chart number formats"),
    ("n820504.docx", "a web add-in"),
    ("mailmerge.docx", "record keys of a mail merge"),
]
BROKEN = "evidence/review-history-benchmark/captures/codex-1/K5-S1-comment.docx"
WNE = "http://schemas.microsoft.com/office/word/2006/wordml"


def rewritten(source: Path, target: Path, edits: dict[str, bytes]) -> None:
    with ZipFile(source) as z, ZipFile(target, "w", ZIP_DEFLATED) as out:
        for name in z.namelist():
            out.writestr(name, edits.pop(name, None) or z.read(name))
        for name, data in edits.items():
            out.writestr(name, data)


def with_reaction(target: Path) -> None:
    """Word's review record, with a reaction to its first comment."""
    source, part = ROOT / "evidence/review-history-benchmark/sources/word-review.docx", "word/commentsExtensible.xml"
    xml = ZipFile(source).read(part).decode()
    start = xml.index("<w16cex:commentExtensible ")
    end = xml.index("/>", start)
    reaction = (
        '><w16cex:extLst><w16:ext w16:uri="{CE6994B0-6A32-4C9F-8C6B-6E91EDA988CE}">'
        '<cr:reactions xmlns:cr="http://schemas.microsoft.com/office/comments/2020/reactions">'
        '<cr:reaction reactionType="1"><cr:reactionInfo dateUtc="2026-09-29T10:00:00Z">'
        '<cr:user userId="Jane Roe" userProvider="None" userName="Jane Roe"/></cr:reactionInfo>'
        "</cr:reaction></cr:reactions></w16:ext></w16cex:extLst></w16cex:commentExtensible>")
    rewritten(source, target, {part: (xml[:end] + reaction + xml[end + 2:]).encode()})


def with_shortcut(target: Path) -> None:
    """The reference contract, with a keyboard shortcut that applies a custom style."""
    source = ROOT / "corpus/base.docx"
    z = ZipFile(source)
    types, rels, styles = (z.read(n).decode() for n in (
        "[Content_Types].xml", "word/_rels/document.xml.rels", "word/styles.xml"))
    argument = base64.b64encode(b"\x02\x00" + "Client Clause".encode("utf-16-le")).decode()
    rewritten(source, target, {
        "[Content_Types].xml": types.replace("</Types>", (
            '<Override PartName="/word/customizations.xml" '
            'ContentType="application/vnd.ms-word.keyMapCustomizations+xml"/></Types>')).encode(),
        "word/_rels/document.xml.rels": rels.replace("</Relationships>", (
            '<Relationship Id="rIdKeys" Type="http://schemas.microsoft.com/office/2006/relationships/'
            'keyMapCustomizations" Target="customizations.xml"/></Relationships>')).encode(),
        "word/styles.xml": styles.replace("</w:styles>", (
            '<w:style w:type="paragraph" w:customStyle="1" w:styleId="ClientClause">'
            '<w:name w:val="Client Clause"/><w:qFormat/></w:style></w:styles>')).encode(),
        "word/customizations.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><wne:tcg xmlns:wne="{WNE}">'
            '<wne:keymaps><wne:keymap wne:kcmPrimary="0631"><wne:acd wne:acdName="acd0"/></wne:keymap>'
            '</wne:keymaps><wne:toolbars><wne:acdManifest><wne:acdEntry wne:acdName="acd0"/>'
            f'</wne:acdManifest></wne:toolbars><wne:acds><wne:acd wne:argValue="{argument}" '
            'wne:acdName="acd0" wne:fciIndexBasedOn="0065"/></wne:acds></wne:tcg>').encode()})


def with_former_number(target: Path) -> None:
    """The reference contract, with a list number Word counts itself and the same
    number as the one before a tracked change. Used in the second pass."""
    source, part = ROOT / "corpus/base.docx", "word/document.xml"
    xml = ZipFile(source).read(part).decode()
    at = xml.index("<w:body>") + len("<w:body>")
    field = (
        '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> LISTNUM '
        '</w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"><w:numberingChange w:id="9001" '
        'w:author="Reviewer" w:date="2026-09-29T10:00:00Z" w:original="1)"/></w:fldChar></w:r>'
        '<w:r><w:t xml:space="preserve"> First item</w:t></w:r></w:p>')
    rewritten(source, target, {part: (xml[:at] + field + xml[at:]).encode()})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--second-pass", action="store_true", help="only the former list number")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    rows = []

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def add(original: Path, name: str, contains: str) -> None:
        number = f"{len(rows) + 1:02}"
        copy = args.out / f"OOWord-{number}-copy.docx"
        with tempfile.TemporaryDirectory() as scratch:
            report = anonymize([original], scratch, rng=random.Random(f"word-check/{name}"))
            shutil.move(str(report.outputs[0]), copy)
        rows.append({"n": number, "document": name, "contains": contains, "passed": report.passed,
                     "original_sha256": sha(original), "copy_sha256": sha(copy)})

    if args.second_pass:
        original = args.out / "OOWord-01-original.docx"
        with_former_number(original)
        add(original, "former list number (synthetic)", "the number a list item had before a change")
        print(json.dumps({"pairs": rows}, indent=1))
        return
    corpora = args.corpora.expanduser()
    for name, contains in PUBLIC:
        source = sorted(corpora.rglob(name))[0]
        original = args.out / f"OOWord-{len(rows) + 1:02}-original.docx"
        shutil.copyfile(source, original)
        add(original, str(source.relative_to(corpora)), contains)
    for name, make, contains in (
            ("reaction (synthetic)", with_reaction, "a reaction to a comment"),
            ("shortcut (synthetic)", with_shortcut, "a keyboard shortcut for a custom style")):
        original = args.out / f"OOWord-{len(rows) + 1:02}-original.docx"
        make(original)
        add(original, name, contains)
    broken = args.out / "OOWord-00-broken.docx"
    shutil.copyfile(ROOT / BROKEN, broken)
    print(json.dumps({"broken_control": {"document": BROKEN, "sha256": sha(broken)}, "pairs": rows}, indent=1))


if __name__ == "__main__":
    main()
