"""Endnotes seen by a reader are the ones the main document relates."""
from __future__ import annotations

from copy import deepcopy
import json
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import compare
from ooxml_integrity.comments import REL, W
from ooxml_integrity.runner import verify
from ooxml_integrity.xmlutil import fromstring


DOC = "word/document.xml"
NOTES = "word/endnotes.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
RENAMED = "notes/end-annotations.xml"
TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/endnotes"
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"

ENDNOTES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<w:endnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">\n'
    '<w:endnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:endnote>\n'
    '<w:endnote w:type="continuationSeparator" w:id="0">'
    '<w:p><w:r><w:continuationSeparator/></w:r></w:p></w:endnote>\n'
    '<w:endnote w:id="1"><w:p><w:r><w:endnoteRef/></w:r>'
    '<w:r><w:t xml:space="preserve"> Schedule B, clause 4.2.</w:t></w:r></w:p></w:endnote>\n'
    '<w:endnote w:id="2"><w:p><w:r><w:endnoteRef/></w:r>'
    '<w:r><w:t xml:space="preserve"> Reviewed in appendix C.</w:t></w:r></w:p></w:endnote>\n'
    '</w:endnotes>\n'
).encode("utf-8")


def _root(path, part):
    return fromstring(read_part(path, part).encode())


def _relationship(path):
    rels = _root(path, RELS)
    return rels, rels.find(f"{REL}Relationship[@Type='{TYPE}']")


def _without_references(path):
    doc = _root(path, DOC)
    for ref in list(doc.iter(W + "endnoteReference")):
        ref.getparent().remove(ref)
    return etree.tostring(doc)


def _check(path, exit_code, *args):
    result = run_cli("check", str(path), "--no-config", "--coverage", "--json", *args)
    assert result.returncode == exit_code, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    surface = next(item for item in entry["coverage"]["items"] if item["id"] == "docx.endnotes")
    return entry["findings"], surface


@pytest.fixture
def endnotes_docx(base_docx, tmp_path):
    """A clean document built from base.docx with two linked ordinary endnotes."""
    doc = _root(base_docx, DOC)
    paragraphs = doc.findall(f"{W}body/{W}p")
    assert len(paragraphs) >= 2
    for paragraph, note_id in zip(paragraphs, ("1", "2")):
        run = etree.SubElement(paragraph, W + "r")
        etree.SubElement(run, W + "endnoteReference", {W + "id": note_id})

    rels = _root(base_docx, RELS)
    etree.SubElement(rels, REL + "Relationship", {
        "Id": "rIdEndnotes",
        "Type": TYPE,
        "Target": "endnotes.xml",
    })

    types = _root(base_docx, TYPES)
    ct_ns = types.tag.rpartition("}")[0] + "}"
    etree.SubElement(types, ct_ns + "Override", {
        "PartName": "/" + NOTES,
        "ContentType": CONTENT_TYPE,
    })

    return repack(base_docx, tmp_path / "base-with-endnotes.docx", {
        DOC: etree.tostring(doc),
        RELS: etree.tostring(rels),
        TYPES: etree.tostring(types),
        NOTES: ENDNOTES_XML,
    })


def test_document_without_endnotes_reports_not_present(base_docx):
    findings, surface = _check(base_docx, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("not-present", 0)


def test_conventional_related_endnotes_remain_clean(endnotes_docx):
    findings, surface = _check(endnotes_docx, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)


def test_missing_endnote_entry_in_related_part_reports_end001(endnotes_docx, tmp_path):
    notes = _root(endnotes_docx, NOTES)
    note2 = notes.find(f"{W}endnote[@{W}id='2']")
    notes.remove(note2)
    edited = repack(endnotes_docx, tmp_path / "missing-entry.docx", {
        NOTES: etree.tostring(notes),
    })
    [finding], surface = _check(edited, 1)
    assert (finding["code"], finding["severity"]) == ("END001", "error")
    assert "id=2" in finding["message"].split()
    assert "has no entry in endnotes.xml" in finding["message"]
    assert (surface["status"], surface["count"]) == ("checked", 5)


@pytest.mark.parametrize("keep_references, foreign_type", [
    (True, False), (True, True), (False, False),
], ids=["dangling", "unrelated-type-with-same-suffix", "no-endnotes"])
def test_unlinked_definitions_do_not_count(endnotes_docx, tmp_path, keep_references, foreign_type):
    rels, relationship = _relationship(endnotes_docx)
    if foreign_type:
        relationship.set("Type", "https://example.org/private/endnotes")
    else:
        rels.remove(relationship)
    edits = {RELS: etree.tostring(rels)}
    if not keep_references:
        edits[DOC] = _without_references(endnotes_docx)
    # Both note bodies and both separators remain in the conventional ZIP entry.
    edited = repack(endnotes_docx, tmp_path / "unlinked.docx", edits)
    findings, surface = _check(edited, 1 if keep_references else 0)
    if keep_references:
        assert [(f["code"], f["severity"]) for f in findings] == [("END001", "error")] * 2
        for note_id in (1, 2):
            assert any(
                f"id={note_id}" in f["message"].split()
                and "has no related endnotes part" in f["message"]
                for f in findings
            )
        assert (surface["status"], surface["count"]) == ("checked", 2)
    else:
        assert findings == []
        assert (surface["status"], surface["count"]) == ("not-present", 0)


def test_renamed_related_part_wins_over_a_decoy_and_locates_orphan(endnotes_docx, tmp_path):
    rels, relationship = _relationship(endnotes_docx)
    relationship.set("Target", "../" + RENAMED)
    types = _root(endnotes_docx, TYPES)
    override = deepcopy(types.find(f"*[@PartName='/{NOTES}']"))
    override.set("PartName", "/" + RENAMED)
    types.append(override)
    notes = _root(endnotes_docx, NOTES)
    decoy = etree.Element(W + "endnotes")
    path = repack(endnotes_docx, tmp_path / "renamed.docx", {
        RELS: etree.tostring(rels), TYPES: etree.tostring(types),
        NOTES: etree.tostring(decoy), RENAMED: etree.tostring(notes),
    })
    findings, surface = _check(path, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    orphan = deepcopy(notes.find(f"{W}endnote[@{W}id='1']"))
    orphan.set(W + "id", "17")
    notes.append(orphan)
    edited = repack(path, tmp_path / "orphan.docx", {RENAMED: etree.tostring(notes)})
    [finding], surface = _check(edited, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("END002", "error", RENAMED)
    assert "id=17" in finding["message"].split()
    assert "is defined but never referenced" in finding["message"]
    assert (surface["status"], surface["count"]) == ("checked", 7)


@pytest.mark.parametrize("problem, detail, location", [
    ("duplicate", "multiple", RELS),
    ("external", "internal", RELS),
    ("missing-target", "missing.xml", RELS),
    ("invalid-target", "#unexpected", RELS),
    ("wrong-root", "footnotes", NOTES),
    ("wrong-root-without-references", "footnotes", NOTES),
    ("malformed-xml", NOTES, NOTES),
])
def test_unusable_endnote_relationship_or_root_skips_the_surface(
    endnotes_docx, tmp_path, problem, detail, location,
):
    rels, relationship = _relationship(endnotes_docx)
    edits = {}
    if problem == "duplicate":
        other = deepcopy(relationship)
        other.set("Id", "rIdAnotherEndnotePart")
        rels.append(other)
    elif problem == "external":
        relationship.set("TargetMode", "External")
        relationship.set("Target", "https://example.org/endnotes.xml")
    elif problem == "missing-target":
        relationship.set("Target", "missing.xml")
    elif problem == "invalid-target":
        relationship.set("Target", "endnotes.xml#unexpected")
    elif problem.startswith("wrong-root"):
        notes = _root(endnotes_docx, NOTES)
        notes.tag = W + "footnotes"  # The two matching endnote children still exist.
        edits[NOTES] = etree.tostring(notes)
        if problem.startswith("wrong-root-without-references"):
            edits[DOC] = _without_references(endnotes_docx)
    else:
        edits[NOTES] = b"<endnotes"
    edits[RELS] = etree.tostring(rels)
    edited = repack(endnotes_docx, tmp_path / "damaged.docx", edits)
    findings, surface = _check(edited, 1)
    [failure] = [f for f in findings if f["code"].startswith("END")]
    assert (failure["code"], failure["severity"], failure["part"]) == ("END003", "error", location)
    assert detail in failure["message"]
    assert surface["status"] == "skipped" and detail in surface["reason"]


def test_introduced_keeps_unreadable_endnotes_shared_with_the_source(endnotes_docx, tmp_path):
    rels, relationship = _relationship(endnotes_docx)
    relationship.set("TargetMode", "External")
    relationship.set("Target", "https://example.org/endnotes.xml")
    source = repack(endnotes_docx, tmp_path / "source.docx", {RELS: etree.tostring(rels)})
    edited = repack(source, tmp_path / "edited.docx", {})
    findings, surface = _check(edited, 1, "--against", str(source), "--introduced")
    assert [(f["code"], f["severity"]) for f in findings] == [
        ("END003", "error"),
        ("FID000", "error"),
    ]
    assert surface["status"] == "skipped"


def _renamed_endnotes(
    endnotes_docx, dst, part_name="word/end-annotations.xml", target="end-annotations.xml",
    *, decoy=False,
):
    rels, relationship = _relationship(endnotes_docx)
    relationship.set("Target", target)
    types = _root(endnotes_docx, TYPES)
    override = types.find(f"*[@PartName='/{NOTES}']")
    if decoy:
        copied = deepcopy(override)
        copied.set("PartName", "/" + part_name)
        types.append(copied)
    else:
        override.set("PartName", "/" + part_name)
    notes_bytes = etree.tostring(_root(endnotes_docx, NOTES))
    with ZipFile(endnotes_docx) as src, ZipFile(dst, "w", ZIP_DEFLATED) as out:
        for name in src.namelist():
            if name == NOTES and not decoy:
                continue
            if name == RELS:
                out.writestr(name, etree.tostring(rels))
            elif name == TYPES:
                out.writestr(name, etree.tostring(types))
            elif name == NOTES and decoy:
                out.writestr(name, etree.tostring(etree.Element(W + "endnotes")))
            else:
                out.writestr(name, src.read(name))
        out.writestr(part_name, notes_bytes)
    return dst


@pytest.mark.parametrize("part_name,target,decoy", [
    ("word/end-annotations.xml", "end-annotations.xml", False),
    ("word/end-annotations.xml", "end-annotations.xml", True),
    ("notes/end-annotations.xml", "../notes/end-annotations.xml", True),
    ("notes/annotations.data", "../notes/annotations.data", False),
    ("word/end notes.xml", "end%20notes.xml", False),
])
def test_renamed_endnotes_pair_preserves_clean_copy_and_catches_wiped_text(
    endnotes_docx, tmp_path, part_name, target, decoy,
):
    source = _renamed_endnotes(
        endnotes_docx, tmp_path / "source.docx", part_name, target, decoy=decoy,
    )
    preserved = _renamed_endnotes(
        endnotes_docx, tmp_path / "preserved.docx", part_name, target, decoy=decoy,
    )

    # Control: preserved endnote text in renamed part exits 0 with checked coverage.
    clean_res = run_cli(
        "check", str(preserved), "--against", str(source), "--no-config", "--coverage", "--json",
    )
    assert clean_res.returncode == 0, clean_res.stdout + clean_res.stderr
    [clean_entry] = json.loads(clean_res.stdout)["files"]
    assert clean_entry["findings"] == []
    cov = {item["id"]: item for item in clean_entry["coverage"]["items"]}
    assert cov["docx.endnotes"]["status"] == "checked"
    assert cov["docx.fidelity.note-bodies"]["status"] == "checked"

    # Renaming the endnotes part relative to conventional endnotes_docx is not a loss either.
    assert compare(endnotes_docx, preserved) == []
    assert compare(preserved, endnotes_docx) == []

    # Wiping one endnote's text in the renamed part fails CI with FID006 (exit 1).
    notes = _root(preserved, part_name)
    note1 = notes.find(f"{W}endnote[@{W}id='1']")
    for text_el in note1.iter(W + "t"):
        text_el.text = ""
    wiped = repack(preserved, tmp_path / "wiped.docx", {part_name: etree.tostring(notes)})

    lost_res = run_cli(
        "check", str(wiped), "--against", str(source), "--no-config", "--coverage", "--json",
    )
    assert lost_res.returncode == 1, lost_res.stdout + lost_res.stderr
    [lost_entry] = json.loads(lost_res.stdout)["files"]
    fid006 = [f for f in lost_entry["findings"] if f["code"] == "FID006"]
    assert len(fid006) == 1
    assert fid006[0]["severity"] == "error"
    assert fid006[0]["part"] == part_name


def test_renamed_endnotes_without_other_notes_report_checked_note_bodies_and_fid010(
    endnotes_docx, tmp_path,
):
    source = _renamed_endnotes(endnotes_docx, tmp_path / "source.docx")

    def _strip_other_notes_and_add_endnote_ins(src_path, dst_path, *, keep_ins):
        with ZipFile(src_path) as src, ZipFile(dst_path, "w", ZIP_DEFLATED) as out:
            for name in src.namelist():
                if name in ("word/comments.xml", "word/footnotes.xml"):
                    continue
                blob = src.read(name)
                if name == RELS:
                    rels = fromstring(blob)
                    for r in list(rels.findall(f"{REL}Relationship")):
                        if (r.get("Type") or "").endswith(("/comments", "/footnotes")):
                            rels.remove(r)
                    blob = etree.tostring(rels)
                elif name == TYPES:
                    types = fromstring(blob)
                    for part in ("/word/comments.xml", "/word/footnotes.xml"):
                        for ov in list(types.findall(f"*[@PartName='{part}']")):
                            types.remove(ov)
                    blob = etree.tostring(types)
                elif name == DOC:
                    doc = fromstring(blob)
                    for tag in (
                        "commentRangeStart", "commentRangeEnd",
                        "commentReference", "footnoteReference",
                    ):
                        for el in list(doc.iter(W + tag)):
                            el.getparent().remove(el)
                    blob = etree.tostring(doc)
                elif name == "word/end-annotations.xml":
                    en = fromstring(blob)
                    note1 = en.find(f"{W}endnote[@{W}id='1']")
                    p = note1.find(W + "p")
                    if keep_ins:
                        ins = etree.SubElement(
                            p, W + "ins", {W + "id": "501", W + "author": "Reviewer"},
                        )
                        r = etree.SubElement(ins, W + "r")
                        etree.SubElement(r, W + "t").text = " added"
                    else:
                        r = etree.SubElement(p, W + "r")
                        etree.SubElement(r, W + "t").text = " added"
                    blob = etree.tostring(en)
                out.writestr(name, blob)
        return dst_path

    src_ins = _strip_other_notes_and_add_endnote_ins(
        source, tmp_path / "src_ins.docx", keep_ins=True,
    )
    preserved = _strip_other_notes_and_add_endnote_ins(
        source, tmp_path / "preserved_ins.docx", keep_ins=True,
    )
    unwrapped = _strip_other_notes_and_add_endnote_ins(
        source, tmp_path / "unwrapped_ins.docx", keep_ins=False,
    )

    clean = run_cli(
        "check", str(preserved), "--against", str(src_ins), "--no-config", "--coverage", "--json",
    )
    assert clean.returncode == 0, clean.stdout + clean.stderr
    cov = {i["id"]: i for i in json.loads(clean.stdout)["files"][0]["coverage"]["items"]}
    assert (cov["docx.fidelity.note-bodies"]["status"], cov["docx.fidelity.note-bodies"]["count"]) == ("checked", 1)
    assert (cov["docx.fidelity.note-revisions"]["status"], cov["docx.fidelity.note-revisions"]["count"]) == ("checked", 1)

    lost = run_cli(
        "check", str(unwrapped), "--against", str(src_ins), "--no-config", "--coverage", "--json",
    )
    assert lost.returncode == 1, lost.stdout + lost.stderr
    fid010 = [f for f in json.loads(lost.stdout)["files"][0]["findings"] if f["code"] == "FID010"]
    assert len(fid010) == 1
    assert fid010[0]["part"] == "word/end-annotations.xml"


@pytest.mark.parametrize("def_id,ref_id", [
    ("01", "1"),
    ("1", "01"),
    ("+1", "1"),
    ("002", "02"),
    ("1", " 1 "),
])
def test_canonical_decimal_endnote_ids_match_across_definitions_and_references(
    endnotes_docx, tmp_path, def_id, ref_id,
):
    target_num = str(int(def_id, 10))
    notes = _root(endnotes_docx, NOTES)
    notes.find(f"{W}endnote[@{W}id='{target_num}']").set(W + "id", def_id)
    doc = _root(endnotes_docx, DOC)
    for ref in doc.iter(W + "endnoteReference"):
        if ref.get(W + "id") == target_num:
            ref.set(W + "id", ref_id)
    edited = repack(endnotes_docx, tmp_path / "padded.docx", {
        NOTES: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, surface = _check(edited, 0)
    assert findings == []
    assert surface["status"] == "checked"


@pytest.mark.parametrize("ref_id", ["\u00a01", "1\u2003"], ids=["leading-nbsp", "trailing-em-space"])
def test_non_xml_whitespace_in_endnote_reference(endnotes_docx, tmp_path, ref_id):
    doc = _root(endnotes_docx, DOC)
    ref = doc.find(f".//{W}endnoteReference[@{W}id='1']")
    ref.set(W + "id", ref_id)
    edited = repack(endnotes_docx, tmp_path / "non-xml-space.docx", {DOC: etree.tostring(doc)})

    findings, _ = _check(edited, 1)
    assert [(f["code"], f["severity"]) for f in findings] == [("END001", "error"), ("END002", "error")]
    assert repr(ref_id) in findings[0]["message"]
    assert "id=1" in findings[1]["message"].split()


def test_colliding_decimal_endnote_definitions_do_not_silently_pass(endnotes_docx, tmp_path):
    notes = _root(endnotes_docx, NOTES)
    dup = deepcopy(notes.find(f"{W}endnote[@{W}id='1']"))
    dup.set(W + "id", "01")
    notes.append(dup)
    edited = repack(endnotes_docx, tmp_path / "colliding.docx", {NOTES: etree.tostring(notes)})
    [finding], _ = _check(edited, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("END002", "error", NOTES)
    assert "id=01" in finding["message"].split()


def test_same_spelling_with_a_reference_keeps_existing_endnote_behavior(endnotes_docx, tmp_path):
    notes = _root(endnotes_docx, NOTES)
    notes.append(deepcopy(notes.find(f"{W}endnote[@{W}id='1']")))
    edited = repack(endnotes_docx, tmp_path / "referenced-duplicates.docx", {NOTES: etree.tostring(notes)})
    findings, surface = _check(edited, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 7)


@pytest.mark.parametrize("second_id", ["01", "1"])
def test_each_unreferenced_endnote_is_reported_and_counted_as_introduced(
    endnotes_docx, tmp_path, second_id,
):
    doc = _root(endnotes_docx, DOC)
    ref = doc.find(f".//{W}endnoteReference[@{W}id='1']")
    ref.getparent().remove(ref)
    source = repack(endnotes_docx, tmp_path / "one-orphan.docx", {DOC: etree.tostring(doc)})
    against = ("--against", str(source), "--introduced")
    findings, surface = _check(source, 0, *against)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 5)

    notes = _root(source, NOTES)
    duplicate = deepcopy(notes.find(f"{W}endnote[@{W}id='1']"))
    duplicate.set(W + "id", second_id)
    duplicate.set(W + "type", "normal")
    notes.append(duplicate)
    edited = repack(source, tmp_path / "two-orphans.docx", {NOTES: etree.tostring(notes)})
    findings, surface = _check(edited, 1)
    assert [(f["code"], f["severity"], f["part"]) for f in findings] == [
        ("END002", "error", NOTES),
    ] * 2
    assert sorted(f["message"].split()[1] for f in findings) == sorted(["id=1", f"id={second_id}"])
    assert (surface["status"], surface["count"]) == ("checked", 6)

    findings, _ = _check(edited, 1, *against)
    [new_error] = [f for f in findings if f["severity"] == "error"]
    assert new_error["code"] == "END002"
    assert f"id={second_id}" in new_error["message"].split()


@pytest.mark.parametrize("raw", [None, "x", "  x  ", ""])
def test_invalid_endnote_ids_never_match(endnotes_docx, tmp_path, raw):
    doc = _root(endnotes_docx, DOC)
    notes = _root(endnotes_docx, NOTES)
    separator = notes.find(f"{W}endnote[@{W}type='separator']")
    ordinary = notes.find(f"{W}endnote[@{W}id='1']")
    ref = doc.find(f".//{W}endnoteReference[@{W}id='1']")

    def set_id(element):
        if raw is None:
            del element.attrib[W + "id"]
        else:
            element.set(W + "id", raw)

    set_id(separator)
    control = repack(endnotes_docx, tmp_path / "separator.docx", {NOTES: etree.tostring(notes)})
    findings, surface = _check(control, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    set_id(ordinary)
    set_id(ref)
    edited = repack(control, tmp_path / "invalid-ids.docx", {
        DOC: etree.tostring(doc), NOTES: etree.tostring(notes),
    })
    findings, surface = _check(edited, 1)
    detail = "missing w:id (value=None)" if raw is None else f"non-decimal w:id (value={raw!r})"
    assert [(f["code"], f["severity"], f["message"]) for f in findings] == [
        ("END001", "error", f"endnote reference has {detail}"),
        ("END002", "error", f"endnote definition has {detail}"),
    ]
    assert (surface["status"], surface["count"]) == ("checked", 6)


@pytest.mark.parametrize("choice_id,fallback_id,expected", [
    (None, 1, [("END002", 1)]),
    (1, 999, []),
    (999, 1, [("END001", 999), ("END002", 1)]),
], ids=["fallback-only", "stale-fallback", "dangling-primary"])
def test_endnote_gate_and_coverage_use_the_primary_reference(
    endnotes_docx, tmp_path, choice_id, fallback_id, expected,
):
    doc = read_part(endnotes_docx, DOC)
    ref = '<w:endnoteReference w:id="1"/>'
    assert doc.count(ref) == 1
    choice = f'<w:endnoteReference w:id="{choice_id}"/>' if choice_id is not None else ""
    wrapper = (
        f'<mc:AlternateContent xmlns:mc="{MC}">'
        f'<mc:Choice Requires="w">{choice}</mc:Choice>'
        f'<mc:Fallback><w:endnoteReference w:id="{fallback_id}"/></mc:Fallback>'
        f'</mc:AlternateContent>'
    )
    edited = repack(endnotes_docx, tmp_path / "alternate.docx", {
        DOC: doc.replace(ref, wrapper).encode(),
    })
    findings, surface = _check(edited, 1 if expected else 0)
    assert [(f["code"], f["severity"]) for f in findings] == [(code, "error") for code, _ in expected]
    for finding, (_, note_id) in zip(findings, expected):
        assert f"id={note_id}" in finding["message"].split()
    # Four definitions plus one other reference outside AlternateContent.
    assert surface["count"] == (5 if choice_id is None else 6)


def test_separator_endnotes_are_identified_by_type_not_id(endnotes_docx, tmp_path):
    notes = _root(endnotes_docx, NOTES)
    mapping = {}
    for note in notes.findall(W + "endnote"):
        old = note.get(W + "id")
        kind = note.get(W + "type")
        new = {"separator": "0", "continuationSeparator": "1"}.get(kind, str(int(old) + 1))
        mapping[old] = new
        note.set(W + "id", new)
    doc = _root(endnotes_docx, DOC)
    for ref in doc.iter(W + "endnoteReference"):
        ref.set(W + "id", mapping[ref.get(W + "id")])

    # Control: LibreOffice-style 0/1 separator IDs remain clean.
    clean_path = repack(endnotes_docx, tmp_path / "lo-endnotes.docx", {
        NOTES: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, surface = _check(clean_path, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    # Removing the reference to ordinary endnote id=2 reports END002.
    ref2 = next(r for r in doc.iter(W + "endnoteReference") if r.get(W + "id") == "2")
    ref2.getparent().remove(ref2)
    orphan_path = repack(clean_path, tmp_path / "lo-orphan.docx", {DOC: etree.tostring(doc)})
    [finding], surface = _check(orphan_path, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("END002", "error", NOTES)
    assert "id=2" in finding["message"].split()
    assert (surface["status"], surface["count"]) == ("checked", 5)


@pytest.mark.parametrize("note_type", [None, "normal"], ids=["implicit", "explicit"])
def test_normal_endnote_zero_requires_a_reference(endnotes_docx, tmp_path, note_type):
    notes = _root(endnotes_docx, NOTES)
    normal = notes.find(f"{W}endnote[@{W}id='1']")
    separator = notes.find(f"{W}endnote[@{W}type='continuationSeparator']")
    normal.set(W + "id", "0")
    if note_type is not None:
        normal.set(W + "type", note_type)
    separator.set(W + "id", "1")
    doc = _root(endnotes_docx, DOC)
    ref1 = next(r for r in doc.iter(W + "endnoteReference") if r.get(W + "id") == "1")
    ref1.set(W + "id", "0")

    # Control: referenced ordinary endnote id=0 passes cleanly.
    linked = repack(endnotes_docx, tmp_path / "normal-zero-linked.docx", {
        NOTES: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, _ = _check(linked, 0)
    assert findings == []

    # Unreferenced ordinary endnote id=0 reports END002.
    ref1.getparent().remove(ref1)
    unlinked = repack(linked, tmp_path / "normal-zero-orphan.docx", {DOC: etree.tostring(doc)})
    [finding], _ = _check(unlinked, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("END002", "error", NOTES)
    assert "id=0" in finding["message"].split()


def test_comparison_fails_closed_when_edited_has_endnote_references_without_relationship(
    endnotes_docx, tmp_path,
):
    rels, relationship = _relationship(endnotes_docx)
    rels.remove(relationship)
    # Control: removing both the relationship and the primary references compares without FID000.
    removed_clean = repack(endnotes_docx, tmp_path / "removed-clean.docx", {
        RELS: etree.tostring(rels),
        DOC: _without_references(endnotes_docx),
    })
    assert not any(f.code == "FID000" for f in compare(endnotes_docx, removed_clean))

    # Keeping primary endnoteReference without an endnotes relationship must fail closed.
    unlinked = repack(endnotes_docx, tmp_path / "unlinked-edited.docx", {
        RELS: etree.tostring(rels),
    })
    with pytest.raises(ValueError, match="endnote"):
        compare(endnotes_docx, unlinked)

    report = verify(unlinked, against=endnotes_docx)
    fid000_runner = [f for f in report.findings if f.code == "FID000"]
    assert len(fid000_runner) == 1 and fid000_runner[0].severity.value == "error"

    cli = run_cli(
        "check", str(unlinked), "--against", str(endnotes_docx),
        "--no-config", "--coverage", "--json",
    )
    assert cli.returncode == 1, cli.stdout + cli.stderr
    [entry] = json.loads(cli.stdout)["files"]
    fid000 = [f for f in entry["findings"] if f["code"] == "FID000"]
    assert len(fid000) == 1
    assert fid000[0]["severity"] == "error"
    assert "endnote" in fid000[0]["message"]
    cov = {item["id"]: item for item in entry["coverage"]["items"]}
    assert cov["docx.fidelity.note-bodies"]["status"] == "skipped"


def test_missing_endnote_entry_in_renamed_part_names_that_part_in_end001(endnotes_docx, tmp_path):
    renamed = _renamed_endnotes(
        endnotes_docx, tmp_path / "renamed.docx", RENAMED, "../" + RENAMED,
    )
    findings, surface = _check(renamed, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    notes = _root(renamed, RENAMED)
    notes.remove(notes.find(f"{W}endnote[@{W}id='2']"))
    missing = repack(renamed, tmp_path / "missing-in-renamed.docx", {
        RENAMED: etree.tostring(notes),
    })
    [finding], surface = _check(missing, 1)
    assert (finding["code"], finding["severity"]) == ("END001", "error")
    assert "id=2" in finding["message"].split()
    assert f"has no entry in {RENAMED}" in finding["message"]
    assert "endnotes.xml" not in finding["message"]
    assert (surface["status"], surface["count"]) == ("checked", 5)


def test_normal_endnote_minus_one_without_type_requires_a_reference(endnotes_docx, tmp_path):
    notes = _root(endnotes_docx, NOTES)
    note_minus_one = notes.find(f"{W}endnote[@{W}id='-1']")
    del note_minus_one.attrib[W + "type"]

    # Control: an ordinary endnote with w:id="-1" (no w:type) is clean when referenced.
    doc = _root(endnotes_docx, DOC)
    run = etree.SubElement(doc.find(f"{W}body/{W}p"), W + "r")
    etree.SubElement(run, W + "endnoteReference", {W + "id": "-1"})
    linked = repack(endnotes_docx, tmp_path / "minus-one-linked.docx", {
        NOTES: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, _ = _check(linked, 0)
    assert findings == []

    # Without a reference, ordinary endnote w:id="-1" (no w:type) must report END002.
    unreferenced = repack(endnotes_docx, tmp_path / "minus-one-orphan.docx", {
        NOTES: etree.tostring(notes),
    })
    [finding], _ = _check(unreferenced, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("END002", "error", NOTES)
    assert "id=-1" in finding["message"].split()
