"""NUM001-NUM004 compare list ids and levels as numbers: "02", "+2" and "2" are one id."""
from __future__ import annotations

import json
import re
import zipfile

import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import check

DOC, NUMBERING, STYLES = "word/document.xml", "word/numbering.xml", "word/styles.xml"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PARAGRAPH = '<w:ilvl w:val="{level}"/><w:numId w:val="{number}"/>'


def _level(index):
    return f'<w:lvl w:ilvl="{index}"><w:numFmt w:val="bullet"/><w:lvlText w:val="-"/></w:lvl>'


def _abstract(number, *levels, link=""):
    return (f'<w:abstractNum w:abstractNumId="{number}">{link}'
            f'{"".join(_level(index) for index in levels)}</w:abstractNum>')


def _num(number, abstract, override=""):
    return f'<w:num w:numId="{number}"><w:abstractNumId w:val="{abstract}"/>{override}</w:num>'


def _override(index):
    return f'<w:lvlOverride w:ilvl="{index}">{_level(index)}</w:lvlOverride>'


def _document(source, target, definitions, *, number="2", level="0", style=""):
    """The reference document with one list paragraph and these definitions."""
    document = read_part(source, DOC)
    first = PARAGRAPH.format(level="0", number="2")
    assert document.count(first) == 2, "the reference document changed"
    head, tail = document.split(first, 1)
    kept = [re.sub(r"<w:numPr>.*?</w:numPr>", "", part, flags=re.S)
            for part in (head.rsplit("<w:numPr>", 1)[0], tail.split("</w:numPr>", 1)[1])]
    paragraph = f"<w:numPr>{PARAGRAPH.format(level=level, number=number)}</w:numPr>"
    edits = {
        DOC: paragraph.join(kept).encode(),
        NUMBERING: f'<w:numbering xmlns:w="{W_NS}">{definitions}</w:numbering>'.encode(),
    }
    if style:
        edits[STYLES] = read_part(source, STYLES).replace("</w:styles>", style + "</w:styles>").encode()
    return repack(source, target, edits)


def _numbering_findings(path):
    return [(f.code, f.severity.value, f.message) for f in check(path) if f.code.startswith("NUM")]


PLAIN = _abstract("1", "0", "1") + _num("2", "1")
LINK, HOUSE = '<w:numStyleLink w:val="House"/>', '<w:styleLink w:val="House"/>'


def _house(number):
    return ('<w:style w:type="numbering" w:styleId="House"><w:name w:val="House"/><w:pPr><w:numPr>'
            f'<w:numId w:val="{number}"/></w:numPr></w:pPr></w:style>')


@pytest.mark.parametrize("definitions, use", [
    pytest.param(PLAIN, {}, id="control"),
    pytest.param(PLAIN, {"number": "02"}, id="paragraph"),
    pytest.param(PLAIN, {"number": "+2"}, id="paragraph-signed"),
    pytest.param(PLAIN, {"number": " 2 "}, id="paragraph-whitespace"),
    pytest.param(PLAIN, {"level": "01"}, id="paragraph-level"),
    pytest.param(_abstract("1", "0") + _num("02", "1"), {}, id="num"),
    pytest.param(_abstract("1", "0") + _num("2", "01"), {}, id="num-target"),
    pytest.param(_abstract("01", "0") + _num("2", "1"), {}, id="abstract"),
    pytest.param(_abstract("1", "00", "01") + _num("2", "1"), {"level": "1"}, id="level"),
    pytest.param(_abstract("1", "0") + _num("2", "1", _override("3")), {"level": "3"},
                 id="override-control"),
    pytest.param(_abstract("1", "0") + _num("2", "1", _override("03")), {"level": "3"}, id="override"),
    pytest.param(_abstract("1", "0") + _num("02", "1", _override("3")), {"level": "03"},
                 id="override-of-padded-num"),
    pytest.param(_abstract("01", link=LINK) + _abstract("3", "0", link=HOUSE) + _num("2", "1"), {},
                 id="style-link"),
    pytest.param(_abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("4", "3"),
                 {"style": _house("4")}, id="numbering-style-control"),
    pytest.param(_abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("4", "3"),
                 {"style": _house("04")}, id="numbering-style"),
    pytest.param(_abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("04", "03"),
                 {"style": _house("4")}, id="numbering-style-target"),
])
def test_another_spelling_of_a_defined_id_is_clean(base_docx, tmp_path, definitions, use):
    path = _document(base_docx, tmp_path / "defined.docx", definitions, **use)
    assert _numbering_findings(path) == []


@pytest.mark.parametrize("definitions, use, expected", [
    pytest.param(PLAIN, {"number": "099"},
                 ("NUM002", "error", "numId=099 undefined in numbering.xml - numbering disappears"),
                 id="paragraph"),
    pytest.param(PLAIN, {"number": "-2"},
                 ("NUM002", "error", "numId=-2 undefined in numbering.xml - numbering disappears"),
                 id="negative"),
    pytest.param(PLAIN, {"number": "2x"},
                 ("NUM002", "error", "numId=2x undefined in numbering.xml - numbering disappears"),
                 id="not-a-number"),
    pytest.param(PLAIN, {"number": "20"},
                 ("NUM002", "error", "numId=20 undefined in numbering.xml - numbering disappears"),
                 id="trailing-zero"),
    pytest.param(_abstract("1", "0") + _num("2", "09"), {"number": "02"},
                 ("NUM003", "error", "numId=02 -> abstractNumId=09, which does not exist"),
                 id="abstract"),
    pytest.param(_abstract("01", "0", "1") + _num("2", "1"), {"level": "07"},
                 ("NUM004", "warn", "level ilvl=07 undefined in abstractNum 1"), id="level"),
    pytest.param(_abstract("1", "0") + _num("2", "1", _override("03")), {"level": "4"},
                 ("NUM004", "warn", "level ilvl=4 undefined in abstractNum 1"), id="override"),
    pytest.param(_abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("4", "3"),
                 {"style": _house("05")}, ("NUM004", "warn", "level ilvl=0 undefined in abstractNum 1"),
                 id="numbering-style"),
])
def test_an_undefined_id_is_reported_as_written(base_docx, tmp_path, definitions, use, expected):
    path = _document(base_docx, tmp_path / "undefined.docx", definitions, **use)
    assert _numbering_findings(path) == [expected]


@pytest.mark.parametrize("zero", ["0", "00", "+0", "-0"])
def test_zero_is_no_list_even_when_one_is_defined(base_docx, tmp_path, zero):
    dangling = _abstract("1", "0") + _num("0", "9")
    path = _document(base_docx, tmp_path / "zero.docx", dangling, number=zero)
    assert _numbering_findings(path) == []
    # A numbering style that names list 0 gives no levels either.
    linked = (_abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("0", "3"))
    path = _document(base_docx, tmp_path / "zero-style.docx", linked, style=_house(zero))
    assert _numbering_findings(path) == [
        ("NUM004", "warn", "level ilvl=0 undefined in abstractNum 1")]


@pytest.mark.parametrize("number, expected", [
    ("00", []),
    ("02", [("NUM001", "error", "paragraph references numId=02 but no numbering part is related"
                                " - the list becomes plain text")]),
])
def test_without_a_numbering_part(base_docx, tmp_path, number, expected):
    source = _document(base_docx, tmp_path / "with-part.docx", PLAIN, number=number)
    path = tmp_path / "without-part.docx"
    with zipfile.ZipFile(source) as before, zipfile.ZipFile(path, "w") as after:
        for name in before.namelist():
            if name != NUMBERING:
                after.writestr(name, before.read(name))
    assert _numbering_findings(path) == expected


NO_ABSTRACT = ("NUM003", "error", "numId=2 -> abstractNumId=9, which does not exist")
NO_LEVEL = ("NUM004", "warn", "level ilvl=0 undefined in abstractNum 1")


@pytest.mark.parametrize("definitions, expected", [
    pytest.param(_abstract("1", "0") + _num("2", "9") + _num("02", "1"), [], id="num"),
    pytest.param(_abstract("1", "0") + _num("02", "1") + _num("2", "9"), [NO_ABSTRACT], id="num-reversed"),
    pytest.param(_abstract("1", "1") + _abstract("01", "0") + _num("2", "1"), [], id="abstract"),
    pytest.param(_abstract("01", "0") + _abstract("1", "1") + _num("2", "1"), [NO_LEVEL],
                 id="abstract-reversed"),
    # The style link of a definition that does not count gives no levels.
    pytest.param(_abstract("3", "0", link=HOUSE) + _abstract("1", "1") + _abstract("01", link=LINK)
                 + _num("2", "1"), [], id="style-link"),
    pytest.param(_abstract("3", "0", link=HOUSE) + _abstract("01", link=LINK) + _abstract("1", "1")
                 + _num("2", "1"), [NO_LEVEL], id="style-link-reversed"),
])
def test_the_last_of_two_definitions_with_one_number_counts(base_docx, tmp_path, definitions, expected):
    path = _document(base_docx, tmp_path / "twice.docx", definitions)
    assert _numbering_findings(path) == expected


@pytest.mark.parametrize("number, exit_code, codes", [("02", 0, []), ("099", 1, ["NUM002"] * 2)])
def test_the_default_gate(base_docx, tmp_path, number, exit_code, codes):
    """The report that led here: only the spelling of an id in the reference document changes."""
    document = read_part(base_docx, DOC)
    assert document.count('<w:numId w:val="2"/>') == 2, "the reference document changed"
    path = repack(base_docx, tmp_path / "spelling.docx", {
        DOC: document.replace('<w:numId w:val="2"/>', f'<w:numId w:val="{number}"/>').encode()})
    result = run_cli("check", str(path), "--no-config", "--json")
    assert result.returncode == exit_code, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    assert [finding["code"] for finding in entry["findings"]] == codes
