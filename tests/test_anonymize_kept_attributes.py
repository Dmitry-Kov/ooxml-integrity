"""Attributes and pictures in which a word, name or file of the original stayed
in a copy that passed. One synthetic marker for each place; a control word in
the same package shows that the run replaced what it already knew.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile

import pytest

from ooxml_integrity.anonymize import leak_scan
from test_anonymize import NS, REL, package, package_bytes, run

MARK, CONTROL = "Zorblatt", "Quibbler"
TEXT = f"<w:p><w:r><w:t>{CONTROL}</w:t></w:r></w:p>"
BROKEN = "<w:p>"  # an unclosed paragraph: the part is read as raw text
GRAPHICS = "http://schemas.openxmlformats.org/drawingml/2006"
OFFICE = "http://schemas.microsoft.com/office"
PARSED_AND_RAW = pytest.mark.parametrize("tail", ["", BROKEN], ids=["parsed", "raw"])


def drawing(marker=MARK):
    """What Word writes into o:gfxdata: a ZIP with the shape's DrawingML, its
    pictures and an embedded workbook, base64 in lines of 76 characters."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("drs/shapexml.xml", f'<a descr="{marker}"/>')
        z.writestr("drs/embeddings/Microsoft_Excel_Worksheet1.xlsx", b"original workbook")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    return "&#xA;".join(encoded[i:i + 76] for i in range(0, len(encoded), 76))


def shape(attributes="", inside="", tag="v:shape"):
    return (f'<w:p><w:r><w:pict><{tag} id="s1" alt="{CONTROL}" {attributes}>{inside}</{tag}>'
            '</w:pict></w:r></w:p>')


def copy_of(tmp_path, body="", *, secrets=(MARK,), **case):
    """The copy's parts as one text. The source holds every secret and the
    control word, the copy none, and the run passes."""
    source = package(tmp_path / "source.docx", TEXT + body, **case)
    before = package_bytes(source)
    assert all(s.encode() in before for s in (CONTROL, *secrets))
    report = run(tmp_path, source)
    after = package_bytes(report.outputs[0])
    assert [s for s in (CONTROL, *secrets) if s.encode() in after] == []
    assert report.passed, report.render(tmp_path)
    return after.decode("utf-8", "replace")


# --- a second copy of the content, encoded in an attribute ------------------------

@PARSED_AND_RAW
def test_a_shapes_encoded_copy_is_taken_out(tmp_path, tail):
    data = drawing()
    first_line = data.split("&#xA;")[0]
    copy = copy_of(tmp_path, shape(f'o:gfxdata="{data}" style="width:9pt"') + tail,
                   secrets=[first_line])
    assert "gfxdata" not in copy and 'style="width:9pt"' in copy


@PARSED_AND_RAW
def test_an_equations_encoded_copy_is_taken_out(tmp_path, tail):
    xml = f"&lt;m:oMath&gt;&lt;m:t&gt;{MARK}&lt;/m:t&gt;&lt;/m:oMath&gt;"
    copy = copy_of(tmp_path, shape(f'equationxml="{xml}"') + tail)
    assert "equationxml" not in copy


def test_the_scan_reports_an_encoded_copy_whatever_it_holds(tmp_path):
    # its words cannot be compared with the text's, so its presence counts
    shapes = shape(f'o:gfxdata="{drawing()}"')
    paths = [package(tmp_path / "parsed.docx", shapes),
             package(tmp_path / "raw.docx", shapes + BROKEN),
             package(tmp_path / "plain.docx", shape('style="width:9pt"'))]
    leaks, _ = leak_scan(paths, set(), set())
    assert [(x["file"], x["where"]) for x in leaks] == [
        (1, "shape/@gfxdata"), (2, "(unparsed part)")]


@pytest.mark.parametrize("prolog, end", [
    ("", "</svg>"),
    ('<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/x.dtd">', "</svg>"),
    ("", "")], ids=["plain", "DOCTYPE", "broken"])
@pytest.mark.parametrize("name", ["image1.svg", "image1.SVG", "image1.bin"])
def test_an_svg_is_a_picture_however_it_is_written(tmp_path, prolog, end, name):
    svg = f'{prolog}<svg xmlns="http://www.w3.org/2000/svg" id="{MARK}"><path d="M10 90L7 3"/>{end}'
    extension = name.rsplit(".", 1)[1]
    copy = copy_of(tmp_path, secrets=[MARK, "M10 90L7 3"], parts={f"word/media/{name}": svg},
                   defaults=f'<Default Extension="{extension}" ContentType="image/svg+xml"/>')
    assert '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>' in copy


# --- the password of a protected document -------------------------------------------

@PARSED_AND_RAW
def test_a_protection_password_is_taken_out_and_the_protection_kept(tmp_path, tail):
    settings = (
        f'<w:settings {NS}><w:writeProtection w:recommended="1" w:algorithmName="SHA-512" '
        'w:hashValue="HASH+w==" w:saltValue="SALT+w==" w:spinCount="100000"/>'
        '<w:documentProtection w:edit="readOnly" w:enforcement="1" '
        'w:cryptProviderType="rsaAES" w:cryptAlgorithmClass="hash" w:cryptSpinCount="100000" '
        f'w:hash="HASH+w==" w:salt="SALT+w=="/>{tail}</w:settings>')
    copy = copy_of(tmp_path, secrets=["HASH+w==", "SALT+w=="],
                   parts={"word/settings.xml": settings})
    # as Word writes protection without a password
    assert '<w:documentProtection w:edit="readOnly" w:enforcement="1"/>' in copy
    assert '<w:writeProtection w:recommended="1"/>' in copy


def test_a_hash_that_is_no_password_stays_an_attribute(tmp_path):
    # in a part read as raw text names are compared without their namespace
    part = f'<a:data xmlns:a="https://firm.example/x"><a:file hash="{MARK}" salt="{MARK}"/><a:data>'
    copy = copy_of(tmp_path, parts={"customXml/item1.xml": part})
    assert re.search(r'<\w+:file hash="\w{8}" salt="\w{8}"/>', copy)


# --- names, addresses and words in attributes no rule named ---------------------------

def reactions(user="", info=""):
    """A reaction to a comment: who, and when."""
    return (f'<w16cex:commentsExtensible xmlns:w16cex="{OFFICE}/word/2018/wordml/cex" '
            f'xmlns:cr="{OFFICE}/comments/2020/reactions"><cr:reactions><cr:reaction '
            f'reactionType="1"><cr:reactionInfo {info}><cr:user {user}/></cr:reactionInfo>'
            '</cr:reaction></cr:reactions></w16cex:commentsExtensible>')


def settings(inside):
    return {"word/settings.xml": f"<w:settings {NS}>{inside}</w:settings>"}


PLACES = {
    "signature line": dict(body=shape(inside=(
        f'<o:signatureline o:suggestedsigner="{MARK} Roe" o:suggestedsigner2="{MARK}" '
        f'o:suggestedsigneremail="a@{MARK}.example" signinginstructions="{MARK}" '
        f'o:signinginstructions="{MARK}" addlxml="&lt;{MARK}/&gt;" '
        f'sigprovurl="https://{MARK}.example"/>'))),
    "comment reaction": dict(parts={"word/commentsExtensible.xml": reactions(
        f'userId="S::jane@{MARK}.example" userProvider="AD" userName="{MARK} Roe"')}),
    "comment reaction, prefixed": dict(parts={"word/commentsExtensible.xml": reactions(
        f'cr:userId="S::jane@{MARK}.example" cr:userProvider="AD" cr:userName="{MARK} Roe"')}),
    "online video": dict(
        namespaces=f' xmlns:wp15="{OFFICE}/word/2012/wordprocessingDrawing"',
        body=f'<w:p><wp15:webVideoPr embeddedHtml="&lt;iframe src=&quot;https://{MARK}&quot;&gt;"/></w:p>'),
    "invalid address": dict(
        namespaces=f' xmlns:a="{GRAPHICS}/main"', body=f'<w:p><a:hlinkClick invalidUrl="{MARK}:x"/></w:p>'),
    "place in a linked document": dict(body=f'<w:p><w:hyperlink w:docLocation="{MARK}"/></w:p>'),
    "former list number": dict(body=(
        f'<w:p><w:pPr><w:numPr><w:numberingChange w:id="1" w:original="%1:3:0:{MARK}"/>'
        '</w:numPr></w:pPr></w:p>')),
    "LibreOffice shape name": dict(body=shape(f'ID="{MARK} Box"', tag="v:rect")),
    "linked text box": dict(body=shape(inside=f'<v:textbox style="mso-next-textbox:#{MARK} Box"/>')),
    "picture address": dict(body=shape(inside=(
        f'<v:imagedata src="file:///C:/{MARK}.png" o:althref="http://{MARK}.example"/>'
        f'<v:stroke src="C:/{MARK}.png"><o:left src="C:/{MARK}.png"/></v:stroke>'))),
    "block description": dict(parts={"word/glossary/document.xml": (
        f'<w:glossaryDocument {NS}><w:docPartPr><w:description w:val="{MARK}"/></w:docPartPr>'
        '</w:glossaryDocument>')}),
    "block category": dict(body=(
        f'<w:sdt><w:sdtPr><w:docPartCategory w:val="{MARK}"/></w:sdtPr></w:sdt>')),
    "section title": dict(body=(
        f'<w:sdt><w:sdtPr><w15:sectionTitle w:val="{MARK}"/></w:sdtPr></w:sdt>')),
    "list name": dict(parts={"word/numbering.xml": (
        f'<w:numbering {NS}><w:abstractNum><w:name w:val="{MARK}"/></w:abstractNum></w:numbering>')}),
    "caption label": dict(parts=settings(
        f'<w:captions><w:caption w:name="{MARK}"/><w:autoCaptions><w:autoCaption '
        f'w:name="Word.Table" w:caption="{MARK}"/></w:autoCaptions></w:captions>')),
    "web frame": dict(parts={"word/webSettings.xml": (
        f'<w:webSettings {NS}><w:frame><w:title w:val="{MARK}"/><w:name w:val="{MARK}"/></w:frame>'
        '</w:webSettings>')}),
    "alias of a built-in style": dict(
        parts={"word/styles.xml": (
            f'<w:styles {NS}><w:style w:type="paragraph" w:styleId="Heading1"><w:name '
            f'w:val="heading 1"/><w:aliases w:val="H1,{MARK} Clause"/></w:style></w:styles>')},
        rels=f'<Relationship Id="rId1" Type="{REL}/styles" Target="styles.xml"/>'),
    "theme colour": dict(parts={"word/theme/theme1.xml": (
        f'<a:theme xmlns:a="{GRAPHICS}/main"><a:custClr name="{MARK} Blue"/></a:theme>')}),
    "diagram layout": dict(parts={"word/diagrams/layout1.xml": (
        f'<dgm:layoutDef xmlns:dgm="{GRAPHICS}/diagram"><dgm:title val="{MARK}"/>'
        f'<dgm:desc val="{MARK}"/></dgm:layoutDef>')}),
    "number format": dict(parts={"word/charts/chart1.xml": (
        f'<c:chartSpace xmlns:c="{GRAPHICS}/chart"><c:numFmt formatCode="0 &quot;{MARK}&quot;"/>'
        f'<c:formatCode>0.0 "{MARK}"</c:formatCode></c:chartSpace>')}),
    "chart text box": dict(parts={"word/drawings/drawing1.xml": (
        f'<c:userShapes xmlns:c="{GRAPHICS}/chart" xmlns:cdr="{GRAPHICS}/chartDrawing">'
        f'<cdr:sp macro="{MARK}" textlink="{MARK}!$A$1"/></c:userShapes>')}),
    "linked property": dict(parts={"docProps/custom.xml": (
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties">'
        f'<property pid="2" name="{MARK}" linkTarget="{MARK}"/></Properties>')}),
    "mail merge recipient": dict(parts={"word/recipientData.xml": (
        f'<w:recipients {NS}><w:recipientData><w:uniqueTag w:val="{MARK}EAAAAAAA=="/></w:recipientData>'
        '</w:recipients>')}),
    "macro": dict(parts={"word/vbaData.xml": (
        f'<wne:vbaSuppData xmlns:wne="{OFFICE}/word/2006/wordml"><wne:mcds><wne:mcd '
        f'wne:macroName="P.{MARK}.RUN" wne:name="P.{MARK}.Run" wne:menuHelp="{MARK}"/></wne:mcds>'
        '</wne:vbaSuppData>')}),
    "add-in catalogue": dict(parts={"word/webextensions/webextension1.xml": (
        f'<we:webextension xmlns:we="{OFFICE}/webextensions/webextension/2010/11"><we:reference '
        f'id="x" store="\\\\{MARK}\\apps" storeType="FileSystem"/></we:webextension>')}),
    "schema location": dict(body=(
        '<w:p xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        f'xsi:schemaLocation="urn:x file:///C:/{MARK}/a.xsd" '
        f'xsi:noNamespaceSchemaLocation="C:/{MARK}/b.xsd"/>')),
}


def broken(case):
    """The same package with the part that holds the marker cut open."""
    if "parts" not in case:
        return {**case, "body": case["body"] + BROKEN}
    return {**case, "parts": {
        name: re.sub(r"</([^<>]*)>$", r"<\1></\1>", part) for name, part in case["parts"].items()}}


@pytest.mark.parametrize("place", PLACES)
def test_a_value_no_rule_named_is_replaced(tmp_path, place):
    copy_of(tmp_path, **PLACES[place])


@pytest.mark.parametrize("place", PLACES)
def test_a_value_no_rule_named_is_replaced_in_a_part_that_is_not_well_formed(tmp_path, place):
    case = broken(PLACES[place])
    source = package(tmp_path / "source.docx", TEXT + case.pop("body", ""), **case)
    report = run(tmp_path, source)
    assert report.files[0].lexical and report.passed
    assert MARK.encode() not in package_bytes(report.outputs[0])


@PARSED_AND_RAW
def test_a_custom_styles_id_is_replaced_where_the_settings_name_it(tmp_path, tail):
    copy = copy_of(tmp_path, parts={
        "word/styles.xml": (f'<w:styles {NS}><w:style w:customStyle="1" w:styleId="{MARK}"/>'
                            '<w:style w:styleId="TableNormal"/></w:styles>'),
        "word/settings.xml": (f'<w:settings {NS}><w:clickAndTypeStyle w:val="{MARK}"/>'
                              f'<w:defaultTableStyle w:val="{MARK}"/>'
                              f'<w:defaultTableStyle w:val="TableNormal"/>{tail}</w:settings>'),
        "word/glossary/document.xml": (f'<w:glossaryDocument {NS}><w:docPartPr><w:style '
                                       f'w:val="{MARK}"/></w:docPartPr></w:glossaryDocument>')},
        rels=f'<Relationship Id="rId1" Type="{REL}/styles" Target="styles.xml"/>')
    new = re.search(r'w:customStyle="1" w:styleId="([^"]*)"', copy).group(1)
    assert copy.count(f'w:val="{new}"') == 3
    assert '<w:defaultTableStyle w:val="TableNormal"/>' in copy


def test_who_reacted_is_the_same_person_as_a_comments_author(tmp_path):
    comments = (f'<w:comments {NS}><w:comment w:id="0" w:author="Ann Roe"/>'
                '<w:comment w:id="1" w:author="Jane Doe"/></w:comments>')
    copy = copy_of(tmp_path, secrets=["Jane Doe"], parts={
        "word/comments.xml": comments,
        "word/commentsExtensible.xml": reactions('userName="Jane Doe" userProvider="AD"')})
    assert 'w:id="1" w:author="Author 2"' in copy
    assert 'userName="Author 2" userProvider="AD"' in copy


@pytest.mark.parametrize("attribute", ["dateUtc", "cr:dateUtc"])
def test_a_reactions_date_moves_with_the_others(tmp_path, attribute):
    # one real date left would give away the offset of all the others
    copy = copy_of(
        tmp_path, f'<w:p><w:ins w:id="1" w:author="Ann" w:date="2026-09-29T14:25:00Z"/></w:p>{TEXT}',
        secrets=["2026-09-29"],
        parts={"word/commentsExtensible.xml": reactions(info=f'{attribute}="2026-09-29T14:25:00Z"')})
    moved = re.findall(r'(?:date|dateUtc)="([^"]*)"', copy)
    assert len(moved) == 2 and moved[0] == moved[1]


def test_a_link_to_a_bookmark_follows_its_new_name(tmp_path):
    copy = copy_of(
        tmp_path, f'<w:p><w:bookmarkStart w:id="1" w:name="{MARK}"/><w:bookmarkEnd w:id="1"/></w:p>',
        rels=(f'<Relationship Id="rId9" Type="{REL}/hyperlink" Target="#{MARK}" '
              'TargetMode="External"/>'
              f'<Relationship Id="rId8" Type="{REL}/hyperlink" Target="#{MARK}"/>'))
    name = re.search(r'w:bookmarkStart w:id="1" w:name="([^"]*)"', copy).group(1)
    assert copy.count(f'Target="#{name}"') == 2


def test_a_keyboard_shortcut_still_names_the_style_it_applies(tmp_path):
    # wne:argValue: base64 of a type and the style's name in UTF-16
    def argument(name):
        return base64.b64encode(b"\x02\x00" + name.encode("utf-16-le")).decode()
    secret = argument(f"{MARK} Clause")
    copy = copy_of(
        tmp_path, secrets=[secret, MARK],
        parts={"word/styles.xml": (
                   f'<w:styles {NS}><w:style w:customStyle="1" w:styleId="{MARK}">'
                   f'<w:name w:val="{MARK} Clause"/></w:style></w:styles>'),
               "word/customizations.xml": (
                   f'<wne:tcg xmlns:wne="{OFFICE}/word/2006/wordml"><wne:acds>'
                   f'<wne:acd wne:argValue="{secret}" wne:acdName="acd0"/>'
                   '<wne:acd wne:argValue="no base64" wne:acdName="acd1"/></wne:acds></wne:tcg>')},
        rels=f'<Relationship Id="rId1" Type="{REL}/styles" Target="styles.xml"/>')
    name = re.search(r'<w:name w:val="([^"]*)"', copy).group(1)
    assert f'wne:argValue="{argument(name)}"' in copy and "no base64" not in copy


@PARSED_AND_RAW
def test_a_former_list_number_stays_a_number(tmp_path, tail):
    # Word compares it with the number it shows, and reports a change where they differ
    numbers = ["1.", "4)", "(a)", "IV.", "2.3.1", "%1:3:0:.%2:12:4:)"]
    copy = copy_of(tmp_path, "".join(
        f'<w:p><w:pPr><w:numPr><w:numberingChange w:id="{i}" w:original="{n}"/></w:numPr></w:pPr></w:p>'
        for i, n in enumerate([*numbers, f"{MARK} 7."])) + tail)
    kept = re.findall(r'w:original="([^"]*)"', copy)
    assert kept[:-1] == numbers
    assert re.fullmatch(r"[A-Z][a-z]{7} 7\.", kept[-1]) and MARK not in kept[-1]


def test_the_syntax_around_the_replaced_words_stays(tmp_path):
    copy = copy_of(
        tmp_path,
        '<w:p><w:pPr><w:numPr><w:numberingChange w:id="1" w:original="%1:3:0:."/></w:numPr></w:pPr>'
        '</w:p>' + shape('ID="_x0000_s1026"', '<v:textbox style="mso-next-textbox:#_x0000_s1027"/>'),
        secrets=[],
        parts={"word/charts/chart1.xml": (
            f'<c:chartSpace xmlns:c="{GRAPHICS}/chart"><c:numFmt formatCode="[$-409]mmmm d, yyyy '
            'AM/PM"/><c:formatCode>General</c:formatCode></c:chartSpace>')})
    for kept in ('w:original="%1:3:0:."', 'ID="_x0000_s1026"', "mso-next-textbox:#_x0000_s1027",
                 'formatCode="[$-409]mmmm d, yyyy AM/PM"', ">General<"):
        assert kept in copy


# --- what no rule knows yet -----------------------------------------------------------

@pytest.mark.parametrize("value", [
    "Jane Roe", "jane@acme.example", r"\\server\deals", "C:/Deals/x", "https://acme.example",
    "<client/>", "Каримов", "UEsDBBQABgAIAAAAIQC2gziS/gAAAOEBAAATAAAAW0NvbnRlbnRfVHlwZXNd",
    "UEsDBBQABgAIAAAAIQC2gziSzgAAAOEBAAATAAAAW0NvbnRlbnRfVHlwZXNd"])
def test_the_scan_reports_a_kept_value_that_reads_like_content(tmp_path, value):
    # w:mystery stands for an attribute this module has no rule for
    escaped = value.replace("<", "&lt;")
    report = run(tmp_path, package(tmp_path / "a.docx", f'<w:p><w:r w:mystery="{escaped}"/></w:p>'))
    assert [(x["where"], x["words"]) for x in report.leaks] == [("r/@mystery (kept, no rule)", 1)]
    assert not report.passed
    text = report.render(tmp_path)
    assert "r/@mystery" in text and value not in text and "no residual words" not in text


def test_the_scan_reads_a_number_formats_words_and_attributes(tmp_path):
    chart = (f'<c:chartSpace xmlns:c="{GRAPHICS}/chart" xmlns:f="https://firm.example/x">'
             f'<c:formatCode f:client="{MARK}">General "{MARK}"</c:formatCode></c:chartSpace>')
    path = package(tmp_path / "a.docx", "", parts={"word/charts/chart1.xml": chart})
    leaks, structural = leak_scan([path], {MARK, "General"}, set())
    assert {x["where"]: x["words"] for x in leaks} == {"formatCode": 1, "formatCode/@client": 1}


def test_the_scan_does_not_report_what_the_format_writes(tmp_path):
    body = ('<w:p><w:pPr><w:rPr><w:rFonts w:ascii="Times New Roman"/></w:rPr></w:pPr><w:r><w:pict>'
            '<v:shape id="s1" style="position:absolute;margin-left:1pt" fillcolor="white [3212]">'
            '<v:formulas><v:f eqn="sum @0 1 0"/></v:formulas></v:shape></w:pict></w:r></w:p>')
    report = run(tmp_path, package(tmp_path / "a.docx", body, parts={
        **settings('<w15:docId w15:val="{7596DCDA-49CE-4A92-A1F5-25C316BC34F0}"/>'
                   '<w:zoom w:percent="100"/>'),
        "word/charts/chart1.xml": (
            f'<c:chartSpace xmlns:c="{GRAPHICS}/chart"><c:numFmt formatCode="[$-409]mmmm d, yyyy '
            'h:mm AM/PM"/></c:chartSpace>')}))
    assert report.leaks == [] and report.passed
