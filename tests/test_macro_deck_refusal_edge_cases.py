"""Contract edge-case tests for refusing macro-enabled PowerPoint decks.

Written from the contract (K1-K6) and clarifications (U1-U6) without inspecting
the implementation.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from conftest import ROOT, repack, run_cli
from ooxml_integrity import ERROR, ArchiveLimits, check, check_pptx, verify
from ooxml_integrity.coverage import coverage_for
from ooxml_integrity.introduced import source_findings
from ooxml_integrity.mcp_server import Server
from ooxml_integrity.package import LoadedPackage
from ooxml_integrity.runner import run_checks

CT_PRES = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.presentation.main+xml"
)
CT_TMPL = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.template.main+xml"
)
CT_SHOW = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.slideshow.main+xml"
)

CT_PPTM = b"application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml"
CT_POTM = b"application/vnd.ms-powerpoint.template.macroEnabled.main+xml"
CT_PPSM = b"application/vnd.ms-powerpoint.slideshow.macroEnabled.main+xml"

MACRO_SUFFIXES = [
    pytest.param(".pptm", id="pptm"),
    pytest.param(".potm", id="potm"),
    pytest.param(".ppsm", id="ppsm"),
]

MACRO_TYPES = [
    pytest.param("presentation", CT_PPTM, id="ct-pptm"),
    pytest.param("template", CT_POTM, id="ct-potm"),
    pytest.param("show", CT_PPSM, id="ct-ppsm"),
]

MACRO_PAIRS = [
    pytest.param(".pptm", CT_PPTM, id="pptm-native"),
    pytest.param(".potm", CT_POTM, id="potm-native"),
    pytest.param(".ppsm", CT_PPSM, id="ppsm-native"),
]

REGULAR_DECK_PAIRS = [
    pytest.param(".pptx", CT_PRES, id="pptx"),
    pytest.param(".potx", CT_TMPL, id="potx"),
    pytest.param(".ppsx", CT_SHOW, id="ppsx"),
]

_REFUSAL_HINT = re.compile(
    r"(macro|pptm|potm|ppsm).*(not supported|unsupported|not run|were not)"
    r"|(not supported|unsupported|not run|were not).*(macro|pptm|potm|ppsm)",
    re.I | re.S,
)
_MACRO_REASON_HINT = re.compile(r"macro|pptm|potm|ppsm", re.I)


@pytest.fixture(scope="session")
def source_deck() -> Path:
    p = ROOT / "corpus" / "deck.pptx"
    if not p.exists():
        pytest.skip("corpus/deck.pptx is missing")
    return p


def _make_deck(src: Path, dst: Path, content_type: bytes = CT_PRES) -> Path:
    with zipfile.ZipFile(src) as z:
        ct_xml = z.read("[Content_Types].xml")
    assert CT_PRES in ct_xml
    if content_type == CT_PRES:
        shutil.copy(src, dst)
        return dst
    return repack(src, dst, {"[Content_Types].xml": ct_xml.replace(CT_PRES, content_type)})


def _as_dicts(findings) -> list[dict]:
    return [f if isinstance(f, dict) else f.as_dict() for f in findings]


def _assert_single_macro_refusal(findings) -> None:
    """Assert K2: exactly one PKG006 ERROR naming macro-deck refusal, no PPT*/REL003."""
    rows = _as_dicts(findings)
    assert not any(r["code"].startswith("PPT") for r in rows), rows
    assert not any(r["code"] == "REL003" for r in rows), rows
    assert len(rows) == 1, rows
    f = rows[0]
    assert f["code"] == "PKG006"
    assert f["severity"] == "error"
    assert _REFUSAL_HINT.search(f["message"]), f"unexpected PKG006 message: {f['message']!r}"


def _cov_items(cov) -> list[dict]:
    if isinstance(cov, dict):
        return cov["items"]
    return [item.as_dict() for item in cov.items]


def _assert_macro_deck_coverage(cov) -> None:
    """Assert U3: pptx.* family; package.read and pptx.package-integrity checked;
    all other pptx.* items unsupported with a reason naming macro presentations;
    no docx.* items.
    """
    items = _cov_items(cov)
    by_id = {i["id"]: i for i in items}
    assert not any(i["id"].startswith("docx.") for i in items), items
    assert by_id.get("package.read", {}).get("status") == "checked", items
    assert by_id.get("pptx.package-integrity", {}).get("status") == "checked", items

    other_pptx = [
        i for i in items
        if i["id"].startswith("pptx.") and i["id"] != "pptx.package-integrity"
    ]
    assert other_pptx, items
    for item in other_pptx:
        assert item["status"] == "unsupported", item
        assert _MACRO_REASON_HINT.search(item.get("reason", "")), item


def _cov_sig(cov) -> list[tuple[str, str]]:
    return [(i["id"], i["status"]) for i in _cov_items(cov)]


# -------------------------------------------- K1 & K5: Detection combinations

@pytest.mark.parametrize("suffix", MACRO_SUFFIXES)
def test_macro_suffix_with_regular_content_type_refused_by_path_checked_by_bytes(
    tmp_path, source_deck, suffix,
):
    """K1 + K5: regular deck renamed to .pptm/.potm/.ppsm is refused by path, checked as bytes."""
    renamed = _make_deck(source_deck, tmp_path / f"renamed{suffix}", CT_PRES)
    ref_findings = _as_dicts(check_pptx(source_deck))
    assert any(f["code"].startswith("PPT") for f in ref_findings)

    _assert_single_macro_refusal(check(renamed))
    _assert_single_macro_refusal(check_pptx(renamed))
    _assert_single_macro_refusal(run_checks(renamed))
    _assert_single_macro_refusal(run_checks(LoadedPackage.open(renamed)))
    rep_path = verify(renamed)
    assert rep_path.exit_code == 1
    _assert_single_macro_refusal(rep_path.findings)
    _assert_macro_deck_coverage(rep_path.coverage)

    raw = renamed.read_bytes()
    assert _as_dicts(check_pptx(raw)) == ref_findings
    rep_bytes = verify(raw)
    assert rep_bytes.exit_code == 1
    assert _as_dicts(rep_bytes.findings) == ref_findings


@pytest.mark.parametrize("suffix,regular_ct", REGULAR_DECK_PAIRS)
@pytest.mark.parametrize("_kind,macro_ct", MACRO_TYPES)
def test_regular_deck_suffix_with_macro_content_type_is_refused(
    tmp_path, source_deck, suffix, regular_ct, _kind, macro_ct,
):
    """K1: macro ContentType triggers refusal even on .pptx/.potx/.ppsx paths and raw bytes."""
    del regular_ct
    deck = _make_deck(source_deck, tmp_path / f"disguised{suffix}", macro_ct)
    raw = deck.read_bytes()

    for target in (deck, raw):
        _assert_single_macro_refusal(check(target))
        _assert_single_macro_refusal(check_pptx(target))
        rep = verify(target)
        assert rep.exit_code == 1
        _assert_single_macro_refusal(rep.findings)
        _assert_macro_deck_coverage(rep.coverage)

    _assert_single_macro_refusal(run_checks(LoadedPackage.open(deck)))
    _assert_single_macro_refusal(run_checks(LoadedPackage.open(raw)))


@pytest.mark.parametrize("_kind,macro_ct", MACRO_TYPES)
def test_docx_suffix_with_macro_presentation_content_type_is_refused(
    tmp_path, source_deck, _kind, macro_ct,
):
    """K1: second condition (macro ContentType) applies for any suffix, including .docx."""
    deck = _make_deck(source_deck, tmp_path / "macro_in_docx.docx", macro_ct)
    _assert_single_macro_refusal(check(deck))
    _assert_single_macro_refusal(check_pptx(deck))
    rep = verify(deck)
    assert rep.exit_code == 1
    _assert_single_macro_refusal(rep.findings)
    _assert_macro_deck_coverage(rep.coverage)


@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_native_macro_deck_refused_across_all_entry_points(tmp_path, source_deck, suffix, macro_ct):
    """K2: native .pptm/.potm/.ppsm refused identically across every entry point."""
    deck = _make_deck(source_deck, tmp_path / f"native{suffix}", macro_ct)
    raw = deck.read_bytes()

    for target in (deck, raw):
        _assert_single_macro_refusal(check(target))
        _assert_single_macro_refusal(check_pptx(target))
        _assert_single_macro_refusal(source_findings(target))
        rep = verify(target)
        assert rep.exit_code == 1
        assert rep.passed is False
        _assert_single_macro_refusal(rep.findings)
        _assert_macro_deck_coverage(rep.coverage)

    pkg_path = LoadedPackage.open(deck)
    pkg_bytes = LoadedPackage.open(raw)
    _assert_single_macro_refusal(run_checks(pkg_path))
    _assert_single_macro_refusal(run_checks(pkg_bytes))
    _assert_single_macro_refusal(source_findings(pkg_path))
    _assert_single_macro_refusal(source_findings(pkg_bytes))

    proc_human = run_cli("check", str(deck), "--no-config")
    assert proc_human.returncode == 1
    assert "PKG006" in proc_human.stdout

    proc_json = run_cli("check", str(deck), "--no-config", "--json", "--coverage")
    assert proc_json.returncode == 1
    entry = json.loads(proc_json.stdout)["files"][0]
    _assert_single_macro_refusal(entry["findings"])
    _assert_macro_deck_coverage(entry["coverage"])

    server = Server(no_config=True)
    server.handle({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    })
    mcp_res = server.call({"name": "check", "arguments": {"path": str(deck)}})
    assert mcp_res["isError"] is False
    sc = mcp_res["structuredContent"]
    assert sc["exit_code"] == 1
    mcp_file = sc["report"]["files"][0]
    _assert_single_macro_refusal(mcp_file["findings"])
    _assert_macro_deck_coverage(mcp_file["coverage"])


def test_regular_presentation_bytes_control_still_checked(source_deck):
    """K4 + K5 control: raw bytes of a normal .pptx are still checked as a presentation."""
    raw = source_deck.read_bytes()
    expected = _as_dicts(check_pptx(source_deck))
    assert any(f["code"].startswith("PPT") for f in expected)

    assert _as_dicts(check_pptx(raw)) == expected
    rep = verify(raw)
    assert rep.exit_code == 1
    assert _as_dicts(rep.findings) == expected
    assert any(i["id"].startswith("pptx.") and i["status"] in ("checked", "estimated")
               for i in _cov_items(rep.coverage))


# -------------------------------------------- U1: Unreadable & package defects

@pytest.mark.parametrize("suffix", MACRO_SUFFIXES)
def test_u1_missing_macro_deck_reports_only_pkg000(tmp_path, suffix):
    """U1: missing .pptm/.potm/.ppsm gives only PKG000 ERROR, never PKG006."""
    missing = tmp_path / f"absent{suffix}"
    for findings in (check(missing), check_pptx(missing), run_checks(missing)):
        rows = _as_dicts(findings)
        assert [(r["code"], r["severity"]) for r in rows] == [("PKG000", "error")]

    proc = run_cli("check", str(missing), "--no-config", "--json", "--coverage")
    assert proc.returncode == 1
    entry = json.loads(proc.stdout)["files"][0]
    assert [(f["code"], f["severity"]) for f in entry["findings"]] == [("PKG000", "error")]
    assert not any(i["status"] in ("checked", "estimated") for i in _cov_items(entry["coverage"]))


@pytest.mark.parametrize("suffix", MACRO_SUFFIXES)
def test_u1_corrupt_zip_macro_deck_reports_only_pkg002(tmp_path, suffix):
    """U1: non-ZIP / corrupt .pptm/.potm/.ppsm gives only PKG002 ERROR, never PKG006."""
    bad = tmp_path / f"corrupt{suffix}"
    bad.write_bytes(b"not a zip archive at all")

    for findings in (check(bad), check_pptx(bad), run_checks(bad)):
        rows = _as_dicts(findings)
        assert [(r["code"], r["severity"]) for r in rows] == [("PKG002", "error")]

    proc = run_cli("check", str(bad), "--no-config", "--json", "--coverage")
    assert proc.returncode == 1
    entry = json.loads(proc.stdout)["files"][0]
    assert [(f["code"], f["severity"]) for f in entry["findings"]] == [("PKG002", "error")]
    assert not any(i["status"] in ("checked", "estimated") for i in _cov_items(entry["coverage"]))


def test_u1_over_budget_macro_deck_reports_only_pkg007(tmp_path, source_deck):
    """U1: over-budget .pptm gives only PKG007 ERROR, never PKG006."""
    deck = _make_deck(source_deck, tmp_path / "budget.pptm", CT_PPTM)
    tight = ArchiveLimits(max_entries=1)

    for findings in (
        check(deck, limits=tight),
        check_pptx(deck, limits=tight),
        run_checks(deck, limits=tight),
    ):
        rows = _as_dicts(findings)
        assert [(r["code"], r["severity"]) for r in rows] == [("PKG007", "error")]

    rep = verify(deck, limits=tight)
    assert rep.exit_code == 1
    assert [(f["code"], f["severity"]) for f in _as_dicts(rep.findings)] == [("PKG007", "error")]


def test_u1_unsafe_part_name_macro_deck_reports_only_pkg008(tmp_path):
    """U1: unsafe ZIP member path in .pptm gives only PKG008 ERROR, never PKG006."""
    bad = tmp_path / "unsafe.pptm"
    with zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("../escape.xml", b"<root/>")

    for findings in (check(bad), check_pptx(bad), run_checks(bad)):
        rows = _as_dicts(findings)
        assert [(r["code"], r["severity"]) for r in rows] == [("PKG008", "error")]

    rep = verify(bad)
    assert rep.exit_code == 1
    assert [(f["code"], f["severity"]) for f in _as_dicts(rep.findings)] == [("PKG008", "error")]


@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_u1_readable_macro_deck_with_package_defects_keeps_presentation_package_rules(
    tmp_path, source_deck, suffix, macro_ct,
):
    """U1: readable macro deck runs PresentationInspector package rules + PKG006, no PPT*/REL003."""
    # Uncovered member -> PKG005 ERROR; malformed related slide XML -> XML001 ERROR.
    base_broken_pptx = repack(
        source_deck,
        tmp_path / "broken.pptx",
        {
            "ppt/extra.unknownext": b"uncovered",
            "ppt/slides/slide1.xml": b"<broken",
        },
    )
    macro_broken = _make_deck(base_broken_pptx, tmp_path / f"broken{suffix}", macro_ct)

    # Control: extract the package findings PresentationInspector emits on broken.pptx
    # (excluding layout PPT* and read_deck abort PKG002).
    pptx_pkg_findings = [
        (f.code, f.severity.value, f.part)
        for f in check_pptx(base_broken_pptx)
        if not f.code.startswith("PPT") and f.code != "PKG002"
    ]
    assert ("PKG005", "error", "ppt/extra.unknownext") in pptx_pkg_findings
    assert ("XML001", "error", "ppt/slides/slide1.xml") in pptx_pkg_findings

    for findings in (
        check(macro_broken),
        check_pptx(macro_broken),
        verify(macro_broken).findings,
        verify(macro_broken.read_bytes()).findings,
    ):
        rows = _as_dicts(findings)
        assert not any(r["code"].startswith("PPT") for r in rows), rows
        assert not any(r["code"] == "REL003" for r in rows), rows
        pkg006 = [r for r in rows if r["code"] == "PKG006"]
        assert len(pkg006) == 1 and pkg006[0]["severity"] == "error", rows
        assert _REFUSAL_HINT.search(pkg006[0]["message"]), pkg006[0]["message"]
        other = [(r["code"], r["severity"], r.get("part", "")) for r in rows if r["code"] != "PKG006"]
        assert other == pptx_pkg_findings


# -------------------------------------------- K3 & U3: Coverage consistency

@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_coverage_consistent_across_path_bytes_loaded_package_and_cli(
    tmp_path, source_deck, suffix, macro_ct,
):
    """K3 + U3: coverage_for(path), bytes, LoadedPackage and CLI agree on pptx.* unsupported."""
    deck = _make_deck(source_deck, tmp_path / f"cov{suffix}", macro_ct)
    raw = deck.read_bytes()
    findings = check_pptx(deck)
    _assert_single_macro_refusal(findings)

    cov_path = coverage_for(deck, findings)
    cov_bytes = coverage_for(raw, findings)
    cov_pkg_path = coverage_for(LoadedPackage.open(deck), findings)
    cov_pkg_bytes = coverage_for(LoadedPackage.open(raw), findings)

    proc = run_cli("check", str(deck), "--no-config", "--json", "--coverage")
    assert proc.returncode == 1
    cov_cli = json.loads(proc.stdout)["files"][0]["coverage"]

    for cov in (cov_path, cov_bytes, cov_pkg_path, cov_pkg_bytes, cov_cli):
        _assert_macro_deck_coverage(cov)

    expected_sig = _cov_sig(cov_path)
    assert _cov_sig(cov_bytes) == expected_sig
    assert _cov_sig(cov_pkg_path) == expected_sig
    assert _cov_sig(cov_pkg_bytes) == expected_sig
    assert _cov_sig(cov_cli) == expected_sig


# -------------------------------------------- U4: Content-type normalization

def test_u4_macro_content_type_case_parameters_and_override_part_case(tmp_path, source_deck):
    """U4: media_type normalization (case, MIME parameters, case-insensitive PartName)."""
    with zipfile.ZipFile(source_deck) as z:
        ct_xml = z.read("[Content_Types].xml")
    assert b'PartName="/ppt/presentation.xml"' in ct_xml
    assert CT_PRES in ct_xml

    mutated_ct = ct_xml.replace(
        b'PartName="/ppt/presentation.xml"',
        b'PartName="/PPT/PRESENTATION.XML"',
    ).replace(
        CT_PRES,
        b"Application/Vnd.Ms-Powerpoint.Presentation.MacroEnabled.Main+Xml; charset=utf-8",
    )
    deck = repack(source_deck, tmp_path / "normalized.pptx", {"[Content_Types].xml": mutated_ct})

    for target in (deck, deck.read_bytes()):
        _assert_single_macro_refusal(check(target))
        _assert_single_macro_refusal(check_pptx(target))
        rep = verify(target)
        assert rep.exit_code == 1
        _assert_single_macro_refusal(rep.findings)
        _assert_macro_deck_coverage(rep.coverage)


def test_u4_macro_content_type_declared_via_default_extension(tmp_path, source_deck):
    """U4: macro ContentType declared through <Default Extension="xml"> (no Override)."""
    with zipfile.ZipFile(source_deck) as z:
        ct_xml = z.read("[Content_Types].xml").decode("utf-8")

    # Remove the Override for /ppt/presentation.xml and set Default Extension="xml" to CT_PPTM.
    ct_no_override = re.sub(
        r'<Override[^>]*PartName="/ppt/presentation\.xml"[^>]*/>',
        "",
        ct_xml,
    )
    assert "/ppt/presentation.xml" not in ct_no_override
    ct_default_macro = ct_no_override.replace(
        'Extension="xml" ContentType="application/xml"',
        f'Extension="xml" ContentType="{CT_PPTM.decode()}"',
    )
    assert CT_PPTM.decode() in ct_default_macro

    deck = repack(
        source_deck,
        tmp_path / "default_ct.pptx",
        {"[Content_Types].xml": ct_default_macro.encode("utf-8")},
    )
    for target in (deck, deck.read_bytes()):
        _assert_single_macro_refusal(check(target))
        _assert_single_macro_refusal(check_pptx(target))
        rep = verify(target)
        assert rep.exit_code == 1
        _assert_single_macro_refusal(rep.findings)
        _assert_macro_deck_coverage(rep.coverage)


# -------------------------------------------- U5: DOCX renamed to macro suffix

@pytest.mark.parametrize("suffix", MACRO_SUFFIXES)
def test_u5_docx_renamed_to_macro_suffix_refused_by_path_checked_as_docx_by_bytes(
    tmp_path, base_docx, suffix,
):
    """U5: regular .docx renamed to .pptm/.potm/.ppsm is refused by path, checked as .docx as bytes."""
    renamed = tmp_path / f"doc{suffix}"
    shutil.copy(base_docx, renamed)

    # By path: refused as macro-enabled deck (PKG006 ERROR), no PPT*/REL003, pptx.* unsupported.
    _assert_single_macro_refusal(check(renamed))
    _assert_single_macro_refusal(check_pptx(renamed))
    rep_path = verify(renamed)
    assert rep_path.exit_code == 1
    _assert_single_macro_refusal(rep_path.findings)
    _assert_macro_deck_coverage(rep_path.coverage)

    # As raw bytes: no path extension, WordprocessingML content type -> checked normally as .docx.
    raw = renamed.read_bytes()
    assert check(raw) == []
    rep_bytes = verify(raw)
    assert rep_bytes.exit_code == 0
    assert list(rep_bytes.findings) == []
    assert any(i["id"].startswith("docx.") and i["status"] == "checked"
               for i in _cov_items(rep_bytes.coverage))


# -------------------------------------------- U6: Strict Open XML in macro deck

def test_u6_strict_open_xml_in_macro_deck_reports_only_pkg006_not_pkg009(tmp_path, source_deck):
    """U6: Strict presentation with .pptm or macro ContentType gives PKG006 only, never PKG009."""
    with zipfile.ZipFile(source_deck) as z:
        pres_xml = z.read("ppt/presentation.xml")
    strict_pres = pres_xml.replace(
        b"http://schemas.openxmlformats.org/presentationml/2006/main",
        b"http://purl.oclc.org/ooxml/presentationml/main",
    )
    assert b"http://purl.oclc.org/ooxml/presentationml/main" in strict_pres

    # Clean control: Strict regular .pptx still reports PKG009 ERROR (not PKG006).
    strict_pptx = repack(source_deck, tmp_path / "strict.pptx", {"ppt/presentation.xml": strict_pres})
    ctrl_codes = [(f.code, f.severity.value) for f in check_pptx(strict_pptx)]
    assert ("PKG009", "error") in ctrl_codes
    assert not any(code == "PKG006" for code, _ in ctrl_codes)

    # Strict + .pptm extension -> only PKG006 ERROR, no PKG009.
    strict_pptm = repack(source_deck, tmp_path / "strict.pptm", {"ppt/presentation.xml": strict_pres})
    for findings in (check(strict_pptm), check_pptx(strict_pptm), verify(strict_pptm).findings):
        rows = _as_dicts(findings)
        assert not any(r["code"] == "PKG009" for r in rows), rows
        _assert_single_macro_refusal(rows)

    # Strict + .pptx extension + macro ContentType -> only PKG006 ERROR, no PKG009 (path & bytes).
    strict_macro_ct = _make_deck(strict_pptx, tmp_path / "strict_macro_ct.pptx", CT_PPTM)
    for target in (strict_macro_ct, strict_macro_ct.read_bytes()):
        for findings in (check(target), check_pptx(target), verify(target).findings):
            rows = _as_dicts(findings)
            assert not any(r["code"] == "PKG009" for r in rows), rows
            _assert_single_macro_refusal(rows)


# -------------------------------------------- K4: Unchanged controls & unknown suffixes

@pytest.mark.parametrize("suffix,ct", REGULAR_DECK_PAIRS)
def test_regular_decks_unchanged_controls(tmp_path, source_deck, suffix, ct):
    """K4: .pptx, .potx and .ppsx still run deck checks and report pptx.* coverage."""
    deck = _make_deck(source_deck, tmp_path / f"ok{suffix}", ct)
    expected = _as_dicts(check_pptx(source_deck))

    rep = verify(deck)
    assert rep.exit_code == 1
    assert _as_dicts(rep.findings) == expected
    assert any(i["id"] == "pptx.slide-order" and i["status"] == "checked"
               for i in _cov_items(rep.coverage))


def test_regular_docx_unchanged_control(base_docx):
    """K4: normal .docx still runs DOCX checks and reports docx.* coverage."""
    rep_path = verify(base_docx)
    rep_bytes = verify(base_docx.read_bytes())
    assert rep_path.exit_code == 0
    assert rep_bytes.exit_code == 0
    assert any(i["id"].startswith("docx.") and i["status"] == "checked"
               for i in _cov_items(rep_path.coverage))
    assert _cov_sig(rep_bytes.coverage) == _cov_sig(rep_path.coverage)


@pytest.mark.parametrize(
    "filename",
    [
        pytest.param("deck.bin", id="unknown-bin"),
        pytest.param("deck_no_ext", id="no-extension"),
        pytest.param("deck_as_word.docx", id="docx-extension"),
    ],
)
def test_non_deck_suffix_with_presentation_root_gives_word_pkg006_and_no_pptx_checked(
    tmp_path, source_deck, filename,
):
    """K4 + K3: non-deck suffix with p:presentation root gives Word PKG006 and never pptx.* checked."""
    path = _make_deck(source_deck, tmp_path / filename, CT_PRES)

    rep = verify(path)
    assert rep.exit_code == 1
    rows = _as_dicts(rep.findings)
    assert not any(r["code"].startswith("PPT") for r in rows), rows
    assert any(r["code"] == "PKG006" and r["severity"] == "error" for r in rows), rows

    raw_findings = run_checks(LoadedPackage.open(path))
    cov_path = coverage_for(path, raw_findings)
    cov_pkg = coverage_for(LoadedPackage.open(path), raw_findings)
    proc = run_cli("check", str(path), "--no-config", "--json", "--coverage")
    assert proc.returncode == 1
    cov_cli = json.loads(proc.stdout)["files"][0]["coverage"]

    for cov in (rep.coverage, cov_path, cov_pkg, cov_cli):
        pptx_items = [i for i in _cov_items(cov) if i["id"].startswith("pptx.")]
        assert not any(i["status"] in ("checked", "estimated") for i in pptx_items), pptx_items

    assert _cov_sig(cov_pkg) == _cov_sig(cov_path)
    assert _cov_sig(cov_cli) == _cov_sig(cov_path)


# -------------------------------------------- Case sensitivity, --against (U2), --introduced

@pytest.mark.parametrize(
    "suffix,macro_ct",
    [
        pytest.param(".PPTM", CT_PPTM, id="upper-PPTM"),
        pytest.param(".PoTm", CT_POTM, id="mixed-PoTm"),
        pytest.param(".PPSM", CT_PRES, id="upper-PPSM-regular-ct"),
    ],
)
def test_macro_suffix_letter_case_is_refused(tmp_path, source_deck, suffix, macro_ct):
    deck = _make_deck(source_deck, tmp_path / f"CASE{suffix}", macro_ct)
    proc = run_cli("check", str(deck), "--no-config", "--json", "--coverage")
    assert proc.returncode == 1
    entry = json.loads(proc.stdout)["files"][0]
    _assert_single_macro_refusal(entry["findings"])
    _assert_macro_deck_coverage(entry["coverage"])


@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_u2_macro_deck_with_against_and_introduced_emits_pkg006_and_fid000(
    tmp_path, source_deck, base_docx, suffix, macro_ct,
):
    """U2 + K6: --against on macro deck emits PKG006 + FID000 ERROR; --introduced hides neither."""
    macro = _make_deck(source_deck, tmp_path / f"m{suffix}", macro_ct)

    # Macro deck as edited against itself, without and with --introduced.
    for extra_args in ([], ["--introduced"]):
        proc = run_cli(
            "check", str(macro), "--against", str(macro), *extra_args,
            "--no-config", "--json", "--coverage",
        )
        assert proc.returncode == 1
        entry = json.loads(proc.stdout)["files"][0]
        kept = entry["findings"]
        assert not any(f["code"].startswith("PPT") for f in kept), kept
        assert not any(f["code"] == "REL003" for f in kept), kept
        assert [(f["code"], f["severity"]) for f in kept] == [
            ("PKG006", "error"),
            ("FID000", "error"),
        ]
        assert _REFUSAL_HINT.search(kept[0]["message"]), kept[0]["message"]
        assert entry["suppressed"] == []
        _assert_macro_deck_coverage(entry["coverage"])

    # Macro deck as edited against a regular deck.
    proc_vs_pptx = run_cli(
        "check", str(macro), "--against", str(source_deck), "--no-config", "--json",
    )
    assert proc_vs_pptx.returncode == 1
    kept_vs = json.loads(proc_vs_pptx.stdout)["files"][0]["findings"]
    assert [(f["code"], f["severity"]) for f in kept_vs] == [
        ("PKG006", "error"),
        ("FID000", "error"),
    ]

    # Macro deck as --against source for a DOCX (with and without --introduced): FID000 ERROR.
    _assert_single_macro_refusal(source_findings(macro))
    for extra_args in ([], ["--introduced"]):
        proc_docx = run_cli(
            "check", str(base_docx), "--against", str(macro), *extra_args,
            "--no-config", "--json",
        )
        assert proc_docx.returncode == 1
        docx_entry = json.loads(proc_docx.stdout)["files"][0]
        assert [(f["code"], f["severity"]) for f in docx_entry["findings"]] == [("FID000", "error")]


# -------------------------------------------- Baseline v4, SARIF, Config policy

@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_baseline_v4_never_hides_a_macro_deck_that_could_not_be_checked(
    tmp_path, source_deck, suffix, macro_ct,
):
    deck_a = _make_deck(source_deck, tmp_path / f"a{suffix}", macro_ct)
    deck_b = _make_deck(source_deck, tmp_path / f"b{suffix}", macro_ct)
    baseline = tmp_path / "baseline.json"

    write_proc = run_cli("check", str(deck_a), "--no-config", "--write-baseline", str(baseline))
    assert write_proc.returncode == 0
    doc = json.loads(baseline.read_text(encoding="utf-8"))
    assert doc["version"] == 4
    assert doc["findings"] == {}
    assert "PKG006" in write_proc.stderr

    # A v3 file written by an older checker could include this refusal.
    # Use the original fingerprint so the read-side guard is exercised too.
    from ooxml_integrity.policy import fingerprint

    refusal, = check(deck_a)
    assert refusal.code == "PKG006"
    doc["findings"] = {fingerprint(str(deck_a), refusal): 1}
    baseline.write_text(json.dumps(doc), encoding="utf-8")
    same_proc = run_cli("check", str(deck_a), "--no-config", "--baseline", str(baseline), "--json")
    assert same_proc.returncode == 1
    same_entry = json.loads(same_proc.stdout)["files"][0]
    _assert_single_macro_refusal(same_entry["findings"])
    assert same_entry["suppressed"] == []

    other_proc = run_cli("check", str(deck_b), "--no-config", "--baseline", str(baseline), "--json")
    assert other_proc.returncode == 1
    _assert_single_macro_refusal(json.loads(other_proc.stdout)["files"][0]["findings"])


@pytest.mark.parametrize("suffix,macro_ct", MACRO_PAIRS)
def test_sarif_reports_single_pkg006_error_on_macro_deck(tmp_path, source_deck, suffix, macro_ct):
    deck = _make_deck(source_deck, tmp_path / f"sarif{suffix}", macro_ct)
    sarif_path = tmp_path / "out.sarif"

    proc = run_cli("check", str(deck), "--no-config", "--sarif", str(sarif_path))
    assert proc.returncode == 1
    sarif = json.loads(sarif_path.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    results = sarif["runs"][0]["results"]
    assert [(r["ruleId"], r["level"]) for r in results] == [("PKG006", "error")]


def test_config_ignore_and_severity_override_for_pkg006_on_macro_deck(tmp_path, source_deck):
    decks = tmp_path / "decks"
    decks.mkdir()
    deck_match = _make_deck(source_deck, decks / "a.pptm", CT_PPTM)
    deck_other = _make_deck(source_deck, decks / "b.potm", CT_POTM)
    assert deck_match.is_file() and deck_other.is_file()

    def _run_here(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "ooxml_integrity.cli", *args],
            capture_output=True, text=True, cwd=tmp_path,
        )

    cfg_ignore = tmp_path / "ignore.toml"
    cfg_ignore.write_text(
        '[[ignore]]\n'
        'code = "PKG006"\n'
        'path = "decks/*.pptm"\n'
        'reason = "macro decks accepted unchecked in this folder"\n',
        encoding="utf-8",
    )
    ok_proc = _run_here("check", "decks/a.pptm", "--config", str(cfg_ignore), "--json")
    assert ok_proc.returncode == 0
    ok_entry = json.loads(ok_proc.stdout)["files"][0]
    assert ok_entry["findings"] == []
    assert [f["code"] for f in ok_entry["suppressed"]] == ["PKG006"]

    fail_proc = _run_here("check", "decks/b.potm", "--config", str(cfg_ignore), "--json")
    assert fail_proc.returncode == 1
    _assert_single_macro_refusal(json.loads(fail_proc.stdout)["files"][0]["findings"])

    cfg_sev = tmp_path / "sev.toml"
    cfg_sev.write_text('[severity]\nPKG006 = "warn"\n', encoding="utf-8")

    warn_ok = _run_here("check", "decks/a.pptm", "--config", str(cfg_sev), "--json")
    assert warn_ok.returncode == 0
    warn_findings = json.loads(warn_ok.stdout)["files"][0]["findings"]
    assert [(f["code"], f["severity"]) for f in warn_findings] == [("PKG006", "warn")]

    warn_fail = _run_here(
        "check", "decks/a.pptm", "--config", str(cfg_sev), "--fail-on", "warn", "--json",
    )
    assert warn_fail.returncode == 1
    assert [(f["code"], f["severity"])
            for f in json.loads(warn_fail.stdout)["files"][0]["findings"]] == [("PKG006", "warn")]


def test_direct_check_returns_pkg006_error_on_macro_deck(tmp_path, source_deck):
    """Explicit sanity check on ERROR constant and check() return object."""
    deck = _make_deck(source_deck, tmp_path / "m.pptm", CT_PPTM)
    found = check(deck)
    assert len(found) == 1
    assert found[0].code == "PKG006"
    assert found[0].severity == ERROR
