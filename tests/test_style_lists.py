"""Lists that only a paragraph style names: NUM001-NUM003 when the list is not
defined, and FID020 when an edit takes the number or bullet away."""
from __future__ import annotations

import re
from xml.sax.saxutils import escape

import pytest
from conftest import read_part, repack, run_cli
from test_moved_comment_anchors import _selection

from ooxml_integrity import Expectation, check, compare, introduced, verify
from ooxml_integrity.policy import apply_baseline, make_baseline

ITEMS = ["The Supplier delivers the pumps in March.", "The Customer pays within thirty days.",
         "Either party may end this Agreement."]
INTRO = "The parties agree on the following terms."
#: Paragraph style -> its w:pPr. "Clause" numbers, "Sub" takes the list from it.
STYLES = {"Body": "", "Clause": '<w:numPr><w:numId w:val="51"/></w:numPr>', "Sub": ("Clause", "")}
RELS = "word/_rels/document.xml.rels"


def p(text, style="Clause", more="", extra=""):
    named = f'<w:pStyle w:val="{style}"/>' if style else ""
    return (f'<w:p{extra}><w:pPr>{named}{more}</w:pPr><w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')


def own(number, level=0):
    return f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/></w:numPr>'


@pytest.fixture
def make(base_docx, tmp_path):
    document, styles, numbering = (read_part(base_docx, f"word/{n}.xml") for n in ("document", "styles", "numbering"))
    section = re.findall(r"<w:sectPr\b.*?</w:sectPr>", document, re.S)[-1]
    head = document[:document.index("<w:body>")]

    def build(name, body, *, styled=STYLES, defined="51", abstract="51", related=True, raw_styles=None):
        made = ""
        for style, given in styled.items():
            parent, properties = given if isinstance(given, tuple) else ("", given)
            made += (f'<w:style w:type="paragraph" w:styleId="{style}"><w:name w:val="{style}"/>'
                     + (f'<w:basedOn w:val="{parent}"/>' if parent else "") + f"<w:pPr>{properties}</w:pPr></w:style>")
        lists = (f'<w:abstractNum w:abstractNumId="{abstract}"><w:lvl w:ilvl="0"><w:start w:val="1"/>'
                 '<w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl></w:abstractNum>')
        parts = {
            "word/document.xml": f"{head}<w:body>{''.join(body)}{section}</w:body></w:document>",
            "word/styles.xml": raw_styles or styles.replace("</w:styles>", made + "</w:styles>"),
            "word/numbering.xml": re.sub(r"(<w:num )", lists + r"\1", numbering, count=1).replace(
                "</w:numbering>", f'<w:num w:numId="{defined}"><w:abstractNumId w:val="51"/></w:num></w:numbering>'),
        }
        if not related:
            parts[RELS] = re.sub(r'<Relationship [^>]*/numbering"[^>]*/>', "", read_part(base_docx, RELS))
        return repack(base_docx, tmp_path / f"{name}.docx", {n: x.encode() for n, x in parts.items()})

    return build


SOURCE = [p(INTRO, "Body"), *map(p, ITEMS)]


def found(findings, *codes):
    return [(f.code, f.severity.value) for f in findings if f.code in codes]


def lost(source, edited):
    """What FID020 names, and that nothing else but INFO is said."""
    rows = [f for f in compare(source, edited) if f.code == "FID020"]
    assert all(f.severity.value == "warn" for f in rows)
    return [(f.extra["style"], f.extra["item"]["lost"]) for f in rows]


# --- a style names a list that is not defined ----------------------------------------

@pytest.mark.parametrize("broken, code", [
    (dict(defined="52"), "NUM002"), (dict(abstract="52"), "NUM003"), (dict(related=False), "NUM001")])
def test_a_list_only_a_style_names_must_be_defined(make, broken, code):
    whole, edited = make("whole", SOURCE), make("edited", SOURCE, **broken)
    assert not found(check(whole), "NUM001", "NUM002", "NUM003")
    rows = [f for f in check(edited) if f.code in ("NUM001", "NUM002", "NUM003") and "item" in f.extra]
    # Three paragraphs have the style: it is one mistake.
    assert [(f.code, f.severity.value, f.part, f.extra["item"]) for f in rows] == [
        (code, "error", "word/styles.xml", {"style": "Clause", "numId": "51"})]
    assert 'style "Clause"' in rows[0].message
    # The sample has mistakes of its own, so only the new one may decide.
    for file, code in ((whole, 0), (edited, 1)):
        assert run_cli("check", str(file), "--against", str(whole), "--introduced").returncode == code
    # The comparison leaves it to them.
    assert lost(whole, edited) == []


def test_a_style_that_inherits_the_list_is_named_itself(make):
    edited = make("edited", [p(ITEMS[0], "Sub")], defined="52")
    assert [f.extra["item"]["style"] for f in check(edited) if f.code == "NUM002"] == ["Sub"]


@pytest.mark.parametrize("body", [
    [p(INTRO, "Body")],                                    # nothing uses the style
    [p("", "Clause")],                                     # nothing to number
    [p(ITEMS[0], "Clause", '<w:numPr><w:numId w:val="0"/></w:numPr>')],
    [p(ITEMS[0], "Clause", own(2))],                       # names a defined list itself
], ids=["unused", "empty", "no-list", "own-list"])
def test_a_missing_list_nobody_shows_is_no_error(make, body):
    assert not found(check(make("edited", body, defined="52")), "NUM001", "NUM002", "NUM003")


def test_an_old_mistake_stays_the_same_when_a_paragraph_is_added(make):
    source = make("source", SOURCE, defined="52")
    edited = make("edited", [*SOURCE, p("One more item.")], defined="52")
    new, old = introduced(check(edited), source)
    assert not found(new, "NUM002") and found([f for f, _ in old], "NUM002") == [("NUM002", "error")]


# --- an edit takes the number away ---------------------------------------------------

def test_a_style_that_forgets_its_list(make):
    source, edited = make("source", SOURCE), make("edited", SOURCE, styled={**STYLES, "Clause": ""})
    assert lost(source, edited) == [("Clause", ITEMS)]
    finding = next(f for f in compare(source, edited) if f.code == "FID020")
    assert finding.where == "document/p2" and finding.extra["paragraphs"] == [2, 3, 4]
    assert "3 list items" in finding.message and ITEMS[0] in finding.message
    assert lost(edited, source) == lost(source, source) == []
    # A warning, as for a paragraph that loses its own w:numPr.
    gate = "check", str(edited), "--against", str(source), "--introduced"
    assert run_cli(*gate).returncode == 0
    assert run_cli(*gate, "--fail-on", "warn").returncode == 1


@pytest.mark.parametrize("item", [
    p(ITEMS[1], "Body"), p(ITEMS[1], "Clause", '<w:numPr><w:numId w:val="0"/></w:numPr>'),
    p(ITEMS[1].replace("thirty", "sixty"), "Body"), p(ITEMS[1], "Clause", own(51, level=7)),
], ids=["another-style", "list-0", "another-style-and-word", "level-not-defined"])
def test_one_item_that_shows_no_number_now(make, item):
    source = make("source", SOURCE)
    edited = make("edited", [SOURCE[0], SOURCE[1], item, SOURCE[3]])
    [(style, items)] = lost(source, edited)
    assert style == "Clause" and len(items) == 1 and items[0].startswith("The Customer pays")


def test_the_item_is_found_among_equal_texts(make):
    source = make("source", [p("None.", "Body"), p("None."), p(ITEMS[0]), p("None.")])
    edited = make("edited", [p("None.", "Body"), p("None."), p(ITEMS[0]), p("None.", "Body")])
    assert [f.extra["paragraphs"] for f in compare(source, edited) if f.code == "FID020"] == [[4]]


TRACKED = ('<w:pPrChange w:id="901" w:author="Editor" w:date="2026-01-05T10:00:00Z"><w:pPr>'
           '<w:pStyle w:val="Clause"/></w:pPr></w:pPrChange>')
HARMLESS = {
    "one-word": [SOURCE[0], SOURCE[1], p(ITEMS[1].replace("thirty", "sixty")), SOURCE[3]],
    "removed": [SOURCE[0], SOURCE[1], SOURCE[3]],
    "moved": [SOURCE[0], SOURCE[2], SOURCE[1], SOURCE[3]],
    "a-new-item": [*SOURCE, p("The courts of Ireland decide disputes.")],
    "a-new-plain-paragraph": [*SOURCE[:3], p("This was agreed by telephone.", "Body"), SOURCE[3]],
    "reworded-beside-a-plain-one": [SOURCE[0], p(ITEMS[0].replace("March", "April")),
                                    p("Delivery is free of charge.", "Body"), *SOURCE[2:]],
    "its-own-list": [SOURCE[0], *(p(i, "Body", own(51)) for i in ITEMS)],
    "a-style-with-the-list": [SOURCE[0], *(p(i, "Sub") for i in ITEMS)],
    "tracked": [*SOURCE[:3], p(ITEMS[2], "Body", TRACKED)],
}


@pytest.mark.parametrize("name", HARMLESS)
def test_an_item_that_keeps_its_number_is_not_reported(make, name):
    assert lost(make("source", SOURCE), make("edited", HARMLESS[name])) == []


def test_lists_may_be_numbered_again(make):
    styles = {**STYLES, "Clause": STYLES["Clause"].replace("51", "77")}
    assert lost(make("source", SOURCE), make("edited", SOURCE, styled=styles, defined="77")) == []


def test_an_item_that_named_its_list_itself_stays_with_fid001(make):
    source = make("source", [SOURCE[0], *(p(i, "Body", own(51)) for i in ITEMS)])
    edited = make("edited", [SOURCE[0], p(ITEMS[0], "Body", own(51)), *(p(i, "Body") for i in ITEMS[1:])])
    assert found(compare(source, edited), "FID001", "FID020") == [("FID001", "warn")]


def test_text_beside_alternate_content_is_read_the_same(make):
    box = ('<w:p><w:r><mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
           '<mc:Choice Requires="wps" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
           '<w:t>box</w:t></mc:Choice><mc:Fallback><w:t>box</w:t></mc:Fallback></mc:AlternateContent></w:r></w:p>')
    source, edited = (make(n, [box, *SOURCE], styled=s) for n, s in (("source", STYLES), ("edited", {**STYLES, "Clause": ""})))
    assert lost(source, edited) == [("Clause", ITEMS)]


# --- around the finding --------------------------------------------------------------

def test_accepting_lost_numbers_leaves_a_moved_comment_visible(make):
    def item(text, *comments):
        return f'<w:p><w:pPr><w:pStyle w:val="Clause"/></w:pPr>{_selection(text, *comments)}</w:p>'

    before = [item(ITEMS[0], 1), item(ITEMS[1]), item(ITEMS[2], 2)]
    after = [item(ITEMS[0]), item(ITEMS[1], 1), before[2]]
    plain = {**STYLES, "Clause": ""}
    source = make("source", before)
    unnumbered = make("unnumbered", before, styled=plain)
    edited = make("edited", after, styled=plain)
    report = verify(edited, against=source, introduced=True)
    assert sorted((f.code, f.severity.value) for f in report.findings) == [
        ("FID020", "warn"), ("FID021", "error")]

    baseline = make_baseline({str(edited): compare(source, unnumbered)})
    remaining = verify(edited, against=source, introduced=True, baseline=baseline["findings"])
    assert [f.code for f in remaining.findings] == ["FID021"]
    assert remaining.exit_code == 1


def test_an_accepted_item_does_not_hide_another(make, tmp_path):
    source = make("source", SOURCE)
    one = make("one", [*SOURCE[:3], p(ITEMS[2], "Body")])
    two = make("two", [*SOURCE[:2], p(ITEMS[1], "Body"), p(ITEMS[2], "Body")])
    baseline = make_baseline({"x.docx": compare(source, one)})
    assert ITEMS[2] not in str(baseline)

    def left(edited):
        return found(apply_baseline("x.docx", compare(source, edited), dict(baseline["findings"]))[0], "FID020")
    assert left(one) == [] and left(two) == [("FID020", "warn")]


def test_a_requested_change_can_be_declared(make):
    source, edited = make("source", SOURCE), make("edited", [*SOURCE[:3], p(ITEMS[2], "Body")])
    rule = Expectation("FID020", {"style": "Clause"})
    assert verify(edited, against=source, introduced=True, fail_on="warn").exit_code == 1
    assert verify(edited, against=source, introduced=True, fail_on="warn", expect=[rule]).exit_code == 0


def test_styles_nobody_can_read_are_no_clean_result(make):
    source, broken = make("source", SOURCE), make("broken", SOURCE, raw_styles="<w:styles")
    for before, after in ((source, broken), (broken, source)):
        findings = compare(before, after)
        assert found(findings, "FID000", "FID020") == [("FID000", "error")]


def test_coverage_counts_the_lists_styles_name(make):
    def item(path):
        return next(c for c in verify(path).coverage.items if c.id == "docx.numbering")
    listed, plain = item(make("listed", SOURCE)), item(make("plain", [p(INTRO, "Body")]))
    assert (listed.status.value, listed.count) == ("checked", 1) and "only a style names" in listed.reason
    assert plain.status.value == "not-present"
