"""FID019: which marker a paragraph shows, and what happens when nobody can tell.

What Word shows was read from Word for Mac 16.118 with the documents of
evidence/docx-list-marker-resolution/word. The other tests cover the comparison:
a part that cannot be read must never look like a clean result.
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import random
import re
from collections import Counter
from unittest.mock import patch

import pytest

from conftest import ROOT, needs_evidence, read_part, repack, run_cli
from ooxml_integrity import ERROR, WARN, Expectation, LoadedPackage, check, compare, expect, verify
from ooxml_integrity import list_markers, paragraph_matching
from ooxml_integrity.list_markers import W, ListMarkers, _Level, _Numbering, _Shown, assess
from ooxml_integrity.policy import apply_baseline, make_baseline
from ooxml_integrity.xmlutil import fromstring

DOCUMENT, NUMBERING, STYLES, FOOTNOTES = (
    f"word/{n}.xml" for n in ("document", "numbering", "styles", "footnotes"))
RELATIONSHIPS = "word/_rels/document.xml.rels"
WORD = ROOT / "evidence" / "docx-list-marker-resolution" / "word"
BULLET, ESCAPED = 'w:val="&#8226;"', 'w:val="&amp;#8226;"'
LIST = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr>'
SURFACE = "docx.fidelity.list-markers"


def edit(base, path, **parts):
    """`base` with each (old, new) replaced everywhere in word/NAME.xml."""
    changed = {}
    for name, edits in parts.items():
        part = RELATIONSHIPS if name == "relationships" else f"word/{name}.xml"
        xml = read_part(base, part)
        for old, new in edits:
            assert old in xml, old
            xml = xml.replace(old, new)
        changed[part] = xml.encode()
    return repack(base, path, changed)


def codes(findings, *wanted):
    return [(f.code, f.severity.value) for f in findings if f.code in wanted]


@pytest.fixture
def pair(base_docx, tmp_path):
    """Two versions of the sample, the second with its bullets escaped again."""
    def build(**parts):
        source = edit(base_docx, tmp_path / "source.docx", **parts) if parts else base_docx
        return source, edit(source, tmp_path / "edited.docx", numbering=[(BULLET, ESCAPED)])
    return build


# --- Word's answers -----------------------------------------------------------------

def _word_cases():
    spec = importlib.util.spec_from_file_location("list_marker_cases", WORD / "cases.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@needs_evidence
def test_every_marker_word_showed_is_the_one_the_checker_reads(tmp_path):
    cases = _word_cases()
    observed = json.loads((WORD / "observed.json").read_text(encoding="utf-8"))["files"]
    different, paragraphs = [], 0
    for name in cases.DOCUMENTS:
        path, _ = cases.write(tmp_path, name)
        assert cases.content_sha256(path) == observed[path.name]["content_sha256"]
        package = LoadedPackage.open(path)
        numbering = _Numbering(package.trees[NUMBERING], package.trees[STYLES])
        for paragraph in package.trees[DOCUMENT].iter(W + "p"):
            label = "".join(t.text for t in paragraph.iter(W + "t"))
            if label:
                paragraphs += 1
                word = observed[path.name]["word"][label]
                if (numbering.marker(paragraph) or "") != word:
                    different.append((name, label, word))
    # For a list no one defines Word makes one up. Its marker cannot be escaped.
    assert different == [("ids-and-styles", "undefined-list", "1.")]
    assert paragraphs == 128


# --- through the whole comparison ---------------------------------------------------

def styled(number):
    return dict(styles=[("</w:styles>", '<w:style w:type="paragraph" w:styleId="Bullet"><w:name w:val="Bullet"/>'
                         f'<w:pPr><w:numPr><w:numId w:val="{number}"/></w:numPr></w:pPr></w:style></w:styles>')],
                document=[('<w:pStyle w:val="ListParagraph"/>' + LIST, '<w:pStyle w:val="Bullet"/>')])


def alternate(first, second, requires="w14"):
    return ('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
            'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:unk="urn:example:unknown">'
            f'<mc:Choice Requires="{requires}">{first}</mc:Choice><mc:Fallback>{second}</mc:Fallback>'
            "</mc:AlternateContent>")


TEXT = f"<w:lvlText {BULLET}/>"
OTHER = '<w:lvlText w:val="-"/>'


@pytest.mark.parametrize("parts", [
    styled("2"), styled("02"), styled("+2"),
    dict(document=[(LIST, LIST.replace('"2"', '"02"').replace('"0"', '"00"'))]),
    dict(numbering=[('<w:num w:numId="2"><w:abstractNumId w:val="1"/>',
                     '<w:num w:numId="002"><w:abstractNumId w:val="01"/>')]),
    dict(numbering=[(TEXT, alternate(TEXT, TEXT))]),
    dict(numbering=[(TEXT, alternate(TEXT, OTHER))]),
    dict(numbering=[(TEXT, alternate(OTHER, TEXT, requires="unk"))]),
    dict(document=[(LIST, alternate(LIST, LIST))]),
    dict(document=[(LIST, alternate(LIST.replace('"2"', '"1"'), LIST, requires="unk"))]),
], ids=["style", "style-02", "style-plus", "paragraph-02", "definition-002", "text-in-both", "text-in-choice",
        "text-in-fallback", "list-in-both", "list-in-fallback"])
def test_the_escaped_bullet_is_found_however_the_list_is_written(pair, parts):
    source, edited = pair(**parts)
    found, = [f for f in compare(source, edited) if f.code == "FID019"]
    assert (found.severity, found.extra["paragraphs"]) == (ERROR, 2)
    assert codes(compare(source, source), "FID019", "FID000") == []


@pytest.mark.parametrize("parts", [
    # numId 0 is no list, even when the part defines a list 0.
    dict(numbering=[('w:numId="2"', 'w:numId="0"')], document=[(LIST, LIST.replace('"2"', '"0"'))]),
    dict(numbering=[('w:numId="2"', 'w:numId="00"')], document=[(LIST, LIST.replace('"2"', '"000"'))]),
    # The last definition of an id counts. Here that is the numbered list.
    dict(numbering=[("</w:numbering>", '<w:num w:numId="02"><w:abstractNumId w:val="0"/></w:num></w:numbering>')]),
    # Word reads the other branch.
    dict(numbering=[(TEXT, alternate(OTHER, TEXT))]),
    dict(numbering=[(TEXT, alternate(TEXT, OTHER, requires="unk"))]),
], ids=["zero", "zero-padded", "last-definition", "text-in-unread-fallback", "text-in-unknown-choice"])
def test_a_marker_word_does_not_show_is_not_reported(pair, parts):
    assert codes(compare(*pair(**parts)), "FID019", "FID000") == []


SHAPES = "http://schemas.microsoft.com/office/word/{}/wordprocessingShape"


@pytest.mark.parametrize(("namespace", "read"), [
    (SHAPES.format("2010"), "choice"), (SHAPES.format("2008/6/28"), "fallback"),
    ("http://schemas.microsoft.com/office/mac/drawingml/2008/main", "fallback"),
    ("http://schemas.microsoft.com/office/drawing/2010/main", "choice"),
    ("http://schemas.openxmlformats.org/drawingml/2006/chart", "choice"),
    ("http://schemas.microsoft.com/office/drawing/2016/5/11/chartex", "fallback"),
], ids=["shapes-2010", "shapes-2008", "mac-2008", "drawing-2010", "chart", "chart-2016-5-11"])
@pytest.mark.parametrize("bulleted", ["choice", "fallback"])
def test_only_the_marker_in_the_branch_word_reads_can_be_damaged(pair, namespace, read, bulleted):
    """Every list exists. One branch names the bulleted one, the other the numbered one."""
    numbered = LIST.replace('"2"', '"1"')
    choice, fallback = (LIST, numbered) if bulleted == "choice" else (numbered, LIST)
    group = alternate(choice, fallback, requires="s").replace("urn:example:unknown", namespace).replace(
        "xmlns:unk", "xmlns:s")
    source, edited = pair(document=[(LIST, group)])
    assert [f.extra["paragraphs"] for f in compare(source, edited) if f.code == "FID019"] == (
        [2] if bulleted == read else [])


NOTE = f'<w:footnote w:id="98"><w:p><w:pPr>{LIST}</w:pPr><w:r><w:t>Item</w:t></w:r></w:p></w:footnote></w:footnotes>'


@pytest.mark.parametrize(("reference", "paragraphs"), [
    ("", None),
    ('<w:r><w:footnoteReference w:id="98"/></w:r>', 1),
    ('<w:r><w:footnoteReference w:id="0098"/></w:r>', 1),
    (f'<w:r>{alternate("<w:t>x</w:t>", chr(60) + "w:footnoteReference w:id=" + chr(34) + "98" + chr(34) + "/>")}</w:r>',
     None),
], ids=["unused", "used", "used-padded", "used-in-unread-branch"])
def test_a_list_in_a_note_counts_only_when_the_text_refers_to_it(pair, reference, paragraphs):
    source, edited = pair(document=[(LIST, ""), ("<w:sectPr", f"<w:p>{reference}</w:p><w:sectPr")],
                          footnotes=[("</w:footnotes>", NOTE)])
    for introduced in (False, True):
        found = [f.extra["paragraphs"] for f in verify(edited, against=source, introduced=introduced).findings
                 if f.code == "FID019"]
        assert found == ([] if paragraphs is None else [paragraphs])


def test_a_text_box_in_a_table_does_not_take_the_list_of_the_table():
    numbering = fromstring(f'<w:numbering xmlns:w="{W[1:-1]}"><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0">'
                           '<w:lvlText w:val="A"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId '
                           'w:val="0"/></w:num></w:numbering>'.encode())
    styles = fromstring(f'<w:styles xmlns:w="{W[1:-1]}"><w:style w:type="table" w:styleId="Base"><w:pPr><w:numPr>'
                        '<w:numId w:val="1"/></w:numPr></w:pPr></w:style><w:style w:type="table" w:styleId="Grid">'
                        '<w:basedOn w:val="Base"/></w:style></w:styles>'.encode())
    body = fromstring(f'<w:body xmlns:w="{W[1:-1]}"><w:tbl><w:tblPr><w:tblStyle w:val="Grid"/></w:tblPr><w:tr><w:tc>'
                      "<w:p><w:r><w:txbxContent><w:p/></w:txbxContent></w:r></w:p></w:tc></w:tr></w:tbl>"
                      "<w:p/></w:body>".encode())
    reader = _Numbering(numbering, styles)
    assert [reader.marker(p) for p in body.iter(W + "p")] == ["A", None, None]


def test_missing_table_properties_are_resolved_once_per_table():
    styles = fromstring(f'<w:styles xmlns:w="{W[1:-1]}"><w:style w:type="table" w:styleId="Base" w:default="1">'
                        '<w:pPr><w:numPr><w:numId w:val="7"/></w:numPr></w:pPr></w:style></w:styles>'.encode())
    reader = _Numbering(fromstring(f'<w:numbering xmlns:w="{W[1:-1]}"/>'.encode()), styles)
    rows = "<w:tr><w:tc><w:p/></w:tc></w:tr>" * 10
    table = fromstring(f'<w:tbl xmlns:w="{W[1:-1]}">{rows}</w:tbl>'.encode())
    with patch.object(list_markers, "_value", wraps=list_markers._value) as read:
        assert [reader.shown(p)[1] for p in table.iter(W + "p")] == [("7", "0")] * 10
    assert sum(call.args[0] is table for call in read.call_args_list) == 1


def test_long_style_chains_are_read_once():
    depth = 4000
    chain = "".join(f'<w:style w:type="{kind}" w:styleId="{kind}{i}"><w:basedOn w:val="{kind}{i + 1}"/></w:style>'
                    for kind in ("paragraph", "table") for i in range(depth))
    styles = fromstring(f'<w:styles xmlns:w="{W[1:-1]}">{chain}</w:styles>'.encode())
    reader = _Numbering(fromstring(f'<w:numbering xmlns:w="{W[1:-1]}"/>'.encode()), styles)
    row = '<w:p><w:pPr><w:pStyle w:val="paragraph0"/></w:pPr></w:p>'
    table = (f'<w:tbl xmlns:w="{W[1:-1]}"><w:tblPr><w:tblStyle w:val="table0"/></w:tblPr><w:tr><w:tc>'
             f"{row * 3000}</w:tc></w:tr></w:tbl>")
    assert {reader.marker(p) for p in fromstring(table.encode()).iter(W + "p")} == {None}


# --- parts nobody can read ----------------------------------------------------------

BROKEN = {"malformed": b"<w:numbering", "empty": b"", "root": b"<root/>",
          "too-deep": b"<w:numbering xmlns:w='" + W[1:-1].encode() + b"'>" + b"<w:x>" * 300 + b"</w:x>" * 300
          + b"</w:numbering>"}


@pytest.mark.parametrize("damage", sorted(BROKEN))
@pytest.mark.parametrize("escaped", [True, False], ids=["escaped", "unchanged"])
def test_an_unreadable_source_never_gives_a_clean_comparison(base_docx, tmp_path, damage, escaped):
    source = repack(base_docx, tmp_path / "source.docx", {NUMBERING: BROKEN[damage]})
    edited = edit(base_docx, tmp_path / "edited.docx", numbering=[(BULLET, ESCAPED)]) if escaped else base_docx
    for a, b in ((source, edited), (source.read_bytes(), edited.read_bytes()),
                 (LoadedPackage.open(source), LoadedPackage.open(edited))):
        failure, = [f for f in compare(a, b) if f.severity is ERROR]
        assert (failure.code, failure.extra) == ("FID000", {"surface": SURFACE})
        assert "source numbering could not be read" in failure.message
    for introduced in (False, True):
        for coverage in (False, True):
            report = verify(edited, against=source, introduced=introduced, coverage=coverage)
            assert codes(report.findings, "FID000", "FID019") == [("FID000", "error")]
            assert report.exit_code == 1


@pytest.mark.parametrize("options", [(), ("--introduced",), ("--coverage",), ("--introduced", "--coverage")])
def test_the_command_line_reports_the_incomplete_comparison(base_docx, tmp_path, options):
    source = repack(base_docx, tmp_path / "source.docx", {NUMBERING: b"<w:numbering"})
    result = run_cli("check", str(base_docx), "--against", str(source), "--no-config", "--json", *options)
    report = json.loads(result.stdout)["files"][0]
    assert result.returncode == 1
    assert [(f["code"], f["severity"]) for f in report["findings"]] == [("FID000", "error")]
    if "--coverage" in options:
        items = {i["id"]: i for i in report["coverage"]["items"]}
        assert items[SURFACE]["status"] == "skipped"
        assert "source numbering could not be read" in items[SURFACE]["reason"]
        # The rest of the comparison ran, and its findings are not lost.
        assert items["docx.fidelity.main-story"]["status"] == "checked"
        assert items["docx.fidelity.note-bodies"]["status"] == "checked"


def test_other_losses_are_still_reported_beside_it(base_docx, tmp_path):
    source = repack(base_docx, tmp_path / "source.docx", {NUMBERING: b"<root/>"})
    edited = edit(base_docx, tmp_path / "edited.docx",
                  document=[('<w:commentReference w:id="1"/>', "")])
    assert {c for c, _ in codes(compare(source, edited), "FID000", "FID001")} == {"FID000", "FID001"}


def test_nothing_can_accept_an_incomplete_comparison(base_docx, tmp_path):
    source = repack(base_docx, tmp_path / "source.docx", {NUMBERING: b"<w:numbering"})
    failure, = compare(source, base_docx)
    kept, matched = expect([failure], [Expectation("FID000", reason="known", required=False)])
    assert (kept, matched) == ([failure], [])
    allowance = make_baseline({"a.docx": [failure]})["findings"]
    assert allowance == {}
    assert apply_baseline("a.docx", [failure], {})[0] == [failure]


@pytest.mark.parametrize("change", [
    # Without a numbering part Word shows no markers, so none was escaped.
    lambda xml: re.sub(r'<Relationship [^>]*relationships/numbering"[^>]*/>', "", xml),
    # One public file, LibreOffice's tdf129659.docx, names a part that is not there.
    lambda xml: xml.replace('Target="numbering.xml"', 'Target="gone.xml"'),
], ids=["no-relationship", "missing-target"])
def test_a_document_without_numbering_is_compared_as_before(base_docx, tmp_path, change):
    relationships = read_part(base_docx, RELATIONSHIPS)
    assert change(relationships) != relationships
    source = repack(base_docx, tmp_path / "source.docx", {RELATIONSHIPS: change(relationships).encode()})
    assert codes(compare(source, source), "FID000", "FID019") == []
    assert codes(compare(source, base_docx), "FID000", "FID019") == []
    assert codes(compare(base_docx, source), "FID000", "FID019") == []


def test_an_ambiguous_numbering_relationship_is_not_a_clean_comparison(base_docx, tmp_path):
    relationships = read_part(base_docx, RELATIONSHIPS)
    entry = re.search(r'<Relationship [^>]*relationships/numbering"[^>]*/>', relationships)[0]
    second = re.sub(r'Id="[^"]*"', 'Id="rIdSecond"', entry).replace("numbering.xml", "other.xml")
    source = repack(base_docx, tmp_path / "source.docx", {
        RELATIONSHIPS: relationships.replace(entry, entry + second).encode(),
        "word/other.xml": read_part(base_docx, NUMBERING).encode()})
    assert codes(compare(source, base_docx), "FID000") == [("FID000", "error")]


def test_unreadable_styles_leave_the_markers_unconfirmed(pair, tmp_path):
    source, edited = pair(**styled("2"))
    broken = repack(edited, tmp_path / "broken.docx", {STYLES: b"<w:styles"})
    report = verify(broken, against=source)
    assert {("XML001", "error"), ("FID000", "error")} <= set(codes(report.findings, "XML001", "FID000"))
    item, = [i for i in report.coverage.items if i.id == SURFACE]
    assert item.status.value == "skipped" and "edited styles" in item.reason
    assert codes(compare(source, broken), "FID000") == [("FID000", "error")]
    # A list the paragraphs name themselves is still found.
    plain, escaped = pair()
    direct = repack(escaped, tmp_path / "direct.docx", {STYLES: b"<w:styles"})
    assert codes(compare(plain, direct), "FID000", "FID019") == [("FID000", "error"), ("FID019", "error")]


def test_unreadable_source_styles_leave_the_comparison_incomplete(pair, tmp_path):
    """They tell which paragraphs were in a list, which FID020 has to know. What
    the source defines is still compared."""
    source, edited = pair()
    broken = repack(source, tmp_path / "broken.docx", {STYLES: b"<w:styles"})
    assert codes(compare(broken, edited), "FID000", "FID019") == [("FID000", "error"), ("FID019", "error")]
    assert codes(compare(broken, source), "FID000", "FID019") == [("FID000", "error")]


def test_an_unreadable_copy_matters_only_if_the_source_has_markers(base_docx, tmp_path):
    empty = repack(base_docx, tmp_path / "empty.docx", {
        NUMBERING: f'<w:numbering xmlns:w="{W[1:-1]}"/>'.encode()})
    broken = repack(base_docx, tmp_path / "broken.docx", {NUMBERING: b"<w:numbering"})
    assert codes(compare(empty, broken), "FID000") == []
    assert codes(compare(base_docx, broken), "FID000") == [("FID000", "error")]
    assert "XML001" in {f.code for f in check(broken)}


# --- text the source already had ----------------------------------------------------

BODY = ("Invoices are payable within 30 days.", "Late payment attracts statutory interest.")
GOOD, BAD = "&#8226;", "&amp;#8226;"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def listed(text, number, level=0, id=""):
    run = f"<w:r><w:t>{text}</w:t></w:r>" if text else ""
    known = f' xmlns:w14="{W14}" w14:paraId="{id}"' if id else ""
    return (f'<w:p{known}><w:pPr><w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/></w:numPr></w:pPr>{run}</w:p>')


def lists(base, path, definitions, *paragraphs, notes=None):
    """The sample with its last two items replaced by `paragraphs` and with these
    lists: number -> the marker of each level."""
    document = read_part(base, DOCUMENT)
    items = re.findall(r"<w:p>(?:(?!</w:p>).)*?" + re.escape(LIST) + r".*?</w:p>", document, re.S)
    assert len(items) == 2
    document = document.replace(items[0], "").replace(items[1], "".join(paragraphs))
    numbering = "".join(
        f'<w:abstractNum w:abstractNumId="{n}">' + "".join(
            f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{marker}"/></w:lvl>'
            for i, marker in enumerate(markers)) + "</w:abstractNum>" for n, markers in definitions.items())
    numbering += "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="{n}"/></w:num>' for n in definitions)
    parts = {DOCUMENT: document.replace('<w:numId w:val="1"/>', '<w:numId w:val="0"/>').encode(),
             NUMBERING: f'<w:numbering xmlns:w="{W[1:-1]}">{numbering}</w:numbering>'.encode()}
    if notes is not None:
        parts[FOOTNOTES] = read_part(base, FOOTNOTES).replace("</w:footnotes>", notes + "</w:footnotes>").encode()
    return repack(base, path, parts)


@pytest.fixture
def damaged(base_docx, tmp_path):
    def count(source, edited):
        """Paragraphs FID019 names. Each side is (definitions, paragraphs)."""
        paths = [lists(base_docx, tmp_path / f"{n}.docx", side[0], *side[1]) for n, side in enumerate((source, edited))]
        for pair in (paths, [LoadedPackage.open(p) for p in paths]):
            found = [f for f in compare(*pair) if f.code in ("FID000", "FID019")]
            assert [f.code for f in found] in ([], ["FID019"])
        return found[0].extra["paragraphs"] if found else 0
    return count


def items(number, *texts, level=0):
    return [listed(text, number, level) for text in texts]


A, B = BODY


@pytest.mark.parametrize(("source", "edited", "expected"), [
    # Level 0 is shown, level 1 is not.
    (({2: [BAD, GOOD]}, items(2, A, B)), ({2: [BAD, BAD]}, items(2, A, B)), 0),
    (({2: [GOOD, BAD]}, items(2, A, B)), ({2: [BAD, BAD]}, items(2, A, B)), 2),
    (({2: [GOOD, GOOD]}, items(2, A, B)), ({2: [GOOD, BAD]}, items(2, A, B)), 0),
    (({2: [GOOD, BAD]}, items(2, A, B)), ({2: [BAD, GOOD]}, items(2, A, B)), 2),
    (({2: [BAD, BAD]}, items(2, A, B)), ({2: [BAD, BAD]}, items(2, A, B)), 0),
    (({2: [BAD, GOOD]}, items(2, A, B)), ({2: [GOOD, BAD]}, items(2, A, B)), 0),
], ids=["inactive-only", "active-only", "unused-control", "switched", "same", "repaired"])
def test_what_the_reader_saw_decides(damaged, source, edited, expected):
    assert damaged(source, edited) == expected


@pytest.mark.parametrize("numbers", [(2, 3), (3, 2), (7, 9)])
@pytest.mark.parametrize(("before", "after", "expected"), [
    # first list, second list -> the markers after the edit
    ((GOOD, BAD), (GOOD, BAD), 0), ((GOOD, BAD), (BAD, BAD), 1), ((GOOD, BAD), (BAD, GOOD), 1),
    ((GOOD, GOOD), (BAD, GOOD), 1), ((GOOD, GOOD), (BAD, BAD), 2), ((BAD, BAD), (BAD, BAD), 0),
])
def test_lists_may_be_renumbered(damaged, numbers, before, after, expected):
    """One item in each of two lists. The edited file numbers them another way."""
    first, second = numbers
    source = ({2: [before[0]], 3: [before[1]]}, items(2, A) + items(3, B))
    edited = ({first: [after[0]], second: [after[1]]}, items(first, A) + items(second, B))
    assert damaged(source, edited) == expected


OLD = ({2: [GOOD], 3: [BAD]}, items(2, "one", "two") + items(3, "three", "four"))


@pytest.mark.parametrize(("paragraphs", "expected"), [
    # Items added to and removed from the list that always read so.
    (items(2, "one", "two") + items(3, "three", "new", "four", "newer"), 0),
    (items(2, "one", "two") + items(3, "four"), 0),
    (items(2, "one") + items(3, "new", "three", "four"), 0),
    (items(3, "new"), 0),
    ([], 0),
    # Its text is edited, or all of it is new.
    (items(2, "one", "two") + items(3, "third", "fourth"), 0),
    (items(2, "one", "two") + items(3, "a", "b", "c", "d", "e"), 0),
    # A bulleted item was given the other list. The reader now sees the text.
    (items(2, "one") + items(3, "two", "three", "four"), 1),
], ids=["added", "removed", "added-where-a-bullet-was", "only-new", "none", "edited", "all-new", "restyled"])
def test_items_come_and_go_in_a_list_that_always_read_so(damaged, paragraphs, expected):
    assert damaged(OLD, (OLD[0], paragraphs)) == expected


@pytest.mark.parametrize(("paragraphs", "expected"), [
    (items(2, "one", "two") + items(3, "three", "four"), 2),
    # New items of the damaged list count: Word prints the text there as well.
    (items(2, "one", "new", "two", "newer") + items(3, "three", "four"), 4),
    (items(2, "first", "second") + items(3, "three", "four"), 2),
    (items(2, "a", "b", "c", "d", "e") + items(3, "three", "four"), 5),
    (items(2, "two") + items(3, "four"), 1),
    (items(2, "one", "", "two") + items(3, "three", "four"), 3),
], ids=["same", "added", "edited", "all-new", "removed", "empty-item"])
def test_every_item_of_an_escaped_list_counts_beside_an_old_one(damaged, paragraphs, expected):
    assert damaged(OLD, ({2: [BAD], 3: [BAD]}, paragraphs)) == expected


def test_a_list_that_only_new_paragraphs_use_is_judged_by_its_definition(damaged):
    unused = ({2: ["-"], 3: [GOOD], 4: [BAD]}, items(2, A, B))
    use = items(2, A, B)
    assert damaged(unused, (unused[0], use + items(4, "new"))) == 0
    assert damaged(unused, ({2: ["-"], 3: [BAD], 4: [BAD]}, use + items(3, "new"))) == 1
    assert damaged(unused, ({2: ["-"], 3: [BAD], 4: [GOOD]}, use + items(3, "new"))) == 1
    # Renumbered, so that only the number of definitions is left to compare.
    assert damaged(unused, ({2: ["-"], 8: [BAD], 9: [BAD]}, use + items(8, "new"))) == 1
    assert damaged(unused, ({2: ["-"], 8: [GOOD], 9: [BAD]}, use + items(9, "new"))) == 0


def test_a_reused_list_id_says_nothing_when_lists_were_renumbered(damaged):
    """List 2 is now the one that always read so, and none of its words is left."""
    source = ({2: [GOOD], 3: [BAD]}, items(2, "one") + items(3, "two"))
    edited = ({6: [GOOD], 2: [BAD]}, items(6, "one", "new") + items(2, "two edited", "newer"))
    assert damaged(source, edited) == 0


def test_an_escaped_list_is_not_blamed_on_a_new_one_beside_it(damaged):
    """One list was escaped, and its item shows it. Nothing is left of the other list's
    words, but it is not needed to explain the one definition that changed."""
    source = ({2: [GOOD], 3: [GOOD], 4: [BAD]}, items(2, "one") + items(3, "two") + items(4, "three", "four"))
    edited = ({7: [BAD], 8: [GOOD], 9: [BAD]}, items(7, "one") + items(8, "two") + items(9, "x", "y", "z"))
    assert damaged(source, edited) == 1


def test_repeated_texts_are_found_in_order(damaged):
    same = ["N/A"] * 6
    source = ({2: [GOOD], 3: [BAD]}, items(2, *same) + items(3, *same))
    assert damaged(source, source) == 0
    assert damaged(source, ({2: [BAD], 3: [BAD]}, source[1])) == 6


# --- which item is which --------------------------------------------------------------

#: An item is (text, list, the paragraph it is). List 2 has the bullet, list 3 always read so.
SMALL = [("Scope", 2, "A1"), ("Price", 2, "B2"), ("Tax", 3, "C3")]
REPEATED = [("N/A", 3, "A1"), ("N/A", 2, "B2")]
THREE = [("Deposit", 3, "A1"), ("N/A", 3, "B2"), ("N/A", 2, "C3")]
ITEMS = {
    # An item came between two with its text. The others show what they showed.
    "inserted": (REPEATED, [("N/A", 3, "A1"), ("N/A", 3, "D4"), ("N/A", 2, "B2")], (GOOD, BAD), 0),
    "inserted-first": (REPEATED, [("N/A", 3, "D4"), *REPEATED], (GOOD, BAD), 0),
    "removed": (THREE, [THREE[0], THREE[2]], (GOOD, BAD), 0),
    # The item with the bullet is left of the two, and its list was escaped.
    "removed-and-escaped": (THREE, [THREE[0], THREE[2], ("new", 2, "D4")], (BAD, BAD), 2),
    # Price went to the other list, was reworded, or both. Its neighbours stay.
    "list": (SMALL, [SMALL[0], ("Price", 3, "B2"), SMALL[2]], (GOOD, BAD), 1),
    "words": (SMALL, [SMALL[0], ("Price (USD)", 2, "B2"), SMALL[2]], (GOOD, BAD), 0),
    "list-and-words": (SMALL, [SMALL[0], ("Price (USD)", 3, "B2"), SMALL[2]], (GOOD, BAD), 1),
    "list-and-words-beside-a-new-one": (
        SMALL, [SMALL[0], ("Price (USD)", 3, "B2"), ("new", 3, "D4"), SMALL[2]], (GOOD, BAD), 1),
}
#: How the ids of the source and of the edited file are written.
IDS = {
    "kept": (lambda n, id: f"{id:0>8}", lambda n, id: f"{id:0>8}"),
    "lower-case": (lambda n, id: f"{id:0>8}", lambda n, id: f"{id:0>8}".lower()),
    "none": (lambda n, id: "", lambda n, id: ""),
    "dropped": (lambda n, id: f"{id:0>8}", lambda n, id: ""),
    "one-for-all": (lambda n, id: "0000000A", lambda n, id: "0000000A"),
    "new": (lambda n, id: f"{id:0>8}", lambda n, id: f"5E{7919 * (n + 3):06X}"),
    "counted": (lambda n, id: f"{n + 1:08X}", lambda n, id: f"{n + 1:08X}"),
}


YEARS = [("Year 2025", 2, "A1"), ("Current fees", 2, "B7"), ("Future fees", 2, "C2"), ("Year 2026", 3, "D9")]


def _next_year(first, last):
    return [("Year 2026", first, "A1"), *YEARS[1:3], ("Year 2027", last, "D9")]


@pytest.mark.parametrize("ids", ["kept", "none", "dropped", "one-for-all", "new", "counted"])
@pytest.mark.parametrize(("after", "expected"), [
    (_next_year(2, 3), 0), (_next_year(3, 3), 1), (_next_year(3, 2), 1), ([(YEARS[0][0], 3, "A1"), *YEARS[1:]], 1),
], ids=["clean", "damaged", "traded", "list-only"])
def test_the_name_of_another_item_is_no_sign_of_the_item(damaged, after, expected, ids):
    """The first item gets the name the last one had. Each stays where it is."""
    lists = {2: [GOOD], 3: [BAD]}
    source, edited = ([listed(text, number, id=write(n, id)) for n, (text, number, id) in enumerate(story)]
                      for story, write in zip((YEARS, after), IDS[ids]))
    assert damaged((lists, source), (lists, edited)) == expected


@pytest.mark.parametrize("labels", [("2025", "2026", "2027"), ("FY2025", "FY2026", "FY2027"), ("9", "8", "7"),
                                    ("Spring", "Humid", "Yellow")], ids="/".join)
@pytest.mark.parametrize(("before", "after", "expected"), [
    # The second item always read so, and now the first one does. Or nothing changed.
    ((2, 3), (3, 3), 1), ((3, 2), (3, 2), 0), ((2, 3), (2, 3), 0), ((2, 2), (2, 3), 1), ((3, 3), (3, 3), 0),
], ids=["loss", "clean", "clean-second", "loss-second", "clean-both"])
def test_items_side_by_side_that_take_the_next_label_stay_where_they_are(
        base_docx, tmp_path, labels, before, after, expected):
    known = {2: [GOOD], 3: [BAD]}
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", known, *(
        listed(text, number, id=id) for text, number, id in zip(texts, numbers, ("000003A2", "00000334"))))
        for n, (texts, numbers) in enumerate(((labels[:2], before), (labels[1:], after))))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        assert report.exit_code == bool(expected)


@pytest.mark.parametrize("label", [lambda n: "ABCDEFGHIJKLMN"[n] * 3, lambda n: f"Plan {n}"], ids=["names", "sentences"])
@pytest.mark.parametrize("length", [2, 8, 9, 10, 13])
def test_the_damaged_item_is_found_at_every_place_of_a_row(label, length):
    """One item always read so. After the labels moved on, another one does as well, or none."""
    def side(texts, escaped):
        story = [_Shown(text, _Level("&#8226;" if n in escaped else "\u2022", int(n in escaped)), (str(2 + (n in escaped)), "0"),
                        f"{7919 * (n * n + 5):08X}") for n, text in enumerate(texts)]
        return ListMarkers(NUMBERING, Counter({"\u2022": 1, "&#8226;": 1}), Counter(p.level.marker for p in story),
                           {"document": story}, {("2", "0"): "\u2022", ("3", "0"): "&#8226;"})

    before, after = ([label(n + later) for n in range(length)] for later in (0, 1))
    for always in range(length):
        for another in range(length):
            found = assess(side(before, {always}), side(after, {always, another}))
            assert [f.extra["paragraphs"] for f in found] == [1] * (always != another), (always, another)


@pytest.mark.parametrize("change", ["lost", "new"])
@pytest.mark.parametrize("last_id", ["", "0000AAAA"], ids=["last-without-id", "last-with-id"])
@pytest.mark.parametrize("place", [0, 1, 2])
@pytest.mark.parametrize(("before", "after", "expected"), [
    # The first or the last one always read so. Another one does after the edit, or none.
    ((3, 2, 2), (3, 2, 2), 0), ((3, 2, 2), (3, 2, 3), 1), ((3, 2, 2), (3, 3, 2), 1), ((2, 2, 3), (2, 3, 3), 1),
    ((2, 2, 3), (2, 2, 3), 0), ((2, 2, 3), (3, 2, 3), 1), ((3, 2, 2), (3, 3, 3), 2),
], ids=["clean", "last", "middle", "beside-the-last", "clean-last", "first", "two"])
def test_an_item_that_lost_its_id_is_counted_in_its_row(
        base_docx, tmp_path, before, after, expected, place, last_id, change):
    """The names move on by one. The old text of a marker in one item hides no new one."""
    ids = ["03A29930", "33243710", "47A99100"]
    new = [("0F7520D1" if change == "new" else "") if n == place else id for n, id in enumerate(ids)]
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [GOOD], 3: [BAD]}, *(
        listed(*item) for item in ((text, number, 0, id) for text, number, id in zip(texts, numbers, side))),
        listed("Totals", 2, id=last_id)) for n, (texts, numbers, side) in enumerate((
            (("Jan", "Feb", "Mar"), before, ids), (("Feb", "Mar", "Apr"), after, new))))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        assert report.exit_code == bool(expected)


@pytest.mark.parametrize("last", [None, "<w:p/>", f'<w:p xmlns:w14="{W14}" w14:paraId="00000005"/>', "<w:p><w:r><w:t>Summary</w:t></w:r></w:p>"],
                         ids=["nothing", "empty", "empty-with-id", "text"])
@pytest.mark.parametrize("items", [
    ("Collect signed certificates from the vendor.", "Pay invoices within thirty business days.",
     "Archive approved records for seven years.", "Confirm delivery with the account manager."),
    ("Alder", "Birch", "Cedar", "a new one"),
], ids=["sentences", "names"])
@pytest.mark.parametrize(("before", "after", "expected"), [
    # The lists of the three items, before and after a new one came first.
    ((2, 2, 3), (2, 2, 2, 3), 0), ((2, 2, 3), (2, 2, 3, 3), 1), ((3, 2, 2), (2, 3, 3, 2), 1), ((3, 2, 2), (2, 3, 2, 2), 0),
    ((2, 3, 2), (2, 3, 3, 2), 1), ((3, 2, 2), (2, 3, 3, 3), 2),
], ids=["clean", "second", "beside-the-first", "clean-first", "first", "two"])
def test_items_are_found_again_when_one_came_first_and_ids_are_counted(
        base_docx, tmp_path, before, after, expected, items, last):
    """What stands behind the list has no part in it, with or without an id."""
    *old, new = items
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [GOOD], 3: [BAD]}, *(
        listed(text, number, 0, f"{place + 1:08X}") for place, (text, number) in enumerate(zip(texts, numbers))),
        *([last] if last and n else [])) for n, (texts, numbers) in enumerate(((old, before), ([new, *old], after))))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        assert report.exit_code == bool(expected)


@pytest.mark.parametrize(("before", "after", "expected"), [
    # (text, list, id): all ids were kept, each year became the next one, and an item went or came.
    ([("2021", 2, "A"), ("2022", 3, "B"), ("2023", 2, "C")], [("2022", 3, "A"), ("2024", 2, "C")], 1),
    ([("2021", 3, "A"), ("2022", 2, "B"), ("2023", 2, "C")], [("2022", 3, "A"), ("2024", 2, "C")], 0),
    ([("2021", 2, "A"), ("2022", 2, "B"), ("2023", 3, "C")],
     [("2022", 2, "A"), ("2023", 2, "D"), ("2024", 3, "B"), ("2025", 3, "C")], 1),
    # The ids were given out again. The first item had other words and went, one like the others came last.
    ([("", 3, "1"), ("2021", 2, "2"), ("2022", 2, "3")], [("2021", 3, "1"), ("2022", 2, "2"), ("2023", 2, "3")], 1),
    ([("", 2, "1"), ("2021", 3, "2"), ("2022", 2, "3")], [("2021", 3, "1"), ("2022", 2, "2"), ("2023", 2, "3")], 0),
    # Two items of a list that counts traded places, each with its marker, or one more is damaged.
    ([("2021", 3, "1"), ("2022", 2, "2"), ("2023", 2, "3")], [("2022", 2, "1"), ("2021", 3, "2"), ("2023", 2, "3")], 0),
    ([("2021", 3, "1"), ("2022", 2, "2"), ("2023", 2, "3")], [("2022", 2, "1"), ("2021", 3, "2"), ("2023", 3, "3")], 1),
], ids=["one-went", "one-went-clean", "one-came", "one-alike-came", "one-alike-came-clean", "traded-clean", "traded"])
def test_a_row_of_years_moves_on_while_other_things_happen(base_docx, tmp_path, before, after, expected):
    """An empty paragraph and another line behind the list keep their own ids."""
    ids = {name: f"{7919 * (n * n + 5):08X}" for n, name in enumerate("ABCD")} | {name: f"{int(name):08X}" for name in "123"}
    behind = "".join(f'<w:p xmlns:w14="{W14}" w14:paraId="{id}">{text}</w:p>' for id, text in (
        ("5EED0001", ""), ("7E503305", "<w:r><w:t>All deliveries require a receipt.</w:t></w:r>")))
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [GOOD], 3: [BAD]}, *(
        listed(f"Fees and expenses for the year {year}" if year else "Collect signed certificates from the vendor.", number, 0, ids[id])
        for year, number, id in rows), behind) for n, rows in enumerate((before, after)))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        assert report.exit_code == bool(expected)


@pytest.mark.parametrize("last_id", ["7E503305", ""], ids=["last-id", "no-last-id"])
@pytest.mark.parametrize(("ids", "cities", "before", "after", "expected"), [
    # One comes first. The last item, or the first one, always read so.
    *((ids, "Lisbon London Paris Zurich", *lists_and_count) for ids in ("counted", "given-out-again", "kept") for lists_and_count in (
        ((2, 2, 3), (2, 2, 2, 3), 0), ((2, 2, 3), (2, 2, 3, 3), 1), ((3, 2, 2), (2, 3, 2, 2), 0), ((3, 2, 2), (2, 3, 3, 2), 1))),
    # Two trade places, each with its marker, or the other one is damaged as well.
    *((ids, "Paris London Zurich", (3, 2, 2), *lists_and_count) for ids in ("counted", "kept") for lists_and_count in (
        ((2, 3, 2), 0), ((3, 3, 2), 1))),
    # They trade their words and nothing else, so each marker stays in its place.
    ("given-out-again", "Paris London Zurich", (3, 2, 2), (3, 2, 2), 0),
    ("given-out-again", "Paris London Zurich", (3, 2, 2), (3, 3, 2), 1),
])
def test_sentences_with_the_same_wording_are_told_apart(base_docx, tmp_path, ids, cities, before, after, expected, last_id):
    """The unchanged paragraph behind the list, with an id or without, has no part in it."""
    old, new = "London Paris Zurich".split(), cities.split()
    kept = {city: f"{7919 * (n * n + 5):08X}" for n, city in enumerate((*old, "Lisbon"))}
    given = [f"{n + 1:08X}" for n in range(4)] if ids == "counted" else [*kept.values()]
    own = f' w14:paraId="{last_id}"' if last_id else ""
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [GOOD], 3: [BAD]}, *(
        listed(f"Deliver the signed forms to {city}.", number, 0, kept[city] if ids == "kept" else given[place])
        for place, (city, number) in enumerate(zip(side, numbers))),
        f'<w:p xmlns:w14="{W14}"{own}><w:r><w:t>All deliveries require a receipt.</w:t></w:r></w:p>')
        for n, (side, numbers) in enumerate(((old, before), (new, after))))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        assert report.exit_code == bool(expected)


@pytest.mark.parametrize("extra", ["empty", "text", "heading"])
@pytest.mark.parametrize(("cities", "after", "expected"), [
    # London always read so. It and the others stand in another order now, each with its marker.
    ("Paris London Zurich", (2, 3, 2), 0), ("Paris Zurich London", (2, 2, 3), 0),
    # Paris reads so as well, or London was corrected and Paris damaged.
    ("Paris London Zurich", (3, 3, 2), 1), ("Paris London Zurich", (3, 2, 2), 1), ("Paris Zurich London", (3, 2, 2), 1),
], ids=["traded-clean", "round-clean", "both", "traded", "round"])
def test_a_paragraph_without_an_id_does_not_change_which_item_is_damaged(base_docx, tmp_path, cities, after, expected, extra):
    """A tool gave every paragraph of the document a number for its id, before and after the
    edit. Then a paragraph came without one, wherever it stands, or the heading lost its own."""
    def story(cities, numbers):
        texts = ["Deliveries", *(f"Deliver the signed forms to {city}." for city in cities.split()), "All deliveries require a receipt."]
        return [listed(text, number) if number else f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text, number in zip(texts, (0, *numbers, 0))]

    def package(name, content):
        path = lists(base_docx, tmp_path / f"{name}.docx", {2: [GOOD], 3: [BAD]}, *content)
        number = itertools.count(1)
        return repack(path, tmp_path / f"{name}-numbered.docx", {DOCUMENT: re.sub(
            "<w:p(?=[ />])( without)?", lambda m: "<w:p" if m[1] else f'<w:p xmlns:w14="{W14}" w14:paraId="{next(number):08X}"',
            read_part(path, DOCUMENT)).encode()})

    source, edited = package("source", story("London Paris Zurich", (3, 2, 2))), story(cities, after)
    new = "<w:p without/>" if extra == "empty" else "<w:p without><w:r><w:t>For information only.</w:t></w:r></w:p>"
    stories = [[edited[0].replace("<w:p>", "<w:p without>"), *edited[1:]]] if extra == "heading" else [
        [*edited[:place], new, *edited[place:]] for place in range(len(edited) + 1)]
    for place, content in enumerate(stories):
        path = package(place, content)
        for introduced in (False, True):
            report = verify(path, against=source, introduced=introduced)
            assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected), place
            assert report.exit_code == bool(expected)


@pytest.mark.parametrize(("change", "after", "expected"), [
    # Four answers, "Yes", "No", "Yes" and "No". The second one always read so.
    ("the next years", (2, 3, 2, 2), 0), ("the next years", (3, 2, 2, 2), 1),
    ("the last years", (2, 3, 2, 2), 0), ("the last years", (3, 2, 2, 2), 1),
    ("nothing", (2, 3, 2, 2), 0), ("nothing", (3, 2, 2, 2), 1),
    ("other years", (2, 3, 2, 2), 0), ("other years", (3, 2, 2, 2), 1),
    # Here the first question did go, with its answer, and the ids count again.
    ("one went", (3, 2, 2), 0), ("one went", (3, 3, 2), 1),
], ids=lambda value: value if isinstance(value, str) else "")
@pytest.mark.parametrize("question", ["Does the policy cover the year {}?", "Gilt die Zusage auch für das Jahr {}?",
                                      "Were the accounts for {} approved by the board?"])
def test_an_answer_stays_under_its_question_when_the_years_move_on(base_docx, tmp_path, question, change, after, expected):
    """Only the questions were typed again. Every answer is where it was, with its id, and the
    text of a question is that of the next one before."""
    def form(name, years, markers):
        answers = [("Yes", "No", "Yes", "No")[year] for year in range(4 - len(markers), 4)]
        rows = [row for year, answer, marker in zip(years, answers, markers) for row in ((question.format(year), 0), (answer, marker))]
        path = lists(base_docx, tmp_path / f"{name}.docx", {2: [GOOD], 3: [BAD]}, *(
            listed(text, number) if number else f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text, number in rows))
        ids = itertools.count(1)
        return repack(path, tmp_path / f"{name}-numbered.docx", {DOCUMENT: re.sub(
            "<w:p(?=[ >/])", lambda _: f'<w:p xmlns:w14="{W14}" w14:paraId="{next(ids):08X}"', read_part(path, DOCUMENT)).encode()})

    first = {"the next years": 2022, "the last years": 2020, "other years": 2031, "one went": 2022}.get(change, 2021)
    source, edited = form("source", range(2021, 2025), (2, 3, 2, 2)), form("edited", range(first, first + 4), after)
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [expected] * bool(expected)
        if change == "one went":  # which is a loss of its own
            assert any(f.severity is ERROR and f.code != "FID019" for f in report.findings)
        else:
            assert report.exit_code == bool(expected)


@pytest.mark.parametrize("length", [9, 10])
@pytest.mark.parametrize("damage", [False, True], ids=["clean", "loss"])
def test_a_long_row_of_short_labels_through_the_whole_comparison(base_docx, tmp_path, length, damage):
    names = "Spring Humid Yellow Box Quartz Lemon Hut Draft Mill Onyx Fjord".split()
    numbers = [2] * (length - 1) + [3]
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [GOOD], 3: [BAD]}, *(
        listed(names[k + n], 3 if n and damage and k == length - 2 else number, id=f"{7919 * (k * k + 5):08X}")
        for k, number in enumerate(numbers))) for n in (0, 1))
    for introduced in (False, True):
        report = verify(edited, against=source, introduced=introduced)
        assert [f.extra["paragraphs"] for f in report.findings if f.code == "FID019"] == [1] * damage
        assert report.exit_code == damage


@pytest.mark.parametrize("texts", [("Price", "Tax"), ("N/A", "N/A")], ids=["two-texts", "one-text"])
@pytest.mark.parametrize("number", [2, 7])
@pytest.mark.parametrize("ids", ["kept", "none", "new"])
def test_levels_of_one_list_can_trade_their_numbers(damaged, texts, number, ids):
    """Both the definitions and the references, and nothing changes for the reader."""
    def story(list_number, levels, write):
        return [listed(text, list_number, level, write(n, id)) for n, (text, level, id) in enumerate(zip(texts, levels, ("A1", "B7")))]

    source = ({2: [GOOD, BAD]}, story(2, (0, 1), IDS[ids][0]))
    assert damaged(source, ({number: [BAD, GOOD]}, story(number, (1, 0), IDS[ids][1]))) == 0
    # Only the definitions, or only the references: one item is damaged, one repaired.
    assert damaged(source, ({number: [BAD, GOOD]}, story(number, (0, 1), IDS[ids][1]))) == 1
    assert damaged(source, ({number: [GOOD, BAD]}, story(number, (1, 0), IDS[ids][1]))) == 1


@pytest.mark.parametrize("ids", IDS)
@pytest.mark.parametrize("numbers", [(2, 3), (3, 2), (7, 9)], ids=["same-lists", "traded-ids", "new-list-ids"])
@pytest.mark.parametrize("change", ITEMS)
def test_each_item_is_compared_with_the_one_it_was(damaged, change, numbers, ids):
    before, after, markers, expected = ITEMS[change]
    new = dict(zip((2, 3), numbers))
    source, edited = ([listed(text, lists[number], id=write(n, id)) for n, (text, number, id) in enumerate(story)]
                      for story, lists, write in ((before, {2: 2, 3: 3}, IDS[ids][0]), (after, new, IDS[ids][1])))
    found = damaged(({2: [GOOD], 3: [BAD]}, source), ({new[2]: [markers[0]], new[3]: [markers[1]]}, edited))
    if (change, ids) == ("removed-and-escaped", "counted") and numbers != (2, 3):
        # One item went and one came: the counted ids name the places, and nothing
        # tells. By them only one item showed the bullet before.
        assert found in (1, expected)
    else:
        assert found == expected


def test_only_an_id_tells_an_item_with_other_words_from_a_new_one(damaged):
    source = [listed(*item[:2], id=f"0000{item[2]:0>4}") for item in SMALL]
    lists_as_before = {2: [GOOD], 3: [BAD]}
    same, other = (damaged((lists_as_before, source), (lists_as_before, [
        source[0], listed("Rate", 3, id=id), source[2]])) for id in ("000000B2", "7A5C10D4"))
    assert (same, other) == (1, 0)


def test_random_edits_with_ids_are_counted_item_by_item():
    """Items repeat, move, come, go and are reworded, lists are numbered again and
    escaped. Every list that is shown keeps an item, so the damage is known."""
    rng = random.Random(1951)
    documents = wrong = 0

    def side(markers, items):
        levels = {number: _Level(marker, n) for n, (number, marker) in enumerate(markers.items())}
        story = [_Shown(text, levels[number], (str(number), "0"), id) for text, number, id in items]
        return ListMarkers(NUMBERING, Counter(markers.values()), Counter(p.level.marker for p in story),
                           {"document": story}, {(str(number), "0"): m for number, m in markers.items()})

    while documents < 2000:
        lists = {n: rng.random() < 0.4 for n in range(2, 2 + rng.randint(2, 4))}  # does it always read so?
        new_id = lambda: f"{rng.randrange(1 << 31):08X}"  # noqa: E731
        before = [(rng.choice(("N/A", "N/A", "yes", f"text number {n}")), rng.choice(list(lists)), new_id())
                  for n in range(rng.randint(2, 9))]
        escaped = {n for n, always in lists.items() if not always and rng.random() < 0.35}
        numbers = dict(zip(lists, rng.sample(range(2, 20), len(lists)))) if rng.random() < 0.5 else {n: n for n in lists}
        after, had = [], []
        for text, number, id in before:
            chance = rng.random()
            if chance < 0.1:
                continue
            to = rng.choice(list(lists)) if chance < 0.2 else number
            after.append((text + (" (USD)" if chance > 0.9 else ""), to, id))
            had.append(not lists[number])
            if rng.random() < 0.15:
                after.append((f"new {rng.random()}", rng.choice(list(lists)), new_id()))
                had.append(False)
        kept = {number for item in after for number in [item[1]] if any(i[1:] == item[1:] for i in before)}
        if {number for _, number, _ in after} - kept or len(set(lists.values())) == 1:
            continue
        documents += 1
        want = sum(number in escaped or (lists[number] and bullet) for (_, number, _), bullet in zip(after, had))
        found = assess(side({n: "&#8226;" if always else "\u2022" for n, always in lists.items()}, before),
                       side({numbers[n]: "&#8226;" if always or n in escaped else "\u2022" for n, always in lists.items()},
                            [(text, numbers[number], id) for text, number, id in after]))
        got = sum(f.extra["paragraphs"] for f in found)
        assert bool(got) is bool(want), (lists, escaped, numbers, before, after)
        wrong += got != want
    assert wrong <= 20


def _alternate(prefix, choice, fallback):
    return (f'<mc:AlternateContent {MC} xmlns:w14="{W14}" xmlns:next="urn:example:next"><mc:Choice Requires="{prefix}">'
            f"{choice}</mc:Choice><mc:Fallback>{fallback}</mc:Fallback></mc:AlternateContent>")


@pytest.mark.parametrize("prefix", ["w14", "next"])
@pytest.mark.parametrize("wrapped", ["paragraphs", "runs", "part of a text"])
def test_the_text_of_an_item_comes_from_the_branch_word_reads(damaged, prefix, wrapped):
    """Lists 2 and 3 trade their ids: harmless. Trading only their markers is not."""
    def story(first, second):
        both = [listed("one", first), listed("two", second)]
        if wrapped == "paragraphs":
            return [_alternate(prefix, "".join(both), "".join(both))]
        whole = wrapped == "runs"
        return [re.sub(r"<w:r><w:t>(\w)(\w+)</w:t></w:r>", lambda m: (
            "" if whole else f"<w:r><w:t>{m[1]}</w:t></w:r>") + _alternate(
            prefix, *2 * [f"<w:r><w:t>{m[0][10:-12] if whole else m[2]}</w:t></w:r>"]), item) for item in both]

    source = ({2: [GOOD], 3: [BAD]}, story(2, 3))
    assert damaged(source, ({2: [BAD], 3: [GOOD]}, story(3, 2))) == 0
    assert damaged(source, ({2: [BAD], 3: [GOOD]}, story(2, 3))) == 1


@pytest.mark.parametrize(("last", "expected"), [("99", 0), ("1", 2)])
def test_a_last_definition_that_leads_nowhere_leaves_no_marker(base_docx, tmp_path, last, expected):
    """Word makes up "1." and "2." then. The marker of the earlier definition is not shown."""
    paths = []
    for name, marker in (("source", BULLET), ("edited", ESCAPED)):
        numbering = read_part(base_docx, NUMBERING)
        assert '<w:num w:numId="2">' in numbering and BULLET in numbering
        abstract = re.search(r'<w:num w:numId="2"><w:abstractNumId w:val="(\d+)"/>', numbering)[1]
        target = abstract if last == "1" else last
        twice = f'<w:num w:numId="02"><w:abstractNumId w:val="{target}"/></w:num></w:numbering>'
        paths.append(repack(base_docx, tmp_path / f"{name}.docx", {
            NUMBERING: numbering.replace("</w:numbering>", twice).replace(BULLET, marker).encode()}))
    assert sum(f.extra["paragraphs"] for f in compare(*paths) if f.code == "FID019") == expected


def test_notes_and_headers_are_compared_apart_from_the_text(base_docx, tmp_path):
    """Only the footnote's list was escaped. The text has the same words in a list that always read so."""
    note = ('<w:footnote w:id="98">' + listed("Item", 2) + "</w:footnote>")
    reference = '<w:p><w:r><w:footnoteReference w:id="98"/></w:r></w:p>'
    source, edited = (lists(base_docx, tmp_path / f"{n}.docx", {2: [marker], 3: [BAD]},
                            *items(3, "Item"), reference, notes=note) for n, marker in enumerate((GOOD, BAD)))
    assert [f.extra["paragraphs"] for f in compare(source, edited) if f.code == "FID019"] == [1]
    assert codes(compare(edited, edited), "FID019") == []


def test_the_order_of_the_notes_in_their_part_does_not_matter(base_docx, tmp_path):
    """Both notes read "Item". One list always read so, the other was escaped."""
    first, second = (f'<w:footnote w:id="{n}">{listed("Item", number)}</w:footnote>' for n, number in ((98, 2), (99, 3)))
    references = "".join(f'<w:p><w:r><w:footnoteReference w:id="{n}"/></w:r></w:p>' for n in (98, 99))
    source = lists(base_docx, tmp_path / "source.docx", {2: [GOOD], 3: [BAD]}, references, notes=first + second)
    for n, notes in enumerate((first + second, second + first)):
        edited = lists(base_docx, tmp_path / f"{n}.docx", {2: [BAD], 3: [BAD]}, references, notes=notes)
        assert [f.extra["paragraphs"] for f in compare(source, edited) if f.code == "FID019"] == [1]
        healthy = lists(base_docx, tmp_path / f"{n}-same.docx", {2: [GOOD], 3: [BAD]}, references, notes=notes)
        assert codes(compare(source, healthy), "FID019") == []


def test_many_equal_paragraphs_do_not_stall_the_comparison(monkeypatch):
    monkeypatch.setattr(paragraph_matching, "MAX_DIFFERENCES", 100)
    good, bad = _Level("\u2022", 0), _Level("&#8226;", 1)
    defined = Counter({"\u2022": 1, "&#8226;": 1})
    old = [_Shown("first", good, ("2", "0"))] + [_Shown("x", good, ("2", "0"))] * 50_000
    new = [_Shown("other", bad, ("2", "0"))] + [_Shown("x", bad, ("2", "0"))] * 49_999
    source = ListMarkers(NUMBERING, defined, paragraphs={"document": old}, levels={("2", "0"): "\u2022"})
    edited = ListMarkers(NUMBERING, defined, Counter({"&#8226;": 50_000}), {"document": new})
    found, = assess(source, edited)  # by the list id: list 2 had the character
    assert found.extra["paragraphs"] == 50_000


def test_unreadable_source_styles_matter_when_the_source_has_to_be_asked(base_docx, tmp_path):
    """Which marker its paragraphs showed is then unknown. That is not a clean result."""
    source = lists(base_docx, tmp_path / "source.docx", {2: [GOOD, BAD]}, *items(2, A, B))
    edited = lists(base_docx, tmp_path / "edited.docx", {2: [BAD, GOOD]}, *items(2, A, B))
    broken = repack(source, tmp_path / "broken.docx", {STYLES: b"<w:styles"})
    assert codes(compare(broken, edited), "FID000", "FID019") == [("FID000", "error"), ("FID019", "error")]
    report = verify(edited, against=broken)
    item, = [i for i in report.coverage.items if i.id == SURFACE]
    assert item.status.value == "skipped" and "source styles" in item.reason


def test_txt002_is_unchanged(pair):
    _, edited = pair()
    assert codes(check(edited), "TXT002", "FID019") == [("TXT002", WARN.value)]
