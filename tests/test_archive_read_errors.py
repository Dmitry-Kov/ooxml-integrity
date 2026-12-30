"""A failed ZIP member read belongs to that document and must survive routing."""
from __future__ import annotations

import io
import json
import struct
import zipfile
import zlib

import pytest

from conftest import ROOT, run_cli
from test_mcp_server import INITIALIZED, call, exchange, init
from ooxml_integrity import (
    ERROR, CoverageStatus, LoadedPackage, PackageIssue, Policy, check, check_many, check_pptx,
    cli, compare, verify,
)
from ooxml_integrity.archive import read_package

DOCX = ROOT / "corpus/base.docx"
PPTX = ROOT / "corpus/deck.pptx"
DOCUMENT = "word/document.xml"
MEDIA = "word/media/chart.png"
CASES = [(DOCX, DOCUMENT), (DOCX, MEDIA), (PPTX, "ppt/presentation.xml"),
         (PPTX, "docProps/thumbnail.jpeg")]


def _damaged(path, part):
    """Damage the first deflate block of one member in a copy of the fixture."""
    data = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(part)
    assert info.compress_type == zipfile.ZIP_DEFLATED
    start = info.header_offset
    name_size, extra_size = struct.unpack_from("<HH", data, start + 26)
    data[start + 30 + name_size + extra_size] |= 0b110  # reserved block type
    return bytes(data)


@pytest.mark.parametrize("path,part", CASES)
def test_corrupt_member_is_one_error_and_skips_coverage(path, part):
    inspect = check if path == DOCX else check_pptx
    assert not any(f.code.startswith("PKG") for f in inspect(path))
    raw = _damaged(path, part)
    stream = io.BytesIO(raw)
    stream.seek(7)
    with pytest.raises(PackageIssue) as caught:
        LoadedPackage.open(stream)
    assert isinstance(caught.value.__cause__, zlib.error)
    assert stream.tell() == 7

    report = verify(stream)
    assert report.exit_code == 1 and report.sha256 is None
    assert stream.tell() == 7
    assert [(i.id, i.status) for i in report.coverage.items] == [
        ("package.read", CoverageStatus.SKIPPED),
    ]
    for findings in (inspect(raw), report.findings):
        assert [(f.code, f.severity, f.part) for f in findings] == [("PKG001", ERROR, part)]


@pytest.mark.parametrize("path,part", CASES)
def test_a_single_short_read_cannot_be_retried_into_a_pass(path, part, monkeypatch):
    original = zipfile.ZipExtFile.read
    failed = False

    def fail_once(member, *args, **kwargs):
        nonlocal failed
        if member.name == part and not failed:
            failed = True
            raise EOFError
        return original(member, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipExtFile, "read", fail_once)
    report = verify(path)
    assert failed
    assert [(f.code, f.severity, f.part) for f in report.findings] == [("PKG001", ERROR, part)]
    assert report.coverage.items[0].status == CoverageStatus.SKIPPED


@pytest.mark.parametrize("path,part", CASES)
def test_cli_json_keeps_the_next_document(path, part, tmp_path):
    broken = tmp_path / path.name
    broken.write_bytes(_damaged(path, part))
    run = run_cli("check", str(broken), str(DOCX), "--json", "--coverage", "--no-config")
    assert run.returncode == 1 and "Traceback" not in run.stderr
    bad, good = json.loads(run.stdout)["files"]
    assert bad["path"] == str(broken)
    assert [(f["code"], f["severity"], f["part"]) for f in bad["findings"]] == [
        ("PKG001", "error", part),
    ]
    assert bad["coverage"]["items"][0]["status"] == "skipped"
    assert good["path"] == str(DOCX) and good["findings"] == []
    assert good["coverage"]["items"][0]["status"] == "checked"


@pytest.mark.parametrize("part", [DOCUMENT, MEDIA])
def test_source_read_failure_stops_comparison_even_for_streamed_media(part, tmp_path):
    source = tmp_path / "original.docx"
    source.write_bytes(_damaged(DOCX, part))
    report = verify(DOCX, against=source, introduced=True)
    assert report.exit_code == 1 and report.source_sha256 is None
    assert [(f.code, f.severity) for f in report.findings] == [("FID000", ERROR)]
    assert part in report.findings[0].message
    assert report.suppressed == ()
    items = {i.id: i for i in report.coverage.items}
    assert items["package.read"].status == CoverageStatus.CHECKED
    assert items["docx.fidelity.main-story"].status == CoverageStatus.SKIPPED
    assert part in items["docx.fidelity.main-story"].reason

    run = run_cli("check", str(DOCX), "--against", str(source), "--introduced",
                  "--json", "--no-config")
    assert run.returncode == 1 and "Traceback" not in run.stderr
    [entry] = json.loads(run.stdout)["files"]
    assert [(f["code"], f["severity"]) for f in entry["findings"]] == [("FID000", "error")]


def test_a_failed_source_cannot_hide_findings_in_later_files(
    runs_dir, tmp_path, monkeypatch, capsys,
):
    # A retry would succeed and --introduced would absorb the missing comment.
    edited = runs_dir / "t4_fast_fee/agreement.docx"
    source = tmp_path / "original.docx"
    source.write_bytes(edited.read_bytes())
    original = zipfile.ZipFile.open
    attempts = []

    def fail_once(archive, info, *args, **kwargs):
        if archive.filename == str(source) and info.filename == MEDIA:
            attempts.append(info.filename)
            if len(attempts) == 1:
                raise EOFError
        return original(archive, info, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", fail_once)
    assert cli.main(["check", str(DOCX), str(edited), "--against", str(source),
                     "--introduced", "--coverage", "--json", "--no-config"]) == 1
    first, second = json.loads(capsys.readouterr().out)["files"]
    assert attempts == [MEDIA]
    assert [f["code"] for f in first["findings"]] == ["FID000"]
    assert {f["code"] for f in second["findings"]} == {"FID000", "CMT005"}
    assert second["suppressed"] == []


def test_mcp_keeps_serving_after_member_failures(tmp_path):
    broken = tmp_path / "source.docx"
    broken.write_bytes(_damaged(DOCX, MEDIA))
    replies = exchange(
        init(), INITIALIZED,
        call("check", {"path": str(broken)}),
        call("compare", {"source": str(broken), "edited": str(DOCX)}, rid=2),
        call("check", {"path": str(DOCX)}, rid=3),
    )
    assert [r["id"] for r in replies] == [0, 1, 2, 3]
    results = [r["result"]["structuredContent"] for r in replies[1:]]
    assert [r["exit_code"] for r in results] == [1, 1, 0]
    assert [[f["code"] for f in r["report"]["files"][0]["findings"]]
            for r in results] == [["PKG001"], ["FID000"], []]


def test_python_batch_and_direct_readers_keep_the_member_error():
    broken = _damaged(DOCX, DOCUMENT)
    bad, good = check_many([broken, DOCX.read_bytes()]).values()
    assert [(f.code, f.severity, f.part) for f in bad] == [("PKG001", ERROR, DOCUMENT)]
    assert good == []
    for read in (read_package, lambda data: compare(data, DOCX)):
        with pytest.raises(PackageIssue) as caught:
            read(broken)
        assert (caught.value.code, caught.value.part) == ("PKG001", DOCUMENT)


def test_unreadable_deck_still_refuses_a_requested_comparison(tmp_path):
    deck = tmp_path / "broken.pptx"
    deck.write_bytes(b"not a ZIP")
    config = tmp_path / "project.toml"
    config.write_text('[severity]\nPKG002 = "off"\n', encoding="utf-8")
    policy = Policy.load(config)
    assert verify(deck, policy=policy).passed
    report = verify(deck, against=DOCX, policy=policy)
    assert report.exit_code == 1
    assert [(f.code, f.severity) for f in report.findings] == [("FID000", ERROR)]
    assert [s.finding.code for s in report.suppressed] == ["PKG002"]
    assert report.coverage.items[0].status == CoverageStatus.SKIPPED

    run = run_cli("check", str(deck), "--against", str(DOCX), "--config", str(config), "--json")
    assert run.returncode == 1
    [entry] = json.loads(run.stdout)["files"]
    assert [f["code"] for f in entry["findings"]] == ["FID000"]


@pytest.mark.parametrize("error,code", [
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"), "PKG001"),
    (OSError("read failed"), "PKG002"),
    (NotImplementedError("unsupported method"), "PKG002"),
])
def test_member_open_errors_keep_their_classification_and_part(monkeypatch, error, code):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(zipfile.ZipFile, "open", fail)
    with pytest.raises(PackageIssue) as caught:
        read_package(DOCX, members=[DOCUMENT])
    assert caught.value.__cause__ is error
    assert (caught.value.code, caught.value.part) == (code, DOCUMENT)
