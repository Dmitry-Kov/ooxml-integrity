"""One check per file, including when the caller requests a coverage inventory."""
from __future__ import annotations

import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from conftest import repack
from ooxml_integrity import (
    ERROR, CoverageStatus, LoadedPackage, PackageIssue, check, check_pptx, cli,
    compare, coverage, coverage_for, fidelity, fonts, pptx_checks, verify,
)
from ooxml_integrity.mcp_server import Server
from ooxml_integrity.policy import Ignore, Policy
from test_note_revisions import package as note_package
from test_pptx_autofit_coverage import make_deck, metrics as metrics


def track(monkeypatch, module, name, *, implementation=None):
    """Count work through both the check and the standalone inventory imports."""
    spy = Mock(wraps=implementation or getattr(module, name))
    monkeypatch.setattr(module, name, spy)
    monkeypatch.setattr(coverage, name, spy)
    return spy


def item(report, identifier):
    return next(i for i in report.items if i.id == identifier)


def test_docx_uses_the_same_assessments_for_findings_and_coverage(
        base_docx, tmp_path, monkeypatch):
    source = LoadedPackage.open(base_docx)
    edited = source.parts[source.main].replace(
        b"professional indemnity insurance", b"shipping insurance",
    )
    target = LoadedPackage.open(repack(base_docx, tmp_path / "edited.docx", {source.main: edited}))
    expected = check(target) + compare(source, target)
    inventories = [track(monkeypatch, fidelity, name) for name in (
        "revision_text_views", "pending_inventory", "note_revision_inventory",
    )]
    assessments = [track(monkeypatch, fidelity, name) for name in (
        "assess_revision_text_views", "assess_insertion_growth", "assess_note_revisions",
    )]

    for enabled in (True, False, True):
        report = verify(target, against=source, coverage=enabled)
        assert report.findings == tuple(expected)
        assert any(f.code == "FID009" and f.severity == ERROR for f in report.findings)
        assert [spy.call_count for spy in inventories] == [2, 2, 2]
        assert [spy.call_count for spy in assessments] == [1, 1, 1]
        if enabled:
            growth = item(report.coverage, "docx.fidelity.insertion-attribution")
            assert (growth.status, growth.count) == (CoverageStatus.ESTIMATED, 1)
            assert report.coverage == coverage_for(target, expected, source=source)
            assert [spy.call_count for spy in assessments] == [2, 2, 2]
        else:
            assert report.coverage is None
        for spy in inventories + assessments:
            spy.reset_mock()


def test_failed_comparison_discards_partial_results_before_policy(base_docx, monkeypatch):
    growth = track(monkeypatch, fidelity, "assess_insertion_growth")
    growth.side_effect = ValueError("interrupted")
    policy = Policy(ignores=[Ignore("FID000", reason="exercise filtering")])
    report = verify(base_docx, against=base_docx, policy=policy)
    assert growth.call_count == 1
    failure, = report.suppressed
    assert (failure.finding.code, failure.finding.severity) == ("FID000", ERROR)
    for surface in ("revision-text", "insertion-attribution", "note-revisions"):
        result = item(report.coverage, "docx.fidelity." + surface)
        assert result.status == CoverageStatus.SKIPPED
        assert result.reason == failure.finding.message


def test_list_marker_failure_leaves_revision_results_intact(base_docx, tmp_path, monkeypatch):
    source = repack(base_docx, tmp_path / "source.docx", {"word/numbering.xml": b"<broken"})
    assess = track(monkeypatch, fidelity, "assess_revision_text_views")
    report = verify(base_docx, against=source)
    failure, = report.findings
    assert (failure.code, failure.severity) == ("FID000", ERROR)
    assert item(report.coverage, "docx.fidelity.list-markers").status == CoverageStatus.SKIPPED
    assert item(report.coverage, "docx.fidelity.revision-text").status == CoverageStatus.CHECKED
    assert assess.call_count == 1
    assert report.coverage == coverage_for(base_docx, [failure], source=source)


def test_cli_and_mcp_keep_note_comparisons_local_to_one_pair(
        base_docx, tmp_path, monkeypatch, capsys):
    source, _ = note_package(base_docx, tmp_path / "source.docx", [[("ins", "note")]])
    lost, _ = note_package(source, tmp_path / "lost.docx", [[(None, "note")]])
    changed, _ = note_package(source, tmp_path / "changed.docx", [[(None, "other")]])
    expected = [coverage_for(p, check(p) + compare(source, p), source=source)
                for p in (lost, changed)]
    assert [item(c, "docx.fidelity.note-revisions").status for c in expected] == [
        CoverageStatus.CHECKED, CoverageStatus.SKIPPED,
    ]
    assess = track(monkeypatch, fidelity, "assess_note_revisions")
    assert cli.main(["check", str(lost), str(changed), "--against", str(source),
                     "--no-config", "--json", "--coverage-details", "--introduced"]) == 1
    files = json.loads(capsys.readouterr().out)["files"]
    assert [f["coverage"] for f in files] == [c.as_dict() for c in expected]
    assert any(f["code"] == "FID010" for f in files[0]["findings"])
    assert assess.call_count == 2

    reply = Server(no_config=True).run(str(lost), str(source), edited_name="edited")
    assert reply["report"]["files"][0]["coverage"] == expected[0].as_dict()
    assert assess.call_count == 3


@pytest.mark.parametrize("mode,status", [
    ("exact", CoverageStatus.CHECKED),
    ("approximate", CoverageStatus.ESTIMATED),
    ("substitute", CoverageStatus.ESTIMATED),
    ("unavailable", CoverageStatus.SKIPPED),
])
def test_pptx_measures_once_and_only_counts_eligible_shapes(
        tmp_path, metrics, monkeypatch, mode, status):
    target = LoadedPackage.open(make_deck(tmp_path, ["grow", "fixed"]))
    if mode == "substitute":
        face = replace(fonts.resolve_face("Test"), match="similar")
        monkeypatch.setattr(fonts, "resolve_face", lambda *args: face)
        monkeypatch.setattr(coverage, "resolve_face", lambda *args: face)
    if mode == "unavailable":
        monkeypatch.setattr("ooxml_integrity.pptx_layout._metrics_for", lambda run: None)
    layout = pptx_checks.layout_shape

    def measure(shape):
        result = layout(shape)
        # Grow-to-fit shapes still need diagnostics, but cannot lower confidence.
        if shape.autofit == "spAutoFit" or mode == "approximate":
            return replace(result, confident=False)
        return result

    read = track(monkeypatch, pptx_checks, "read_deck")
    measured = track(monkeypatch, pptx_checks, "layout_shape", implementation=measure)
    report = verify(target)
    overflow = item(report.coverage, "pptx.text-overflow")
    assert (overflow.status, overflow.count) == (status, 1)
    assert read.call_count == 1
    assert [call.args[0].name for call in measured.call_args_list] == ["grow-0", "fixed-1"]
    expected = check_pptx(target)
    assert report.findings == tuple(expected)
    read.reset_mock()
    measured.reset_mock()
    assert report.coverage == coverage_for(target, expected)
    assert read.call_count == 1
    assert measured.call_count == (1 if mode in ("exact", "approximate") else 0)


@pytest.mark.parametrize("error,code", [
    (PackageIssue("PKG009", "strict", part="ppt/presentation.xml"), "PKG009"),
    (ValueError("bad slide"), "PKG002"),
])
def test_unreadable_deck_is_not_retried_for_coverage(tmp_path, monkeypatch, error, code):
    read = track(monkeypatch, pptx_checks, "read_deck")
    read.side_effect = error
    target = make_deck(tmp_path, ["fixed"])
    report = verify(target)
    assert [(f.code, f.severity) for f in report.findings] == [(code, ERROR)]
    assert read.call_count == 1
    failure, = report.coverage.items
    assert failure.id == "package.read" and failure.status == CoverageStatus.SKIPPED
    assert report.coverage == coverage_for(target, list(report.findings))


def test_partial_layout_failure_stays_skipped_without_retry(tmp_path, metrics, monkeypatch):
    layout = pptx_checks.layout_shape

    def interrupted(shape):
        if shape.name == "fixed-1":
            raise ValueError("interrupted")
        return layout(shape)

    measured = track(monkeypatch, pptx_checks, "layout_shape", implementation=interrupted)
    report = verify(make_deck(tmp_path, ["fixed", "fixed", "fixed"]))
    assert [(f.code, f.severity) for f in report.findings] == [("INT001", ERROR)]
    overflow = item(report.coverage, "pptx.text-overflow")
    assert (overflow.status, overflow.count) == (CoverageStatus.SKIPPED, 3)
    assert "INT001" in overflow.reason
    assert measured.call_count == 2
