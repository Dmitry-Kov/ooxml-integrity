"""Edge-case contract tests for baseline v4 per-item finding identity."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from lxml import etree
import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import ERROR, WARN, Finding, check
from ooxml_integrity.comments import REL, W
from ooxml_integrity.policy import (
    BASELINE_VERSION,
    ConfigError,
    apply_baseline,
    fingerprint,
    make_baseline,
    read_baseline,
)
from ooxml_integrity.sarif import build as build_sarif
from ooxml_integrity.xmlutil import fromstring


DOC = "word/document.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
FOOTNOTES = "word/footnotes.xml"
ENDNOTES = "word/endnotes.xml"
COMMENTS = "word/comments.xml"
STYLES = "word/styles.xml"
HEADER = "word/header1.xml"

ENDNOTES_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/endnotes"
ENDNOTES_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.endnotes+xml"
CUSTOM_XML_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml"
HYPERLINK_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"


def _root(path: Path, part: str):
    return fromstring(read_part(path, part).encode("utf-8"))


def _note_elem(kind: str, raw_id: str | None, *, text: str = " Note."):
    attrib = {} if raw_id is None else {W + "id": raw_id}
    note = etree.Element(W + kind, attrib)
    p = etree.SubElement(note, W + "p")
    etree.SubElement(etree.SubElement(p, W + "r"), W + kind + "Ref")
    t = etree.SubElement(etree.SubElement(p, W + "r"), W + "t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return note


def _with_endnotes(base_docx: Path, dst: Path) -> Path:
    doc = _root(base_docx, DOC)
    for paragraph, note_id in zip(doc.findall(f"{W}body/{W}p"), ("1", "2")):
        run = etree.SubElement(paragraph, W + "r")
        etree.SubElement(run, W + "endnoteReference", {W + "id": note_id})
    rels = _root(base_docx, RELS)
    etree.SubElement(rels, REL + "Relationship", {
        "Id": "rIdEndnotes",
        "Type": ENDNOTES_REL_TYPE,
        "Target": "endnotes.xml",
    })
    types = _root(base_docx, TYPES)
    ct_ns = types.tag.rpartition("}")[0] + "}"
    etree.SubElement(types, ct_ns + "Override", {
        "PartName": "/" + ENDNOTES,
        "ContentType": ENDNOTES_CT,
    })
    endnotes = etree.Element(W + "endnotes", nsmap={"w": W[1:-1]})
    sep1 = etree.SubElement(endnotes, W + "endnote", {W + "type": "separator", W + "id": "-1"})
    etree.SubElement(etree.SubElement(etree.SubElement(sep1, W + "p"), W + "r"), W + "separator")
    sep2 = etree.SubElement(
        endnotes, W + "endnote", {W + "type": "continuationSeparator", W + "id": "0"},
    )
    etree.SubElement(
        etree.SubElement(etree.SubElement(sep2, W + "p"), W + "r"), W + "continuationSeparator",
    )
    endnotes.append(_note_elem("endnote", "1", text=" Endnote one."))
    endnotes.append(_note_elem("endnote", "2", text=" Endnote two."))
    return repack(base_docx, dst, {
        DOC: etree.tostring(doc),
        RELS: etree.tostring(rels),
        TYPES: etree.tostring(types),
        ENDNOTES: etree.tostring(endnotes),
    })


def _make_pair(rule: str, base_docx: Path, workdir: Path) -> tuple[Path, Path, str]:
    """Build two variants (defect on item A, defect on item B) and the CLI fail-on level."""
    doc_a = workdir / "variant-a.docx"
    doc_b = workdir / "variant-b.docx"

    if rule == "FTN002":
        for dst, note_id in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            ref = next(r for r in doc.iter(W + "footnoteReference") if r.get(W + "id") == note_id)
            ref.getparent().remove(ref)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "END002":
        en_base = _with_endnotes(base_docx, workdir / "en-base.docx")
        for dst, note_id in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(en_base, DOC)
            ref = next(r for r in doc.iter(W + "endnoteReference") if r.get(W + "id") == note_id)
            ref.getparent().remove(ref)
            repack(en_base, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "CMT001":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            end = next(e for e in doc.iter(W + "commentRangeEnd") if e.get(W + "id") == cid)
            end.getparent().remove(end)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "CMT002":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            start = next(e for e in doc.iter(W + "commentRangeStart") if e.get(W + "id") == cid)
            start.getparent().remove(start)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "CMT003":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            ref = next(e for e in doc.iter(W + "commentReference") if e.get(W + "id") == cid)
            ref.getparent().remove(ref)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "CMT004":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            comments = _root(base_docx, COMMENTS)
            cm = comments.find(f"{W}comment[@{W}id='{cid}']")
            comments.remove(cm)
            repack(base_docx, dst, {COMMENTS: etree.tostring(comments)})
        return doc_a, doc_b, "error"

    if rule == "CMT005":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            for tag in ("commentRangeStart", "commentRangeEnd", "commentReference"):
                for el in list(doc.iter(W + tag)):
                    if el.get(W + "id") == cid:
                        el.getparent().remove(el)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "CMT010":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            start = next(e for e in doc.iter(W + "commentRangeStart") if e.get(W + "id") == cid)
            end = next(e for e in doc.iter(W + "commentRangeEnd") if e.get(W + "id") == cid)
            end.addnext(start)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "warn"

    if rule == "CMT007":
        for dst, cid in ((doc_a, "1"), (doc_b, "2")):
            doc = _root(base_docx, DOC)
            start = next(e for e in doc.iter(W + "commentRangeStart") if e.get(W + "id") == cid)
            parent = start.getparent()
            parent.insert(parent.index(start) + 1, etree.Element(W + "commentRangeStart", {W + "id": cid}))
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "REV001":
        for dst, collision_id in ((doc_a, "101"), (doc_b, "103")):
            doc = _root(base_docx, DOC)
            rev = next(e for e in doc.iter(W + "del") if e.get(W + "id") == "102")
            rev.set(W + "id", collision_id)
            repack(base_docx, dst, {DOC: etree.tostring(doc)})
        return doc_a, doc_b, "error"

    if rule == "STY002":
        for dst, style_id, target in (
            (doc_a, "Heading1", "MissingParentA"),
            (doc_b, "Heading2", "MissingParentB"),
        ):
            styles = _root(base_docx, STYLES)
            style = styles.find(f"{W}style[@{W}styleId='{style_id}']")
            style.find(W + "basedOn").set(W + "val", target)
            repack(base_docx, dst, {STYLES: etree.tostring(styles)})
        return doc_a, doc_b, "warn"

    if rule == "REL002":
        for dst, rid, target in (
            (doc_a, "rIdMissingA", "missing-a.xml"),
            (doc_b, "rIdMissingB", "missing-b.xml"),
        ):
            rels = _root(base_docx, RELS)
            etree.SubElement(rels, REL + "Relationship", {
                "Id": rid,
                "Type": CUSTOM_XML_REL_TYPE,
                "Target": target,
            })
            repack(base_docx, dst, {RELS: etree.tostring(rels)})
        return doc_a, doc_b, "error"

    if rule == "REL003":
        for dst, rid, target in (
            (doc_a, "rIdUnusedA", "https://example.org/unused-a"),
            (doc_b, "rIdUnusedB", "https://example.org/unused-b"),
        ):
            rels = _root(base_docx, RELS)
            etree.SubElement(rels, REL + "Relationship", {
                "Id": rid,
                "Type": HYPERLINK_REL_TYPE,
                "Target": target,
                "TargetMode": "External",
            })
            repack(base_docx, dst, {RELS: etree.tostring(rels)})
        return doc_a, doc_b, "info"

    raise ValueError(f"unknown rule {rule}")


@pytest.mark.parametrize("rule", [
    "FTN002", "END002",
    "CMT001", "CMT002", "CMT003", "CMT004", "CMT005", "CMT007", "CMT010",
    "REV001", "STY002", "REL002", "REL003",
])
def test_swapping_broken_item_is_not_hidden_by_baseline(base_docx, tmp_path, rule):
    """Recording item A in a baseline suppresses A, never a newly broken item B."""
    doc_a, doc_b, fail_on = _make_pair(rule, base_docx, tmp_path)
    target = tmp_path / "contract.docx"
    baseline_path = tmp_path / "baseline.json"

    # Write baseline on variant A.
    shutil.copy(doc_a, target)
    findings_a = [f for f in check(target) if f.code == rule]
    assert len(findings_a) == 1

    write_res = run_cli(
        "check", str(target), "--no-config", "--fail-on", fail_on,
        "--write-baseline", str(baseline_path),
    )
    assert write_res.returncode == 0, write_res.stdout + write_res.stderr

    # Clean control: re-checking the exact same variant A passes (exit 0).
    same_res = run_cli(
        "check", str(target), "--no-config", "--fail-on", fail_on,
        "--baseline", str(baseline_path), "--json",
    )
    assert same_res.returncode == 0, same_res.stdout + same_res.stderr
    [same_entry] = json.loads(same_res.stdout)["files"]
    assert same_entry["findings"] == []

    # Fix A and break B at the same path -> must NOT be suppressed (exit 1).
    shutil.copy(doc_b, target)
    swap_res = run_cli(
        "check", str(target), "--no-config", "--fail-on", fail_on,
        "--baseline", str(baseline_path), "--json",
    )
    assert swap_res.returncode == 1, swap_res.stdout + swap_res.stderr
    [swap_entry] = json.loads(swap_res.stdout)["files"]
    swap_rule_findings = [f for f in swap_entry["findings"] if f["code"] == rule]
    assert len(swap_rule_findings) == 1

    # Also verify through make_baseline / apply_baseline directly.
    allowance = make_baseline({"contract.docx": check(doc_a)})["findings"]
    kept_same, suppressed_same = apply_baseline("contract.docx", check(doc_a), allowance)
    assert [f for f in kept_same if f.code == rule] == []
    assert len([f for f, _ in suppressed_same if f.code == rule]) == 1

    kept_b, suppressed_b = apply_baseline("contract.docx", check(doc_b), allowance)
    assert len([f for f in kept_b if f.code == rule]) == 1
    assert [f for f, _ in suppressed_b if f.code == rule] == []


def test_baseline_counts_identical_items_and_reports_second_occurrence(base_docx, tmp_path):
    """One recorded unreferenced footnote id=1 suppresses one, not two."""
    doc = _root(base_docx, DOC)
    ref1 = next(r for r in doc.iter(W + "footnoteReference") if r.get(W + "id") == "1")
    ref1.getparent().remove(ref1)
    one_orphan = repack(base_docx, tmp_path / "one.docx", {DOC: etree.tostring(doc)})

    notes = _root(one_orphan, FOOTNOTES)
    notes.append(_note_elem("footnote", "1", text=" Second unreferenced id=1."))
    two_orphans = repack(one_orphan, tmp_path / "two.docx", {FOOTNOTES: etree.tostring(notes)})

    target = tmp_path / "doc.docx"
    baseline_path = tmp_path / "baseline.json"
    shutil.copy(one_orphan, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(baseline_path)).returncode == 0

    # Control: one occurrence stays suppressed.
    ctrl = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert ctrl.returncode == 0, ctrl.stdout + ctrl.stderr
    assert json.loads(ctrl.stdout)["files"][0]["findings"] == []

    # Two occurrences: one suppressed, second reported (exit 1).
    shutil.copy(two_orphans, target)
    res = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert res.returncode == 1, res.stdout + res.stderr
    [entry] = json.loads(res.stdout)["files"]
    assert [f["code"] for f in entry["findings"]] == ["FTN002"]
    assert len(entry["suppressed"]) == 1

    # Direct API check.
    allowance = make_baseline({"doc.docx": check(one_orphan)})["findings"]
    kept, suppressed = apply_baseline("doc.docx", check(two_orphans), allowance)
    assert [f.code for f in kept] == ["FTN002"]
    assert [f.code for f, _ in suppressed] == ["FTN002"]


def test_two_recorded_items_both_suppressed_and_fixing_one_passes(base_docx, tmp_path):
    """Recording items A and B suppresses both; fixing A leaves B suppressed (exit 0)."""
    doc_both = _root(base_docx, DOC)
    for ref in list(doc_both.iter(W + "footnoteReference")):
        ref.getparent().remove(ref)
    both_broken = repack(base_docx, tmp_path / "both.docx", {DOC: etree.tostring(doc_both)})

    doc_one = _root(base_docx, DOC)
    ref2 = next(r for r in doc_one.iter(W + "footnoteReference") if r.get(W + "id") == "2")
    ref2.getparent().remove(ref2)
    only_b_broken = repack(base_docx, tmp_path / "only-b.docx", {DOC: etree.tostring(doc_one)})

    target = tmp_path / "doc.docx"
    baseline_path = tmp_path / "baseline.json"
    shutil.copy(both_broken, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(baseline_path)).returncode == 0

    # Both remain broken -> both suppressed, exit 0.
    both_res = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert both_res.returncode == 0, both_res.stdout + both_res.stderr
    [both_entry] = json.loads(both_res.stdout)["files"]
    assert both_entry["findings"] == []
    assert len(both_entry["suppressed"]) == 2

    # Fix A (id=1), leave B (id=2) broken -> exit 0, 1 suppressed.
    shutil.copy(only_b_broken, target)
    one_res = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert one_res.returncode == 0, one_res.stdout + one_res.stderr
    [one_entry] = json.loads(one_res.stdout)["files"]
    assert one_entry["findings"] == []
    assert len(one_entry["suppressed"]) == 1

    # Direct API check.
    allowance = make_baseline({"doc.docx": check(both_broken)})["findings"]
    kept, suppressed = apply_baseline("doc.docx", check(only_b_broken), allowance)
    assert kept == []
    assert [f.code for f, _ in suppressed] == ["FTN002"]


@pytest.mark.parametrize("first_id,second_id", [
    (None, "x"),
    ("x", None),
    ("x", "y"),
], ids=["missing-to-alpha", "alpha-to-missing", "alpha-to-other-alpha"])
def test_invalid_footnote_ids_have_distinct_baseline_identities(base_docx, tmp_path, first_id, second_id):
    def _with_bad_note(dst: Path, raw_id: str | None) -> Path:
        notes = _root(base_docx, FOOTNOTES)
        notes.append(_note_elem("footnote", raw_id, text=" Invalid id note."))
        return repack(base_docx, dst, {FOOTNOTES: etree.tostring(notes)})

    doc_a = _with_bad_note(tmp_path / "a.docx", first_id)
    doc_b = _with_bad_note(tmp_path / "b.docx", second_id)
    target = tmp_path / "doc.docx"
    baseline_path = tmp_path / "baseline.json"

    shutil.copy(doc_a, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(baseline_path)).returncode == 0

    # Control: same invalid id stays suppressed.
    ctrl = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path))
    assert ctrl.returncode == 0, ctrl.stdout + ctrl.stderr

    # Swapping to another invalid id must NOT be suppressed.
    shutil.copy(doc_b, target)
    res = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert res.returncode == 1, res.stdout + res.stderr
    [entry] = json.loads(res.stdout)["files"]
    assert [f["code"] for f in entry["findings"]] == ["FTN002"]


def test_same_id_in_different_parts_does_not_collide_in_baseline(base_docx, tmp_path):
    # 1. Comment id=1 broken (CMT001) in word/document.xml vs word/header1.xml.
    doc_body = _root(base_docx, DOC)
    end1 = next(e for e in doc_body.iter(W + "commentRangeEnd") if e.get(W + "id") == "1")
    end1.getparent().remove(end1)
    body_broken = repack(base_docx, tmp_path / "body-cmt1.docx", {DOC: etree.tostring(doc_body)})

    hdr = _root(base_docx, HEADER)
    hdr_p = hdr.find(W + "p")
    hdr_p.insert(0, etree.Element(W + "commentRangeStart", {W + "id": "1"}))
    hdr_broken = repack(base_docx, tmp_path / "hdr-cmt1.docx", {HEADER: etree.tostring(hdr)})

    target = tmp_path / "doc.docx"
    baseline_path = tmp_path / "cmt-baseline.json"
    shutil.copy(body_broken, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(baseline_path)).returncode == 0

    shutil.copy(hdr_broken, target)
    res = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert res.returncode == 1, res.stdout + res.stderr
    [entry] = json.loads(res.stdout)["files"]
    assert any(f["code"] == "CMT001" and f["part"] == HEADER for f in entry["findings"])

    # 2. Footnote id=1 (FTN002) vs Endnote id=1 (END002) never collide.
    en_base = _with_endnotes(base_docx, tmp_path / "en-base.docx")
    doc_fn = _root(en_base, DOC)
    fn_ref1 = next(r for r in doc_fn.iter(W + "footnoteReference") if r.get(W + "id") == "1")
    fn_ref1.getparent().remove(fn_ref1)
    fn_broken = repack(en_base, tmp_path / "fn1.docx", {DOC: etree.tostring(doc_fn)})

    doc_en = _root(en_base, DOC)
    en_ref1 = next(r for r in doc_en.iter(W + "endnoteReference") if r.get(W + "id") == "1")
    en_ref1.getparent().remove(en_ref1)
    en_broken = repack(en_base, tmp_path / "en1.docx", {DOC: etree.tostring(doc_en)})

    fn_baseline = tmp_path / "fn-baseline.json"
    shutil.copy(fn_broken, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(fn_baseline)).returncode == 0

    shutil.copy(en_broken, target)
    en_res = run_cli("check", str(target), "--no-config", "--baseline", str(fn_baseline), "--json")
    assert en_res.returncode == 1, en_res.stdout + en_res.stderr
    [en_entry] = json.loads(en_res.stdout)["files"]
    assert [f["code"] for f in en_entry["findings"]] == ["END002"]


def test_baseline_file_contains_no_document_text_secrets(base_docx, tmp_path):
    """Baseline hashes item identities and never leaks style, comment, bookmark or rel text."""
    secret_style = "SecretStyleNameAlpha"
    secret_parent = "SecretMissingParentBeta"
    secret_comment = "CONFIDENTIAL_COMMENT_BODY_999"
    secret_bookmark = "SecretBookmarkNameOmega"
    secret_rel_id = "rIdSecretRelGamma"
    secret_target = "secret-target-delta.xml"
    secret_bad_id = "SecretBadNoteIdXYZ"

    # Build source with a secret bookmark and secret comment text.
    src_doc = _root(base_docx, DOC)
    p0 = src_doc.find(f"{W}body/{W}p")
    p0.insert(0, etree.Element(W + "bookmarkStart", {W + "id": "900", W + "name": secret_bookmark}))
    p0.append(etree.Element(W + "bookmarkEnd", {W + "id": "900"}))
    src_comments = _root(base_docx, COMMENTS)
    next(src_comments.find(f"{W}comment[@{W}id='1']").iter(W + "t")).text = secret_comment
    source = repack(base_docx, tmp_path / "source.docx", {
        DOC: etree.tostring(src_doc),
        COMMENTS: etree.tostring(src_comments),
    })

    # Edited: drop secret bookmark (FID015), drop secret comment text (FID004),
    # add broken style (STY002), broken rel (REL002), and invalid footnote id (FTN002).
    ed_comments = _root(source, COMMENTS)
    next(ed_comments.find(f"{W}comment[@{W}id='1']").iter(W + "t")).text = "Altered."
    ed_styles = _root(source, STYLES)
    st = etree.SubElement(ed_styles, W + "style", {W + "type": "paragraph", W + "styleId": secret_style})
    etree.SubElement(st, W + "name", {W + "val": secret_style})
    etree.SubElement(st, W + "basedOn", {W + "val": secret_parent})
    ed_rels = _root(source, RELS)
    etree.SubElement(ed_rels, REL + "Relationship", {
        "Id": secret_rel_id,
        "Type": CUSTOM_XML_REL_TYPE,
        "Target": secret_target,
    })
    ed_notes = _root(source, FOOTNOTES)
    ed_notes.append(_note_elem("footnote", secret_bad_id, text=" Secret note body."))
    edited = repack(base_docx, tmp_path / "edited.docx", {
        COMMENTS: etree.tostring(ed_comments),
        STYLES: etree.tostring(ed_styles),
        RELS: etree.tostring(ed_rels),
        FOOTNOTES: etree.tostring(ed_notes),
    })

    baseline_path = tmp_path / "baseline.json"
    res = run_cli(
        "check", str(edited), "--against", str(source), "--no-config",
        "--fail-on", "warn", "--write-baseline", str(baseline_path),
    )
    assert res.returncode == 0, res.stdout + res.stderr

    raw_baseline = baseline_path.read_text(encoding="utf-8")
    data = json.loads(raw_baseline)
    assert data["version"] == 4
    assert data["findings"]

    for secret in (
        secret_style, secret_parent, secret_comment, secret_bookmark,
        secret_rel_id, secret_target, secret_bad_id,
    ):
        assert secret not in raw_baseline, f"document secret {secret!r} leaked into baseline"

    assert any("item-sha256=" in key for key in data["findings"])


def test_fingerprint_item_key_order_path_separators_and_message_invariance(monkeypatch):
    from ooxml_integrity import policy as policy_mod

    # Nested dict keys sort at every level; message text is ignored.
    f_ab = Finding(
        "STY002", WARN, "first wording", part=STYLES,
        extra={"item": {"outer": {"z": 1, "a": 2}, "list": [{"b": True, "a": False}]}},
    )
    f_ba = Finding(
        "STY002", WARN, "completely different wording", part=STYLES,
        extra={"item": {"list": [{"a": False, "b": True}], "outer": {"a": 2, "z": 1}}},
    )
    f_other = Finding(
        "STY002", WARN, "first wording", part=STYLES,
        extra={"item": {"outer": {"z": 1, "a": 3}, "list": [{"b": True, "a": False}]}},
    )

    sep_path = os.sep.join(("dir", "sub", "contract.docx"))
    fp_ab = fingerprint("dir/sub/contract.docx", f_ab)
    fp_ba = fingerprint(sep_path, f_ba)
    fp_other = fingerprint("dir/sub/contract.docx", f_other)

    assert "item-sha256=" in fp_ab
    assert fp_ab == fp_ba
    assert fp_ab != fp_other

    # When os.sep is Windows backslash, backslashes normalize to forward slashes.
    monkeypatch.setattr(policy_mod.os, "sep", "\\")
    assert fingerprint("dir\\sub\\contract.docx", f_ab) == fp_ab

    # Any JSON-serializable item value is accepted and hashed distinctly.
    json_items = ["1", 1, ["1"], {"id": "1"}, True]
    fps = [
        fingerprint("contract.docx", Finding("FTN002", ERROR, "m", part=FOOTNOTES, extra={"item": v}))
        for v in json_items
    ]
    assert all("item-sha256=" in fp for fp in fps)
    assert len(set(fps)) == len(json_items)

    # item-sha256 is added for any non-FID rule even when `where` is non-empty.
    w1 = Finding("FTN001", ERROR, "m", where="/w:document/w:body/w:p[1]", extra={"item": {"id": "1"}})
    w2 = Finding("FTN001", ERROR, "m", where="/w:document/w:body/w:p[1]", extra={"item": {"id": "2"}})
    fp_w1 = fingerprint("contract.docx", w1)
    fp_w2 = fingerprint("contract.docx", w2)
    assert "item-sha256=" in fp_w1 and "item-sha256=" in fp_w2
    assert fp_w1 != fp_w2

    # Existing FID discriminators take precedence and do not add item-sha256.
    fid_a = Finding("FID001", ERROR, "lost 1", extra={"tag": "commentReference", "item": {"id": "1"}})
    fid_b = Finding("FID001", ERROR, "lost 1", extra={"tag": "footnoteReference"})
    fp_fid_a = fingerprint("contract.docx", fid_a)
    assert "item-sha256=" not in fp_fid_a
    assert fp_fid_a != fingerprint("contract.docx", fid_b)

    body_a = Finding("FID004", ERROR, "missing A", part=COMMENTS, extra={"body": "Secret A"})
    body_b = Finding("FID004", ERROR, "missing B", part=COMMENTS, extra={"body": "Secret B"})
    assert fingerprint("contract.docx", body_a) != fingerprint("contract.docx", body_b)
    assert "Secret A" not in fingerprint("contract.docx", body_a)


def test_item_granularity_for_notes_comments_styles_and_relationships(base_docx, tmp_path):
    target = tmp_path / "doc.docx"

    # 1. FTN002 / END002: canonical decimal ID — unreferenced "1" and "01" share one identity.
    doc_no_ref1 = _root(base_docx, DOC)
    r1 = next(r for r in doc_no_ref1.iter(W + "footnoteReference") if r.get(W + "id") == "1")
    r1.getparent().remove(r1)
    fn_1 = repack(base_docx, tmp_path / "fn-1.docx", {DOC: etree.tostring(doc_no_ref1)})
    notes_01 = _root(fn_1, FOOTNOTES)
    notes_01.find(f"{W}footnote[@{W}id='1']").set(W + "id", "01")
    fn_01 = repack(fn_1, tmp_path / "fn-01.docx", {FOOTNOTES: etree.tostring(notes_01)})

    fn_bl = tmp_path / "fn-bl.json"
    shutil.copy(fn_1, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(fn_bl)).returncode == 0
    shutil.copy(fn_01, target)
    res_01 = run_cli("check", str(target), "--no-config", "--baseline", str(fn_bl), "--json")
    assert res_01.returncode == 0, res_01.stdout + res_01.stderr
    assert json.loads(res_01.stdout)["files"][0]["findings"] == []

    # 2. CMT007: item is comment id — same id=1 with repeated start vs repeated end shares identity.
    doc_dup_start = _root(base_docx, DOC)
    s1 = next(e for e in doc_dup_start.iter(W + "commentRangeStart") if e.get(W + "id") == "1")
    s1.getparent().insert(s1.getparent().index(s1) + 1, etree.Element(W + "commentRangeStart", {W + "id": "1"}))
    cmt_start = repack(base_docx, tmp_path / "cmt-start.docx", {DOC: etree.tostring(doc_dup_start)})

    doc_dup_end = _root(base_docx, DOC)
    e1 = next(e for e in doc_dup_end.iter(W + "commentRangeEnd") if e.get(W + "id") == "1")
    e1.getparent().insert(e1.getparent().index(e1) + 1, etree.Element(W + "commentRangeEnd", {W + "id": "1"}))
    cmt_end = repack(base_docx, tmp_path / "cmt-end.docx", {DOC: etree.tostring(doc_dup_end)})

    cmt_bl = tmp_path / "cmt-bl.json"
    shutil.copy(cmt_start, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(cmt_bl)).returncode == 0
    shutil.copy(cmt_end, target)
    res_cmt = run_cli("check", str(target), "--no-config", "--baseline", str(cmt_bl), "--json")
    assert res_cmt.returncode == 0, res_cmt.stdout + res_cmt.stderr
    assert json.loads(res_cmt.stdout)["files"][0]["findings"] == []

    # 3. STY002: styleId + attribute (basedOn vs next/link).
    #    Same styleId + same attribute (basedOn) with another missing target -> SAME item.
    st_a = _root(base_docx, STYLES)
    st_a.find(f"{W}style[@{W}styleId='Heading1']").find(W + "basedOn").set(W + "val", "MissingA")
    sty_basedon_a = repack(base_docx, tmp_path / "sty-a.docx", {STYLES: etree.tostring(st_a)})

    st_b = _root(base_docx, STYLES)
    st_b.find(f"{W}style[@{W}styleId='Heading1']").find(W + "basedOn").set(W + "val", "MissingB")
    sty_basedon_b = repack(base_docx, tmp_path / "sty-b.docx", {STYLES: etree.tostring(st_b)})

    st_next = _root(base_docx, STYLES)
    st_next.find(f"{W}style[@{W}styleId='Heading1']").find(W + "next").set(W + "val", "MissingNext")
    sty_next = repack(base_docx, tmp_path / "sty-next.docx", {STYLES: etree.tostring(st_next)})

    sty_allowance = make_baseline({"doc.docx": check(sty_basedon_a)})["findings"]
    kept_same_attr, supp_same_attr = apply_baseline("doc.docx", check(sty_basedon_b), sty_allowance)
    assert [f for f in kept_same_attr if f.code == "STY002"] == []
    assert len([f for f, _ in supp_same_attr if f.code == "STY002"]) == 1

    kept_diff_attr, supp_diff_attr = apply_baseline("doc.docx", check(sty_next), sty_allowance)
    assert [f.code for f in kept_diff_attr if f.code == "STY002"] == ["STY002"]
    assert [f for f, _ in supp_diff_attr if f.code == "STY002"] == []

    # 4. REL002: unique Id ignores Target change; missing Id or duplicate Id includes Target.
    def _rel_doc(dst: Path, entries: list[dict[str, str]]) -> Path:
        rels = _root(base_docx, RELS)
        for attrs in entries:
            etree.SubElement(rels, REL + "Relationship", attrs)
        return repack(base_docx, dst, {RELS: etree.tostring(rels)})

    rel_u1 = _rel_doc(tmp_path / "rel-u1.docx", [
        {"Id": "rIdMiss", "Type": CUSTOM_XML_REL_TYPE, "Target": "a.xml"},
    ])
    rel_u2 = _rel_doc(tmp_path / "rel-u2.docx", [
        {"Id": "rIdMiss", "Type": CUSTOM_XML_REL_TYPE, "Target": "b.xml"},
    ])
    u_allowance = make_baseline({"doc.docx": check(rel_u1)})["findings"]
    kept_u, supp_u = apply_baseline("doc.docx", check(rel_u2), u_allowance)
    assert [f for f in kept_u if f.code == "REL002"] == []
    assert len([f for f, _ in supp_u if f.code == "REL002"]) == 1

    # Missing Id: Target distinguishes items.
    rel_m1 = _rel_doc(tmp_path / "rel-m1.docx", [
        {"Type": CUSTOM_XML_REL_TYPE, "Target": "missing-a.xml"},
    ])
    rel_m2 = _rel_doc(tmp_path / "rel-m2.docx", [
        {"Type": CUSTOM_XML_REL_TYPE, "Target": "missing-b.xml"},
    ])
    m_allowance = make_baseline({"doc.docx": check(rel_m1)})["findings"]
    kept_m_same, _ = apply_baseline("doc.docx", check(rel_m1), m_allowance)
    assert [f for f in kept_m_same if f.code == "REL002"] == []
    kept_m_diff, _ = apply_baseline("doc.docx", check(rel_m2), m_allowance)
    assert [f.code for f in kept_m_diff if f.code == "REL002"] == ["REL002"]

    # Duplicate Id: Target distinguishes items.
    rel_d1 = _rel_doc(tmp_path / "rel-d1.docx", [
        {"Id": "rIdDup", "Type": CUSTOM_XML_REL_TYPE, "Target": "missing-a.xml"},
        {"Id": "rIdDup", "Type": HYPERLINK_REL_TYPE, "Target": "https://example.org/ok", "TargetMode": "External"},
    ])
    rel_d2 = _rel_doc(tmp_path / "rel-d2.docx", [
        {"Id": "rIdDup", "Type": CUSTOM_XML_REL_TYPE, "Target": "missing-b.xml"},
        {"Id": "rIdDup", "Type": HYPERLINK_REL_TYPE, "Target": "https://example.org/ok", "TargetMode": "External"},
    ])
    d_allowance = make_baseline({"doc.docx": check(rel_d1)})["findings"]
    kept_d_same, _ = apply_baseline("doc.docx", check(rel_d1), d_allowance)
    assert [f for f in kept_d_same if f.code == "REL002"] == []
    kept_d_diff, _ = apply_baseline("doc.docx", check(rel_d2), d_allowance)
    assert [f.code for f in kept_d_diff if f.code == "REL002"] == ["REL002"]


def _has_key(obj, key: str) -> bool:
    if isinstance(obj, dict):
        if key in obj:
            return True
        return any(_has_key(v, key) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_key(v, key) for v in obj)
    return False


def test_internal_item_key_is_never_exposed_in_cli_json_as_dict_or_sarif(base_docx, tmp_path):
    """FTN002, CMT005 and REV001 reports must not expose `item` at any nesting level."""
    doc = _root(base_docx, DOC)
    # Trigger FTN002 (remove footnoteReference id=1).
    fn1 = next(r for r in doc.iter(W + "footnoteReference") if r.get(W + "id") == "1")
    fn1.getparent().remove(fn1)
    # Trigger CMT005 (remove all anchors for comment id=1).
    for tag in ("commentRangeStart", "commentRangeEnd", "commentReference"):
        for el in list(doc.iter(W + tag)):
            if el.get(W + "id") == "1":
                el.getparent().remove(el)
    # Trigger REV001 (duplicate revision id 101).
    del102 = next(e for e in doc.iter(W + "del") if e.get(W + "id") == "102")
    del102.set(W + "id", "101")

    damaged = repack(base_docx, tmp_path / "three-defects.docx", {DOC: etree.tostring(doc)})
    findings = check(damaged)
    assert {"FTN002", "CMT005", "REV001"} <= {f.code for f in findings}

    # 1. Finding.as_dict()
    for finding in findings:
        assert not _has_key(finding.as_dict(), "item"), f"item leaked in as_dict(): {finding.as_dict()}"

    # 2. SARIF output
    sarif = build_sarif({"three-defects.docx": findings})
    assert not _has_key(sarif, "item"), "item leaked in SARIF output"

    # 3. CLI JSON output (unsuppressed)
    cli_res = run_cli("check", str(damaged), "--no-config", "--json")
    assert cli_res.returncode == 1, cli_res.stdout + cli_res.stderr
    cli_report = json.loads(cli_res.stdout)
    assert {"FTN002", "CMT005", "REV001"} <= {
        f["code"] for f in cli_report["files"][0]["findings"]
    }
    assert not _has_key(cli_report, "item"), f"item leaked in CLI JSON: {cli_res.stdout}"

    # 4. CLI JSON output (suppressed via baseline)
    bl = tmp_path / "bl.json"
    assert run_cli("check", str(damaged), "--no-config", "--write-baseline", str(bl)).returncode == 0
    supp_res = run_cli("check", str(damaged), "--no-config", "--baseline", str(bl), "--json")
    assert supp_res.returncode == 0, supp_res.stdout + supp_res.stderr
    supp_report = json.loads(supp_res.stdout)
    assert supp_report["files"][0]["findings"] == []
    assert len(supp_report["files"][0]["suppressed"]) >= 3
    assert not _has_key(supp_report, "item"), f"item leaked in suppressed CLI JSON: {supp_res.stdout}"


def test_rel001_same_element_attributes_and_identical_xpath_across_parts(base_docx, tmp_path):
    """REL001 distinguishes attribute + rid on one element and part + where across parts."""
    r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    target = tmp_path / "contract.docx"

    def _blip_doc(dst: Path, *, embed: str, link: str | None = None) -> Path:
        doc = _root(base_docx, DOC)
        blip = doc.find(f".//{a_ns}blip")
        blip.set(r_ns + "embed", embed)
        if link is not None:
            blip.set(r_ns + "link", link)
        return repack(base_docx, dst, {DOC: etree.tostring(doc)})

    # 1a. Two different dangling rids on the same <a:blip> (r:embed vs r:link).
    embed_bad = _blip_doc(tmp_path / "embed-bad.docx", embed="rIdMissingEmbed")
    link_bad = _blip_doc(tmp_path / "link-bad.docx", embed="rId7", link="rIdMissingLink")
    bl_same_el = tmp_path / "bl-same-el.json"

    shutil.copy(embed_bad, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(bl_same_el)).returncode == 0
    # Control: exact same broken r:embed stays clean.
    assert run_cli("check", str(target), "--no-config", "--baseline", str(bl_same_el)).returncode == 0
    # Fix r:embed and break r:link on the same element -> must report REL001 (exit 1).
    shutil.copy(link_bad, target)
    res_link = run_cli("check", str(target), "--no-config", "--baseline", str(bl_same_el), "--json")
    assert res_link.returncode == 1, res_link.stdout + res_link.stderr
    assert [f["code"] for f in json.loads(res_link.stdout)["files"][0]["findings"]] == ["REL001"]

    # 1b. Exact same dangling rid on two different attributes of the same <a:blip>.
    embed_same_rid = _blip_doc(tmp_path / "embed-same-rid.docx", embed="rIdSameBad")
    link_same_rid = _blip_doc(tmp_path / "link-same-rid.docx", embed="rId7", link="rIdSameBad")
    both_same_rid = _blip_doc(tmp_path / "both-same-rid.docx", embed="rIdSameBad", link="rIdSameBad")

    both_rel001 = [f for f in check(both_same_rid) if f.code == "REL001"]
    assert len(both_rel001) == 2
    assert len({fingerprint("contract.docx", f) for f in both_rel001}) == 2

    bl_same_rid = tmp_path / "bl-same-rid.json"
    shutil.copy(embed_same_rid, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(bl_same_rid)).returncode == 0
    shutil.copy(link_same_rid, target)
    res_attr = run_cli("check", str(target), "--no-config", "--baseline", str(bl_same_rid), "--json")
    assert res_attr.returncode == 1, res_attr.stdout + res_attr.stderr
    assert [f["code"] for f in json.loads(res_attr.stdout)["files"][0]["findings"]] == ["REL001"]

    # 2. Identical XPath /w:hdr/w:p/w:hyperlink and identical r:id across three header parts.
    hdr_rel_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header"
    hdr_ct = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"

    def _three_headers(dst: Path, broken_headers: tuple[int, ...]) -> Path:
        edits = {}
        rels = _root(base_docx, RELS)
        types = _root(base_docx, TYPES)
        ct_ns = types.tag.rpartition("}")[0] + "}"
        for idx in (1, 2, 3):
            part_name = f"word/header{idx}.xml"
            hdr = _root(base_docx, HEADER)
            if idx in broken_headers:
                etree.SubElement(hdr.find(W + "p"), W + "hyperlink", {r_ns + "id": "rIdSameHdrBad"})
            edits[part_name] = etree.tostring(hdr)
            if idx > 1:
                etree.SubElement(rels, REL + "Relationship", {
                    "Id": f"rIdExtraHdr{idx}",
                    "Type": hdr_rel_type,
                    "Target": f"header{idx}.xml",
                })
                etree.SubElement(types, ct_ns + "Override", {
                    "PartName": "/" + part_name,
                    "ContentType": hdr_ct,
                })
        edits[RELS] = etree.tostring(rels)
        edits[TYPES] = etree.tostring(types)
        return repack(base_docx, dst, edits)

    h1_bad = _three_headers(tmp_path / "h1-bad.docx", (1,))
    h2_bad = _three_headers(tmp_path / "h2-bad.docx", (2,))
    h3_bad = _three_headers(tmp_path / "h3-bad.docx", (3,))
    all3_bad = _three_headers(tmp_path / "all3-bad.docx", (1, 2, 3))

    all3_rel001 = [f for f in check(all3_bad) if f.code == "REL001"]
    assert len(all3_rel001) == 3
    assert len({f.where for f in all3_rel001}) == 1  # identical XPath in all 3 parts
    assert len({fingerprint("contract.docx", f) for f in all3_rel001}) == 3

    bl_hdr = tmp_path / "bl-hdr.json"
    shutil.copy(h1_bad, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(bl_hdr)).returncode == 0
    # Control: header1 still broken passes.
    assert run_cli("check", str(target), "--no-config", "--baseline", str(bl_hdr)).returncode == 0
    # Fixing header1 and breaking header2 or header3 fails (exit 1).
    for other_hdr, expected_part in ((h2_bad, "word/header2.xml"), (h3_bad, "word/header3.xml")):
        shutil.copy(other_hdr, target)
        res_h = run_cli("check", str(target), "--no-config", "--baseline", str(bl_hdr), "--json")
        assert res_h.returncode == 1, res_h.stdout + res_h.stderr
        rel_findings = [f for f in json.loads(res_h.stdout)["files"][0]["findings"] if f["code"] == "REL001"]
        assert [(f["code"], f["part"]) for f in rel_findings] == [("REL001", expected_part)]


def test_fingerprint_escaping_prevents_separator_collisions():
    """Crafted part/where/file strings with ::, boundary colons and %3A must stay injective."""
    cases = [
        (
            ("doc.docx", Finding("REL001", ERROR, "m", part="word/a::b.xml", where="c")),
            ("doc.docx", Finding("REL001", ERROR, "m", part="word/a", where="b.xml::c")),
        ),
        (
            ("doc.docx", Finding("REL001", ERROR, "m", part="word/a.xml", where="x::y")),
            ("doc.docx", Finding("REL001", ERROR, "m", part="word/a.xml::where=x", where="y")),
        ),
        (
            ("doc.docx", Finding("REL001", ERROR, "m", part="a:", where=":b")),
            ("doc.docx", Finding("REL001", ERROR, "m", part="a", where="::b")),
        ),
        (
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a::b")),
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a%3A%3Ab")),
        ),
        (
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a:")),
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a%3A")),
        ),
        (
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a:b")),
            ("doc.docx", Finding("PKG005", ERROR, "m", part="a%3Ab")),
        ),
        (
            ("dir::x.docx", Finding("REL001", ERROR, "m", part="p")),
            ("dir", Finding("x.docx", ERROR, "m", part="REL001::p")),
        ),
        (
            ("doc.docx", Finding("FID001", ERROR, "m", part="word/a.xml", where="tag=x")),
            ("doc.docx", Finding("FID001", ERROR, "m", part="word/a.xml", extra={"tag": "x"})),
        ),
    ]
    for (file_a, find_a), (file_b, find_b) in cases:
        fp_a = fingerprint(file_a, find_a)
        fp_b = fingerprint(file_b, find_b)
        assert fp_a != fp_b, f"fingerprint collision: {fp_a!r} for {find_a} vs {find_b}"


def test_ppt006_and_ppt007_distinguish_items_at_same_location(tmp_path):
    """PPT006 distinguishes overlapping neighbor; PPT007 distinguishes missing font family."""
    from pptx import Presentation
    from pptx.util import Inches
    from ooxml_integrity.pptx_checks import check_font_availability, check_overlap
    from ooxml_integrity.pptx_layout import read_deck

    def _deck(dst: Path, *, overlap_left: bool, overlap_right: bool) -> Path:
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        c = slide.shapes.add_textbox(Inches(3), Inches(2), Inches(3), Inches(1.5))
        c.name = "CenterBox"
        c.text_frame.text = "Center"
        left_x = Inches(2) if overlap_left else Inches(0.2)
        l_box = slide.shapes.add_textbox(left_x, Inches(2), Inches(2), Inches(1.5))
        l_box.name = "LeftBox"
        l_box.text_frame.text = "Left"
        right_x = Inches(5) if overlap_right else Inches(7.2)
        r_box = slide.shapes.add_textbox(right_x, Inches(2), Inches(2), Inches(1.5))
        r_box.name = "RightBox"
        r_box.text_frame.text = "Right"
        prs.save(dst)
        return dst

    deck_left = _deck(tmp_path / "ov-left.pptx", overlap_left=True, overlap_right=False)
    deck_right = _deck(tmp_path / "ov-right.pptx", overlap_left=False, overlap_right=True)
    deck_both = _deck(tmp_path / "ov-both.pptx", overlap_left=True, overlap_right=True)

    ov_left = check_overlap(read_deck(deck_left))
    ov_right = check_overlap(read_deck(deck_right))
    ov_both = check_overlap(read_deck(deck_both))
    assert len(ov_left) == 1 and len(ov_right) == 1 and len(ov_both) == 2
    assert len({f.where for f in ov_both}) == 1  # both anchored at slide1/CenterBox
    assert len({fingerprint("deck.pptx", f) for f in ov_both}) == 2

    allowance = make_baseline({"deck.pptx": ov_left})["findings"]
    assert apply_baseline("deck.pptx", ov_left, allowance)[0] == []
    kept_right, supp_right = apply_baseline("deck.pptx", ov_right, allowance)
    assert [f.code for f in kept_right] == ["PPT006"] and supp_right == []

    # PPT007: two unavailable fonts at the same location (one shape, and two shapes).
    def _font_deck(dst: Path, fonts: tuple[str, ...], shapes_per_font: int) -> Path:
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        for s_idx in range(shapes_per_font):
            tb = slide.shapes.add_textbox(Inches(1), Inches(1 + s_idx * 2), Inches(4), Inches(1))
            tb.name = f"FontBox{s_idx + 1}"
            p = tb.text_frame.paragraphs[0]
            for fam in fonts:
                run = p.add_run()
                run.text = f"Text in {fam} "
                run.font.name = fam
        prs.save(dst)
        return dst

    for shapes_per_font in (1, 2):
        f_a = check_font_availability(read_deck(
            _font_deck(tmp_path / f"f-a-{shapes_per_font}.pptx", ("NoSuchFontAlpha",), shapes_per_font),
        ))
        f_b = check_font_availability(read_deck(
            _font_deck(tmp_path / f"f-b-{shapes_per_font}.pptx", ("NoSuchFontBeta",), shapes_per_font),
        ))
        f_ab = check_font_availability(read_deck(
            _font_deck(
                tmp_path / f"f-ab-{shapes_per_font}.pptx",
                ("NoSuchFontAlpha", "NoSuchFontBeta"),
                shapes_per_font,
            ),
        ))
        if len(f_ab) != 2:
            pytest.skip("font resolution unavailable in current environment")
        assert len({f.where for f in f_ab}) == 1
        assert len({fingerprint("deck.pptx", f) for f in f_ab}) == 2
        f_allow = make_baseline({"deck.pptx": f_a})["findings"]
        assert apply_baseline("deck.pptx", f_a, f_allow)[0] == []
        kept_fb, supp_fb = apply_baseline("deck.pptx", f_b, f_allow)
        assert [f.code for f in kept_fb] == ["PPT007"] and supp_fb == []


def test_baseline_version_4_and_rejection_of_v3_v2_v1_garbage_and_bad_counts(base_docx, tmp_path):
    assert BASELINE_VERSION == 4
    built = make_baseline({"doc.docx": [Finding("FTN002", ERROR, "m", part=FOOTNOTES, extra={"item": "1"})]})
    assert built["version"] == 4

    # Earlier versions rejected with exit 2 and actionable regeneration message.
    for old_version in (3, 2, 1):
        p = tmp_path / f"v{old_version}.json"
        p.write_text(json.dumps({"version": old_version, "findings": {}}), encoding="utf-8")
        with pytest.raises(ConfigError) as exc:
            read_baseline(p)
        assert "--write-baseline" in str(exc.value)
        cli = run_cli("check", str(base_docx), "--no-config", "--baseline", str(p))
        assert cli.returncode == 2
        assert "--write-baseline" in cli.stderr

    # Garbage version values rejected.
    for idx, bad_version in enumerate((None, "4", True, False, 0, 5, 4.0, [], {})):
        p = tmp_path / f"bad-ver-{idx}.json"
        payload = {"findings": {}} if bad_version is None else {"version": bad_version, "findings": {}}
        p.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ConfigError):
            read_baseline(p)
        cli = run_cli("check", str(base_docx), "--no-config", "--baseline", str(p))
        assert cli.returncode == 2

    # Version 4 with non-integer or negative counts rejected.
    for idx, bad_count in enumerate(("1", 1.5, True, False, -1, None, [])):
        p = tmp_path / f"bad-count-{idx}.json"
        p.write_text(json.dumps({"version": 4, "findings": {"k": bad_count}}), encoding="utf-8")
        with pytest.raises(ConfigError):
            read_baseline(p)
        cli = run_cli("check", str(base_docx), "--no-config", "--baseline", str(p))
        assert cli.returncode == 2


def test_findings_with_where_still_baseline_by_location(base_docx, root, tmp_path):
    # 1. FTN001 (carries XPath in `where`): baselining one dangling ref suppresses it,
    #    while adding a second dangling ref at another location is reported.
    notes = _root(base_docx, FOOTNOTES)
    notes.remove(notes.find(f"{W}footnote[@{W}id='1']"))
    one_dangling = repack(base_docx, tmp_path / "ftn1.docx", {FOOTNOTES: etree.tostring(notes)})

    notes_two = _root(one_dangling, FOOTNOTES)
    notes_two.remove(notes_two.find(f"{W}footnote[@{W}id='2']"))
    two_dangling = repack(one_dangling, tmp_path / "ftn2.docx", {FOOTNOTES: etree.tostring(notes_two)})

    target = tmp_path / "doc.docx"
    baseline_path = tmp_path / "ftn-where-baseline.json"
    shutil.copy(one_dangling, target)
    assert run_cli("check", str(target), "--no-config", "--write-baseline", str(baseline_path)).returncode == 0

    ctrl = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path))
    assert ctrl.returncode == 0, ctrl.stdout + ctrl.stderr

    shutil.copy(two_dangling, target)
    extra = run_cli("check", str(target), "--no-config", "--baseline", str(baseline_path), "--json")
    assert extra.returncode == 1, extra.stdout + extra.stderr
    [entry] = json.loads(extra.stdout)["files"]
    assert [f["code"] for f in entry["findings"]] == ["FTN001"]

    # 2. PPTX findings (carry slide/shape in `where`): baselining one shape suppresses
    #    that shape regardless of measurement wording, while another shape is reported.
    ppt_a = Finding("PPT001", ERROR, "text needs 118pt in a 48pt box", where="slide1/Title 1")
    ppt_a_shifted = Finding("PPT001", ERROR, "text needs 121pt in a 48pt box", where="slide1/Title 1")
    ppt_b = Finding("PPT001", ERROR, "text needs 90pt in a 48pt box", where="slide1/Title 2")
    ppt_allowance = make_baseline({"deck.pptx": [ppt_a]})["findings"]
    assert "item-sha256=" not in next(iter(ppt_allowance))
    kept_same, suppressed_same = apply_baseline("deck.pptx", [ppt_a_shifted], ppt_allowance)
    assert kept_same == [] and len(suppressed_same) == 1
    kept_other, suppressed_other = apply_baseline("deck.pptx", [ppt_b], ppt_allowance)
    assert [f.where for f in kept_other] == ["slide1/Title 2"] and suppressed_other == []

    # Real deck via CLI: every baselinable PPT* finding is suppressed by --write-baseline.
    deck = root / "corpus" / "deck.pptx"
    if deck.exists():
        ppt_target = tmp_path / "deck.pptx"
        ppt_baseline = tmp_path / "ppt-baseline.json"
        shutil.copy(deck, ppt_target)
        assert run_cli(
            "check", str(ppt_target), "--no-config", "--write-baseline", str(ppt_baseline),
        ).returncode == 0
        ppt_res = run_cli(
            "check", str(ppt_target), "--no-config", "--baseline", str(ppt_baseline), "--json",
        )
        [ppt_entry] = json.loads(ppt_res.stdout)["files"]
        remaining_ppt = [
            f for f in ppt_entry["findings"]
            if f["code"].startswith("PPT") and f["code"] != "PPT000"
        ]
        assert remaining_ppt == []
        assert any(f["code"].startswith("PPT") for f in ppt_entry["suppressed"])
