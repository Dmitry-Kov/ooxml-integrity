"""A recorded finding must not hide a new loss or a defect on another item."""
from __future__ import annotations

import hashlib
import json

import pytest
from conftest import needs_evidence, read_part, repack, run_cli
from lxml import etree
from test_related_endnotes import endnotes_docx as endnotes_docx

from ooxml_integrity import ERROR, WARN, Expectation, Finding, check
from ooxml_integrity.comments import W
from ooxml_integrity.fonts import ResolvedFace
from ooxml_integrity.inspector import NS
from ooxml_integrity.policy import (
    BASELINE_VERSION,
    ConfigError,
    Policy,
    apply_baseline,
    fingerprint,
    make_baseline,
    read_baseline,
)
from ooxml_integrity.pptx_checks import check_font_availability, check_overlap
from ooxml_integrity.pptx_layout import Deck, Paragraph, Run, Shape
from ooxml_integrity.xmlutil import fromstring


def _count_loss(tag: str, *, before: int = 2, after: int = 1) -> Finding:
    return Finding(
        "FID001",
        ERROR,
        f"{tag}: {before} -> {after}",
        extra={"tag": tag, "before": before, "after": after},
    )


def _body_loss(body: str, *, code: str = "FID004") -> Finding:
    return Finding(
        code,
        ERROR,
        "a source body was lost",
        part="word/comments.xml",
        extra={"body": body, "author": "Reviewer", "lost": 1,
               "in_source": 1},
    )


def test_baseline_distinguishes_constructs_with_the_same_fid001_code():
    old = _count_loss("commentReference")
    new = _count_loss("ins")
    baseline = make_baseline({"edited.docx": [old]})
    allowance = dict(baseline["findings"])

    kept, dropped = apply_baseline("edited.docx", [new], allowance)

    assert kept == [new]
    assert dropped == []
    assert fingerprint("edited.docx", old) != fingerprint("edited.docx", new)


@pytest.mark.parametrize("code", ["FID001", "FID002"])
def test_count_fingerprint_uses_tag_but_not_volatile_counts(code):
    before = Finding(
        code, ERROR, "old measurement",
        extra={"tag": "commentReference", "before": 2, "after": 1},
    )
    after = Finding(
        code, ERROR, "new measurement",
        extra={"tag": "commentReference", "before": 200, "after": 199},
    )

    assert fingerprint("edited.docx", before) == fingerprint("edited.docx", after)


def test_baseline_distinguishes_lost_bodies_without_leaking_them():
    body_a = "Board approval required before the confidential acquisition."
    body_b = "Confirm the termination fee against the signed schedule."
    old = _body_loss(body_a)
    new = _body_loss(body_b)
    baseline = make_baseline({"edited.docx": [old]})
    allowance = dict(baseline["findings"])

    kept, dropped = apply_baseline("edited.docx", [new], allowance)

    assert kept == [new]
    assert dropped == []
    serialized = json.dumps(baseline)
    assert body_a not in serialized
    assert hashlib.sha256(body_a.encode()).hexdigest() in serialized


@pytest.mark.parametrize("code", ["FID004", "FID005", "FID006"])
def test_body_fingerprint_is_stable_across_message_and_metadata_changes(code):
    body = "The body identity remains the same."
    old = _body_loss(body, code=code)
    changed = Finding(
        code,
        ERROR,
        "measurement and wording changed",
        part=old.part,
        extra={"body": body, "author": "Another display name", "lost": 7,
               "in_source": 20},
    )

    assert fingerprint("edited.docx", old) == fingerprint("edited.docx", changed)


def test_story_body_fingerprint_includes_kind_and_variant_without_plaintext():
    body = "Confidential acquisition code name"
    header = Finding(
        "FID007", ERROR, "lost header",
        extra={"story_kind": "header", "variant": "default", "body": body},
    )
    footer = Finding(
        "FID007", ERROR, "lost footer",
        extra={"story_kind": "footer", "variant": "default", "body": body},
    )

    assert fingerprint("edited.docx", header) != fingerprint("edited.docx", footer)
    assert body not in fingerprint("edited.docx", header)
    assert hashlib.sha256(body.encode()).hexdigest() in fingerprint(
        "edited.docx", header,
    )


def test_story_construct_fingerprint_is_stable_across_counts():
    old = Finding(
        "FID008", ERROR, "one lost",
        extra={"story_kind": "header", "variant": "first", "tag": "ins",
               "before": 2, "after": 1},
    )
    changed = Finding(
        "FID008", ERROR, "many lost",
        extra={"story_kind": "header", "variant": "first", "tag": "ins",
               "before": 200, "after": 20},
    )

    assert fingerprint("edited.docx", old) == fingerprint("edited.docx", changed)


def test_make_baseline_writes_version_three():
    baseline = make_baseline({"edited.docx": [_count_loss("ins")]})
    assert baseline["version"] == BASELINE_VERSION == 3


@pytest.mark.parametrize("part,where,location", [
    ("word/header1.xml", "", "word/header1.xml"),
    ("", "/w:hdr/w:p", "/w:hdr/w:p"),
    ("word/header1.xml", "/w:hdr/w:p", "word/header1.xml::where=/w:hdr/w:p"),
])
def test_fingerprint_preserves_ordinary_locations(part, where, location):
    finding = Finding("REL001", ERROR, "missing relationship", part=part, where=where)
    assert fingerprint("report.docx", finding) == f"report.docx::REL001::{location}"


@pytest.mark.parametrize("first,second", [
    (("report.docx", "part::where=middle", "end"), ("report.docx", "part", "middle::where=end")),
    (("report.docx", "part", "/w:p"), ("report.docx", "", "part::where=/w:p")),
    (("report.docx", "part:", "/w:p"), ("report.docx", "", "part:::where=/w:p")),
    (("report.docx::REL001::other", "", "/w:p"), ("report.docx", "", "other::REL001::/w:p")),
    (("report.docx", "part::end", ""), ("report.docx", "part%3A%3Aend", "")),
])
def test_delimiters_in_fingerprint_components_cannot_merge_two_findings(first, second):
    def key(file, part, where):
        return fingerprint(file, Finding("REL001", ERROR, "missing relationship", part=part, where=where))

    assert key(*first) != key(*second)


def test_colon_at_the_end_of_one_component_cannot_move_to_the_next():
    standard = Finding("REL001", ERROR, "missing relationship", where="/w:p")
    prefixed = Finding(":REL001", ERROR, "missing relationship", where="/w:p")
    assert fingerprint("report.docx:", standard) != fingerprint("report.docx", prefixed)


def test_item_fingerprint_hashes_canonical_json_without_disclosing_item():
    item = {"styleId": "Privé", "attribute": "next"}
    plain = b'{"attribute":"next","styleId":"Priv\\u00e9"}'
    digest = hashlib.sha256(plain).hexdigest()
    key = f"edited.docx::STY002::word/styles.xml::item-sha256={digest}"
    for order in (item, dict(reversed(list(item.items())))):
        finding = Finding("STY002", WARN, "missing style", part="word/styles.xml",
                          extra={"item": order})
        assert fingerprint("edited.docx", finding) == key
        assert make_baseline({"edited.docx": [finding]})["findings"] == {key: 1}


def test_existing_fidelity_discriminator_takes_precedence_over_item():
    old = _count_loss("ins")
    with_item = Finding(old.code, old.severity, old.message, extra={**old.extra, "item": "unrelated"})
    assert fingerprint("edited.docx", with_item) == fingerprint("edited.docx", old)


def test_item_survives_reporting_and_severity_override_but_is_private():
    finding = Finding("CMT005", WARN, "orphaned comment", part="word/comments.xml",
                      extra={"item": "17", "detail": "public"})
    key = fingerprint("edited.docx", finding)
    assert "item-sha256=" in key
    assert finding.as_dict()["extra"] == {"detail": "public"}
    assert finding.extra == {"item": "17", "detail": "public"}
    assert fingerprint("edited.docx", finding) == key
    assert not Expectation.parse("CMT005:item=17").matches(finding)
    assert Expectation.parse("CMT005:detail=public").matches(finding)

    policy = Policy(severity={"CMT005": "error"})
    [adjusted], dropped = policy.apply("edited.docx", [finding])
    assert dropped == [] and adjusted.severity == ERROR
    assert adjusted.as_dict()["extra"] == {"detail": "public"}
    assert fingerprint("edited.docx", adjusted) == key


@pytest.mark.parametrize("code,tags", [
    ("FTN002", ("footnoteReference",)),
    ("END002", ("endnoteReference",)),
    ("CMT005", ("commentRangeStart", "commentRangeEnd", "commentReference")),
])
def test_cli_baseline_tracks_the_orphaned_item(endnotes_docx, tmp_path, code, tags):
    target = tmp_path / "edited.docx"
    baseline = tmp_path / "baseline.json"
    args = ("check", str(target), "--no-config")

    def orphan(item_id):
        main = fromstring(read_part(endnotes_docx, "word/document.xml").encode())
        for tag in tags:
            element = main.find(f".//{W}{tag}[@{W}id='{item_id}']")
            assert element is not None
            element.getparent().remove(element)
        repack(endnotes_docx, target, {"word/document.xml": etree.tostring(main)})

    orphan("1")
    [first] = check(target)
    written = run_cli(*args, "--write-baseline", str(baseline))
    assert written.returncode == 0, written.stderr
    control = run_cli(*args, "--baseline", str(baseline), "--json")
    assert control.returncode == 0, control.stdout + control.stderr
    [entry] = json.loads(control.stdout)["files"]
    assert entry["findings"] == []
    [hidden] = entry["suppressed"]
    assert (hidden["code"], hidden["suppressed_because"]) == (code, "in baseline")
    assert "id=1" in hidden["message"].split()
    assert "extra" not in hidden

    orphan("2")
    [second] = check(target)
    assert fingerprint(str(target), first) != fingerprint(str(target), second)
    changed = run_cli(*args, "--baseline", str(baseline), "--json")
    assert changed.returncode == 1, changed.stdout + changed.stderr
    [entry] = json.loads(changed.stdout)["files"]
    assert entry["suppressed"] == []
    [finding] = entry["findings"]
    assert (finding["code"], finding["severity"], finding["part"]) == (code, "error", hidden["part"])
    assert "id=2" in finding["message"].split()
    assert "extra" not in finding


@pytest.mark.parametrize("style_id,attribute", [("Heading2", "basedOn"), ("Heading1", "next")])
def test_cli_style_baseline_distinguishes_owner_and_attribute(base_docx, tmp_path, style_id, attribute):
    target = tmp_path / "edited.docx"
    baseline = tmp_path / "baseline.json"
    part = "word/styles.xml"
    args = ("check", str(target), "--no-config", "--fail-on", "info")

    def break_reference(owner, tag):
        styles = fromstring(read_part(base_docx, part).encode())
        reference = styles.find(f"{W}style[@{W}styleId='{owner}']/{W}{tag}")
        assert reference is not None
        reference.set(W + "val", "UndefinedStyle")
        repack(base_docx, target, {part: etree.tostring(styles)})

    break_reference("Heading1", "basedOn")
    written = run_cli(*args, "--write-baseline", str(baseline))
    assert written.returncode == 0, written.stderr
    break_reference(style_id, attribute)
    result = run_cli(*args, "--baseline", str(baseline), "--json")
    assert result.returncode == 1, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    assert entry["suppressed"] == []
    [finding] = entry["findings"]
    assert finding["code"] == "STY002"
    assert f"style {style_id}: {attribute}" in finding["message"]


def _record_one_rel001(target, baseline):
    args = ("check", str(target), "--no-config")
    written = run_cli(*args, "--write-baseline", str(baseline))
    assert written.returncode == 0, written.stderr
    control = run_cli(*args, "--baseline", str(baseline), "--json")
    assert control.returncode == 0, control.stdout + control.stderr
    [entry] = json.loads(control.stdout)["files"]
    assert entry["findings"] == []
    [hidden] = entry["suppressed"]
    assert (hidden["code"], hidden["severity"], hidden["suppressed_because"]) == (
        "REL001", "error", "in baseline")
    return hidden


def _new_rel001(target, baseline):
    changed = run_cli("check", str(target), "--no-config", "--baseline", str(baseline), "--json")
    assert changed.returncode == 1, changed.stdout + changed.stderr
    [entry] = json.loads(changed.stdout)["files"]
    assert entry["suppressed"] == []
    [finding] = entry["findings"]
    assert (finding["code"], finding["severity"]) == ("REL001", "error")
    return finding


@pytest.mark.parametrize("attribute,rid", [("embed", "rMissing"), ("link", "rOther")],
                         ids=["different-attribute", "different-id"])
def test_cli_rel001_baseline_tracks_each_attribute_and_id_on_a_node(base_docx, tmp_path, attribute, rid):
    part = "word/document.xml"
    target = tmp_path / "edited.docx"
    baseline = tmp_path / "baseline.json"

    def break_image_reference(broken_attr, broken_id):
        document = fromstring(read_part(base_docx, part).encode())
        image = document.find(".//a:blip", NS)
        assert image is not None
        relationship = "{" + NS["r"] + "}"
        working_id = image.attrib[relationship + "embed"]
        image.set(relationship + "link", working_id)
        image.set(relationship + broken_attr, broken_id)
        repack(base_docx, target, {part: etree.tostring(document)})

    break_image_reference("link", "rMissing")
    hidden = _record_one_rel001(target, baseline)
    break_image_reference(attribute, rid)
    finding = _new_rel001(target, baseline)
    assert hidden["part"] == finding["part"] == part
    assert hidden["where"] == finding["where"]
    assert "rMissing" in hidden["message"].split()
    assert rid in finding["message"].split()


@needs_evidence
def test_cli_rel001_baseline_scopes_identical_header_references_to_their_part(root, tmp_path):
    source = root / "evidence/docx-beta/sources/multi-section-05.docx"
    target = tmp_path / "edited.docx"
    baseline = tmp_path / "baseline.json"

    def break_header_link(part):
        header = fromstring(read_part(source, part).encode())
        paragraph = header.find(W + "p")
        assert paragraph is not None
        hyperlink = etree.SubElement(paragraph, W + "hyperlink", {"{" + NS["r"] + "}id": "rMissing"})
        etree.SubElement(etree.SubElement(hyperlink, W + "r"), W + "t").text = "Header link"
        repack(source, target, {part: etree.tostring(header)})

    break_header_link("word/header1.xml")
    hidden = _record_one_rel001(target, baseline)
    break_header_link("word/header2.xml")
    finding = _new_rel001(target, baseline)
    assert (hidden["part"], finding["part"]) == ("word/header1.xml", "word/header2.xml")
    assert hidden["where"] == finding["where"]
    assert "rMissing" in hidden["message"].split() and "rMissing" in finding["message"].split()


@pytest.mark.parametrize('key,new_value', [
    ('author', 'Another confidential author'), ('date', '2026-10-02T10:00:00Z'),
    ('source_text_sha256', hashlib.sha256(b'another source').hexdigest()),
    ('additional_text', 'another confidential addition'),
])
def test_insertion_growth_acknowledgement_does_not_hide_a_different_warning(key, new_value):
    extra = {'author': 'Private reviewer', 'date': '2026-10-01T10:00:00Z',
             'source_text_sha256': hashlib.sha256(b'private source').hexdigest(),
             'additional_text': 'private new text', 'additional_characters': 16}
    old = Finding('FID011', WARN, 'old wording', part='word/document.xml', extra=extra)
    new = Finding('FID011', WARN, 'new wording', part=old.part,
                  extra={**extra, key: new_value})
    baseline = make_baseline({'edited.docx': [old]})
    kept, dropped = apply_baseline('edited.docx', [new], dict(baseline['findings']))
    assert kept == [new] and dropped == []
    encoded = json.dumps(baseline)
    assert extra['author'] not in encoded and extra['additional_text'] not in encoded
    same = Finding('FID011', ERROR, 'changed wording/severity', part=old.part, extra=extra)
    assert fingerprint('edited.docx', old) == fingerprint('edited.docx', same)


def test_version_one_baseline_is_rejected_with_regeneration_instruction(tmp_path):
    path = tmp_path / "v1.json"
    path.write_text(json.dumps({"version": 1, "findings": {}}), encoding="utf-8")

    with pytest.raises(ConfigError, match=r"version 1.*--write-baseline"):
        read_baseline(path)


def test_cli_rejects_version_two_with_a_migration_instruction(base_docx, tmp_path):
    path = tmp_path / "v2.json"
    path.write_text(json.dumps({"version": 2, "findings": {}}), encoding="utf-8")
    result = run_cli("check", str(base_docx), "--no-config", "--baseline", str(path))
    assert result.returncode == 2
    assert "version 2" in result.stderr and "same part" in result.stderr
    assert "--write-baseline" in result.stderr


@pytest.mark.parametrize("version", [4, 99, "3", None, True])
def test_unknown_or_malformed_baseline_versions_are_rejected(tmp_path, version):
    path = tmp_path / "unknown.json"
    path.write_text(
        json.dumps({"version": version, "findings": {}}),
        encoding="utf-8",
    )

    with pytest.raises(
            ConfigError,
            match=r"(?i)unsupported baseline version.*regenerate"):
        read_baseline(path)


def test_read_baseline_keeps_the_existing_dictionary_api(tmp_path):
    path = tmp_path / "current.json"
    expected = {"edited.docx::PPT001::slide1/Title": 2}
    path.write_text(
        json.dumps({"version": BASELINE_VERSION, "findings": expected}),
        encoding="utf-8",
    )

    assert read_baseline(path) == expected


def _text_shape(name, left, *fonts):
    runs = [Run("text", 12, family, False, False) for family in fonts]
    return Shape(name, 1, left, 0, 100, 100, paragraphs=[Paragraph(runs)])


def test_ppt006_baseline_distinguishes_two_neighbours_of_one_shape(tmp_path):
    shapes = [_text_shape("Centre", 50, "Arial"), _text_shape("Left", 0, "Arial"),
              _text_shape("Right", 100, "Arial")]
    deck = Deck(tmp_path / "shapes.pptx", 200, 100, shapes, {})
    left, right = check_overlap(deck)
    assert left.where == right.where == "slide1/Centre"
    assert "Left" in left.message and "Right" in right.message
    assert fingerprint(str(deck.path), left) != fingerprint(str(deck.path), right)


@pytest.mark.parametrize("copies", [1, 2])
def test_ppt007_baseline_distinguishes_missing_fonts_in_the_same_shapes(tmp_path, monkeypatch, copies):
    def missing(family, bold=False, italic=False):
        return ResolvedFace(family, tmp_path / "fallback.ttf", "Fallback", "fallback")

    monkeypatch.setattr("ooxml_integrity.fonts.resolve_face", missing)
    shapes = [_text_shape(f"Box{i}", i * 100, "Missing A", "Missing B") for i in range(copies)]
    deck = Deck(tmp_path / "fonts.pptx", 200, 100, shapes, {})
    first, second = check_font_availability(deck)
    assert first.where == second.where == ("slide1/Box0" if copies == 1 else "2 shapes")
    assert "Missing A" in first.message and "Missing B" in second.message
    assert fingerprint(str(deck.path), first) != fingerprint(str(deck.path), second)
