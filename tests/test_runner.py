"""Tests for PR #3: unified runner.py, verify() API, schema contract, and --json-out."""
from __future__ import annotations

import ast
import copy
import hashlib
import io
import json
from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation

from ooxml_integrity import (
    SCHEMA_VERSION,
    VERIFICATION_REPORT_SCHEMA,
    CoverageStatus,
    Expectation,
    Finding,
    LoadedPackage,
    Policy,
    Severity,
    VerificationReport,
    __version__,
    check,
    check_pptx,
    cli,
    coverage_for,
    runner,
    verify,
)
from ooxml_integrity import archive as archive_mod
from ooxml_integrity.inspector import PresentationInspector
from ooxml_integrity.introduced import source_findings
from ooxml_integrity.policy import Ignore, make_baseline
from tests.conftest import ROOT, read_part, repack

EXPECTED_VERIFICATION_DICT_KEYS = {
    "schema",
    "schema_version",
    "checker_version",
    "passed",
    "exit_code",
    "verdict",
    "fail_on",
    "profile",
    "path",
    "sha256",
    "source_path",
    "source_sha256",
    "config",
    "baseline",
    "introduced",
    "summary",
    "worst",
    "findings",
    "suppressed",
    "expected",
    "coverage",
}

EXPECTED_CLI_ENVELOPE_KEYS = {
    "version",
    "fail_on",
    "config",
    "baseline",
    "files",
}


class _NonSeekableStream:
    def seekable(self) -> bool:
        return False

    def read(self, size: int = -1) -> bytes:
        return b""

    def seek(self, offset: int, whence: int = 0) -> int:
        raise io.UnsupportedOperation("seek")


def _break_comment_end(src: Path, dst: Path) -> Path:
    xml = read_part(src, "word/document.xml")
    tree = etree.fromstring(xml.encode("utf-8"))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    end = tree.find(f".//{w}commentRangeEnd")
    assert end is not None
    parent = end.getparent()
    assert parent is not None
    parent.remove(end)
    return repack(src, dst, {"word/document.xml": etree.tostring(tree, xml_declaration=True, encoding="UTF-8")})


def _break_style(src: Path, dst: Path) -> Path:
    xml = read_part(src, "word/document.xml")
    assert 'w:val="ClauseBody"' in xml
    return repack(src, dst, {
        "word/document.xml": xml.replace('w:val="ClauseBody"', 'w:val="MissingStyle"', 1).encode("utf-8"),
    })


def test_verify_clean_docx_path_and_in_memory_parity(base_docx: Path) -> None:
    raw = base_docx.read_bytes()
    expected_sha = hashlib.sha256(raw).hexdigest()

    from_path = verify(base_docx, label="contract.docx")
    from_str = verify(str(base_docx), label="contract.docx")
    from_bytes = verify(raw, label="contract.docx")
    from_stream = verify(io.BytesIO(raw), label="contract.docx")
    from_pkg = verify(LoadedPackage.open(raw, label="contract.docx"))

    for report in (from_path, from_str, from_bytes, from_stream, from_pkg):
        assert isinstance(report, VerificationReport)
        assert report.schema == VERIFICATION_REPORT_SCHEMA == "ooxml-integrity.verification-report.v1"
        assert report.schema_version == SCHEMA_VERSION == 1
        assert report.checker_version == __version__
        assert report.passed is True
        assert report.exit_code == 0
        assert report.fail_on == Severity.ERROR
        assert report.profile == "default"
        assert report.path == "contract.docx"
        assert report.sha256 == expected_sha
        assert report.source_path is None
        assert report.source_sha256 is None
        assert report.findings == ()
        assert report.suppressed == ()
        assert report.expected == ()
        assert report.coverage is not None
        assert "no findings in checked surfaces" in report.verdict
        assert "no findings in checked surfaces" in report.to_text()

        as_dict = report.to_dict()
        assert set(as_dict) == EXPECTED_VERIFICATION_DICT_KEYS
        assert json.loads(report.to_json()) == as_dict
        assert as_dict["schema"] == "ooxml-integrity.verification-report.v1"
        assert as_dict["schema_version"] == 1
        assert as_dict["passed"] is True
        assert as_dict["sha256"] == expected_sha
        assert as_dict["summary"] == {"error": 0, "warn": 0, "info": 0}
        assert as_dict["worst"] is None

        # Multi-file CLI envelope keeps its own distinct key set (no schema_version collision).
        cli_payload = report.to_cli_report()
        assert set(cli_payload) == EXPECTED_CLI_ENVELOPE_KEYS
        assert "schema" not in cli_payload
        assert "schema_version" not in cli_payload
        assert cli_payload["version"] == __version__
        assert cli_payload["files"][0]["path"] == "contract.docx"

        sarif = report.to_sarif()
        assert sarif["version"] == "2.1.0"
        assert sarif["runs"][0]["results"] == []

    assert from_str.to_dict() == from_path.to_dict()
    assert from_bytes.to_dict() == from_path.to_dict()
    assert from_stream.to_dict() == from_path.to_dict()
    assert from_pkg.to_dict() == from_path.to_dict()

    without_cov = verify(base_docx, coverage=False, label="contract.docx")
    assert without_cov.coverage is None
    assert set(without_cov.to_dict()) == EXPECTED_VERIFICATION_DICT_KEYS
    assert "clean" in without_cov.verdict
    assert "clean" in without_cov.to_text()


def test_verify_against_introduced_and_expect(base_docx: Path, tmp_path: Path) -> None:
    # Source already has one STY001; edited inherits STY001 and introduces CMT001.
    source = _break_style(base_docx, tmp_path / "source.docx")
    edited = _break_comment_end(source, tmp_path / "edited.docx")

    report = verify(
        edited,
        against=source,
        introduced=True,
        expect=["CMT001"],
        coverage=True,
    )
    assert report.passed is True
    assert report.exit_code == 0
    assert report.introduced is True
    assert report.sha256 == hashlib.sha256(edited.read_bytes()).hexdigest()
    assert report.source_sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    assert [s.finding.code for s in report.suppressed] == ["STY001"]
    assert [e.finding.code for e in report.expected] == ["CMT001"]
    assert report.findings == ()

    as_dict = report.to_dict()
    assert set(as_dict) == EXPECTED_VERIFICATION_DICT_KEYS
    assert as_dict["schema"] == VERIFICATION_REPORT_SCHEMA
    assert as_dict["introduced"] is True

    text = report.to_text(show_suppressed=True)
    assert "[expected]" in text
    assert "[hidden] STY001" in text

    cli_payload = report.to_cli_report()
    assert set(cli_payload) == EXPECTED_CLI_ENVELOPE_KEYS | {"introduced"}
    assert cli_payload["introduced"] is True
    assert "expected" in cli_payload["files"][0]
    assert len(cli_payload["files"][0]["expected"]) == 1
    assert len(cli_payload["files"][0]["suppressed"]) == 1

    sarif = report.to_sarif()
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"][0]["results"]) == 2


def test_verify_matches_cli_findings_on_same_files(
    base_docx: Path, runs_dir: Path, capsys,
) -> None:
    fast = runs_dir / "t4_fast_fee" / "agreement.docx"
    deck = ROOT / "corpus" / "deck.pptx"
    cases: list[tuple[Path, Path | None, bool]] = [
        (base_docx, None, False),
        (fast, base_docx, False),
        (fast, base_docx, True),
    ]
    if deck.is_file():
        cases.append((deck, None, False))

    for target, source, introduced_flag in cases:
        argv = ["check", str(target), "--no-config", "--json", "--coverage"]
        if source is not None:
            argv.extend(["--against", str(source)])
        if introduced_flag:
            argv.append("--introduced")
        cli_rc = cli.main(argv)
        cli_json = json.loads(capsys.readouterr().out)

        report = verify(
            target,
            against=source,
            introduced=introduced_flag,
            coverage=True,
        )
        assert report.exit_code == cli_rc
        assert [f.as_dict() for f in report.findings] == cli_json["files"][0]["findings"]
        assert report.to_cli_report() == cli_json


DECK = ROOT / "corpus" / "deck.pptx"
MAIN_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
MACRO_MESSAGE = (
    "macro-enabled PowerPoint presentations (.pptm/.potm/.ppsm) are not supported; "
    "presentation checks were not run"
)


def _assert_macro_refusal(findings, main="ppt/presentation.xml"):
    assert [(f.code, f.severity, f.message, f.part) for f in findings] == [
        ("PKG006", Severity.ERROR, MACRO_MESSAGE, main),
    ]


def _assert_macro_coverage(coverage):
    items = {item.id: item for item in coverage.items}
    assert items["package.read"].status == CoverageStatus.CHECKED
    assert items["pptx.package-integrity"].status == CoverageStatus.CHECKED
    assert not any(identifier.startswith("docx.") for identifier in items)
    assert "pptx.slide-order" in items
    for item in coverage.items:
        if item.id.startswith("pptx.") and item.id != "pptx.package-integrity":
            assert item.status == CoverageStatus.UNSUPPORTED
            assert "macro" in item.reason.lower()


def _assert_macro_routing(source):
    for checker in (check, check_pptx, runner.run_checks, source_findings):
        _assert_macro_refusal(checker(source))
    report = verify(source)
    assert report.exit_code == 1
    _assert_macro_refusal(report.findings)
    _assert_macro_coverage(report.coverage)
    assert coverage_for(source, list(report.findings)) == report.coverage


@pytest.mark.parametrize("extension", [".pptm", ".POTM", ".ppsm"])
def test_macro_extension_refuses_an_ordinary_deck_only_by_path(tmp_path, extension):
    path = tmp_path / ("deck" + extension)
    raw = DECK.read_bytes()
    path.write_bytes(raw)

    for source in (path, LoadedPackage.open(path)):
        _assert_macro_routing(source)

    # A reporting label cannot give pathless, non-macro content a macro suffix.
    report = verify(raw, label=path.name)
    assert any(f.code.startswith("PPT") for f in report.findings)
    assert all(f.code != "PKG006" for f in report.findings)


@pytest.mark.parametrize("kind,suffix", [
    ("presentation", ".pptx"), ("template", ".docx"), ("slideshow", ".unknown"),
])
def test_macro_content_type_refuses_the_package_even_without_its_extension(
    tmp_path, kind, suffix,
):
    types = read_part(DECK, "[Content_Types].xml")
    assert MAIN_TYPE in types
    macro_type = f"application/vnd.ms-powerpoint.{kind}.macroEnabled.main+xml"
    path = repack(DECK, tmp_path / ("deck" + suffix), {
        "[Content_Types].xml": types.replace(MAIN_TYPE, macro_type).encode(),
    })
    for source in (path, path.read_bytes(), LoadedPackage.open(path.read_bytes())):
        _assert_macro_routing(source)


def test_macro_type_follows_office_document_relationship_and_extension_default(tmp_path, monkeypatch):
    # Leave the ordinary ppt/presentation.xml as a decoy. The actual main part
    # is in the same directory, with an extension whose Default declares the type.
    main = "ppt/show.deck"
    macro_type = "application/vnd.ms-powerpoint.slideshow.macroEnabled.main+xml"
    types = read_part(DECK, "[Content_Types].xml")
    decl = f'<Default Extension="deck" ContentType="{macro_type}"/>'
    rels = read_part(DECK, "_rels/.rels")
    path = repack(DECK, tmp_path / "ordinary.pptx", {
        "[Content_Types].xml": types.replace("</Types>", decl + "</Types>").encode(),
        "_rels/.rels": rels.replace("ppt/presentation.xml", main).encode(),
        main: read_part(DECK, "ppt/presentation.xml").encode(),
        "ppt/_rels/show.deck.rels": read_part(DECK, "ppt/_rels/presentation.xml.rels").encode(),
    })
    # Refusal applies before either findings or coverage tries to read layouts.
    def unexpected_layout(*args, **kwargs):
        pytest.fail("macro-enabled input reached the layout reader")

    monkeypatch.setattr("ooxml_integrity.pptx_checks.read_deck", unexpected_layout)
    monkeypatch.setattr("ooxml_integrity.coverage.read_deck", unexpected_layout)
    _assert_macro_refusal(verify(path).findings, main=main)


@pytest.mark.parametrize("kind,extension", [
    ("presentation", ".pptx"), ("template", ".potx"), ("slideshow", ".ppsx"),
])
def test_supported_main_type_takes_precedence_over_unrelated_macro_declaration(
    tmp_path, kind, extension, monkeypatch,
):
    # A single blank slide needs no font metrics. Keep the machine capability
    # probe independent of the installed fonts for this clean routing control.
    monkeypatch.setattr("ooxml_integrity.pptx_checks.measurement_available", lambda: (True, ""))
    blank = tmp_path / "blank.pptx"
    pres = Presentation()
    pres.slides.add_slide(pres.slide_layouts[6])
    pres.save(blank)
    types = etree.fromstring(read_part(blank, "[Content_Types].xml").encode())
    override, = types.findall('{*}Override[@PartName="/ppt/presentation.xml"]')
    override.set("ContentType", MAIN_TYPE.replace(".presentation.main", f".{kind}.main"))
    # The macro Default is overridden for the presentation's main part.
    default, = types.findall('{*}Default[@Extension="xml"]')
    default.set("ContentType", "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml")
    path = repack(blank, tmp_path / ("deck" + extension), {
        "[Content_Types].xml": etree.tostring(types),
    })
    for source in (path, path.read_bytes()):
        findings = runner.run_checks(source)
        assert findings == source_findings(source) == []
        items = {item.id: item for item in coverage_for(source, findings).items}
        assert items["pptx.slide-order"].status == CoverageStatus.CHECKED


def test_ordinary_deck_with_non_deck_path_uses_word_checks_and_coverage(tmp_path):
    path = tmp_path / "deck.docx"
    path.write_bytes(DECK.read_bytes())
    for source in (path, LoadedPackage.open(path)):
        findings = runner.run_checks(source)
        assert any(f.code == "PKG006" and "macro" not in f.message for f in findings)
        assert not any(f.code.startswith("PPT") for f in findings)
        assert source_findings(source) == findings
        coverage = coverage_for(source, findings)
        assert not any(item.id.startswith("pptx.") and
                       item.status in (CoverageStatus.CHECKED, CoverageStatus.ESTIMATED)
                       for item in coverage.items)


def test_macro_refusal_preserves_package_errors(tmp_path):
    malformed_part = "ppt/slides/slide1.xml"
    invalid_xml = repack(DECK, tmp_path / "broken.pptm", {malformed_part: b"<broken"})
    findings = verify(invalid_xml).findings
    assert {(f.code, f.part) for f in findings} == {
        ("XML001", malformed_part), ("PKG006", "ppt/presentation.xml"),
    }
    unreadable = tmp_path / "unreadable.potm"
    unreadable.write_bytes(b"not a zip")
    assert [f.code for f in verify(unreadable).findings] == ["PKG002"]


def test_unfinished_macro_package_check_has_skipped_coverage(tmp_path, monkeypatch):
    path = tmp_path / "deck.pptm"
    path.write_bytes(DECK.read_bytes())

    def check_relationships(inspector):
        raise RuntimeError("forced package check failure")

    monkeypatch.setattr(PresentationInspector, "CHECKS", tuple(
        check_relationships if c.__name__ == "check_relationships" else c
        for c in PresentationInspector.CHECKS
    ))
    report = verify(path)
    assert {f.code for f in report.findings} == {"PKG006", "INT001"}
    items = {item.id: item for item in report.coverage.items}
    assert items["package.read"].status == CoverageStatus.CHECKED
    assert items["pptx.package-integrity"].status == CoverageStatus.SKIPPED
    assert "INT001" in items["pptx.package-integrity"].reason
    assert items["pptx.slide-order"].status == CoverageStatus.UNSUPPORTED


def test_macro_suffix_on_word_document_refuses_only_the_named_input(base_docx, tmp_path):
    path = tmp_path / "word.pptm"
    raw = base_docx.read_bytes()
    path.write_bytes(raw)
    _assert_macro_refusal(verify(path).findings, main="word/document.xml")
    assert verify(raw).passed

    # A Word-to-Word comparison would succeed. The unsupported source suffix
    # prevents it, including when --introduced also self-checks the source.
    report = verify(base_docx, against=path, introduced=True)
    assert [(f.code, f.severity) for f in report.findings] == [("FID000", Severity.ERROR)]
    assert report.exit_code == 1
    assert report.suppressed == ()
    assert verify(base_docx, against=raw, introduced=True).passed


def test_strict_macro_deck_receives_the_macro_refusal_before_strict_checks(tmp_path):
    from tests.test_strict_ooxml import _strict

    strict = _strict(DECK, tmp_path / "strict.pptx")
    assert [f.code for f in verify(strict).findings] == ["PKG009"]
    macro_type = "application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml"
    types = read_part(strict, "[Content_Types].xml").replace(MAIN_TYPE, macro_type)
    macro = repack(strict, tmp_path / "strict-macro.pptx", {"[Content_Types].xml": types.encode()})
    _assert_macro_refusal(verify(macro.read_bytes()).findings)
    _assert_macro_refusal(check_pptx(macro))


def test_verify_single_pass_zip_reads(
    base_docx: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    edited = _break_comment_end(base_docx, tmp_path / "edited.docx")
    opens: list[object] = []
    real_open = archive_mod._open_archive_with_stream

    def counting_open(source, limits):
        opens.append(source)
        return real_open(source, limits)

    monkeypatch.setattr(archive_mod, "_open_archive_with_stream", counting_open)

    report = verify(edited, against=base_docx, introduced=True, coverage=True)
    assert report.exit_code == 1
    assert len(opens) == 2


def test_verdict_separates_an_ignore_from_baseline_and_inherited_findings() -> None:
    path = "edited.docx"
    ignored = Finding("CMT005", Severity.ERROR, "orphaned")
    known = Finding("PKG004", Severity.WARN, "overrides")
    original = Finding("REL001", Severity.ERROR, "dangling")
    policy = Policy(ignores=[Ignore("CMT005", reason="in baseline")])
    allowance = make_baseline({path: [ignored, known, original]})["findings"]
    kept, hidden, _ = runner.apply_policy(
        path, [ignored, known, original], policy, allowance=allowance, inherited_from=[original],
    )
    assert kept == []
    verdict = runner.format_verdict(path, kept, Severity.ERROR, None, hidden=hidden)
    assert "1 finding(s) suppressed by config: CMT005" in verdict
    assert "1 finding(s) suppressed by baseline: PKG004" in verdict
    assert "1 finding(s) already in the original, not failing: REL001" in verdict


def test_verify_does_not_spend_the_callers_baseline(runs_dir: Path) -> None:
    """A baseline is the caller's record of what is accepted. `verify()` used
    to count it down in place, so the second of two identical calls failed on
    a finding the first one had hidden."""
    doc = runs_dir / "t4_fast_fee" / "agreement.docx"
    found = check(doc)
    assert [(f.code, f.severity) for f in found] == [("CMT005", Severity.ERROR)]
    baseline = make_baseline({str(doc): found})["findings"]
    recorded = dict(baseline)
    assert sum(recorded.values()) == 1

    reports = [verify(doc, baseline=baseline) for _ in range(3)]

    assert baseline == recorded
    for report in reports:
        assert report.passed and report.exit_code == runner.EXIT_OK
        assert report.findings == ()
        assert [(s.finding.code, s.reason) for s in report.suppressed] == [
            ("CMT005", "in baseline"),
        ]
        assert "suppressed by baseline" in report.verdict
        assert "suppressed by config" not in report.verdict

    # Controls: the baseline is what hides the finding, and one call still
    # counts, so a recorded count of zero hides nothing.
    for unaccepted in (None, {key: 0 for key in recorded}):
        report = verify(doc, baseline=unaccepted)
        assert not report.passed and report.exit_code == runner.EXIT_FINDINGS
        assert [(f.code, f.severity) for f in report.findings] == [
            ("CMT005", Severity.ERROR),
        ]
        assert report.suppressed == ()


def test_verify_leaves_its_arguments_as_they_were(
    base_docx: Path, runs_dir: Path,
) -> None:
    """Every argument `verify()` could write to, in one call made twice."""
    edited = bytearray((runs_dir / "t4_fast_fee" / "agreement.docx").read_bytes())
    source = io.BytesIO(base_docx.read_bytes())
    source.seek(11)
    policy = Policy(
        severity={"FID014": "off"},
        expectations=[Expectation("FID002", {"tag": "pStyle"}, reason="restyled")],
    )
    expect = [Expectation("FID001", {"tag": "commentReference"}), "FID001:before=2,after=1"]
    baseline = make_baseline({"edited.docx": check(edited)})["findings"]
    before = copy.deepcopy((bytes(edited), policy, expect, baseline))

    def run() -> VerificationReport:
        return verify(
            edited, against=source, policy=policy, expect=expect,
            baseline=baseline, introduced=True, label="edited.docx",
        )

    first, second = run(), run()

    assert (bytes(edited), policy, expect, baseline) == before
    assert source.tell() == 11 and not source.closed
    assert first.to_dict() == second.to_dict()
    # Each argument took part: nothing is left to fail on.
    assert first.passed and first.findings == ()
    assert sorted(e.finding.code for e in first.expected) == ["FID001", "FID002"]
    assert ("CMT005", "in baseline") in [
        (s.finding.code, s.reason) for s in first.suppressed
    ]
    assert "FID014" in {s.finding.code for s in first.suppressed}
    assert "suppressed by baseline: CMT005" in first.verdict
    assert "suppressed by config: FID014" in first.verdict


def test_verify_fail_closed_and_validation(
    base_docx: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing = verify(tmp_path / "absent.docx")
    assert missing.passed is False
    assert missing.exit_code == 1
    assert missing.sha256 is None
    assert [f.code for f in missing.findings] == ["PKG000"]

    corrupt = verify(b"not a zip", label="broken.docx")
    assert corrupt.passed is False
    assert corrupt.exit_code == 1
    assert corrupt.sha256 is None
    assert [f.code for f in corrupt.findings] == ["PKG002"]

    non_seekable = verify(_NonSeekableStream(), label="pipe.docx")  # type: ignore[arg-type]
    assert non_seekable.passed is False
    assert non_seekable.exit_code == 1
    assert non_seekable.sha256 is None
    assert [f.code for f in non_seekable.findings] == ["PKG002"]

    missing_source = verify(base_docx, against=tmp_path / "no-source.docx")
    assert missing_source.passed is False
    assert any(f.code == "FID000" for f in missing_source.findings)

    with pytest.raises(ValueError, match="introduced=True requires against"):
        verify(base_docx, introduced=True)

    with pytest.raises(ValueError, match="unknown profile"):
        verify(base_docx, profile="nonexistent")

    def boom(*args, **kwargs):
        raise RuntimeError("unexpected checker bug")

    monkeypatch.setattr(runner, "check", boom)
    with pytest.raises(RuntimeError, match="unexpected checker bug"):
        verify(base_docx)


def test_cli_json_out_single_pass_and_safety(
    base_docx: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    doc = tmp_path / "copy.docx"
    doc.write_bytes(base_docx.read_bytes())
    json_out = tmp_path / "report.json"
    sarif_out = tmp_path / "report.sarif"

    opens: list[object] = []
    real_open = archive_mod._open_archive_with_stream

    def counting_open(source, limits):
        opens.append(source)
        return real_open(source, limits)

    monkeypatch.setattr(archive_mod, "_open_archive_with_stream", counting_open)

    rc = cli.main([
        "check", str(doc),
        "--json-out", str(json_out),
        "--sarif", str(sarif_out),
        "--no-config",
    ])
    captured = capsys.readouterr()
    assert rc == cli.EXIT_OK
    assert "clean" in captured.out
    assert not captured.out.lstrip().startswith("{")
    assert len(opens) == 1

    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert set(payload) == EXPECTED_CLI_ENVELOPE_KEYS
    assert payload["version"] == __version__
    assert payload["files"][0]["path"] == str(doc)
    assert payload["files"][0]["summary"] == {"error": 0, "warn": 0, "info": 0}
    assert json.loads(sarif_out.read_text(encoding="utf-8"))["version"] == "2.1.0"

    # Refuses overwriting input document.
    original_bytes = doc.read_bytes()
    rc = cli.main(["check", str(doc), "--json-out", str(doc), "--no-config"])
    err = capsys.readouterr().err
    assert rc == cli.EXIT_USAGE
    assert "--json-out" in err
    assert doc.read_bytes() == original_bytes

    # Refuses sharing the same path between --json-out and --sarif, writing neither.
    shared = tmp_path / "shared.json"
    rc = cli.main([
        "check", str(doc),
        "--json-out", str(shared), "--sarif", str(shared), "--no-config",
    ])
    err = capsys.readouterr().err
    assert rc == cli.EXIT_USAGE
    assert "--json-out" in err and "--sarif" in err
    assert not shared.exists()

    # Refuses directory destination for --json-out before writing --sarif.
    bad_dir = tmp_path / "as-dir"
    bad_dir.mkdir()
    fresh_sarif = tmp_path / "fresh.sarif"
    rc = cli.main([
        "check", str(doc),
        "--json-out", str(bad_dir), "--sarif", str(fresh_sarif), "--no-config",
    ])
    err = capsys.readouterr().err
    assert rc == cli.EXIT_USAGE
    assert "--json-out" in err
    assert not fresh_sarif.exists()


def test_no_private_cli_imports_or_runner_duplicates() -> None:
    for rel in ("src/ooxml_integrity/mcp_server.py", "src/ooxml_integrity/anonymize.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "cli", f"{rel} must not import from cli"
                for alias in node.names:
                    assert alias.name != "cli", f"{rel} must not import cli"

    bridge_path = ROOT / "demo" / "bridge.py"
    if bridge_path.is_file():
        bridge_tree = ast.parse(bridge_path.read_text(encoding="utf-8"))
        for node in ast.walk(bridge_tree):
            if isinstance(node, ast.ImportFrom) and node.module == "ooxml_integrity.cli":
                for alias in node.names:
                    assert not alias.name.startswith("_"), (
                        f"demo/bridge.py must not import private cli.{alias.name}"
                    )

    # cli.py must not keep duplicate helpers; only _run_one stays as a thin
    # alias to runner.run_checks for the SHA-256-pinned research/revision_evidence.py.
    assert cli._run_one is runner.run_checks
    for removed in ("_head", "_has_gaps", "_print_human", "_print_coverage"):
        assert not hasattr(cli, removed), f"cli.{removed} should have moved to runner.py"
