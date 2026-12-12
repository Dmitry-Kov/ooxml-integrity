"""The CI summary counts post-policy findings without serializing their details."""
from __future__ import annotations

import json

import pytest
from conftest import read_part, repack, run_cli

from ooxml_integrity import cli
from ooxml_integrity.finding import ERROR, INFO, Finding


@pytest.fixture
def private_style(base_docx, tmp_path):
    part = "word/document.xml"
    old = '<w:rStyle w:val="DefinedTerm"/>'
    doc = read_part(base_docx, part)
    assert doc.count(old) == 1
    return repack(base_docx, tmp_path / "PrivateClient.docx", {
        part: doc.replace(old, '<w:rStyle w:val="PrivateStyle"/>').encode(),
    })


@pytest.mark.parametrize("level, status, exit_code", [
    ("error", "pass", cli.EXIT_OK),
    ("warn", "fail", cli.EXIT_FINDINGS),
])
def test_counts_across_files_respect_threshold(base_docx, private_style, level, status, exit_code):
    result = run_cli("check", str(base_docx), str(private_style), "--no-config",
                     "--summary-only", "--fail-on", level)
    assert result.returncode == exit_code
    assert not result.stderr
    assert len(result.stdout.splitlines()) == 1
    assert json.loads(result.stdout) == {
        "status": status,
        "file_count": 2,
        "fail_on": level,
        "by_severity": {"error": 0, "warn": 1, "info": 0},
        "by_code": {"STY001": 1},
    }
    assert "Private" not in result.stdout


@pytest.mark.parametrize("options,level,exit_code", [
    ([], "warn", cli.EXIT_FINDINGS),
    (["--fail-on=error"], "error", cli.EXIT_OK),
    (["--fail", "info"], "info", cli.EXIT_FINDINGS),
])
def test_summary_uses_parsed_threshold(private_style, tmp_path, options, level, exit_code):
    config = tmp_path / "config.toml"
    config.write_text('fail-on = "warn"\n', encoding="utf-8")
    result = run_cli("check", str(private_style), "--config", str(config),
                     "--summary-only", *options)
    assert result.returncode == exit_code
    assert json.loads(result.stdout)["fail_on"] == level


def test_filename_after_separator_cannot_override_threshold(
        private_style, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    doc = private_style.rename("--fail-on.docx")
    config = tmp_path / "config.toml"
    config.write_text('fail-on = "warn"\n', encoding="utf-8")
    status = cli.main(["check", "--summary-only", "--config", str(config), "--", doc.name])
    assert status == cli.EXIT_FINDINGS
    assert json.loads(capsys.readouterr().out)["fail_on"] == "warn"


def test_summary_uses_config_without_printing_the_path_or_reasons(private_style, tmp_path):
    config = tmp_path / "PrivatePolicy.toml"
    config.write_text('[[ignore]]\ncode = "STY001"\nreason = "PrivateReason"\n',
                      encoding="utf-8")
    result = run_cli("check", str(private_style), "--config", str(config),
                     "--summary-only", "--fail-on", "warn")
    assert result.returncode == cli.EXIT_OK
    assert "Private" not in result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["by_severity"] == {"error": 0, "warn": 0, "info": 0}
    assert payload["by_code"] == {}


def test_unreadable_input_fails_without_a_path(tmp_path):
    result = run_cli("check", str(tmp_path / "PrivateClient.docx"),
                     "--no-config", "--summary-only")
    assert result.returncode == cli.EXIT_FINDINGS
    assert "Private" not in result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "fail"
    assert payload["by_code"] == {"PKG000": 1}


def test_expected_and_missing_changes_do_not_expose_comparison_details(private_style, base_docx):
    result = run_cli("check", str(private_style), "--against", str(base_docx),
                     "--no-config", "--summary-only", "--expect", "STY001",
                     "--expect", "FID004:body=PrivateComment")
    assert result.returncode == cli.EXIT_FINDINGS
    assert "Private" not in result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["file_count"] == 1
    assert payload["by_code"] == {"EXP001": 1}


def test_unmatched_pattern_warning_omits_path_in_summary_mode(tmp_path, base_docx):
    result = run_cli("check", str(base_docx), str(tmp_path / "Private*.docx"),
                     "--no-config", "--summary-only")
    assert result.returncode == cli.EXIT_OK
    assert "no files matched" in result.stderr
    assert "Private" not in result.stdout + result.stderr
    assert json.loads(result.stdout)["by_code"] == {}


@pytest.mark.parametrize("args", [
    ["Private*.docx"],
    ["Private.docx", "--against", "PrivateSource.docx"],
])
def test_summary_omits_paths_when_no_inputs_can_be_checked(args, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["check", "--no-config", "--summary-only", *args]) == cli.EXIT_USAGE
    out, err = capsys.readouterr()
    assert not out and err and "Private" not in err


def test_unknown_code_and_arbitrary_fields_never_enter_summary(monkeypatch, capsys, base_docx):
    def synthetic_checks(*args):
        return [
            Finding("PrivateCode", ERROR, "PrivateMessage", where="PrivateLocation",
                    part="PrivatePart", extra={"item": "PrivateData"}),
            Finding("FID014", INFO, "PrivateEdit", extra={"after": "PrivateText"}),
        ]

    monkeypatch.setattr(cli, "run_checks", synthetic_checks)
    assert cli.main(["check", str(base_docx), "--summary-only", "--no-config"]) == cli.EXIT_FINDINGS
    out, err = capsys.readouterr()
    assert "Private" not in out + err
    payload = json.loads(out)
    assert payload["by_code"] == {"other": 1, "FID014": 1}
    assert payload["by_severity"] == {"error": 1, "warn": 0, "info": 1}


@pytest.mark.parametrize("option", [
    "--json", "--json-out", "--sarif", "--write-baseline",
    "--show-suppressed", "--coverage", "--coverage-details", "--quiet",
])
def test_incompatible_options_fail_before_checking_or_writing(
        option, base_docx, tmp_path, monkeypatch, capsys):
    def unexpected_check(*args):
        pytest.fail("check ran despite conflicting output options")

    monkeypatch.setattr(cli, "run_checks", unexpected_check)
    report = tmp_path / "PrivateReport.json"
    report.write_text("keep", encoding="utf-8")
    argv = ["check", str(base_docx), "--no-config", "--summary-only", option]
    if option in {"--json-out", "--sarif", "--write-baseline"}:
        argv.append(str(report))
    assert cli.main(argv) == cli.EXIT_USAGE
    out, err = capsys.readouterr()
    assert not out
    assert "--summary-only" in err
    assert report.read_text(encoding="utf-8") == "keep"
