"""Rebuild the deck variants and compare each to the presentation it came from."""
from __future__ import annotations

import hashlib
import json
import sys
from types import SimpleNamespace

import pytest
from conftest import ROOT, run_cli

from ooxml_integrity import check_pptx, coverage_for
from ooxml_integrity.archive import read_package
from ooxml_integrity.repack import differences
from ooxml_integrity.xmlutil import fromstring

sys.path.insert(0, str(ROOT))
from research import deck_kind_evidence as evidence  # noqa: E402


DECKS = (
    "deck", "pptx-empty-lines", "pptx-font-collections", "pptx-long-tokens",
    "pptx-master-themes", "pptx-slide-order", "pptx-thin-boxes",
)
KINDS = {"potx": "template", "ppsx": "slideshow"}
TYPES = "[Content_Types].xml"
OVERRIDE = "{http://schemas.openxmlformats.org/package/2006/content-types}Override"
MIME = "application/vnd.openxmlformats-officedocument.presentationml.{}.main+xml"


def test_rebuild_matches_the_manifest_and_committed_files(tmp_path):
    manifest = json.loads(evidence.MANIFEST.read_text(encoding="utf-8"))
    assert evidence.build(tmp_path) == manifest
    assert (tmp_path / "manifest.json").read_bytes() == evidence.MANIFEST.read_bytes()
    assert len(manifest["sources"]) == len(DECKS)
    assert {source["id"] for source in manifest["sources"]} == set(DECKS)
    for source in manifest["sources"]:
        assert source["path"] == f"corpus/{source['id']}.pptx"
        data = (ROOT / source["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == source["sha256"]

    outputs = {f"outputs/{deck}.{kind}" for deck in DECKS for kind in KINDS}
    assert len(manifest["pairs"]) == len(outputs)
    assert {pair["output_path"] for pair in manifest["pairs"]} == outputs
    for directory in (evidence.EVIDENCE, tmp_path):
        assert {p.relative_to(directory).as_posix() for p in (directory / "outputs").iterdir()} == outputs
    for pair in manifest["pairs"]:
        assert pair["output_path"] == f"outputs/{pair['source']}.{pair['kind']}"
        rebuilt = (tmp_path / pair["output_path"]).read_bytes()
        assert hashlib.sha256(rebuilt).hexdigest() == pair["output_sha256"]
        assert rebuilt == (evidence.EVIDENCE / pair["output_path"]).read_bytes()


@pytest.mark.parametrize("deck", DECKS)
def test_only_the_main_part_content_type_changes(deck):
    source_path = ROOT / "corpus" / f"{deck}.pptx"
    source = read_package(source_path)
    mime = MIME.format("presentation")
    override, = fromstring(source[TYPES]).findall(f"{OVERRIDE}[@PartName='/ppt/presentation.xml']")
    assert override.get("ContentType") == mime
    assert source[TYPES].count(mime.encode()) == 1
    for kind, subtype in KINDS.items():
        output_path = evidence.EVIDENCE / "outputs" / f"{deck}.{kind}"
        output = read_package(output_path)
        types = source[TYPES].replace(mime.encode(), MIME.format(subtype).encode())
        assert output == {**source, TYPES: types}, kind
        assert differences(source_path, output_path, {TYPES}) == [], kind


@pytest.mark.parametrize("deck", DECKS)
def test_findings_coverage_and_cli_exit_match_the_source(deck):
    source = ROOT / "corpus" / f"{deck}.pptx"
    findings = check_pptx(source)
    expected = [f.as_dict() for f in findings]
    coverage = coverage_for(source, findings).as_dict()
    cli = run_cli("check", str(source), "--no-config")
    assert cli.returncode in (0, 1), cli.stderr
    for kind in KINDS:
        output = evidence.EVIDENCE / "outputs" / f"{deck}.{kind}"
        actual = check_pptx(output)
        assert [f.as_dict() for f in actual] == expected, kind
        assert coverage_for(output, actual).as_dict() == coverage, kind
        result = run_cli("check", str(output), "--no-config")
        assert result.returncode == cli.returncode, (kind, result.stderr)


def test_evaluate_rejects_order_coverage_and_cli_drift(tmp_path, monkeypatch):
    # A source archive has the fixtures but no Git metadata for the test receipt.
    def test_head(command, *, cwd, text):
        assert command == ["git", "rev-parse", "HEAD"] and cwd == ROOT and text
        return "a" * 40 + "\n"

    monkeypatch.setattr(evidence, "subprocess", SimpleNamespace(check_output=test_head))
    findings = [{"code": "PPT006", "where": "left"}, {"code": "PPT006", "where": "right"}]
    source = {"findings": findings, "coverage": {"items": [{"count": 2}]}, "cli_exit": 0}
    # Each difference must be sufficient on its own to fail that pair's label.
    changes = {
        "deck.potx": {"findings": list(reversed(findings))},
        "deck.ppsx": {"coverage": {"items": [{"count": 1}]}},
        "pptx-slide-order.potx": {"cli_exit": 1},
    }
    monkeypatch.setattr(evidence, "_measure", lambda path: {**source, **changes.get(path.name, {})})
    receipt = tmp_path / "results.json"
    assert evidence.main(["evaluate", "--output", str(receipt)]) == 1
    report = json.loads(receipt.read_text(encoding="utf-8"))
    assert report["checker_commit"] == "a" * 40
    mismatches = {case["id"]: case for case in report["cases"] if not case["matches_label"]}
    assert report["totals"] == {"pairs": 14, "matches": 11, "mismatches": 3}
    for name, fields in changes.items():
        case = mismatches[name.replace(".", "-")]
        assert case["findings_equal"] == ("findings" not in fields)
        assert case["coverage_equal"] == ("coverage" not in fields)
        assert case["cli_exit_equal"] == ("cli_exit" not in fields)
        assert case["differences"] == {
            field: {"source": source[field], "output": value} for field, value in fields.items()
        }

    changes.clear()
    assert evidence.main(["evaluate"]) == 0
