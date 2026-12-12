"""A known defect can be accepted. An incomplete check must stay visible."""
from __future__ import annotations

import json

import pytest

from conftest import read_part, repack, run_cli
from ooxml_integrity import ERROR, WARN, Expectation, Finding, Policy, check, expect
from ooxml_integrity.introduced import UNCHECKED
from ooxml_integrity.mcp_server import Server
from ooxml_integrity.policy import (
    BASELINE_VERSION, ConfigError, apply_baseline, fingerprint, make_baseline,
)


def test_mistyped_ignore_scope_cannot_turn_into_a_global_ignore(tmp_path, runs_dir):
    document = runs_dir / "t4_fast_fee" / "agreement.docx"
    config = tmp_path / "scope.toml"
    args = ("check", str(document), "--config", str(config), "--json")
    prefix = '[[ignore]]\ncode = "CMT005"\nreason = "old files only"\n'
    config.write_text(prefix + 'paths = ["archive/**"]\n', encoding="utf-8")
    result = run_cli(*args)
    assert result.returncode == 2
    assert "ignore[0]" in result.stderr and "paths" in result.stderr

    config.write_text(prefix + 'path = "archive/**"\n', encoding="utf-8")
    result = run_cli(*args)
    assert result.returncode == 1
    assert [f["code"] for f in json.loads(result.stdout)["files"][0]["findings"]] == ["CMT005"]


@pytest.mark.parametrize("field,value", [
    ("path", ["archive/**"]), ("path", ""), ("reason", False), ("code", 123),
])
def test_ignore_fields_must_be_nonempty_strings(field, value):
    entry = {"code": "CMT005", "reason": "legacy files", field: value}
    with pytest.raises(ConfigError, match=field):
        Policy._from_dict({"ignore": [entry]})


@pytest.mark.parametrize("code", sorted(UNCHECKED | {"FID000", "INT001", "EXP001"}))
def test_incomplete_checks_cannot_be_accepted_implicitly(code):
    finding = Finding(code, ERROR, "not checked")
    path = "edited.docx"
    assert make_baseline({path: [finding]})["findings"] == {}
    # Current-format baselines may have been written before the exclusion.
    old = {fingerprint(path, finding): 1}
    assert apply_baseline(path, [finding], old) == ([finding], [])
    for required in (False, True):
        wanted = Expectation(code, required=required, reason="known issue")
        assert expect([finding], [wanted]) == ([finding], [])

    # The project owner can still make a deliberate, reasoned exception.
    policy = Policy._from_dict({"ignore": [{"code": code, "reason": "verified manually"}]})
    kept, ignored = policy.apply(path, [finding])
    assert not kept and [f for f, _ in ignored] == [finding]


def test_unreadable_document_does_not_pass_with_a_saved_baseline(base_docx, tmp_path):
    path = tmp_path / "edited.docx"
    path.write_bytes(b"not an OOXML package")
    baseline = tmp_path / "baseline.json"
    args = ("check", str(path), "--against", str(base_docx), "--no-config")
    written = run_cli(*args, "--write-baseline", str(baseline))
    assert written.returncode == 0
    assert "PKG002" in written.stderr
    assert json.loads(baseline.read_text(encoding="utf-8"))["findings"] == {}

    baseline.write_text(json.dumps({
        "version": BASELINE_VERSION, "findings": {f"{path.as_posix()}::PKG002::": 1},
    }), encoding="utf-8")
    result = run_cli(*args, "--baseline", str(baseline), "--json")
    assert result.returncode == 1
    report = json.loads(result.stdout)["files"][0]
    assert [f["code"] for f in report["findings"]] == ["PKG002"]
    assert report["suppressed"] == []
    path.write_bytes(base_docx.read_bytes())
    assert run_cli(*args, "--baseline", str(baseline)).returncode == 0


def test_unreachable_xml_warning_remains_eligible(base_docx, tmp_path):
    path = repack(base_docx, tmp_path / "dump.docx", {"word/dump.xml": b"text dump"})
    warning, = [f for f in check(path) if f.code == "XML001"]
    assert warning.severity is WARN
    baseline = tmp_path / "baseline.json"
    written = run_cli("check", str(path), "--no-config", "--write-baseline", str(baseline))
    assert written.returncode == 0 and "XML001" not in written.stderr
    recorded = json.loads(baseline.read_text(encoding="utf-8"))["findings"]
    assert apply_baseline(str(path), [warning], recorded.copy())[0] == []
    assert expect([warning], [Expectation("XML001")])[0] == []

    # A later relationship makes the same part necessary to read.
    rels = "word/_rels/document.xml.rels"
    relation = ('<Relationship Id="rIdDump" Target="dump.xml" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/customXml"/>')
    updated = read_part(path, rels).replace("</Relationships>", relation + "</Relationships>")
    repack(path, path, {rels: updated.encode()})
    error, = [f for f in check(path) if f.code == "XML001"]
    assert error.severity is ERROR and error.part == warning.part
    assert apply_baseline(str(path), [error], recorded) == ([error], [])


def test_mcp_expectation_cannot_accept_a_failed_comparison(base_docx, tmp_path):
    source = tmp_path / "source.docx"
    source.write_bytes(b"incomplete download")
    server = Server(no_config=True)
    server.initialize({"protocolVersion": "2025-11-25"})
    result = server.call({"name": "compare", "arguments": {
        "source": str(source), "edited": str(base_docx), "introduced": True,
        "expect": [{"code": "FID000", "reason": "known issue"}],
    }})
    assert not result["isError"]
    outcome = result["structuredContent"]
    assert outcome["exit_code"] == 1
    report = outcome["report"]["files"][0]
    assert [f["code"] for f in report["findings"]] == ["FID000"]
    assert report["expected"] == report["suppressed"] == []
