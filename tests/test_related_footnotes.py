"""Footnotes seen by a reader are the ones the main document relates."""
from copy import deepcopy
import json

from lxml import etree
import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity.comments import REL, W
from ooxml_integrity.xmlutil import fromstring


DOC = "word/document.xml"
NOTES = "word/footnotes.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
RENAMED = "notes/annotations.xml"
TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"


def _root(path, part):
    return fromstring(read_part(path, part).encode())


def _relationship(path):
    rels = _root(path, RELS)
    return rels, rels.find(f"{REL}Relationship[@Type='{TYPE}']")


def _without_references(path):
    doc = _root(path, DOC)
    for ref in doc.iter(W + "footnoteReference"):
        ref.getparent().remove(ref)
    return etree.tostring(doc)


def _check(path, exit_code, *args):
    result = run_cli("check", str(path), "--no-config", "--coverage", "--json", *args)
    assert result.returncode == exit_code, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    surface = next(item for item in entry["coverage"]["items"] if item["id"] == "docx.footnotes")
    return entry["findings"], surface


def test_conventional_related_footnotes_remain_clean(base_docx):
    findings, surface = _check(base_docx, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)


@pytest.mark.parametrize("keep_references, foreign_type", [
    (True, False), (True, True), (False, False),
], ids=["dangling", "unrelated-type-with-same-suffix", "no-footnotes"])
def test_unlinked_definitions_do_not_count(base_docx, tmp_path, keep_references, foreign_type):
    rels, relationship = _relationship(base_docx)
    if foreign_type:
        relationship.set("Type", "https://example.org/private/footnotes")
    else:
        rels.remove(relationship)
    edits = {RELS: etree.tostring(rels)}
    if not keep_references:
        edits[DOC] = _without_references(base_docx)
    # Both note bodies and both separators remain in the conventional ZIP entry.
    edited = repack(base_docx, tmp_path / "unlinked.docx", edits)
    findings, surface = _check(edited, 1 if keep_references else 0)
    if keep_references:
        assert [(f["code"], f["severity"]) for f in findings] == [("FTN001", "error")] * 2
        for note_id in (1, 2):
            assert any(f"id={note_id}" in f["message"].split() for f in findings)
        assert (surface["status"], surface["count"]) == ("checked", 2)
    else:
        assert findings == []
        assert (surface["status"], surface["count"]) == ("not-present", 0)


def test_renamed_related_part_wins_over_a_decoy_and_locates_orphan(base_docx, tmp_path):
    rels, relationship = _relationship(base_docx)
    relationship.set("Target", "../" + RENAMED)
    types = _root(base_docx, TYPES)
    override = deepcopy(types.find(f"*[@PartName='/{NOTES}']"))
    override.set("PartName", "/" + RENAMED)
    types.append(override)
    notes = _root(base_docx, NOTES)
    decoy = etree.Element(W + "footnotes")
    path = repack(base_docx, tmp_path / "renamed.docx", {
        RELS: etree.tostring(rels), TYPES: etree.tostring(types),
        NOTES: etree.tostring(decoy), RENAMED: etree.tostring(notes),
    })
    findings, surface = _check(path, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 6)

    orphan = deepcopy(notes.find(f"{W}footnote[@{W}id='1']"))
    orphan.set(W + "id", "17")
    notes.append(orphan)
    edited = repack(path, tmp_path / "orphan.docx", {RENAMED: etree.tostring(notes)})
    [finding], surface = _check(edited, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("FTN002", "error", RENAMED)
    assert "id=17" in finding["message"].split()
    assert (surface["status"], surface["count"]) == ("checked", 7)


@pytest.mark.parametrize("problem, detail, location", [
    ("duplicate", "multiple", RELS),
    ("external", "internal", RELS),
    ("missing-target", "missing.xml", RELS),
    ("invalid-target", "#unexpected", RELS),
    ("wrong-root", "endnotes", NOTES),
    ("wrong-root-without-references", "endnotes", NOTES),
    ("malformed-xml", NOTES, NOTES),
])
def test_unusable_footnote_relationship_or_root_skips_the_surface(base_docx, tmp_path,
                                                                 problem, detail, location):
    rels, relationship = _relationship(base_docx)
    edits = {}
    if problem == "duplicate":
        other = deepcopy(relationship)
        other.set("Id", "rIdAnotherNotePart")
        rels.append(other)
    elif problem == "external":
        relationship.set("TargetMode", "External")
        relationship.set("Target", "https://example.org/notes.xml")
    elif problem == "missing-target":
        relationship.set("Target", "missing.xml")
    elif problem == "invalid-target":
        relationship.set("Target", "footnotes.xml#unexpected")
    elif problem.startswith("wrong-root"):
        notes = _root(base_docx, NOTES)
        notes.tag = W + "endnotes"  # The two matching footnote children still exist.
        edits[NOTES] = etree.tostring(notes)
        if problem.startswith("wrong-root-without-references"):
            edits[DOC] = _without_references(base_docx)
    else:
        edits[NOTES] = b"<footnotes"
    edits[RELS] = etree.tostring(rels)
    edited = repack(base_docx, tmp_path / "damaged.docx", edits)
    findings, surface = _check(edited, 1)
    [failure] = [f for f in findings if f["code"].startswith("FTN")]
    assert (failure["code"], failure["severity"], failure["part"]) == ("FTN003", "error", location)
    assert detail in failure["message"]
    assert surface["status"] == "skipped" and detail in surface["reason"]


def test_introduced_keeps_unreadable_footnotes_shared_with_the_source(base_docx, tmp_path):
    rels, relationship = _relationship(base_docx)
    relationship.set("TargetMode", "External")
    source = repack(base_docx, tmp_path / "source.docx", {RELS: etree.tostring(rels)})
    edited = repack(source, tmp_path / "edited.docx", {})
    findings, surface = _check(edited, 1, "--against", str(source), "--introduced")
    assert [(f["code"], f["severity"]) for f in findings] == [
        ("FTN003", "error"),
        ("FID000", "error"),
    ]
    assert surface["status"] == "skipped"


def _renamed_footnotes(base_docx, dst, part_name="word/annotations.xml", target="annotations.xml", *, decoy=False):
    rels, relationship = _relationship(base_docx)
    relationship.set("Target", target)
    types = _root(base_docx, TYPES)
    override = types.find(f"*[@PartName='/{NOTES}']")
    if decoy:
        copied = deepcopy(override)
        copied.set("PartName", "/" + part_name)
        types.append(copied)
    else:
        override.set("PartName", "/" + part_name)
    notes_bytes = etree.tostring(_root(base_docx, NOTES))
    from zipfile import ZIP_DEFLATED, ZipFile
    with ZipFile(base_docx) as src, ZipFile(dst, "w", ZIP_DEFLATED) as out:
        for name in src.namelist():
            if name == NOTES and not decoy:
                continue
            if name == RELS:
                out.writestr(name, etree.tostring(rels))
            elif name == TYPES:
                out.writestr(name, etree.tostring(types))
            elif name == NOTES and decoy:
                out.writestr(name, etree.tostring(etree.Element(W + "footnotes")))
            else:
                out.writestr(name, src.read(name))
        out.writestr(part_name, notes_bytes)
    return dst


@pytest.mark.parametrize("part_name,target,decoy", [
    ("word/annotations.xml", "annotations.xml", False),
    ("word/annotations.xml", "annotations.xml", True),
    ("notes/annotations.xml", "../notes/annotations.xml", True),
    ("word/foot notes.xml", "foot%20notes.xml", False),
])
def test_renamed_footnotes_pair_preserves_clean_copy_and_catches_wiped_text(
    base_docx, tmp_path, part_name, target, decoy,
):
    source = _renamed_footnotes(base_docx, tmp_path / "source.docx", part_name, target, decoy=decoy)
    preserved = _renamed_footnotes(base_docx, tmp_path / "preserved.docx", part_name, target, decoy=decoy)

    # Control: preserved footnote text in renamed part exits 0 with checked coverage.
    clean_res = run_cli(
        "check", str(preserved), "--against", str(source), "--no-config", "--coverage", "--json",
    )
    assert clean_res.returncode == 0, clean_res.stdout + clean_res.stderr
    [clean_entry] = json.loads(clean_res.stdout)["files"]
    assert clean_entry["findings"] == []
    cov = {item["id"]: item for item in clean_entry["coverage"]["items"]}
    assert cov["docx.footnotes"]["status"] == "checked"
    assert cov["docx.fidelity.note-bodies"]["status"] == "checked"

    # Renaming the footnotes part relative to conventional base_docx is not a loss either.
    from ooxml_integrity import compare
    assert compare(base_docx, preserved) == []
    assert compare(preserved, base_docx) == []

    # Wiping one footnote's text in the renamed part fails CI with FID005 (exit 1).
    notes = _root(preserved, part_name)
    note1 = notes.find(f"{W}footnote[@{W}id='1']")
    for text_el in note1.iter(W + "t"):
        text_el.text = ""
    wiped = repack(preserved, tmp_path / "wiped.docx", {part_name: etree.tostring(notes)})

    lost_res = run_cli(
        "check", str(wiped), "--against", str(source), "--no-config", "--coverage", "--json",
    )
    assert lost_res.returncode == 1, lost_res.stdout + lost_res.stderr
    [lost_entry] = json.loads(lost_res.stdout)["files"]
    fid005 = [f for f in lost_entry["findings"] if f["code"] == "FID005"]
    assert len(fid005) == 1
    assert fid005[0]["severity"] == "error"
    assert fid005[0]["part"] == part_name


def test_renamed_footnotes_without_comments_report_checked_note_bodies_and_fid010(base_docx, tmp_path):
    source = _renamed_footnotes(base_docx, tmp_path / "source.docx")
    # Strip comments completely so footnotes in word/annotations.xml are the sole note-body part.
    from zipfile import ZIP_DEFLATED, ZipFile
    def _strip_comments_and_add_note_ins(src_path, dst_path, *, keep_ins):
        with ZipFile(src_path) as src, ZipFile(dst_path, "w", ZIP_DEFLATED) as out:
            for name in src.namelist():
                if name == "word/comments.xml":
                    continue
                blob = src.read(name)
                if name == RELS:
                    rels = fromstring(blob)
                    for r in list(rels.findall(f"{REL}Relationship")):
                        if (r.get("Type") or "").endswith("/comments"):
                            rels.remove(r)
                    blob = etree.tostring(rels)
                elif name == TYPES:
                    types = fromstring(blob)
                    for ov in list(types.findall("*[@PartName='/word/comments.xml']")):
                        types.remove(ov)
                    blob = etree.tostring(types)
                elif name == DOC:
                    doc = fromstring(blob)
                    for tag in ("commentRangeStart", "commentRangeEnd", "commentReference"):
                        for el in list(doc.iter(W + tag)):
                            el.getparent().remove(el)
                    blob = etree.tostring(doc)
                elif name == "word/annotations.xml":
                    fn = fromstring(blob)
                    note1 = fn.find(f"{W}footnote[@{W}id='1']")
                    p = note1.find(W + "p")
                    if keep_ins:
                        ins = etree.SubElement(p, W + "ins", {W + "id": "501", W + "author": "Reviewer"})
                        r = etree.SubElement(ins, W + "r")
                        etree.SubElement(r, W + "t").text = " added"
                    else:
                        r = etree.SubElement(p, W + "r")
                        etree.SubElement(r, W + "t").text = " added"
                    blob = etree.tostring(fn)
                out.writestr(name, blob)
        return dst_path

    src_ins = _strip_comments_and_add_note_ins(source, tmp_path / "src_ins.docx", keep_ins=True)
    preserved = _strip_comments_and_add_note_ins(source, tmp_path / "preserved_ins.docx", keep_ins=True)
    unwrapped = _strip_comments_and_add_note_ins(source, tmp_path / "unwrapped_ins.docx", keep_ins=False)

    clean = run_cli("check", str(preserved), "--against", str(src_ins), "--no-config", "--coverage", "--json")
    assert clean.returncode == 0, clean.stdout + clean.stderr
    cov = {i["id"]: i for i in json.loads(clean.stdout)["files"][0]["coverage"]["items"]}
    assert (cov["docx.fidelity.note-bodies"]["status"], cov["docx.fidelity.note-bodies"]["count"]) == ("checked", 1)
    assert (cov["docx.fidelity.note-revisions"]["status"], cov["docx.fidelity.note-revisions"]["count"]) == ("checked", 1)

    lost = run_cli("check", str(unwrapped), "--against", str(src_ins), "--no-config", "--coverage", "--json")
    assert lost.returncode == 1, lost.stdout + lost.stderr
    fid010 = [f for f in json.loads(lost.stdout)["files"][0]["findings"] if f["code"] == "FID010"]
    assert len(fid010) == 1
    assert fid010[0]["part"] == "word/annotations.xml"


@pytest.mark.parametrize("def_id,ref_id", [
    ("01", "1"),
    ("1", "01"),
    ("+1", "1"),
    ("002", "02"),
    ("1", " 1 "),
])
def test_canonical_decimal_footnote_ids_match_across_definitions_and_references(
    base_docx, tmp_path, def_id, ref_id,
):
    target_num = str(int(def_id, 10))
    notes = _root(base_docx, NOTES)
    notes.find(f"{W}footnote[@{W}id='{target_num}']").set(W + "id", def_id)
    doc = _root(base_docx, DOC)
    for ref in doc.iter(W + "footnoteReference"):
        if ref.get(W + "id") == target_num:
            ref.set(W + "id", ref_id)
    edited = repack(base_docx, tmp_path / "padded.docx", {
        NOTES: etree.tostring(notes),
        DOC: etree.tostring(doc),
    })
    findings, surface = _check(edited, 0)
    assert findings == []
    assert surface["status"] == "checked"


@pytest.mark.parametrize("ref_id", ["\u00a01", "1\u2003"], ids=["leading-nbsp", "trailing-em-space"])
def test_non_xml_whitespace_in_footnote_reference(base_docx, tmp_path, ref_id):
    doc = _root(base_docx, DOC)
    ref = doc.find(f".//{W}footnoteReference[@{W}id='1']")
    ref.set(W + "id", ref_id)
    edited = repack(base_docx, tmp_path / "non-xml-space.docx", {DOC: etree.tostring(doc)})

    findings, _ = _check(edited, 1)
    assert [(f["code"], f["severity"]) for f in findings] == [("FTN001", "error"), ("FTN002", "error")]
    assert repr(ref_id) in findings[0]["message"]
    assert "id=1" in findings[1]["message"].split()


def test_colliding_decimal_footnote_definitions_do_not_silently_pass(base_docx, tmp_path):
    notes = _root(base_docx, NOTES)
    dup = deepcopy(notes.find(f"{W}footnote[@{W}id='1']"))
    dup.set(W + "id", "01")
    notes.append(dup)
    edited = repack(base_docx, tmp_path / "colliding.docx", {NOTES: etree.tostring(notes)})
    [finding], _ = _check(edited, 1)
    assert (finding["code"], finding["severity"], finding["part"]) == ("FTN002", "error", NOTES)
    assert "id=01" in finding["message"].split()


@pytest.mark.parametrize("second_id", ["1", "01"])
def test_each_unreferenced_footnote_is_reported_and_counted_under_introduced(
    base_docx, tmp_path, second_id,
):
    doc = _root(base_docx, DOC)
    ref = doc.find(f".//{W}footnoteReference[@{W}id='1']")
    ref.getparent().remove(ref)
    source = repack(base_docx, tmp_path / "one-orphan.docx", {DOC: etree.tostring(doc)})
    findings, surface = _check(source, 0, "--against", str(source), "--introduced")
    assert findings == []
    assert surface["count"] == 5  # One remaining reference and four definitions.

    notes = _root(source, NOTES)
    duplicate = deepcopy(notes.find(f"{W}footnote[@{W}id='1']"))
    duplicate.set(W + "id", second_id)
    notes.append(duplicate)
    edited = repack(source, tmp_path / "two-orphans.docx", {NOTES: etree.tostring(notes)})
    findings, surface = _check(edited, 1)
    assert [(f["code"], f["severity"], f["part"]) for f in findings] == [
        ("FTN002", "error", NOTES), ("FTN002", "error", NOTES),
    ]
    assert sorted(f["message"].split()[1] for f in findings) == sorted(["id=1", f"id={second_id}"])
    assert (surface["status"], surface["count"]) == ("checked", 6)

    findings, _ = _check(edited, 1, "--against", str(source), "--introduced")
    [new_error] = [f for f in findings if f["severity"] == "error"]
    assert new_error["code"] == "FTN002"
    assert f"id={second_id}" in new_error["message"].split()


@pytest.mark.parametrize("raw", [None, "x", " x ", "", "  "])
def test_equal_invalid_footnote_ids_report_both_elements(base_docx, tmp_path, raw):
    notes = _root(base_docx, NOTES)
    doc = _root(base_docx, DOC)
    ref = doc.find(f".//{W}footnoteReference[@{W}id='1']")
    definition = notes.find(f"{W}footnote[@{W}id='1']")
    for element in (ref, definition):
        if raw is None:
            del element.attrib[W + "id"]
        else:
            element.set(W + "id", raw)
    edited = repack(base_docx, tmp_path / "invalid-id.docx", {
        DOC: etree.tostring(doc), NOTES: etree.tostring(notes),
    })
    findings, surface = _check(edited, 1)
    detail = "missing w:id (value=None)" if raw is None else f"non-decimal w:id (value={raw!r})"
    assert [(f["code"], f["severity"], f["message"]) for f in findings] == [
        ("FTN001", "error", f"footnote reference has {detail}"),
        ("FTN002", "error", f"footnote definition has {detail}"),
    ]
    assert (surface["status"], surface["count"]) == ("checked", 6)


def test_invalid_separator_ids_and_unreferenced_minus_one_footnote_remain_clean(base_docx, tmp_path):
    notes = _root(base_docx, NOTES)
    separator = notes.find(f"{W}footnote[@{W}type='separator']")
    del separator.attrib[W + "id"]
    notes.find(f"{W}footnote[@{W}type='continuationSeparator']").set(W + "id", "x")
    ordinary = deepcopy(notes.find(f"{W}footnote[@{W}id='1']"))
    ordinary.set(W + "id", "-1")
    notes.append(ordinary)
    edited = repack(base_docx, tmp_path / "separators.docx", {NOTES: etree.tostring(notes)})
    findings, surface = _check(edited, 0)
    assert findings == []
    assert (surface["status"], surface["count"]) == ("checked", 7)
