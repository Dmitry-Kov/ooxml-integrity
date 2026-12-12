"""Content outside the usual text runs and the independent copy checks."""
from __future__ import annotations

import zipfile

import pytest

from ooxml_integrity.anonymize import CUSTOM, VT, W, binding_check, leak_scan
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring
from test_anonymize import FIRM, firm_binding, package, run
from test_strict_ooxml import _strict


MAIN = "word/document.xml"
FIELD = r' INCLUDETEXT "C:\\Clients\\Evergreen\\Contract.docx" \! \* MERGEFORMAT '
SIMPLE = FIELD.replace('"', '&quot;')


@pytest.mark.parametrize("inner", [
    "<w:r><w:t>Invoice:<!-- label -->Evergreen</w:t></w:r>",
    "<w:r><w:t>Invoice:<?label x?>Evergreen</w:t></w:r>",
    '<w:sdt><w:sdtPr><w:dropDownList w:lastValue="Evergreen"/></w:sdtPr></w:sdt>',
    '<w:sdt><w:sdtPr><w:comboBox w:lastValue="Evergreen"/></w:sdtPr></w:sdt>',
    f'<w:fldSimple w:instr="{SIMPLE}"/>',
    f'<w:r><w:instrText>{FIELD}</w:instrText></w:r>',
    r'<w:r><w:instrText> HYPERLINK "C:\Evergreen\File" \h </w:instrText></w:r>',
])
def test_content_is_masked_and_independently_detectable(tmp_path, inner):
    source = package(tmp_path / "source.docx", f"<w:p>{inner}</w:p>")
    report = run(tmp_path, source)
    data = read_package(report.outputs[0])[MAIN]
    assert report.passed and b"Evergreen" not in data
    if "INCLUDETEXT" in inner:
        assert b"Clients" not in data and b"Contract" not in data
        assert b"INCLUDETEXT" in data and rb"\* MERGEFORMAT" in data
    if "HYPERLINK" in inner:
        assert b"HYPERLINK" in data and rb"\h" in data
    hits, _ = leak_scan([source], {"Evergreen"}, set())
    assert hits and "Evergreen" not in str(hits)


@pytest.mark.parametrize("number", ["147258369", "2147483647", "-2147483648", "0"])
def test_i4_in_a_custom_property_is_content_but_an_app_count_is_structure(tmp_path, number):
    custom = (f'<Properties xmlns="{CUSTOM[1:-1]}" xmlns:vt="{VT[1:-1]}">'
              f'<property name="Account" pid="2"><vt:i4>{number}</vt:i4></property></Properties>')
    app = (f'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
           f'extended-properties" xmlns:vt="{VT[1:-1]}"><HeadingPairs>'
           f'<vt:vector><vt:variant><vt:i4>{number}</vt:i4></vt:variant></vt:vector>'
           '</HeadingPairs></Properties>')
    source = package(tmp_path / "source.docx", "<w:p/>", parts={
        "docProps/custom.xml": custom, "docProps/app.xml": app})
    report = run(tmp_path, source)
    parts = read_package(report.outputs[0])
    changed = fromstring(parts["docProps/custom.xml"]).find(".//" + VT + "i4").text
    assert report.passed and int(changed) != int(number)
    assert -(2**31) <= int(changed) < 2**31
    assert fromstring(parts["docProps/app.xml"]).find(".//" + VT + "i4").text == number
    hits, _ = leak_scan([source], {number.lstrip("-")}, set())
    assert [h["part"] for h in hits] == ["docProps/custom.xml"]


@pytest.mark.parametrize("mode", ["rename", "utf16", "long_prolog"])
def test_strict_is_refused_before_either_copy_is_published(tmp_path, mode):
    good = package(tmp_path / "plain.docx", '<w:p><w:r><w:t>Acme</w:t></w:r></w:p>')
    parts = read_package(_strict(good, tmp_path / "strict.docx"))
    if mode == "rename":
        parts["word/document22.xml"] = parts.pop(MAIN)
        for part in ("[Content_Types].xml", "_rels/.rels"):
            parts[part] = parts[part].replace(b"document.xml", b"document22.xml")
    elif mode == "utf16":
        parts[MAIN] = parts[MAIN].decode().replace("UTF-8", "UTF-16").encode("utf-16")
    else:
        parts[MAIN] = parts[MAIN].replace(b"?>", b"?>" + b" " * 3000, 1)
    src = tmp_path / "other.docx"
    with zipfile.ZipFile(src, "w") as out:
        for name, data in parts.items():
            out.writestr(name, data)
    with pytest.raises(ValueError, match="Strict Open XML"):
        run(tmp_path, good, src)
    assert not list((tmp_path / "out").glob("*.docx"))


def test_a_binding_that_switched_clients_is_reported_even_at_equal_counts(tmp_path):
    case = firm_binding(
        "/ns0:Contract/ns0:Client[(position() = 1 and . = 'Acme') or "
        "(position() = 2 and . != 'Beta')]",
        f'<a:Contract xmlns:a="{FIRM}"><a:Client>Ac<a:b>me</a:b></a:Client>'
        "<a:Client>Be<a:b>ta</a:b></a:Client></a:Contract>")
    src = package(tmp_path / "source.docx", **case)
    report = run(tmp_path, src)
    assert not report.passed
    assert report.changed_bindings == [
        {"file": 1, "part": MAIN, "binding": 1, "original": 1, "anonymized": 1}]
    assert "Acme" not in str(report.changed_bindings)


@pytest.mark.parametrize("step,other", [("@left", "@right"), ("text()[1]", "text()[2]")])
def test_compare_the_specific_attribute_or_text_node_within_a_parent(tmp_path, step, other):
    def make(name, suffix):
        case = firm_binding("/ns0:Contract/" + suffix,
                            f'<a:Contract xmlns:a="{FIRM}" left="a" right="b">'
                            'first<a:x/>second</a:Contract>')
        return package(tmp_path / name, **case)
    src = make("source.docx", step)
    copy = make("copy.docx", other)
    assert binding_check([src], [src]) == (1, [])
    assert binding_check([src], [copy])[1]


def test_scan_does_not_trust_the_field_rewriter(tmp_path, monkeypatch):
    import re

    # Simulate an overbroad field exception. The word occurs only here.
    monkeypatch.setattr("ooxml_integrity.anonymize.FIELD_CODE", re.compile(".*"))
    source = package(tmp_path / "source.docx",
                     f'<w:p><w:fldSimple w:instr="{SIMPLE}"/></w:p>')
    report = run(tmp_path, source)
    assert not report.passed
    assert any(hit["where"] == "fldSimple/@instr" for hit in report.leaks)
    assert "Evergreen" not in report.render(tmp_path / "out")


def test_attribute_binding_stays_on_the_same_slot_next_to_xml_lang(tmp_path):
    case = firm_binding("/ns0:Contract/@name",
                        f'<a:Contract xmlns:a="{FIRM}" name="Acme" xml:lang="en"/>')
    src = package(tmp_path / "source.docx", **case)
    report = run(tmp_path, src)
    assert report.bindings == 1 and report.passed


@pytest.mark.parametrize("invalid", ["Evergreen", "2147483648", "-2147483649"])
def test_anonymize_rejects_a_malformed_integer_before_writing_a_copy(tmp_path, invalid):
    custom = (f'<Properties xmlns="{CUSTOM[1:-1]}" xmlns:vt="{VT[1:-1]}">'
              f'<property name="Account" pid="2"><vt:i4>{invalid}</vt:i4></property></Properties>')
    source = package(tmp_path / "source.docx", "<w:p/>", parts={"docProps/custom.xml": custom})
    with pytest.raises(ValueError, match="invalid integer") as exc:
        run(tmp_path, source)
    assert invalid not in str(exc.value)
    assert not list((tmp_path / "out").glob("*.docx"))


def test_distinct_integer_properties_stay_distinct_and_match_their_visible_text(tmp_path):
    values = ("2147483647", "2147483646", "2147483645", "2147483644")
    props = "".join(f'<property pid="{i}" name="ID{i}"><vt:i4>{value}</vt:i4></property>'
                    for i, value in enumerate(values, 2))
    custom = f'<Properties xmlns="{CUSTOM[1:-1]}" xmlns:vt="{VT[1:-1]}">{props}</Properties>'
    body = f'<w:p><w:r><w:t>{" ".join(values)}</w:t></w:r></w:p>'
    source = package(tmp_path / "source.docx", body, parts={"docProps/custom.xml": custom})
    report = run(tmp_path, source, source)
    assert report.passed
    for path in report.outputs:
        parts = read_package(path)
        masked = [n.text for n in fromstring(parts["docProps/custom.xml"]).iter(VT + "i4")]
        assert len({int(n) for n in masked}) == len(values)
        assert all(0 <= int(n) < 2**31 for n in masked)
        assert fromstring(parts[MAIN]).find(".//" + W + "t").text.split() == masked
