"""FID019: a bullet that an edit turned into the text "&#8226;"."""
from __future__ import annotations

import json
from collections import Counter

import pytest

from conftest import ROOT, needs_evidence, read_part, repack, run_cli
from ooxml_integrity import ERROR, WARN, Expectation, LoadedPackage, check, compare, expect
from ooxml_integrity.list_markers import W, ListMarkers, assess, decoded, read
from ooxml_integrity.policy import apply_baseline, make_baseline
from ooxml_integrity.xmlutil import fromstring

NUMBERING = "word/numbering.xml"
DOCUMENT = "word/document.xml"
BULLET = 'w:val="&#8226;"'
ESCAPED = 'w:val="&amp;#8226;"'
CAPTURES = ROOT / "evidence" / "review-history-benchmark"


def _with(base, path, **parts):
    """`base` with (old, new) replaced once in document/numbering/styles.xml."""
    changed = {}
    for name, edits in parts.items():
        part = f"word/{name}.xml"
        xml = read_part(base, part)
        for old, new in edits:
            assert old in xml, old
            xml = xml.replace(old, new)
        changed[part] = xml.encode()
    return repack(base, path, changed)


def _found(source, edited):
    return [f for f in compare(source, edited) if f.code == "FID019"]


@pytest.fixture
def escaped(base_docx, tmp_path):
    return _with(base_docx, tmp_path / "escaped.docx", numbering=[(BULLET, ESCAPED)])


@pytest.mark.parametrize("opened", [False, True])
def test_a_bullet_escaped_again_is_an_error(base_docx, escaped, opened):
    source, edited = (LoadedPackage.open(p) if opened else p for p in (base_docx, escaped))
    finding, = _found(source, edited)
    assert (finding.severity, finding.part) == (ERROR, NUMBERING)
    # The sample ends in a list of two bulleted items.
    assert {k: finding.extra[k] for k in ("before", "after", "paragraphs")} == {
        "before": "\u2022", "after": "&#8226;", "paragraphs": 2}
    # One file cannot tell damage from an XML tutorial, so TXT002 still warns.
    assert [f.severity for f in check(edited) if f.code == "TXT002"] == [WARN]


@pytest.mark.parametrize(("before", "after"), [
    # Word's own bullet is a private-use character, which TXT002 leaves out.
    ("\uf0b7", "&amp;#61623;"), ("\uf0b7", "&amp;#xF0B7;"), ("\u2022", "&amp;#x2022;"),
    ("&amp;", "&amp;amp;"), ("&gt;", "&amp;gt;"), ("%1\u2013", "%1&amp;#8211;"),
])
def test_any_reference_to_the_source_marker_counts(base_docx, tmp_path, before, after):
    source = _with(base_docx, tmp_path / "source.docx", numbering=[(BULLET, f'w:val="{before}"')])
    edited = _with(source, tmp_path / "edited.docx",
                   numbering=[(f'w:val="{before}"', f'w:val="{after}"')])
    assert len(_found(source, edited)) == 1


@pytest.mark.parametrize("new", [
    'w:val="&#x2022;"',        # the same character, written another way
    'w:val="\u25aa"',          # another bullet, chosen on purpose
    'w:val="&amp;#9642;"',     # a character the source never used as a marker
    'w:val="&amp;#8226"',      # not a reference
])
def test_other_marker_changes_are_not_this_defect(base_docx, tmp_path, new):
    assert _found(base_docx, _with(base_docx, tmp_path / "edited.docx",
                                   numbering=[(BULLET, new)])) == []


def test_a_source_that_already_shows_the_text_is_not_blamed_on_the_edit(escaped, base_docx):
    assert _found(escaped, escaped) == []
    assert _found(escaped, base_docx) == []  # repairing it is not a defect either


def test_a_level_no_paragraph_uses_prints_nothing(base_docx, tmp_path):
    level = ('<w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/><w:lvlText w:val="{}"/></w:lvl>'
             '</w:abstractNum>\n<w:num w:numId="1">')
    anchor = '</w:abstractNum>\n<w:num w:numId="1">'
    source = _with(base_docx, tmp_path / "source.docx",
                   numbering=[(anchor, level.format("\u25cb"))])
    edited = _with(base_docx, tmp_path / "edited.docx",
                   numbering=[(anchor, level.format("&amp;#9675;"))])
    assert _found(source, edited) == []
    used = _with(edited, tmp_path / "used.docx", document=[
        ('<w:ilvl w:val="0"/><w:numId w:val="2"/>', '<w:ilvl w:val="1"/><w:numId w:val="2"/>')])
    assert [f.extra["before"] for f in _found(source, used)] == ["\u25cb"]


# --- which list a paragraph shows ---------------------------------------------------

def _xml(tag, body):
    return fromstring(f'<w:{tag} xmlns:w="{W[1:-1]}" xmlns:mc="http://schemas.openxmlformats.org/'
                      f'markup-compatibility/2006">{body}</w:{tag}>'.encode())


def _level(index, text, style=""):
    link = f'<w:pStyle w:val="{style}"/>' if style else ""
    return f'<w:lvl w:ilvl="{index}">{link}<w:lvlText w:val="{text}"/></w:lvl>'


def _num(number, abstract, override=""):
    return f'<w:num w:numId="{number}"><w:abstractNumId w:val="{abstract}"/>{override}</w:num>'


def _numpr(number=None, level=None):
    return ("<w:numPr>" + (f'<w:ilvl w:val="{level}"/>' if level is not None else "")
            + (f'<w:numId w:val="{number}"/>' if number is not None else "") + "</w:numPr>")


def _style(name, numbering="", based="", extra=""):
    return (f'<w:style w:type="paragraph" w:styleId="{name}" {extra}>'
            + (f'<w:basedOn w:val="{based}"/>' if based else "")
            + f"<w:pPr>{numbering}</w:pPr></w:style>")


def _paragraph(style="", numbering=""):
    name = f'<w:pStyle w:val="{style}"/>' if style else ""
    return f"<w:p><w:pPr>{name}{numbering}</w:pPr></w:p>"


NUMBERS = (
    f'<w:abstractNum w:abstractNumId="0">{_level(0, "A")}{_level(1, "B")}'
    f'{_level(2, "C", "Third")}</w:abstractNum>'
    '<w:abstractNum w:abstractNumId="1"><w:numStyleLink w:val="House"/></w:abstractNum>'
    f'<w:abstractNum w:abstractNumId="2"><w:styleLink w:val="House"/>{_level(0, "H")}</w:abstractNum>'
    + _num(1, 0) + _num(2, 1)
    + _num(3, 0, f'<w:lvlOverride w:ilvl="0">{_level(0, "O")}</w:lvlOverride>') + _num(4, 9))
STYLES = (
    _style("Item", _numpr(1)) + _style("Deeper", _numpr(level=1), "Item") + _style("Child", "", "Deeper")
    + _style("Third", _numpr(1, 0)) + _style("Plain", _numpr(0), "Item")
    + _style("LoopA", "", "LoopB") + _style("LoopB", "", "LoopA"))


def _shown(paragraphs, styles=STYLES):
    trees = {"n": _xml("numbering", NUMBERS), "s": _xml("styles", styles)}
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    relations = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 f'<Relationship Id="r1" Type="{kind}numbering" Target="n"/>'
                 f'<Relationship Id="r2" Type="{kind}styles" Target="s"/></Relationships>')
    result = read({"_rels/d.rels": relations.encode(), "n": b"", "s": b"", "d": b""}, trees,
                  names={"n", "s", "d"}, main="d", stories=[_xml("body", paragraphs)])
    assert result.problem == ""
    return dict(result.shown)


@pytest.mark.parametrize(("paragraph", "marker"), [
    (_paragraph(numbering=_numpr(1, 1)), "B"),
    (_paragraph(numbering=_numpr(1)), "A"),
    (_paragraph("Item"), "A"),
    (_paragraph("Deeper"), "B"),
    (_paragraph("Child"), "B"),
    (_paragraph("Child", _numpr(level=0)), "A"),
    # Its w:ilvl is 0, which "Item" already has. Word gives it no list, although
    # level 2 names it (test_list_marker_resolution.py compares with Word).
    (_paragraph("Third"), None),
    (_paragraph(numbering=_numpr(2, 0)), "H"),
    (_paragraph(numbering=_numpr(3, 0)), "O"),
    (_paragraph(numbering=_numpr(3, 1)), "B"),
    (_paragraph("Item", _numpr(0)), None),
    (_paragraph("Plain"), None),
    (_paragraph("LoopA"), None),
    (_paragraph("Undefined"), None),
    (_paragraph(numbering=_numpr(4, 0)), None),
    (_paragraph(numbering=_numpr(1, 7)), None),
    (_paragraph(), None),
    # A list the paragraph had before a tracked formatting change.
    (f"<w:p><w:pPr><w:pPrChange><w:pPr>{_numpr(1, 0)}</w:pPr></w:pPrChange></w:pPr></w:p>", None),
    # The second copy of a text box is not a second item.
    (f"<mc:AlternateContent><mc:Choice>{_paragraph('Item')}</mc:Choice>"
     f"<mc:Fallback>{_paragraph('Item')}</mc:Fallback></mc:AlternateContent>", "A"),
])
def test_the_marker_a_paragraph_shows(paragraph, marker):
    assert _shown(paragraph) == ({} if marker is None else {marker: 1})


def test_the_default_paragraph_style_can_carry_a_list():
    styles = _style("Normal", _numpr(1), extra='w:default="1"')
    assert _shown(_paragraph(), styles) == {"A": 1}


def test_a_long_style_chain_is_followed_once():
    depth = 5000
    styles = _style("S0", _numpr(1, 1)) + "".join(
        _style(f"S{i}", "", f"S{i - 1}") for i in range(1, depth))
    assert _shown(_paragraph(f"S{depth - 1}") * 3, styles) == {"B": 3}


@pytest.mark.parametrize(("text", "expected"), [
    ("&#8226;", "\u2022"), ("&#x2022;", "\u2022"), ("&#0008226;", "\u2022"), ("&amp;#8226;", "&#8226;"),
    ("&#0;", "&#0;"), ("&#xD800;", "&#xD800;"), ("&#1114112;", "&#1114112;"), ("&nbsp;", "&nbsp;"),
    ("&#" + "9" * 5000 + ";", "&#" + "9" * 5000 + ";"),
])
def test_references_are_decoded_once_and_only_when_valid(text, expected):
    assert decoded(text) == expected


# --- incomplete input, gates, real captures -----------------------------------------

def _markers(path):
    package = LoadedPackage.open(path)
    return read(package.parts, package.trees, names=set(package.names), main=package.main)


def test_unreadable_numbering_is_reported_as_not_compared(base_docx, escaped, tmp_path):
    broken = repack(base_docx, tmp_path / "broken.docx", {NUMBERING: b"<w:numbering"})
    assert _markers(broken).problem
    assert _found(broken, escaped) == []
    result = run_cli("check", str(escaped), "--against", str(broken), "--no-config", "--json", "--coverage")
    items = {i["id"]: i for i in json.loads(result.stdout)["files"][0]["coverage"]["items"]}
    item = items["docx.fidelity.list-markers"]
    assert item["status"] == "skipped" and "source numbering" in item["reason"]


def test_the_default_gate_fails_and_introduced_does_not_excuse_it(base_docx, escaped):
    args = ("check", str(escaped), "--against", str(base_docx), "--no-config", "--json", "--coverage")
    for extra in ((), ("--introduced",)):
        result = run_cli(*args, *extra)
        report = json.loads(result.stdout)["files"][0]
        assert result.returncode == 1
        assert [f["code"] for f in report["findings"] if f["severity"] == "error"] == ["FID019"]
        items = {i["id"]: i["status"] for i in report["coverage"]["items"]}
        assert items["docx.fidelity.list-markers"] == "checked"


def test_an_expectation_and_a_baseline_name_the_marker_not_the_item_count():
    source = ListMarkers(defined=frozenset({"\u2022", "\u25cb"}))

    def found(**shown):
        return assess(source, ListMarkers(NUMBERING, shown=Counter(
            {{"bullet": "&#8226;", "circle": "&#9675;"}[k]: n for k, n in shown.items()})))

    two, three = found(bullet=2), found(bullet=3)
    allowance = make_baseline({"a.docx": two})["findings"]
    assert apply_baseline("a.docx", three, dict(allowance))[0] == []
    assert len(apply_baseline("a.docx", found(bullet=2, circle=1), dict(allowance))[0]) == 1
    kept, matched = expect(two, [Expectation("FID019", {"after": "&#8226;"}, reason="known writer")])
    assert (kept, len(matched)) == ([], 1)


@needs_evidence
def test_the_capture_word_showed_with_literal_bullets_is_an_error():
    """word-check/README.md, file 1: Word for Mac printed "&#8226;" for both bullets."""
    finding, = _found(ROOT / "corpus" / "base.docx",
                      CAPTURES / "captures" / "docx-cli-5" / "K1-S1-plain.docx")
    assert finding.extra["paragraphs"] == 2
