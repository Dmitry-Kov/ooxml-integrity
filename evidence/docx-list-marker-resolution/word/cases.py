"""Write synthetic documents that each ask Word which list marker a paragraph shows.

    python evidence/docx-list-marker-resolution/word/cases.py NEW_DIRECTORY [ROUND] > CASES.json

Every document is corpus/base.docx with another body, numbering part and, where
a case needs it, styles. Each paragraph's text names its case. Each level's
marker names the level, so the marker Word shows says which one it chose. The
directory must not exist. ROUND is second, third or fourth. See PROTOCOL.md.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from conftest import read_part, repack  # noqa: E402

BASE = ROOT / "corpus/base.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NAMESPACES = (f'xmlns:w="{W}" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
              'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
              'xmlns:unk="urn:example:unknown-to-every-reader" mc:Ignorable="w14 unk"')


def level(index, text, style=""):
    link = f'<w:pStyle w:val="{style}"/>' if style else ""
    return (f'<w:lvl w:ilvl="{index}"><w:start w:val="1"/><w:numFmt w:val="bullet"/>{link}'
            f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/></w:lvl>')


def abstract(number, *levels, link=""):
    return (f'<w:abstractNum w:abstractNumId="{number}"><w:multiLevelType w:val="multilevel"/>'
            f'{link}{"".join(levels)}</w:abstractNum>')


def num(number, target, override=""):
    return f'<w:num w:numId="{number}"><w:abstractNumId w:val="{target}"/>{override}</w:num>'


def override(index, body):
    return f'<w:lvlOverride w:ilvl="{index}">{body}</w:lvlOverride>'


def numpr(number=None, index=None):
    return ("<w:numPr>" + (f'<w:ilvl w:val="{index}"/>' if index is not None else "")
            + (f'<w:numId w:val="{number}"/>' if number is not None else "") + "</w:numPr>")


def style(name, properties="", based="Normal", kind="paragraph"):
    parent = f'<w:basedOn w:val="{based}"/>' if based and kind == "paragraph" else ""
    return (f'<w:style w:type="{kind}" w:customStyle="1" w:styleId="{name}"><w:name w:val="{name}"/>'
            f"{parent}<w:pPr>{properties}</w:pPr></w:style>")


def paragraph(label, style_name="", properties=""):
    named = f'<w:pStyle w:val="{style_name}"/>' if style_name else ""
    return f"<w:p><w:pPr>{named}{properties}</w:pPr><w:r><w:t>{label}</w:t></w:r></w:p>"


def branches(*items):
    """mc:AlternateContent of (required prefix or None for the fallback, content)."""
    inside = "".join(f'<mc:Choice Requires="{prefix}">{body}</mc:Choice>' if prefix
                     else f"<mc:Fallback>{body}</mc:Fallback>" for prefix, body in items)
    return f"<mc:AlternateContent>{inside}</mc:AlternateContent>"


PLAIN = abstract(0, level(0, "A0"), level(1, "A1"))

#: document -> (abstractNums, nums, styles, [(label, paragraph arguments, expected marker)])
DOCUMENTS = {
    "ids-and-styles": (
        abstract(0, level(0, "A0"), level(1, "A1"), level(2, "A2", "Third"), level(3, "A3", "Fourth"))
        + abstract(1, link='<w:numStyleLink w:val="House"/>')
        + abstract(2, level(0, "H0"), level(1, "H1"), link='<w:styleLink w:val="House"/>')
        + abstract("03", level("00", "P0"), level("01", "P1"))
        + abstract(4, link='<w:numStyleLink w:val="Office"/>'),
        num(1, 0) + num(2, 1) + num(3, 0, override(0, level(0, "O0")))
        + num(4, 0, override(0, '<w:startOverride w:val="3"/>'))
        + num(5, 2, override(0, level(0, "HO0"))) + num(6, 3) + num("07", "00")
        + num(8, 0, override("00", level("00", "Z0"))) + num(9, 4),
        style("Item", numpr(1)) + style("Deeper", numpr(index=1), "Item") + style("Child", "", "Deeper")
        + style("Third", numpr(1, 0)) + style("Fourth", numpr(1)) + style("ThirdChild", "", "Third")
        + style("Plain", numpr(0), "Item") + style("Padded", numpr("01", "01"))
        + style("House", numpr(5), kind="numbering") + style("Office", numpr(1), kind="numbering"),
        [("direct", ("", numpr(1, 1)), "A1"), ("direct-padded", ("", numpr("01", "01")), "A1"),
         ("style", ("Item",), "A0"), ("style-level", ("Deeper",), "A1"), ("style-child", ("Child",), "A1"),
         ("style-padded", ("Padded",), "A1"),
         ("linked-level-over-ilvl", ("Third",), "A2"), ("linked-level", ("Fourth",), "A3"),
         ("linked-level-child", ("ThirdChild",), "A2"),
         ("style-cancels", ("Plain",), ""), ("direct-cancels", ("Item", numpr(0)), ""),
         ("direct-padded-cancels", ("Item", numpr("00")), ""),
         ("direct-level-only", ("Item", numpr(index=1)), "A1"),
         ("direct-list-only", ("Deeper", numpr(1)), "A1"),
         ("direct-list-only-linked", ("Third", numpr(3)), "A2"),
         ("list-style", ("", numpr(2, 0)), "H0"), ("list-style-level", ("", numpr(2, 1)), "H1"),
         ("list-style-without-stylelink", ("", numpr(9, 1)), "A1"),
         ("override", ("", numpr(3, 0)), "O0"), ("override-other-level", ("", numpr(3, 1)), "A1"),
         ("override-start-only", ("", numpr(4, 0)), "A0"), ("override-padded", ("", numpr(8, 0)), "Z0"),
         ("abstract-padded", ("", numpr(6, 0)), "P0"), ("level-padded", ("", numpr(6, 1)), "P1"),
         ("num-padded", ("", numpr(7, 0)), "A0"),
         ("undefined-list", ("", numpr(99, 0)), ""), ("undefined-level", ("", numpr(1, 7)), "")]),
    "signed-id": (PLAIN, num(1, 0), "", [("plus", ("", numpr("+1", "+1")), "A1")]),
    "duplicate-num": (PLAIN + abstract(1, level(0, "B0")), num(1, 0) + num("01", 1), "",
                      [("first-spelling", ("", numpr(1, 0)), "A0"), ("second-spelling", ("", numpr("01", 0)), "A0")]),
    "duplicate-abstract": (PLAIN + abstract("00", level(0, "B0")), num(1, 0), "",
                           [("duplicate-abstract", ("", numpr(1, 0)), "A0")]),
    "duplicate-level": (abstract(0, level(0, "A0"), level("00", "B0")), num(1, 0), "",
                        [("duplicate-level", ("", numpr(1, 0)), "A0")]),
    "zero-defined": (PLAIN, num(0, 0) + num(1, 0), style("Item", numpr(0, 0)) + style("One", numpr(1)),
                     [("zero-direct", ("", numpr(0, 0)), ""), ("zero-style", ("Item",), ""),
                      ("zero-over-style", ("One", numpr(0)), "")]),
    "alternate-text": (abstract(0, level(0, "A0").replace(
        '<w:lvlText w:val="A0"/>', branches(("w14", '<w:lvlText w:val="CHOICE"/>'),
                                            (None, '<w:lvlText w:val="FALLBACK"/>')))), num(1, 0), "",
        [("known-choice", ("", numpr(1, 0)), "CHOICE")]),
    "alternate-text-unknown": (abstract(0, level(0, "A0").replace(
        '<w:lvlText w:val="A0"/>', branches(("unk", '<w:lvlText w:val="CHOICE"/>'),
                                            (None, '<w:lvlText w:val="FALLBACK"/>')))), num(1, 0), "",
        [("unknown-choice", ("", numpr(1, 0)), "FALLBACK")]),
    "alternate-text-second": (abstract(0, level(0, "A0").replace(
        '<w:lvlText w:val="A0"/>', branches(("unk", '<w:lvlText w:val="FIRST"/>'), ("w14", '<w:lvlText w:val="SECOND"/>'),
                                            (None, '<w:lvlText w:val="FALLBACK"/>')))), num(1, 0), "",
        [("second-choice", ("", numpr(1, 0)), "SECOND")]),
    "alternate-structure": (
        abstract(0, branches(("w14", level(0, "L-CHOICE")), (None, level(0, "L-FALLBACK"))), level(1, "A1")),
        num(1, 0) + branches(("w14", num(2, 0)), (None, num(2, 0))),
        style("Item", branches(("w14", numpr(1, 1)), (None, numpr(1, 0)))),
        [("level", ("", numpr(1, 0)), "L-CHOICE"), ("num", ("", numpr(2, 1)), "A1"),
         ("numpr", ("", branches(("w14", numpr(1, 1)), (None, numpr(1, 0)))), "A1"),
         ("numpr-unknown", ("", branches(("unk", numpr(1, 1)), (None, numpr(1, 0)))), "L-CHOICE"),
         ("style-numpr", ("Item",), "A1"),
         ("numid", ("", "<w:numPr>" + '<w:ilvl w:val="1"/>' + branches(
             ("w14", '<w:numId w:val="1"/>'), (None, '<w:numId w:val="1"/>')) + "</w:numPr>"), "A1")]),
    "document-defaults": (PLAIN, num(1, 0), style("Plain", numpr(0)),
                          [("defaults", (), "A1"), ("defaults-cancelled", ("Plain",), ""),
                           ("defaults-level", ("", numpr(index=0)), "A0")]),
    "default-style": (PLAIN, num(1, 0), style("Other", ""),
                      [("default-style", (), "A1"), ("based-on-default", ("Other",), "A1"),
                       ("default-style-cancelled", ("", numpr(0)), "")]),
}

#: The second round: one question per document. In the first round the styles of
#: one document could influence each other.
LINKED = abstract(0, level(0, "A0"), level(1, "A1", "Linked"), level(2, "A2"))
OFFICE = style("Office", numpr(5), kind="numbering")
SECOND_ROUND = {
    "style-with-level": (PLAIN, num(1, 0), style("Item", numpr(1, 1)), [("item", ("Item",), "A1")]),
    "style-with-padded-level": (PLAIN, num(1, 0), style("Item", numpr("01", "01")), [("item", ("Item",), "A1")]),
    "style-link-agrees": (LINKED, num(1, 0), style("Linked", numpr(1, 1)) + style("Child", "", "Linked"),
                          [("linked", ("Linked",), "A1"), ("child", ("Child",), "A1")]),
    "style-link-without-level": (LINKED, num(1, 0), style("Linked", numpr(1)) + style("Child", "", "Linked"),
                                 [("linked", ("Linked",), "?"), ("child", ("Child",), "?")]),
    "style-link-disagrees": (LINKED, num(1, 0), style("Linked", numpr(1, 2)) + style("Child", "", "Linked"),
                             [("linked", ("Linked",), "?"), ("child", ("Child",), "?")]),
    "style-link-direct-list": (LINKED, num(1, 0) + num(2, 0, override(0, level(0, "O0")) + override(1, level(1, "O1"))),
                               style("Linked", numpr(1, 1)),
                               [("direct-list", ("Linked", numpr(2)), "O1"),
                                ("direct-both", ("Linked", numpr(2, 0)), "O0")]),
    "style-link-only": (LINKED, num(1, 0), style("Linked"), [("linked", ("Linked",), "")]),
    "two-styles-one-level": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1)),
                             [("first", ("First",), "A1"), ("second", ("Second",), "A1")]),
    "list-style-to-plain-abstract": (PLAIN + abstract(4, link='<w:numStyleLink w:val="Office"/>'),
                                     num(5, 0) + num(9, 4), OFFICE,
                                     [("level-0", ("", numpr(9, 0)), "?"), ("level-1", ("", numpr(9, 1)), "?")]),
    "list-style-overridden": (
        abstract(2, level(0, "H0"), level(1, "H1"), link='<w:styleLink w:val="Office"/>')
        + abstract(4, link='<w:numStyleLink w:val="Office"/>'),
        num(5, 2, override(0, level(0, "STYLE-OVERRIDE")))
        + num(9, 4, override(1, level(1, "OWN-OVERRIDE"))), OFFICE,
        [("level-0", ("", numpr(9, 0)), "H0"), ("level-1", ("", numpr(9, 1)), "OWN-OVERRIDE")]),
    "list-style-undefined": (PLAIN + abstract(4, link='<w:numStyleLink w:val="Nowhere"/>'),
                             num(9, 4), "", [("level-0", ("", numpr(9, 0)), "")]),
    "list-style-and-own-levels": (
        abstract(2, level(0, "H0"), link='<w:styleLink w:val="Office"/>')
        + abstract(4, level(0, "OWN0"), link='<w:numStyleLink w:val="Office"/>'),
        num(5, 2) + num(9, 4), OFFICE, [("level-0", ("", numpr(9, 0)), "?")]),
    "override-without-text": (PLAIN, num(1, 0, override(0, '<w:lvl w:ilvl="0"><w:start w:val="1"/>'
                                                          '<w:numFmt w:val="bullet"/><w:lvlJc w:val="left"/></w:lvl>')),
                              "", [("level-0", ("", numpr(1, 0)), "")]),
    "override-id-differs": (PLAIN, num(1, 0, override(0, level(1, "INNER-1"))), "",
                            [("level-0", ("", numpr(1, 0)), "?"), ("level-1", ("", numpr(1, 1)), "?")]),
    "defaults-and-styles": (PLAIN, num(1, 0) + num(2, 0, override(0, level(0, "O0")) + override(1, level(1, "O1"))),
                            style("Listed", numpr(2)) + style("Leveled", numpr(index=0)) + style("Cancelled", numpr(0)),
                            [("listed", ("Listed",), "?"), ("leveled", ("Leveled",), "A0"),
                             ("cancelled", ("Cancelled",), ""), ("cancelled-directly", ("Listed", numpr(0)), "")]),
    "cancelled-then-leveled": (PLAIN, num(1, 0), style("Item", numpr(1)) + style("Plain", numpr(0), "Item")
                               + style("Again", numpr(index=1), "Plain"), [("again", ("Again",), "")]),
}
#: The third round: when two styles name the same level of a list.
TWO = PLAIN + abstract(1, level(0, "B0"), level(1, "B1"))
BOTH = [("first", ("First",), "A1"), ("second", ("Second",), "")]
THIRD_ROUND = {
    "claims-same-abstract": (PLAIN, num(1, 0) + num(2, 0), style("First", numpr(1, 1)) + style("Second", numpr(2, 1)),
                             [("first", ("First",), "?"), ("second", ("Second",), "?")]),
    "claims-other-abstract": (TWO, num(1, 0) + num(2, 1), style("First", numpr(1, 1)) + style("Second", numpr(2, 1)),
                              [("first", ("First",), "A1"), ("second", ("Second",), "B1")]),
    "claims-other-level": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 0)),
                           [("first", ("First",), "A1"), ("second", ("Second",), "A0")]),
    "claims-use-order": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1)), BOTH[::-1]),
    "claims-first-unused": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1)),
                            [("second", ("Second",), "?")]),
    "claims-linked-second": (LINKED.replace("Linked", "Second"), num(1, 0),
                             style("First", numpr(1, 1)) + style("Second", numpr(1, 1)),
                             [("first", ("First",), "?"), ("second", ("Second",), "?")]),
    "claims-child-repeats": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1), "First"),
                             [("first", ("First",), "A1"), ("second", ("Second",), "?")]),
    "claims-by-level-only": (PLAIN, num(1, 0), style("Item", numpr(1)) + style("First", numpr(index=1), "Item")
                             + style("Second", numpr(1, 1)),
                             [("item", ("Item",), "A0"), ("first", ("First",), "A1"), ("second", ("Second",), "?")]),
    "claims-child-of-second": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1))
                               + style("Child", "", "Second") + style("Moved", numpr(index=0), "Second"),
                               [("child", ("Child",), "?"), ("moved", ("Moved",), "?")]),
    "claims-direct": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1)),
                      [("direct", ("", numpr(1, 1)), "A1"), ("direct-on-second", ("Second", numpr(1, 1)), "A1"),
                       ("direct-level-on-second", ("Second", numpr(index=0)), "?")]),
    "claims-three": (PLAIN, num(1, 0), style("First", numpr(1, 1)) + style("Second", numpr(1, 1))
                     + style("Third", numpr(1, 1)),
                     [("first", ("First",), "A1"), ("second", ("Second",), ""), ("third", ("Third",), "?")]),
    "claims-overridden": (PLAIN, num(1, 0) + num(2, 0, override(1, level(1, "O1"))),
                          style("First", numpr(1, 1)) + style("Second", numpr(2, 1)),
                          [("first", ("First",), "A1"), ("second", ("Second",), "?")]),
    "defaults-other-list": (TWO, num(1, 0) + num(2, 1), style("Listed", numpr(2)) + style("Both", numpr(2, 0)),
                            [("listed", ("Listed",), "?"), ("both", ("Both",), "?"), ("defaults", (), "A1")]),
    "defaults-same-level": (PLAIN, num(1, 0), style("Same", numpr(1, 1)) + style("Other", numpr(1, 0)),
                            [("same", ("Same",), "?"), ("other", ("Other",), "?")]),
}
#: The fourth round: what is left of a style that did not get its level.
FIRST, SECOND = style("First", numpr(1, 1)), style("Second", numpr(1, 1))
HOUSE = (abstract(1, link='<w:numStyleLink w:val="House"/>')
         + abstract(2, level(0, "H0"), level(1, "H1"), link='<w:styleLink w:val="House"/>'))
FOURTH_ROUND = {
    "loser-with-list-parent": (PLAIN, num(1, 0), FIRST + style("Base", numpr(1, 0)) + style("Second", numpr(1, 1), "Base"),
                               [("base", ("Base",), "A0"), ("second", ("Second",), "?")]),
    "loser-other-number": (PLAIN, num(1, 0) + num(2, 0), FIRST + style("Second", numpr(2), "First"),
                           [("second", ("Second",), "?")]),
    "loser-child-other-list": (TWO, num(1, 0) + num(3, 1), FIRST + SECOND + style("Child", numpr(3), "Second"),
                               [("child", ("Child",), "?")]),
    "loser-by-level-only": (PLAIN, num(1, 0), style("Item", numpr(1)) + FIRST + style("Second", numpr(index=1), "Item"),
                            [("second", ("Second",), "?")]),
    "loser-direct-list": (TWO, num(1, 0) + num(3, 1), FIRST + SECOND, [("direct", ("Second", numpr(3)), "?")]),
    "claims-through-list-style": (HOUSE, num(5, 2) + num(2, 1), style("House", numpr(5), kind="numbering")
                                  + style("First", numpr(5, 1)) + style("Second", numpr(2, 1)),
                                  [("first", ("First",), "H1"), ("second", ("Second",), "?")]),
    "claims-default-style": (PLAIN, num(1, 0), style("Free", numpr(1, 1), "") + style("Under", numpr(1, 1)),
                             [("free", ("Free",), "?"), ("under", ("Under",), "?"), ("normal", (), "A1")]),
    "defaults-claim": (PLAIN, num(1, 0) + num(2, 0), style("Free", numpr(1, 1), "") + style("Under", numpr(1, 1))
                       + style("Other", numpr(2, 1), ""),
                       [("free", ("Free",), "?"), ("under", ("Under",), "?"), ("other", ("Other",), "?"),
                        ("normal", (), "A1")]),
    "link-undefined-own-levels": (abstract(4, level(0, "OWN0"), link='<w:numStyleLink w:val="Nowhere"/>'), num(9, 4), "",
                                  [("own", ("", numpr(9, 0)), "?")]),
    "override-inner-without-id": (PLAIN, num(1, 0, override(0, level(0, "INNER").replace(' w:ilvl="0"', ""))), "",
                                  [("level-0", ("", numpr(1, 0)), "?")]),
    "table-style": (PLAIN, num(1, 0), "", [("table-style", (), "?")]),
    "alternate-none-known": (abstract(0, level(0, "A0").replace(
        '<w:lvlText w:val="A0"/>', branches(("unk", '<w:lvlText w:val="CHOICE"/>')))), num(1, 0), "",
        [("no-fallback", ("", numpr(1, 0)), "?")]),
    "alternate-two-names": (abstract(0, level(0, "A0").replace(
        '<w:lvlText w:val="A0"/>', branches(("w14 unk", '<w:lvlText w:val="BOTH"/>'),
                                            (None, '<w:lvlText w:val="FALLBACK"/>')))), num(1, 0), "",
        [("needs-both", ("", numpr(1, 0)), "FALLBACK")]),
}
for _round in (SECOND_ROUND, THIRD_ROUND, FOURTH_ROUND):
    DOCUMENTS.update(_round)


def write(directory: Path, name: str) -> tuple[Path, list]:
    abstracts, nums, styles, cases = DOCUMENTS[name]
    document = read_part(BASE, "word/document.xml")
    section = re.findall(r"<w:sectPr.*?</w:sectPr>", document, re.S)[-1]
    body = "".join(paragraph(label, *arguments) for label, arguments, _ in cases)
    if name == "table-style":
        body = ('<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/><w:tblW w:w="5000" w:type="pct"/></w:tblPr>'
                f'<w:tblGrid><w:gridCol w:w="5000"/></w:tblGrid><w:tr><w:tc><w:tcPr/>{body}</w:tc></w:tr></w:tbl>'
                "<w:p/>")
        styles = (f'<w:style w:type="table" w:customStyle="1" w:styleId="Grid"><w:name w:val="Grid"/>'
                  f"<w:pPr>{numpr(1, 1)}</w:pPr></w:style>")
    opening = document[:document.index("<w:body>")]
    opening = re.sub(r"<w:document [^>]*>", lambda m: re.sub(
        r'\s(?:xmlns:(?:w|mc|w14)|mc:Ignorable)="[^"]*"', "", m[0]).replace(
            "<w:document", f"<w:document {NAMESPACES}"), opening)
    sheet = read_part(BASE, "word/styles.xml")
    sheet = re.sub(r"<w:styles [^>]*>", f"<w:styles {NAMESPACES}>", sheet).replace(
        "</w:styles>", styles + "</w:styles>")
    if name.startswith("defaults-") or name == "document-defaults":  # in w:docDefaults
        sheet, count = re.subn(r"<w:pPrDefault>.*?</w:pPrDefault>|<w:pPrDefault/>", "", sheet, flags=re.S)
        sheet = sheet.replace("</w:docDefaults>",
                              f"<w:pPrDefault><w:pPr>{numpr(1, 1)}</w:pPr></w:pPrDefault></w:docDefaults>")
        assert "pPrDefault" in sheet
    if name in ("default-style", "claims-default-style"):
        found = re.search(r'<w:style [^>]*w:default="1"[^>]*w:styleId="Normal">.*?</w:style>', sheet, re.S)[0]
        sheet = sheet.replace(found, found.replace("</w:style>", f"<w:pPr>{numpr(1, 1)}</w:pPr></w:style>"))
    return repack(BASE, directory / f"OOMarkers-{name}.docx", {
        "word/document.xml": f"{opening}<w:body>{body}{section}</w:body></w:document>".encode(),
        "word/numbering.xml": f"<w:numbering {NAMESPACES}>{abstracts}{nums}</w:numbering>".encode(),
        "word/styles.xml": sheet.encode()}), cases


def content_sha256(path: Path) -> str:
    """A digest of the parts. The file's own changes with the time in its ZIP entries."""
    digest = hashlib.sha256()
    with ZipFile(path) as package:
        for name in sorted(package.namelist()):
            digest.update(name.encode() + b"\0" + hashlib.sha256(package.read(name)).digest())
    return digest.hexdigest()


def main() -> int:
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True)
    out = {}
    rounds = {"second": SECOND_ROUND, "third": THIRD_ROUND, "fourth": FOURTH_ROUND}
    for name in rounds[sys.argv[2]] if sys.argv[2:] else DOCUMENTS:
        path, cases = write(directory, name)
        out[path.name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                          "content_sha256": content_sha256(path),
                          "expected": {label: marker for label, _, marker in cases}}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
