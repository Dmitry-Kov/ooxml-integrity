"""FID019: which marker a paragraph shows, and what happens when nobody can tell.

What Word shows was read from Word for Mac 16.118 with the documents of
evidence/docx-list-marker-resolution/word. The other tests cover the comparison:
a part that cannot be read must never look like a clean result.
"""
from __future__ import annotations

import importlib.util
import json
import re

import pytest

from conftest import ROOT, needs_evidence, read_part, repack, run_cli
from ooxml_integrity import ERROR, WARN, Expectation, LoadedPackage, check, compare, expect, verify
from ooxml_integrity.list_markers import W, ListMarkers, _Numbering, assess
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


def test_unreadable_source_styles_do_not_matter(pair, tmp_path):
    """Only the markers the source defines are compared, not who shows them."""
    source, edited = pair()
    broken = repack(source, tmp_path / "broken.docx", {STYLES: b"<w:styles"})
    assert codes(compare(broken, edited), "FID000", "FID019") == [("FID019", "error")]
    assert codes(compare(broken, source), "FID000", "FID019") == []


def test_an_unreadable_copy_matters_only_if_the_source_has_markers(base_docx, tmp_path):
    empty = repack(base_docx, tmp_path / "empty.docx", {
        NUMBERING: f'<w:numbering xmlns:w="{W[1:-1]}"/>'.encode()})
    broken = repack(base_docx, tmp_path / "broken.docx", {NUMBERING: b"<w:numbering"})
    assert codes(compare(empty, broken), "FID000") == []
    assert codes(compare(base_docx, broken), "FID000") == [("FID000", "error")]
    assert "XML001" in {f.code for f in check(broken)}


# --- text the source already had ----------------------------------------------------

def markers(defined, shown=()):
    return ListMarkers(NUMBERING, defined=_counter(defined), shown=_counter(shown))


def _counter(items):
    from collections import Counter
    return Counter(items)


@pytest.mark.parametrize(("source", "edited", "shown", "reported"), [
    # An unused level already read "&#8226;". A second one does now, and a bullet is gone.
    (["\u2022", "\u2022", "&#8226;"], ["\u2022", "&#8226;", "&#8226;"], ["&#8226;"], True),
    # A paragraph started to use the level that always read so.
    (["\u2022", "&#8226;"], ["\u2022", "&#8226;"], ["&#8226;"], False),
    # A list with that text was added. No bullet turned into it.
    (["\u2022", "&#8226;"], ["\u2022", "&#8226;", "&#8226;"], ["&#8226;"], False),
    # An unused bullet was removed.
    (["\u2022", "\u2022", "&#8226;"], ["\u2022", "&#8226;"], ["&#8226;"], False),
])
def test_an_older_literal_marker_neither_hides_nor_causes_a_finding(source, edited, shown, reported):
    assert [f.code for f in assess(markers(source), markers(edited, shown))] == (["FID019"] if reported else [])


def test_txt002_is_unchanged(pair):
    _, edited = pair()
    assert codes(check(edited), "TXT002", "FID019") == [("TXT002", WARN.value)]
