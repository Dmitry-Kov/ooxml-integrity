"""Styles and numbering are read through the main document's relationships."""
from __future__ import annotations

from copy import deepcopy
import json

from lxml import etree
import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import LoadedPackage
from ooxml_integrity.comments import REL, W
from ooxml_integrity.xmlutil import fromstring

NUMBERING = "word/numbering.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
STYLES_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"
NUMBERING_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering"


def _root(path, part):
    return fromstring(read_part(path, part).encode())


def _relationship(path, relationship_type):
    rels = _root(path, RELS)
    return rels, rels.find(f"{REL}Relationship[@Type='{relationship_type}']")


def _check(path, exit_code):
    result = run_cli("check", str(path), "--no-config", "--coverage", "--json")
    assert result.returncode == exit_code, result.stdout + result.stderr
    [entry] = json.loads(result.stdout)["files"]
    surfaces = {item["id"]: item for item in entry["coverage"]["items"]}
    return entry["findings"], surfaces


def _without_relationship(path, relationship_type):
    rels, relationship = _relationship(path, relationship_type)
    rels.remove(relationship)
    return etree.tostring(rels)


def _renamed_part(path, filename, new_name, relationship_type, root_tag):
    """Move the part and point its typed relationship at the new name.

    The old conventional part becomes an empty decoy, so selecting it by name
    instead of by relationship changes the result.
    """
    rels, relationship = _relationship(path, relationship_type)
    relationship.set("Target", new_name)
    types = _root(path, TYPES)
    override = types.find(f"*[@PartName='/word/{filename}']")
    if override is not None:
        copied = deepcopy(override)
        copied.set("PartName", "/word/" + new_name)
        types.append(copied)
    original = _root(path, f"word/{filename}")
    decoy = etree.Element(root_tag)
    return {
        RELS: etree.tostring(rels),
        TYPES: etree.tostring(types),
        f"word/{filename}": etree.tostring(decoy),
        f"word/{new_name}": etree.tostring(original),
    }


def _set_override_content_type(edits, part_name, content_type):
    types = fromstring(edits[TYPES])
    override = types.find(f"*[@PartName='/{part_name}']")
    assert override is not None
    override.set("ContentType", content_type)
    edits[TYPES] = etree.tostring(types)


def test_renamed_styles_part_is_used_instead_of_a_decoy(base_docx, tmp_path):
    edits = _renamed_part(base_docx, "styles.xml", "template-styles.xml",
                          STYLES_TYPE, W + "styles")
    path = repack(base_docx, tmp_path / "renamed-styles.docx", edits)
    findings, surfaces = _check(path, 0)
    assert findings == []
    assert (surfaces["docx.styles"]["status"], surfaces["docx.styles"]["count"]) == (
        "checked", 26)
    assert "evaluated 17 reference(s) and 9 definition(s)" in surfaces["docx.styles"]["reason"]


def test_unlinked_styles_part_does_not_supply_definitions(base_docx, tmp_path):
    rels = _without_relationship(base_docx, STYLES_TYPE)
    path = repack(base_docx, tmp_path / "unlinked-styles.docx", {RELS: rels})
    findings, surfaces = _check(path, 1)
    assert len(findings) == 17
    assert {finding["code"] for finding in findings} == {"STY001"}
    assert surfaces["docx.styles"]["status"] == "checked"
    assert surfaces["docx.styles"]["count"] == 17
    assert "no styles relationship reaches word/styles.xml" in surfaces["docx.styles"]["reason"]


def test_renamed_numbering_part_is_used_instead_of_a_decoy(base_docx, tmp_path):
    edits = _renamed_part(base_docx, "numbering.xml", "list-definitions.xml",
                          NUMBERING_TYPE, W + "numbering")
    path = repack(base_docx, tmp_path / "renamed-numbering.docx", edits)
    findings, surfaces = _check(path, 0)
    assert findings == []
    assert surfaces["docx.numbering"]["status"] == "checked"


def test_unlinked_numbering_part_does_not_supply_definitions(base_docx, tmp_path):
    rels = _without_relationship(base_docx, NUMBERING_TYPE)
    path = repack(base_docx, tmp_path / "unlinked-numbering.docx", {RELS: rels})
    findings, surfaces = _check(path, 1)
    assert len(findings) == 5
    assert [(finding["code"], finding["severity"]) for finding in findings] == [
        ("NUM001", "error")] * 5
    assert surfaces["docx.numbering"]["status"] == "checked"
    assert surfaces["docx.numbering"]["count"] == 5
    assert "no numbering part is related" in surfaces["docx.numbering"]["reason"]


def test_malformed_numbering_part_does_not_cascade_as_missing(base_docx, tmp_path):
    path = repack(base_docx, tmp_path / "malformed-numbering.docx", {
        NUMBERING: b"<w:numbering",
    })
    findings, surfaces = _check(path, 1)
    assert [(finding["code"], finding["severity"], finding["part"])
            for finding in findings] == [("XML001", "error", NUMBERING)]
    assert surfaces["docx.numbering"]["status"] == "skipped"
    assert "could not be safely parsed" in surfaces["docx.numbering"]["reason"]


def test_a_wrong_content_type_cannot_hide_later_xml_damage(base_docx, tmp_path):
    edits = _renamed_part(base_docx, "styles.xml", "styles.data",
                          STYLES_TYPE, W + "styles")
    _set_override_content_type(edits, "word/styles.data", "application/octet-stream")
    source = repack(base_docx, tmp_path / "source.docx", edits)
    source_findings, _ = _check(source, 1)
    assert [(finding["code"], finding["severity"])
            for finding in source_findings] == [("PKG010", "error")]

    damaged = repack(source, tmp_path / "damaged.docx", {"word/styles.data": b"<w:styles"})
    damaged_findings, _ = _check(damaged, 1)
    assert [(finding["code"], finding["severity"])
            for finding in damaged_findings] == [
                ("XML001", "error"), ("PKG010", "error")]

    introduced = run_cli(
        "check", str(damaged), "--against", str(source), "--introduced",
        "--no-config", "--json",
    )
    assert introduced.returncode == 1
    payload = json.loads(introduced.stdout)["files"][0]
    # FID000: without the styles, not every list marker could be compared.
    assert [(finding["code"], finding["severity"])
            for finding in payload["findings"]] == [("XML001", "error"), ("FID000", "error")]
    assert [(finding["code"], finding["severity"])
            for finding in payload["suppressed"]] == [("PKG010", "error")]

    target = tmp_path / "target.docx"
    target.write_bytes(source.read_bytes())
    baseline = tmp_path / "baseline.json"
    written = run_cli("check", str(target), "--no-config",
                      "--write-baseline", str(baseline))
    assert written.returncode == 0
    target.write_bytes(damaged.read_bytes())
    checked = run_cli("check", str(target), "--no-config",
                      "--baseline", str(baseline), "--json")
    assert checked.returncode == 1
    payload = json.loads(checked.stdout)["files"][0]
    assert [(finding["code"], finding["severity"])
            for finding in payload["findings"]] == [("XML001", "error")]
    assert [(finding["code"], finding["severity"])
            for finding in payload["suppressed"]] == [("PKG010", "error")]


def test_package_xml_coverage_counts_every_parsed_part(base_docx, tmp_path):
    edits = _renamed_part(base_docx, "styles.xml", "styles.data",
                          STYLES_TYPE, W + "styles")
    path = repack(base_docx, tmp_path / "content-type-parsed.docx", edits)
    _, surfaces = _check(path, 0)
    package = LoadedPackage.open(path)
    assert surfaces["package.xml"]["status"] == "checked"
    assert surfaces["package.xml"]["count"] == len(package.trees) + len(package.xml_errors)


@pytest.mark.parametrize("kind, filename, new_name, relationship_type, root_tag", [
    ("styles", "styles.xml", "template-styles.XML", STYLES_TYPE, W + "styles"),
    ("styles", "styles.xml", "styles.data", STYLES_TYPE, W + "styles"),
    ("numbering", "numbering.xml", "numbering-rules.XML", NUMBERING_TYPE, W + "numbering"),
    ("numbering", "numbering.xml", "numbering.data", NUMBERING_TYPE, W + "numbering"),
])
def test_related_part_is_parsed_by_case_insensitive_name_or_content_type(
        base_docx, tmp_path, kind, filename, new_name, relationship_type, root_tag):
    edits = _renamed_part(base_docx, filename, new_name, relationship_type, root_tag)
    edits[f"word/{new_name}"] = f"<w:{kind}".encode()
    path = repack(base_docx, tmp_path / f"broken-{new_name}.docx", edits)
    findings, surfaces = _check(path, 1)
    assert [(finding["code"], finding["severity"], finding["part"])
            for finding in findings] == [("XML001", "error", f"word/{new_name}")]
    surface = surfaces[f"docx.{kind}"]
    assert surface["status"] == "skipped"
    assert "could not be safely parsed" in surface["reason"]


@pytest.mark.parametrize("kind, filename, relationship_type, old_root, wrong_root, code", [
    ("styles", "styles.xml", STYLES_TYPE, "styles", "settings", "STY003"),
    ("numbering", "numbering.xml", NUMBERING_TYPE, "numbering", "document", "NUM005"),
])
def test_related_part_with_the_wrong_root_is_an_error(
        base_docx, tmp_path, kind, filename, relationship_type, old_root, wrong_root, code):
    path = repack(base_docx, tmp_path / f"wrong-root-{kind}.docx", {
        f"word/{filename}": read_part(base_docx, f"word/{filename}").replace(
            f"<w:{old_root} ", f"<w:{wrong_root} ", 1).replace(
            f"</w:{old_root}>", f"</w:{wrong_root}>").encode(),
    })
    findings, surfaces = _check(path, 1)
    assert [(finding["code"], finding["severity"], finding["part"])
            for finding in findings] == [(code, "error", f"word/{filename}")]
    assert surfaces[f"docx.{kind}"]["status"] == "skipped"
    assert "wrong root" in surfaces[f"docx.{kind}"]["reason"]


@pytest.mark.parametrize("kind, filename, relationship_type, code", [
    ("styles", "styles.xml", STYLES_TYPE, "STY003"),
    ("numbering", "numbering.xml", NUMBERING_TYPE, "NUM005"),
])
def test_ambiguous_related_part_relationship_is_an_error(
        base_docx, tmp_path, kind, filename, relationship_type, code):
    rels, relationship = _relationship(base_docx, relationship_type)
    duplicate = deepcopy(relationship)
    duplicate.set("Id", "rIdSecondRelatedPart")
    rels.append(duplicate)
    path = repack(base_docx, tmp_path / f"duplicate-{kind}.docx",
                  {RELS: etree.tostring(rels)})
    findings, surfaces = _check(path, 1)
    assert [(finding["code"], finding["severity"], finding["part"])
            for finding in findings] == [(code, "error", RELS)]
    assert surfaces[f"docx.{kind}"]["status"] == "skipped"
    assert "could not be resolved" in surfaces[f"docx.{kind}"]["reason"]
