"""Edge-case contract tests for footnote and endnote w:id matching."""
from __future__ import annotations

import json

from lxml import etree
import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity.comments import REL, W
from ooxml_integrity.xmlutil import fromstring


DOC = "word/document.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

KIND_META = {
    "footnote": {
        "part": "word/footnotes.xml",
        "root": "footnotes",
        "elem": "footnote",
        "ref": "footnoteReference",
        "mark": "footnoteRef",
        "rel_type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes",
        "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        "missing": "FTN001",
        "orphan": "FTN002",
        "surface": "docx.footnotes",
    },
    "endnote": {
        "part": "word/endnotes.xml",
        "root": "endnotes",
        "elem": "endnote",
        "ref": "endnoteReference",
        "mark": "endnoteRef",
        "rel_type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/endnotes",
        "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml",
        "missing": "END001",
        "orphan": "END002",
        "surface": "docx.endnotes",
    },
}

KINDS = pytest.mark.parametrize("kind", ["footnote", "endnote"])


def _root(path, part):
    return fromstring(read_part(path, part).encode("utf-8"))


def _note_element(kind: str, raw_id: str | None, *, note_type: str | None = None, text: str = " Note."):
    meta = KIND_META[kind]
    attrib = {}
    if raw_id is not None:
        attrib[W + "id"] = raw_id
    if note_type is not None:
        attrib[W + "type"] = note_type
    note = etree.Element(W + meta["elem"], attrib)
    p = etree.SubElement(note, W + "p")
    etree.SubElement(etree.SubElement(p, W + "r"), W + meta["mark"])
    t = etree.SubElement(etree.SubElement(p, W + "r"), W + "t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return note


def _clean_doc(base_docx, dst, kind: str):
    """Build a clean document with 2 separators, 2 ordinary notes (1, 2) and 2 refs (1, 2)."""
    if kind == "footnote":
        return repack(base_docx, dst, {})

    meta = KIND_META["endnote"]
    doc = _root(base_docx, DOC)
    paragraphs = doc.findall(f"{W}body/{W}p")
    for paragraph, note_id in zip(paragraphs, ("1", "2")):
        run = etree.SubElement(paragraph, W + "r")
        etree.SubElement(run, W + meta["ref"], {W + "id": note_id})

    rels = _root(base_docx, RELS)
    etree.SubElement(rels, REL + "Relationship", {
        "Id": "rIdEndnotes",
        "Type": meta["rel_type"],
        "Target": "endnotes.xml",
    })

    types = _root(base_docx, TYPES)
    ct_ns = types.tag.rpartition("}")[0] + "}"
    etree.SubElement(types, ct_ns + "Override", {
        "PartName": "/" + meta["part"],
        "ContentType": meta["content_type"],
    })

    endnotes = etree.Element(W + meta["root"], nsmap={"w": W[1:-1]})
    sep1 = etree.SubElement(endnotes, W + "endnote", {W + "type": "separator", W + "id": "-1"})
    etree.SubElement(etree.SubElement(etree.SubElement(sep1, W + "p"), W + "r"), W + "separator")
    sep2 = etree.SubElement(
        endnotes, W + "endnote", {W + "type": "continuationSeparator", W + "id": "0"},
    )
    etree.SubElement(
        etree.SubElement(etree.SubElement(sep2, W + "p"), W + "r"), W + "continuationSeparator",
    )
    endnotes.append(_note_element("endnote", "1", text=" First endnote."))
    endnotes.append(_note_element("endnote", "2", text=" Second endnote."))

    return repack(base_docx, dst, {
        DOC: etree.tostring(doc),
        RELS: etree.tostring(rels),
        TYPES: etree.tostring(types),
        meta["part"]: etree.tostring(endnotes),
    })


def _check(path, kind: str, exit_code: int, *args: str):
    meta = KIND_META[kind]
    result = run_cli("check", str(path), "--no-config", "--coverage", "--json", *args)
    assert result.returncode == exit_code, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    surface = next(item for item in entry["coverage"]["items"] if item["id"] == meta["surface"])
    return entry["findings"], surface


@KINDS
def test_clean_control_for_both_note_kinds(base_docx, tmp_path, kind):
    doc = _clean_doc(base_docx, tmp_path / f"{kind}-clean.docx", kind)
    findings, surface = _check(doc, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)


@KINDS
@pytest.mark.parametrize("def_id,ref_id,rekey_zero_sep", [
    (" 1 ", "1", False),
    ("1", " 1 ", False),
    ("\t1\n", "1", False),
    ("\r1\r\n", "1", False),
    ("+1", "1", False),
    ("1", "+1", False),
    ("-0", "0", True),
    ("0", "-0", True),
    ("00", "0", True),
    ("0", "00", True),
    ("+0", "-0", True),
    ("-" + "0" * 5000, "0", True),
    ("999999999999999999999999999999", "+00999999999999999999999999999999", False),
    ("9" * 5000, "+000" + "9" * 5000, False),
])
def test_canonical_valid_id_spellings_match_between_reference_and_definition(
    base_docx, tmp_path, kind, def_id, ref_id, rekey_zero_sep,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    if rekey_zero_sep:
        sep = notes.find(f"{W}{meta['elem']}[@{W}type='continuationSeparator']")
        sep.set(W + "id", "99")
    notes.find(f"{W}{meta['elem']}[@{W}id='1']").set(W + "id", def_id)

    doc = _root(base, DOC)
    ref = next(r for r in doc.iter(W + meta["ref"]) if r.get(W + "id") == "1")
    ref.set(W + "id", ref_id)

    edited = repack(base, tmp_path / "canonical.docx", {
        meta["part"]: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, surface = _check(edited, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)


@KINDS
@pytest.mark.parametrize("raw_id", [
    " 17 ", "+17", "-0", "00", "999999999999999999999999999999", "9" * 5000,
])
@pytest.mark.parametrize("note_type", [None, "normal"], ids=["implicit", "explicit-normal"])
def test_unreferenced_ordinary_note_with_valid_edge_ids_reports_orphan(
    base_docx, tmp_path, kind, raw_id, note_type,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    if raw_id in ("-0", "00"):
        sep = notes.find(f"{W}{meta['elem']}[@{W}type='continuationSeparator']")
        sep.set(W + "id", "99")
    notes.append(_note_element(kind, raw_id, note_type=note_type, text=" Orphan."))

    edited = repack(base, tmp_path / "orphan.docx", {meta["part"]: etree.tostring(notes)})
    [finding], surface = _check(edited, kind, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == (
        meta["orphan"], "error", meta["part"],
    )
    assert raw_id in finding["message"]
    assert (surface["status"], surface["count"]) == ("checked", 7)


@KINDS
@pytest.mark.parametrize("raw_ids", [
    ("1", "01"),
    ("1", "1"),
    ("1", "01", "+1"),
    ("1", "1", "01"),
    (" 1 ", "01", "+1"),
], ids=["diff-2", "same-2", "distinct-3", "mixed-3", "whitespace-mixed-3"])
@pytest.mark.parametrize("note_type", [None, "normal"], ids=["implicit", "explicit-normal"])
def test_unreferenced_duplicate_definitions_report_one_finding_per_element(
    base_docx, tmp_path, kind, raw_ids, note_type,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    original = notes.find(f"{W}{meta['elem']}[@{W}id='1']")
    notes.remove(original)
    for idx, raw_id in enumerate(raw_ids):
        notes.append(_note_element(kind, raw_id, note_type=note_type, text=f" Dup {idx}."))

    doc = _root(base, DOC)
    ref1 = next(r for r in doc.iter(W + meta["ref"]) if r.get(W + "id") == "1")
    ref1.getparent().remove(ref1)

    edited = repack(base, tmp_path / "unreferenced-dups.docx", {
        meta["part"]: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, surface = _check(edited, kind, 1)
    assert len(findings) == len(raw_ids)
    assert [(f["code"], f["severity"], f["part"]) for f in findings] == [
        (meta["orphan"], "error", meta["part"])
    ] * len(raw_ids)
    # Every raw spelling appears at least as many times across findings as defined.
    messages = [f["message"] for f in findings]
    for raw_id in set(raw_ids):
        needed = raw_ids.count(raw_id)
        matched = sum(1 for msg in messages if raw_id in msg)
        assert matched >= needed, f"expected {needed} finding(s) containing {raw_id!r}, got {messages}"
    # 2 separators + note 2 + len(raw_ids) definitions + 1 remaining ref (id=2).
    assert (surface["status"], surface["count"]) == ("checked", 4 + len(raw_ids))


@KINDS
def test_referenced_identical_spelling_duplicate_produces_no_finding(base_docx, tmp_path, kind):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    notes.append(_note_element(kind, "1", text=" Identical spelling repeat."))

    edited = repack(base, tmp_path / "same-spelling-referenced.docx", {
        meta["part"]: etree.tostring(notes),
    })
    findings, surface = _check(edited, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 7)


@KINDS
def test_referenced_three_definitions_with_distinct_spellings_flag_later_spellings(
    base_docx, tmp_path, kind,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    notes.append(_note_element(kind, "01", text=" Zero-padded dup."))
    notes.append(_note_element(kind, "+1", note_type="normal", text=" Plus-signed dup."))

    edited = repack(base, tmp_path / "three-referenced.docx", {
        meta["part"]: etree.tostring(notes),
    })
    findings, surface = _check(edited, kind, 1)
    assert len(findings) == 2
    assert [(f["code"], f["severity"], f["part"]) for f in findings] == [
        (meta["orphan"], "error", meta["part"])
    ] * 2
    assert any("01" in f["message"] for f in findings)
    assert any("+1" in f["message"] for f in findings)
    assert (surface["status"], surface["count"]) == ("checked", 8)


@KINDS
def test_multiple_references_to_same_canonical_id(base_docx, tmp_path, kind):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    doc = _root(base, DOC)
    extra_run = etree.SubElement(doc.find(f"{W}body/{W}p"), W + "r")
    etree.SubElement(extra_run, W + meta["ref"], {W + "id": "01"})

    # Clean control: two references ("1" and "01") to one definition ("1") are valid.
    linked = repack(base, tmp_path / "two-refs-linked.docx", {DOC: etree.tostring(doc)})
    findings, surface = _check(linked, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 7)

    # Removing definition "1" causes both references to emit FTN001/END001.
    notes = _root(linked, meta["part"])
    notes.remove(notes.find(f"{W}{meta['elem']}[@{W}id='1']"))
    broken = repack(linked, tmp_path / "two-refs-missing.docx", {
        meta["part"]: etree.tostring(notes),
    })
    findings, surface = _check(broken, kind, 1)
    assert [(f["code"], f["severity"]) for f in findings] == [(meta["missing"], "error")] * 2
    assert any("01" in f["message"] for f in findings)
    assert any("1" in f["message"] for f in findings)
    assert (surface["status"], surface["count"]) == ("checked", 6)


@KINDS
@pytest.mark.parametrize("bad_id", [
    "", "   ", "x", "1.0", "1a", "+", "-", "1 2", "١", "\u00a01", "1\u00a0", "\u20031",
], ids=[
    "empty", "spaces", "alpha", "float", "alnum", "plus", "minus", "inner-space",
    "arabic-digit", "nbsp-leading", "nbsp-trailing", "em-space",
])
def test_invalid_id_never_matches_even_with_identical_raw_value(
    base_docx, tmp_path, kind, bad_id,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)

    # 1. Reference only with invalid w:id -> FTN001/END001 ERROR.
    doc_bad = _root(base, DOC)
    run = etree.SubElement(doc_bad.find(f"{W}body/{W}p"), W + "r")
    etree.SubElement(run, W + meta["ref"], {W + "id": bad_id})
    ref_only = repack(base, tmp_path / "ref-only.docx", {DOC: etree.tostring(doc_bad)})
    [f_ref], surface = _check(ref_only, kind, 1)
    assert (f_ref["code"], f_ref["severity"]) == (meta["missing"], "error")
    if bad_id:
        assert bad_id in f_ref["message"] or repr(bad_id) in f_ref["message"]
    assert (surface["status"], surface["count"]) == ("checked", 7)

    # 2. Ordinary definition only with invalid w:id -> FTN002/END002 ERROR.
    notes_bad = _root(base, meta["part"])
    notes_bad.append(_note_element(kind, bad_id, text=" Bad id def."))
    def_only = repack(base, tmp_path / "def-only.docx", {meta["part"]: etree.tostring(notes_bad)})
    [f_def], surface = _check(def_only, kind, 1)
    assert (f_def["code"], f_def["severity"], f_def["part"]) == (
        meta["orphan"], "error", meta["part"],
    )
    if bad_id:
        assert bad_id in f_def["message"] or repr(bad_id) in f_def["message"]
    assert (surface["status"], surface["count"]) == ("checked", 7)

    # 3. Both reference and ordinary definition with the exact same invalid w:id ->
    #    they must NOT match each other: both FTN001/END001 and FTN002/END002 fire.
    both = repack(base, tmp_path / "both-bad.docx", {
        DOC: etree.tostring(doc_bad),
        meta["part"]: etree.tostring(notes_bad),
    })
    findings, surface = _check(both, kind, 1)
    assert sorted((f["code"], f["severity"]) for f in findings) == sorted([
        (meta["missing"], "error"),
        (meta["orphan"], "error"),
    ])
    if bad_id:
        assert all(bad_id in f["message"] or repr(bad_id) in f["message"] for f in findings)
    assert (surface["status"], surface["count"]) == ("checked", 8)


@KINDS
@pytest.mark.parametrize("mode", ["ref-only", "def-only", "def-normal-only", "both"])
def test_missing_id_attribute_on_reference_definition_and_both(base_docx, tmp_path, kind, mode):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    edits = {}
    expected_codes = []
    expected_count = 6

    if mode in ("ref-only", "both"):
        doc = _root(base, DOC)
        run = etree.SubElement(doc.find(f"{W}body/{W}p"), W + "r")
        etree.SubElement(run, W + meta["ref"])  # no w:id attribute
        edits[DOC] = etree.tostring(doc)
        expected_codes.append((meta["missing"], "error"))
        expected_count += 1

    if mode in ("def-only", "def-normal-only", "both"):
        notes = _root(base, meta["part"])
        note_type = "normal" if mode == "def-normal-only" else None
        notes.append(_note_element(kind, None, note_type=note_type, text=" Missing id."))
        edits[meta["part"]] = etree.tostring(notes)
        expected_codes.append((meta["orphan"], "error"))
        expected_count += 1

    edited = repack(base, tmp_path / f"missing-attr-{mode}.docx", edits)
    findings, surface = _check(edited, kind, 1)
    assert sorted((f["code"], f["severity"]) for f in findings) == sorted(expected_codes)
    assert all(f["message"] for f in findings)
    assert (surface["status"], surface["count"]) == ("checked", expected_count)


@KINDS
@pytest.mark.parametrize("sep_type", ["separator", "continuationSeparator"])
@pytest.mark.parametrize("bad_id", [None, "", "not-a-number"], ids=["absent", "empty", "alpha"])
def test_typed_separators_with_missing_or_invalid_id_produce_no_findings(
    base_docx, tmp_path, kind, sep_type, bad_id,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    notes = _root(base, meta["part"])
    sep = notes.find(f"{W}{meta['elem']}[@{W}type='{sep_type}']")
    if bad_id is None:
        del sep.attrib[W + "id"]
    else:
        sep.set(W + "id", bad_id)

    edited = repack(base, tmp_path / "sep-bad-id.docx", {meta["part"]: etree.tostring(notes)})
    findings, surface = _check(edited, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)


@KINDS
def test_fallback_only_reference_leaves_duplicate_definitions_unreferenced_and_ignores_invalid_fallback(
    base_docx, tmp_path, kind,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    doc_text = read_part(base, DOC)
    ref_xml = f'<w:{meta["ref"]} w:id="1"/>'
    assert doc_text.count(ref_xml) == 1

    # Control: valid primary reference with invalid fallback reference stays clean.
    safe_wrapper = (
        f'<mc:AlternateContent xmlns:mc="{MC}">'
        f'<mc:Choice Requires="w">{ref_xml}</mc:Choice>'
        f'<mc:Fallback><w:{meta["ref"]} w:id="bad-fallback"/></mc:Fallback>'
        f'</mc:AlternateContent>'
    )
    safe = repack(base, tmp_path / "safe-fallback.docx", {
        DOC: doc_text.replace(ref_xml, safe_wrapper).encode("utf-8"),
    })
    findings, surface = _check(safe, kind, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    # Fallback-only reference with two definitions ("1" and "01") -> both report orphan.
    fallback_only_wrapper = (
        f'<mc:AlternateContent xmlns:mc="{MC}">'
        f'<mc:Choice Requires="w"/>'
        f'<mc:Fallback>{ref_xml}</mc:Fallback>'
        f'</mc:AlternateContent>'
    )
    notes = _root(base, meta["part"])
    notes.append(_note_element(kind, "01", text=" Duplicate zero-padded."))
    fallback_only = repack(base, tmp_path / "fallback-only.docx", {
        DOC: doc_text.replace(ref_xml, fallback_only_wrapper).encode("utf-8"),
        meta["part"]: etree.tostring(notes),
    })
    findings, surface = _check(fallback_only, kind, 1)
    assert [(f["code"], f["severity"], f["part"]) for f in findings] == [
        (meta["orphan"], "error", meta["part"])
    ] * 2
    assert any("01" in f["message"] for f in findings)
    assert any("1" in f["message"] for f in findings)
    # 5 definitions (2 separators + "1" + "01" + "2") + 1 primary reference ("2").
    assert (surface["status"], surface["count"]) == ("checked", 6)


@pytest.mark.parametrize("raw_id", ["-1", "-01", " -1 "], ids=["literal", "zero-padded", "xml-spaces"])
@pytest.mark.parametrize("note_type", [None, "normal"], ids=["implicit", "explicit-normal"])
def test_footnote_minus_one_exception_versus_endnote_minus_one(
    base_docx, tmp_path, raw_id, note_type,
):
    # Footnote with canonical id -1 without separator type keeps the legacy exemption.
    fn_base = _clean_doc(base_docx, tmp_path / "fn-base.docx", "footnote")
    fn_notes = _root(fn_base, KIND_META["footnote"]["part"])
    fn_sep = fn_notes.find(f"{W}footnote[@{W}id='-1']")
    fn_sep.set(W + "id", raw_id)
    if note_type is None:
        del fn_sep.attrib[W + "type"]
    else:
        fn_sep.set(W + "type", note_type)
    fn_edited = repack(fn_base, tmp_path / "fn-minus-one.docx", {
        KIND_META["footnote"]["part"]: etree.tostring(fn_notes),
    })
    fn_findings, fn_surface = _check(fn_edited, "footnote", 0)
    assert fn_findings == []
    assert (fn_surface["status"], fn_surface["count"]) == ("checked", 6)

    # Endnote with canonical id -1 without separator type has NO exemption and reports END002.
    en_base = _clean_doc(base_docx, tmp_path / "en-base.docx", "endnote")
    en_notes = _root(en_base, KIND_META["endnote"]["part"])
    en_sep = en_notes.find(f"{W}endnote[@{W}id='-1']")
    en_sep.set(W + "id", raw_id)
    if note_type is None:
        del en_sep.attrib[W + "type"]
    else:
        en_sep.set(W + "type", note_type)
    en_edited = repack(en_base, tmp_path / "en-minus-one.docx", {
        KIND_META["endnote"]["part"]: etree.tostring(en_notes),
    })
    [en_finding], en_surface = _check(en_edited, "endnote", 1)
    assert (en_finding["code"], en_finding["severity"], en_finding["part"]) == (
        "END002", "error", KIND_META["endnote"]["part"],
    )
    assert raw_id in en_finding["message"]
    assert (en_surface["status"], en_surface["count"]) == ("checked", 6)


@KINDS
@pytest.mark.parametrize("raw_id", [None, "bad", "\u00a01"], ids=["missing", "alpha", "nbsp"])
def test_invalid_reference_id_reports_invalid_id_even_without_related_part(
    base_docx, tmp_path, kind, raw_id,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    rels = _root(base, RELS)
    rel = rels.find(f"{REL}Relationship[@Type='{meta['rel_type']}']")
    rels.remove(rel)
    doc = _root(base, DOC)
    for ref in list(doc.iter(W + meta["ref"])):
        ref.getparent().remove(ref)
    run = etree.SubElement(doc.find(f"{W}body/{W}p"), W + "r")
    attrib = {} if raw_id is None else {W + "id": raw_id}
    etree.SubElement(run, W + meta["ref"], attrib)

    edited = repack(base, tmp_path / "unlinked-invalid-ref.docx", {
        RELS: etree.tostring(rels),
        DOC: etree.tostring(doc),
    })
    [finding], surface = _check(edited, kind, 1)
    assert (finding["code"], finding["severity"]) == (meta["missing"], "error")
    assert "no related" not in finding["message"]
    if raw_id is None:
        assert "missing" in finding["message"]
    else:
        assert "non-decimal" in finding["message"]
        assert repr(raw_id) in finding["message"] or raw_id in finding["message"]
    assert (surface["status"], surface["count"]) == ("checked", 1)


@KINDS
def test_introduced_cli_suppresses_inherited_orphan_and_catches_new_duplicate_spelling(
    base_docx, tmp_path, kind,
):
    meta = KIND_META[kind]
    base = _clean_doc(base_docx, tmp_path / "base.docx", kind)
    # Remove reference to id=1 so source already has one unreferenced note id=1.
    doc = _root(base, DOC)
    ref1 = next(r for r in doc.iter(W + meta["ref"]) if r.get(W + "id") == "1")
    ref1.getparent().remove(ref1)
    source = repack(base, tmp_path / "source.docx", {DOC: etree.tostring(doc)})

    # Sanity check: source itself fails single-file check with 1 orphan finding for id=1.
    [src_finding], _ = _check(source, kind, 1)
    assert (src_finding["code"], src_finding["severity"]) == (meta["orphan"], "error")
    assert "1" in src_finding["message"]

    # Control: unchanged copy passes under --against source --introduced (exit 0).
    same = repack(source, tmp_path / "same.docx", {})
    findings, _ = _check(same, kind, 0, "--against", str(source), "--introduced")
    assert findings == []

    # Adding a new unreferenced note "01" alongside inherited unreferenced "1" fails (exit 1).
    notes = _root(source, meta["part"])
    notes.append(_note_element(kind, "01", text=" New unreferenced zero-padded."))
    added_dup = repack(source, tmp_path / "added-dup.docx", {meta["part"]: etree.tostring(notes)})
    findings, surface = _check(added_dup, kind, 1, "--against", str(source), "--introduced")
    orphans = [f for f in findings if f["code"] == meta["orphan"]]
    assert len(orphans) == 1
    assert orphans[0]["severity"] == "error"
    assert "01" in orphans[0]["message"]
    assert (surface["status"], surface["count"]) == ("checked", 6)

    # Adding a new ordinary note with invalid w:id="bad" alongside inherited "1" fails (exit 1).
    notes_invalid = _root(source, meta["part"])
    notes_invalid.append(_note_element(kind, "bad", text=" New invalid id."))
    added_invalid = repack(source, tmp_path / "added-invalid.docx", {
        meta["part"]: etree.tostring(notes_invalid),
    })
    findings, surface = _check(added_invalid, kind, 1, "--against", str(source), "--introduced")
    orphans = [f for f in findings if f["code"] == meta["orphan"]]
    assert len(orphans) == 1
    assert orphans[0]["severity"] == "error"
    assert "bad" in orphans[0]["message"]
    assert (surface["status"], surface["count"]) == ("checked", 6)
