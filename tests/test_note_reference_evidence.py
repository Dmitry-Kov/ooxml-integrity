"""Check the stored note-reference pairs, construction labels and candidate receipt."""
from __future__ import annotations

import hashlib
import json
import posixpath
import sys
from collections import Counter

import pytest
from conftest import ROOT

from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

sys.path.insert(0, str(ROOT))
from research import note_reference_evidence as evidence  # noqa: E402


KINDS = ("footnote", "endnote")
MUTATIONS = (
    "control", "renamed-part-control", "padded-id-control", "lost-reference",
    "lost-definition", "duplicate-unreferenced", "missing-id", "non-decimal-id",
    "nbsp-id", "relationship-duplicate", "relationship-external",
    "relationship-missing-target", "wrong-root", "relationship-removed",
)
ORIGINAL = ROOT / "evidence/review-history-benchmark/sources/review-a.docx"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
RELS = "word/_rels/document.xml.rels"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def test_rebuild_matches_manifest_and_committed_packages(tmp_path):
    manifest = json.loads(evidence.MANIFEST.read_text(encoding="utf-8"))
    assert evidence.build(tmp_path) == manifest
    [source] = manifest["sources"]
    original = ORIGINAL.read_bytes()
    assert (tmp_path / source["path"]).read_bytes() == original
    assert len(manifest["pairs"]) == len(KINDS) * len(MUTATIONS)
    assert {pair["id"] for pair in manifest["pairs"]} == {
        f"{kind}-{mutation}" for kind in KINDS for mutation in MUTATIONS
    }
    hashes = {source["path"]: source["sha256"]}
    for pair in manifest["pairs"]:
        assert pair["source"] == source["id"]
        hashes[pair["output_path"]] = pair["output_sha256"]
        if pair["id"] in {"footnote-control", "endnote-control"}:
            assert (tmp_path / pair["output_path"]).read_bytes() == original
    assert len(hashes) == 1 + len(manifest["pairs"])
    for directory in (tmp_path, evidence.EVIDENCE):
        assert set(hashes) == {p.relative_to(directory).as_posix() for p in directory.rglob("*.docx")}
    for name, expected_hash in hashes.items():
        rebuilt = (tmp_path / name).read_bytes()
        assert hashlib.sha256(rebuilt).hexdigest() == expected_hash, name
        assert rebuilt == (evidence.EVIDENCE / name).read_bytes(), name


def test_candidate_matches_the_construction_labels():
    manifest = json.loads(evidence.MANIFEST.read_text(encoding="utf-8"))
    labels = {
        pair["id"]: Counter({(f["code"], f["severity"]): f["count"] for f in pair["expected_findings"]})
        for pair in manifest["pairs"]
    }
    expected_count = sum(sum(counts.values()) for counts in labels.values())
    committed = json.loads((evidence.EVIDENCE / "candidate.json").read_text(encoding="utf-8"))
    for receipt in (committed, evidence.evaluate()):
        assert receipt["manifest_sha256"] == hashlib.sha256(evidence.MANIFEST.read_bytes()).hexdigest()
        assert len(receipt["cases"]) == len(labels)
        assert {case["id"] for case in receipt["cases"]} == set(labels)
        for case in receipt["cases"]:
            actual = Counter((f["code"], f["severity"]) for f in case["actual"])
            assert actual == labels[case["id"]], case["id"]
        assert receipt["totals"] == {
            "pairs": len(labels), "tp": expected_count, "fp": 0, "fn": 0, "label_mismatches": 0,
        }


def _output(kind, mutation):
    return read_package(evidence.EVIDENCE / "outputs" / f"{kind}-{mutation}.docx")


def _references(parts, kind):
    document = fromstring(parts["word/document.xml"])
    return [ref.get(W + "id") for ref in document.iter(W + kind + "Reference")]


def _ordinary_notes(parts, kind):
    root = fromstring(parts[f"word/{kind}s.xml"])
    return [(note.get(W + "id"), [t.text for t in note.iter(W + "t")])
            for note in root.findall(W + kind) if note.get(W + "type") in (None, "normal")]


@pytest.mark.parametrize("kind", KINDS)
def test_reference_spelling_and_definition_multiplicity(kind):
    source = read_package(ORIGINAL)
    ordinary = _ordinary_notes(source, kind)
    assert len(ordinary) == 1 and ordinary[0][0] == "1" and ordinary[0][1]
    source_runs = len(fromstring(source["word/document.xml"]).findall(".//" + W + "r"))
    other = "endnote" if kind == "footnote" else "footnote"
    for mutation, ids, count in (
        ("control", ["1"], 1), ("padded-id-control", ["+01"], 1),
        ("missing-id", [None], 1), ("non-decimal-id", ["x"], 1), ("nbsp-id", ["\u00a01"], 1),
        ("lost-reference", [], 1), ("lost-definition", ["1"], 0), ("duplicate-unreferenced", [], 2),
    ):
        parts = _output(kind, mutation)
        assert _references(parts, kind) == ids, mutation
        runs = fromstring(parts["word/document.xml"]).findall(".//" + W + "r")
        assert len(runs) == (source_runs if ids else source_runs - 1), mutation
        assert _ordinary_notes(parts, kind) == ordinary * count, mutation
        assert _references(parts, other) == ["1"], mutation
        assert parts[f"word/{other}s.xml"] == source[f"word/{other}s.xml"], mutation


def _relationships(parts, kind):
    return [r for r in fromstring(parts[RELS]) if r.get("Type") == OFFICE_REL + kind + "s"]


def _target(rel):
    return posixpath.normpath(posixpath.join("word", rel.get("Target"))).lstrip("/")


@pytest.mark.parametrize("kind", KINDS)
def test_relationship_mutations_keep_the_intended_note_parts(kind):
    source = read_package(ORIGINAL)
    original_part = f"word/{kind}s.xml"
    renamed_part = f"notes/{kind}-annotations.xml"
    renamed = _output(kind, "renamed-part-control")
    [rel] = _relationships(renamed, kind)
    assert _target(rel) == renamed_part and original_part not in renamed
    assert renamed[renamed_part] == source[original_part]
    overrides = {c.get("PartName"): c.get("ContentType") for c in fromstring(renamed["[Content_Types].xml"])}
    assert "/" + original_part not in overrides
    assert overrides["/" + renamed_part] == (
        f"application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}s+xml"
    )

    duplicate = _output(kind, "relationship-duplicate")
    first, second = _relationships(duplicate, kind)
    assert first.get("Id") != second.get("Id") and _target(first) != _target(second)
    assert duplicate[_target(first)] == duplicate[_target(second)] == source[original_part]

    [external] = _relationships(_output(kind, "relationship-external"), kind)
    assert external.get("TargetMode") == "External"
    missing = _output(kind, "relationship-missing-target")
    [broken] = _relationships(missing, kind)
    assert _target(broken) not in missing
    wrong_root = _output(kind, "wrong-root")
    assert fromstring(wrong_root[original_part]).tag == W + ("endnotes" if kind == "footnote" else "footnotes")
    detached = _output(kind, "relationship-removed")
    assert _relationships(detached, kind) == []
    assert detached[original_part] == source[original_part] and _references(detached, kind) == ["1"]
