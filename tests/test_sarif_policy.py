"""SARIF should identify the actual document and retain pre-policy severity."""
from __future__ import annotations

import json
from urllib.parse import unquote, urlsplit

from conftest import run_cli
from ooxml_integrity import ERROR, WARN, Expectation, Finding, Policy, expect
from ooxml_integrity.policy import apply_baseline, fingerprint, make_baseline
from ooxml_integrity.sarif import build


def test_sarif_artifact_uri_escapes_path_data_for_active_and_suppressed_findings():
    path = "out/Отчёт #1?100%.docx"
    finding = Finding("CMT005", ERROR, "missing comment anchor")
    report = build({"./" + path: [finding]}, {path: [(finding, "in baseline")]})
    active, suppressed = report["runs"][0]["results"]
    for result in (active, suppressed):
        uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        assert uri.isascii() and uri.endswith("%20%231%3F100%25.docx")
        assert unquote(urlsplit(uri).path) == path


def test_sarif_records_instance_severity_even_when_rule_has_a_different_default():
    original = Finding("STY001", WARN, "undefined character style")
    kept, _ = Policy(severity={"STY001": "info"}).apply("file.docx", [original])
    result, control = build({"file.docx": kept + [original]})["runs"][0]["results"]
    assert result["level"] == "note"
    assert result["properties"] == {"severity": "info", "originalSeverity": "warn"}
    assert control["properties"] == {"severity": "warn"}
    restored, _ = Policy(severity={"STY001": "warn"}).apply("file.docx", kept)
    assert build({"file.docx": restored})["runs"][0]["results"][0] == control


def test_sarif_override_leaves_cli_json_contract_unchanged(tmp_path, runs_dir):
    config = tmp_path / "config.toml"
    config.write_text('[severity]\nCMT005 = "warn"\n', encoding="utf-8")
    sarif = tmp_path / "out.sarif"
    document = runs_dir / "t4_fast_fee" / "agreement.docx"
    run = run_cli("check", str(document), "--config", str(config), "--json",
                  "--sarif", str(sarif))
    assert run.returncode == 0
    finding, = json.loads(run.stdout)["files"][0]["findings"]
    assert finding["severity"] == "warn"
    assert "original_severity" not in finding and "originalSeverity" not in finding
    result, = json.loads(sarif.read_text(encoding="utf-8"))["runs"][0]["results"]
    assert result["properties"]["originalSeverity"] == "error"
    assert result["properties"]["severity"] == "warn"


def test_xml_exclusion_uses_the_severity_before_policy():
    path = "file.docx"
    error = Finding("XML001", ERROR, "unreadable related part", part="word/x.xml")
    warning = Finding("XML001", WARN, "unreferenced part", part="word/x.xml")
    baseline = make_baseline({path: [warning]})["findings"]
    assert baseline == {fingerprint(path, error): 1}
    lowered, _ = Policy(severity={"XML001": "warn"}).apply(path, [error])
    assert apply_baseline(path, lowered, baseline) == (lowered, [])
    assert expect(lowered, [Expectation("XML001")]) == (lowered, [])
    raised, _ = Policy(severity={"XML001": "error"}).apply(path, [warning])
    assert apply_baseline(path, raised, baseline)[0] == []
