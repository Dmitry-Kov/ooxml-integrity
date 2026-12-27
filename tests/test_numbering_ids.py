"""NUM001-NUM004 compare list ids and levels as numbers: "02", "+2" and "2" are one id."""
from __future__ import annotations

import importlib.util
import json
import re
import zipfile

import pytest

from conftest import ROOT, read_part, repack, run_cli
from ooxml_integrity import LoadedPackage, check
from ooxml_integrity.list_markers import _Numbering
from ooxml_integrity.xmlutil import word_branch, word_children, word_find, word_reads, fromstring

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


# --- mc:AlternateContent ------------------------------------------------------------

NAMESPACES = ('xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
              'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:unk="urn:example:unknown"')


def _branches(first, second, requires="w14"):
    fallback = f"<mc:Fallback>{second}</mc:Fallback>" if second is not None else ""
    return (f'<mc:AlternateContent {NAMESPACES}><mc:Choice Requires="{requires}">{first}</mc:Choice>'
            f"{fallback}</mc:AlternateContent>")


def _both(xml):
    return _branches(xml, xml)


TARGET, LEVEL_0 = '<w:abstractNumId w:val="1"/>', _level("0")
WHOLE = _abstract("1", "0") + _num("2", "1", _override("3"))
LINKED = (_abstract("1", link=LINK) + _abstract("3", "0", link=HOUSE) + _num("2", "1"))


@pytest.mark.parametrize("definitions, part, use", [
    (WHOLE, TARGET, {}), (WHOLE, LEVEL_0, {}), (WHOLE, _num("2", "1", _override("3")), {}),
    (WHOLE, _abstract("1", "0"), {}), (WHOLE, _override("3"), {"level": "3"}), (WHOLE, _level("3"), {"level": "3"}),
    (LINKED, LINK, {}), (LINKED, HOUSE, {}),
], ids=["target", "level", "num", "abstract", "override", "level-of-override", "style-use", "style-link"])
def test_every_part_of_a_definition_may_have_branches(base_docx, tmp_path, definitions, part, use):
    assert definitions.count(part) == 1
    path = _document(base_docx, tmp_path / "both.docx", definitions.replace(part, _both(part)), **use)
    assert _numbering_findings(path) == []
    # Without the part the list is not defined, so the check still sees what is missing.
    path = _document(base_docx, tmp_path / "without.docx", definitions.replace(part, _branches("", "")), **use)
    assert [code for code, _, _ in _numbering_findings(path)] in (["NUM002"], ["NUM003"], ["NUM004"])


def test_a_numbering_style_may_have_branches(base_docx, tmp_path):
    definitions = _abstract("1", link=LINK) + _abstract("3", "0") + _num("2", "1") + _num("4", "3")
    for part in ('<w:numId w:val="4"/>', '<w:numPr><w:numId w:val="4"/></w:numPr>'):
        style = _house("4").replace(part, _both(part))
        assert "AlternateContent" in style
        assert _numbering_findings(_document(base_docx, tmp_path / "style.docx", definitions, style=style)) == []


@pytest.mark.parametrize("order", ["last", "first"])
@pytest.mark.parametrize("target, expected", [("1", []), ("9", ["NUM003"])])
def test_two_definitions_of_one_id_with_branches(base_docx, tmp_path, order, target, expected):
    """The last definition counts, also when its target stands in branches."""
    plain = _num("2", "1")
    branched = _num("02", target).replace(f'<w:abstractNumId w:val="{target}"/>',
                                          _both(f'<w:abstractNumId w:val="{target}"/>'))
    definitions = _abstract("1", "0") + (plain + branched if order == "last" else branched + plain)
    for number in ("2", "02"):
        path = _document(base_docx, tmp_path / f"{number}.docx", definitions, number=number)
        assert [code for code, _, _ in _numbering_findings(path)] == (expected if order == "last" else [])


def _use(path, xml):
    """Replace the one w:numPr of the document `_document` wrote."""
    document = read_part(path, DOC)
    old, = re.findall(r"<w:numPr>.*?</w:numPr>", document, re.S)
    return repack(path, path.with_suffix(".used.docx"), {DOC: document.replace(old, xml).encode()})


GOOD, BAD = (f"<w:numPr>{PARAGRAPH.format(level='0', number=number)}</w:numPr>" for number in ("2", "77"))


@pytest.mark.parametrize("use, expected", [
    (_both(GOOD), []),
    (_branches(GOOD, BAD), []),                       # Word does not read the fallback
    (_branches(BAD, GOOD), ["NUM002"]),
    (_branches(BAD, GOOD, requires="unk"), []),       # nor a choice it does not know
    (_branches(GOOD, BAD, requires="unk"), ["NUM002"]),
    (_branches(GOOD, BAD, requires="w14 unk"), ["NUM002"]),
    (_branches(BAD, None, requires="unk"), []),
    ("<w:numPr>" + _both('<w:ilvl w:val="0"/>') + _both('<w:numId w:val="2"/>') + "</w:numPr>", []),
    ("<w:numPr>" + _branches('<w:numId w:val="77"/>', '<w:numId w:val="2"/>') + "</w:numPr>", ["NUM002"]),
    ("<w:numPr>" + _both('<w:ilvl w:val="7"/>') + '<w:numId w:val="2"/></w:numPr>', ["NUM004"]),
], ids=["both", "bad-fallback", "bad-choice", "bad-unknown", "bad-behind-unknown", "one-of-two-unknown",
        "nothing-read", "inside", "inside-bad", "inside-level"])
def test_a_paragraph_is_checked_as_word_reads_it(base_docx, tmp_path, use, expected):
    path = _use(_document(base_docx, tmp_path / "paragraph.docx", PLAIN), use)
    assert [code for code, _, _ in _numbering_findings(path)] == expected


SHAPES = "http://schemas.microsoft.com/office/word/{}/wordprocessingShape"
NAMES = {SHAPES.format("2010"): "choice", SHAPES.format("2008/6/28"): "fallback",
         "http://schemas.microsoft.com/office/mac/drawingml/2008/main": "fallback",
         "http://schemas.microsoft.com/office/drawing/2010/main": "choice",
         "http://schemas.openxmlformats.org/drawingml/2006/chart": "choice",
         "http://schemas.microsoft.com/office/drawing/2016/5/11/chartex": "fallback"}


@pytest.mark.parametrize("namespace, read", NAMES.items(), ids=[
    "shapes-2010", "shapes-2008", "mac-2008", "drawing-2010", "chart", "chart-2016-5-11"])
@pytest.mark.parametrize("bad", ["choice", "fallback"])
@pytest.mark.parametrize("definitions, part, broken, use, code", [
    (PLAIN, None, None, {}, "NUM002"),
    (WHOLE, _num("2", "1", _override("3")), _num("7", "1"), {}, "NUM002"),
    (WHOLE, TARGET, '<w:abstractNumId w:val="99"/>', {}, "NUM003"),
    (WHOLE, _abstract("1", "0"), _abstract("8", "0"), {}, "NUM003"),
    (WHOLE, LEVEL_0, _level("5"), {}, "NUM004"),
    (WHOLE, _override("3"), _override("5"), {"level": "3"}, "NUM004"),
], ids=["paragraph", "num", "target", "abstract", "level", "override"])
def test_the_whole_namespace_decides_which_branch_is_checked(
        base_docx, tmp_path, definitions, part, broken, use, code, bad, namespace, read):
    """What Word reads is reported when it is broken, and only that."""
    good = GOOD if part is None else part
    damaged = BAD if part is None else broken
    branches = _branches(*((damaged, good) if bad == "choice" else (good, damaged)), requires="unk").replace(
        "urn:example:unknown", namespace)
    if part is None:
        path = _use(_document(base_docx, tmp_path / "branches.docx", definitions), branches)
    else:
        assert definitions.count(part) == 1
        path = _document(base_docx, tmp_path / "branches.docx", definitions.replace(part, branches), **use)
    assert [found for found, _, _ in _numbering_findings(path)] == ([code] if bad == read else [])


def _list(number):
    return f"<w:numPr>{PARAGRAPH.format(level='0', number=number)}</w:numPr>"


UNREAD = _branches('<w:numId w:val="2"/>', None, requires="unk")


@pytest.mark.parametrize("use, count", [
    (_branches(GOOD, BAD), 1), (GOOD, 1), (_branches(BAD, None, requires="unk"), 0),
    # A list that is named only where Word does not read it, or not at all.
    (f'<w:numPr><w:ilvl w:val="0"/>{UNREAD}</w:numPr>', 0), ('<w:numPr><w:ilvl w:val="0"/></w:numPr>', 0),
    (f"<w:numPr>{_both(UNREAD)}</w:numPr>", 0), ("", 0),
    # List 0 takes a list away. It refers to none, however it is spelled.
    (_list("0"), 0), (_list("00"), 0), (_list("+0"), 0), (_list("-0"), 0),
    (_branches(_list("0"), GOOD), 0), (_branches(GOOD, _list("0")), 1),
    (_branches(_list("0"), GOOD, requires="unk"), 1), (_branches(GOOD, _list("00"), requires="unk"), 0),
], ids=["branches", "plain", "unread-list", "unread-id", "no-id", "unread-inside-read", "nothing",
        "zero", "two-zeros", "plus-zero", "minus-zero", "zero-read", "zero-not-read", "zero-behind-unknown",
        "zero-in-fallback"])
@pytest.mark.parametrize("related", [True, False], ids=["with-numbering", "without"])
def test_coverage_counts_the_lists_that_were_checked(base_docx, tmp_path, use, count, related):
    path = _use(_document(base_docx, tmp_path / "paragraph.docx", PLAIN), use)
    if not related:
        relationships = read_part(path, "word/_rels/document.xml.rels")
        path = repack(path, tmp_path / "unrelated.docx", {"word/_rels/document.xml.rels": re.sub(
            r'<Relationship [^>]*relationships/numbering"[^>]*/>', "", relationships).encode()})
        assert [code for code, _, _ in _numbering_findings(path)] == ["NUM001"] * count
    result = run_cli("check", str(path), "--no-config", "--json", "--coverage")
    items = {i["id"]: i for i in json.loads(result.stdout)["files"][0]["coverage"]["items"]}
    item = items["docx.numbering"]
    assert (item["status"], item["count"]) == ("checked" if count else "not-present", count)


def test_the_branch_word_reads():
    def group(*branches):
        return fromstring(f"<mc:AlternateContent {NAMESPACES}>" + "".join(
            f'<mc:Choice Requires="{requires}"><{name}/></mc:Choice>' if requires is not None
            else f"<mc:Fallback><{name}/></mc:Fallback>" for requires, name in branches)
            + "</mc:AlternateContent>")

    for branches, read in [
            ([("w14", "a"), (None, "b")], "a"), ([("unk", "a"), (None, "b")], "b"),
            ([("unk", "a"), ("w14", "b"), (None, "c")], "b"), ([("w14 unk", "a"), (None, "b")], "b"),
            ([("", "a"), (None, "b")], "b"), ([("undeclared", "a"), (None, "b")], "b"),
            ([("unk", "a")], None), ([], None)]:
        element = group(*branches)
        branch = word_branch(element)
        assert (None if branch is None else branch[0].tag) == read
        root = fromstring(b"<root/>")
        root.append(element)
        assert [child.tag for child in word_children(root, "a")] == (["a"] if read == "a" else [])
        assert word_find(root, "b", "c") is None
        assert [node.tag for node in root.iter("a", "b", "c") if word_reads(node)] == ([read] if read else [])


WORD = ROOT / "evidence" / "docx-list-marker-resolution" / "word"


@pytest.mark.skipif(not (WORD / "observed.json").exists(), reason="the answers of Word are not in this checkout")
def test_num_findings_fid019_and_word_agree_on_what_a_paragraph_shows(tmp_path):
    """Every paragraph that names a list itself: Word shows a marker, or NUM says why not."""
    spec = importlib.util.spec_from_file_location("list_marker_cases", WORD / "cases.py")
    cases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cases)
    observed = json.loads((WORD / "observed.json").read_text(encoding="utf-8"))["files"]
    different, paragraphs = {}, 0
    for name in cases.DOCUMENTS:
        path, _ = cases.write(tmp_path, name)
        package = LoadedPackage.open(path)
        found = [f for f in check(package) if f.code.startswith("NUM")]
        numbering = _Numbering(package.trees[NUMBERING], package.trees[STYLES])
        root = package.trees[DOC]
        for paragraph in root.iter(f"{{{W_NS}}}p"):
            label = "".join(t.text for t in paragraph.iter(f"{{{W_NS}}}t"))
            number = next((n.get(f"{{{W_NS}}}val") for n in paragraph.iter(f"{{{W_NS}}}numId") if word_reads(n)), None)
            if not label or number is None or not number.strip("+0"):
                continue
            paragraphs += 1
            inside = root.getroottree().getpath(paragraph) + "/"
            codes = [f.code for f in found if f.where.startswith(inside)]
            word, checker = observed[path.name]["word"][label], numbering.marker(paragraph) or ""
            assert checker == word or label == "undefined-list"
            if bool(word) == bool(codes):
                different[f"{name}/{label}"] = codes
    # Word makes up "1." for a list that is not defined, and says nothing about it.
    assert different.pop("ids-and-styles/undefined-list") == ["NUM002"]
    # Word shows nothing here, and no NUM rule covers it: the level is there, but
    # without a text, for another index, or reached only through a style's own list.
    assert different == dict.fromkeys([
        "alternate-none-known/no-fallback", "override-without-text/level-0", "override-id-differs/level-0",
        "ids-and-styles/list-style-without-stylelink", "list-style-to-plain-abstract/level-0",
        "list-style-to-plain-abstract/level-1"], [])
    assert paragraphs > 40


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
