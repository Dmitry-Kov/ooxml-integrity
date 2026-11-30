"""The Action's JSON report must preserve the run's inputs and existing documents."""
from __future__ import annotations

import errno
import json
import os
import runpy

import pytest
from conftest import names_in, one_name
from test_action_contract import ACTION, _check_step

from ooxml_integrity.policy import make_baseline


@pytest.mark.parametrize("role", ["checked", "against"])
@pytest.mark.parametrize("alias", ["direct", "symlink", "hardlink"])
def test_action_json_report_preserves_input_documents(tmp_path, tmp_docx, role, alias):
    original = tmp_docx.read_bytes()
    edited = tmp_path / "edited"
    edited.mkdir()
    first, second = edited / "first.docx", edited / "second.docx"
    for document in (first, second):
        document.write_bytes(original)
    target = second if role == "checked" else tmp_docx
    report = target if alias == "direct" else tmp_path / "report.json"
    try:
        if alias == "hardlink":
            os.link(target, report)
        elif alias == "symlink":
            report.symlink_to(target)
    except (NotImplementedError, OSError) as e:
        pytest.skip(f"{alias} unavailable: {e}")

    result, outputs = _check_step(tmp_path, {"files": "edited/*.docx", "against": tmp_docx.name,
                                             "json-report": report.relative_to(tmp_path).as_posix()})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2"
    assert "json-report" in result.stderr and target.name in result.stderr
    for document in (first, second, tmp_docx, report):
        assert document.read_bytes() == original


@pytest.mark.parametrize("existing", [False, True], ids=["new", "replace"])
def test_action_json_report_writes_a_separate_file(tmp_path, tmp_docx, existing):
    report = tmp_path / "report.json"
    if existing:
        report.write_text(json.dumps({"previous": "x" * 100_000}), encoding="utf-8")
    original = tmp_docx.read_bytes()
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "json-report": report.name})
    assert result.returncode == 0, result.stdout + result.stderr
    assert outputs["exit-code"] == "0"
    [entry] = json.loads(report.read_text(encoding="utf-8"))["files"]
    assert entry["path"] == tmp_docx.name
    assert entry["summary"] == {"error": 0, "warn": 0, "info": 0}
    assert tmp_docx.read_bytes() == original


def test_action_json_report_preserves_source_when_glob_matches_nothing(tmp_path, tmp_docx):
    original = tmp_docx.read_bytes()
    result, _ = _check_step(tmp_path, {"files": "edited/*.docx", "against": tmp_docx.name,
                                       "json-report": tmp_docx.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert tmp_docx.read_bytes() == original


def test_action_json_report_directory_cannot_redirect_copy_to_input(tmp_path, tmp_docx):
    original = tmp_docx.read_bytes()
    directory = tmp_path / "reports"
    directory.mkdir()
    # A directory argument to cp would write to this existing child.
    alias = directory / "report.json"
    try:
        os.link(tmp_docx, alias)
    except OSError as exc:
        pytest.skip(f"hardlink unavailable: {exc}")
    result, _ = _check_step(tmp_path, {"files": tmp_docx.name, "json-report": directory.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert tmp_docx.read_bytes() == alias.read_bytes() == original


@pytest.mark.parametrize("conflict,separate", [("json-report", "sarif"), ("sarif", "json-report")])
@pytest.mark.parametrize("existing", [False, True], ids=["new", "previous"])
def test_action_reports_preserve_baseline_and_separate_report(tmp_path, tmp_docx, conflict, separate,
                                                              existing):
    baseline = tmp_path / "accepted.json"
    original = json.dumps(make_baseline({})).encode()
    baseline.write_bytes(original)
    other = tmp_path / "separate-report.json"
    if existing:
        other.write_bytes(b"previous report")
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "baseline": baseline.name,
                                             conflict: baseline.name, separate: other.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2" and "reports-ready" not in outputs
    assert conflict in result.stderr and baseline.name in result.stderr
    assert baseline.read_bytes() == original
    if existing:
        assert other.read_bytes() == b"previous report"
    else:
        assert not other.exists()


@pytest.mark.parametrize("existing", [False, True], ids=["new", "previous"])
def test_action_refuses_a_shared_destination_for_both_reports(tmp_path, tmp_docx, existing):
    destination = tmp_path / "report.json"
    if existing:
        destination.write_bytes(b"previous report")
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "sarif": destination.name,
                                             "json-report": destination.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2" and "reports-ready" not in outputs
    assert "json-report" in result.stderr and "sarif" in result.stderr
    if existing:
        assert destination.read_bytes() == b"previous report"
    else:
        assert not destination.exists()


@pytest.mark.parametrize("variable, option", [("OOXML_SARIF", "--sarif"),
                                              ("OOXML_JSON_REPORT", "json-report")])
@pytest.mark.parametrize("suffix", ["/", "/."])
@pytest.mark.parametrize("existing", [True, False], ids=["existing-file", "absent"])
def test_publisher_does_not_write_a_file_for_a_destination_spelled_as_a_directory(
        tmp_path, monkeypatch, variable, option, suffix, existing):
    """`Path("previous.json/.")` is `previous.json`: the publisher copied the
    report over that file, exit 0, on every platform."""
    publisher = ACTION.parent / ".github" / "publish_json_report.py"
    if not publisher.is_file():
        pytest.skip("the Action's publisher is not shipped in the PyPI sdist")
    publish = runpy.run_path(str(publisher))["publish"]
    produced, out = tmp_path / "produced", tmp_path / "out"
    produced.mkdir()
    out.mkdir()
    report, sarif = produced / "report.json", produced / "report.sarif"
    report.write_text('{"files": [], "config": null}', encoding="utf-8")
    sarif.write_text('{"runs": []}', encoding="utf-8")
    previous = out / "previous.json"
    if existing:
        previous.write_bytes(b"OLD report")
    for name, value in (("OOXML_AGAINST", ""), ("OOXML_CONFIG", "none"), ("OOXML_BASELINE", ""),
                        ("OOXML_SARIF", ""), ("OOXML_JSON_REPORT", "")):
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(variable, str(previous) + suffix)

    with pytest.raises(ValueError) as refused:
        publish(report, sarif)
    assert str(refused.value).startswith(f"{option}: ") and "directory" in str(refused.value)
    if existing:
        assert previous.read_bytes() == b"OLD report"
    else:
        assert names_in(out) == []


@pytest.mark.parametrize("previous", [None, "sarif", "json-report"])
def test_action_never_publishes_two_reports_into_one_file(tmp_path, tmp_docx, previous):
    """`Report.json` and `report.json` are one file where case is ignored: the
    JSON report was then published over the SARIF one, exit 0. Where they are
    two files, both are published."""
    named = {"sarif": tmp_path / "Report.json", "json-report": tmp_path / "report.json"}
    one_file = one_name(tmp_path, "Report.json", "report.json")
    if previous:
        named[previous].write_bytes(b"previous report")

    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "sarif": "Report.json",
                                             "json-report": "report.json"})
    reports = [tmp_path / name for name in names_in(tmp_path) if name.lower() == "report.json"]
    if one_file:
        assert result.returncode == 2, result.stdout + result.stderr
        assert outputs["exit-code"] == "2" and "reports-ready" not in outputs
        assert "json-report" in result.stderr and "sarif" in result.stderr
        if previous:
            assert [p.read_bytes() for p in reports] == [b"previous report"]
        else:
            assert "Report.json" in result.stderr and "report.json" in result.stderr
            assert "not written" in result.stderr
            assert len(reports) == 1
            assert "runs" in json.loads(reports[0].read_text(encoding="utf-8"))
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert outputs["exit-code"] == "0" and len(reports) == 2
        assert "runs" in json.loads(named["sarif"].read_text(encoding="utf-8"))
        assert "files" in json.loads(named["json-report"].read_text(encoding="utf-8"))


@pytest.mark.parametrize("first, second", [
    pytest.param("Report.json", "report.json", id="case"),
    pytest.param("\u0390.json", "\u0399\u0308\u0301.json", id="greek-case-and-accents"),
    pytest.param("Straße.json", "STRASSE.json", id="sharp-s"),
    pytest.param("scan.sarif", "scan.json", id="two-names-everywhere"),
])
def test_publisher_lets_the_directory_say_whether_two_reports_are_one_file(
        tmp_path, monkeypatch, first, second):
    """The publisher itself, with names whose spelling does not tell: APFS
    reads the Greek pair as one name, exFAT keeps the sharp s apart."""
    publisher = ACTION.parent / ".github" / "publish_json_report.py"
    if not publisher.is_file():
        pytest.skip("the Action's publisher is not shipped in the PyPI sdist")
    publish = runpy.run_path(str(publisher))["publish"]
    produced, out = tmp_path / "produced", tmp_path / "out"
    produced.mkdir()
    out.mkdir()
    report, sarif = produced / "report.json", produced / "report.sarif"
    report.write_text('{"files": [], "config": null}', encoding="utf-8")
    sarif.write_text('{"runs": []}', encoding="utf-8")
    one_file = one_name(out, first, second)
    for name, value in (("OOXML_AGAINST", ""), ("OOXML_CONFIG", "none"), ("OOXML_BASELINE", ""),
                        ("OOXML_SARIF", str(out / first)),
                        ("OOXML_JSON_REPORT", str(out / second))):
        monkeypatch.setenv(name, value)

    if one_file:
        with pytest.raises(ValueError) as refused:
            publish(report, sarif)
        message = str(refused.value)
        assert "json-report" in message and "--sarif" in message and "not written" in message
        assert str(out / first) in message and str(out / second) in message
        written = names_in(out)
        assert len(written) == 1
        assert (out / written[0]).read_bytes() == sarif.read_bytes()
    else:
        publish(report, sarif)
        assert (out / first).read_bytes() == sarif.read_bytes()
        assert (out / second).read_bytes() == report.read_bytes()
        assert len(names_in(out)) == 2


def test_publisher_os_error_while_comparing_two_report_files_refuses_second(
        tmp_path, monkeypatch):
    """An OS error in os.path.samefile fails closed and leaves only the first report."""
    publisher = ACTION.parent / ".github" / "publish_json_report.py"
    if not publisher.is_file():
        pytest.skip("the Action's publisher is not shipped in the PyPI sdist")
    publish = runpy.run_path(str(publisher))["publish"]
    produced, out = tmp_path / "produced", tmp_path / "out"
    produced.mkdir()
    out.mkdir()
    report, sarif = produced / "report.json", produced / "report.sarif"
    report.write_text('{"files": [], "config": null}', encoding="utf-8")
    sarif.write_text('{"runs": []}', encoding="utf-8")
    dest_sarif, dest_json = out / "scan.sarif", out / "scan.json"
    for name, value in (("OOXML_AGAINST", ""), ("OOXML_CONFIG", "none"), ("OOXML_BASELINE", ""),
                        ("OOXML_SARIF", str(dest_sarif)),
                        ("OOXML_JSON_REPORT", str(dest_json))):
        monkeypatch.setenv(name, value)

    def fail_samefile(first, second):
        raise OSError(errno.EIO, os.strerror(errno.EIO))

    with monkeypatch.context() as patch:
        patch.setattr(os.path, "samefile", fail_samefile)
        with pytest.raises(OSError) as refused:
            publish(report, sarif)
    assert refused.value.errno == errno.EIO
    assert dest_sarif.read_bytes() == sarif.read_bytes()
    assert not dest_json.exists()

    # Control: without the error, both reports are published.
    dest_sarif.unlink()
    publish(report, sarif)
    assert dest_sarif.read_bytes() == sarif.read_bytes()
    assert dest_json.read_bytes() == report.read_bytes()


@pytest.mark.parametrize("filename, explicit", [
    ("policy.toml", True), (".ooxml-integrity.toml", False), ("pyproject.toml", False),
])
def test_action_json_report_preserves_loaded_config(tmp_path, tmp_docx, filename, explicit):
    config = tmp_path / filename
    original = b'fail-on = "warn"\n'
    if filename == "pyproject.toml":
        original = b"[tool.ooxml-integrity]\n" + original
    config.write_bytes(original)
    destination = config
    if filename == ".ooxml-integrity.toml":
        destination = tmp_path / "report.json"
        try:
            os.link(config, destination)
        except OSError as exc:
            pytest.skip(f"hardlink unavailable: {exc}")
    inputs = {"files": tmp_docx.name, "json-report": destination.name}
    if explicit:
        inputs["config"] = config.name
    result, outputs = _check_step(tmp_path, inputs)
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2"
    assert "json-report" in result.stderr and destination.name in result.stderr
    assert config.read_bytes() == destination.read_bytes() == original


def test_action_json_report_with_config_disabled(tmp_path, tmp_docx):
    unused = tmp_path / ".ooxml-integrity.toml"
    unused.write_text('fail-on = "warn"\n', encoding="utf-8")
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "config": "none",
                                             "json-report": unused.name})
    assert result.returncode == 0, result.stdout + result.stderr
    assert outputs["exit-code"] == "0"
    assert json.loads(unused.read_text(encoding="utf-8"))["config"] is None


@pytest.mark.parametrize("suffix,symlink", [
    (".docx", False), (".PPTX", False), (".potx", False), (".ppsx", False), (".docx", True),
], ids=["docx", "PPTX", "potx", "ppsx", "json-link-to-docx"])
def test_action_json_report_preserves_unselected_office_file(tmp_path, tmp_docx, root, suffix, symlink):
    document = tmp_path / ("review-copy" + suffix)
    source = tmp_docx if suffix == ".docx" else root / "corpus" / "deck.pptx"
    original = source.read_bytes()
    document.write_bytes(original)
    destination = document
    if symlink:
        destination = tmp_path / "report.json"
        try:
            destination.symlink_to(document)
        except (OSError, NotImplementedError) as exc:
            pytest.skip(f"symlink unavailable: {exc}")
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, "json-report": destination.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2"
    assert "json-report" in result.stderr and destination.name in result.stderr
    assert document.read_bytes() == original


@pytest.mark.parametrize("linked,separate", [("json-report", "sarif"), ("sarif", "json-report")])
@pytest.mark.parametrize("existing", [False, True], ids=["new", "previous"])
def test_action_rejects_hardlinked_output_before_publishing_either_report(
        tmp_path, tmp_docx, linked, separate, existing):
    original = tmp_docx.read_bytes()
    document = tmp_path / "review-copy.docx"
    document.write_bytes(original)
    alias = tmp_path / "report.json"
    try:
        os.link(document, alias)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"hardlink unavailable: {exc}")
    other = tmp_path / "separate-report.json"
    if existing:
        other.write_bytes(b"previous report")

    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name, linked: alias.name, separate: other.name})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2" and "reports-ready" not in outputs
    assert linked in result.stderr and alias.name in result.stderr
    assert document.read_bytes() == alias.read_bytes() == original
    if existing:
        assert other.read_bytes() == b"previous report"
    else:
        assert not other.exists()
