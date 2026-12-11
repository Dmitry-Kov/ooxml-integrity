"""Edge-case tests for .potx and .ppsx routing derived from documented contracts.

Only documented behaviour and the equivalence principle ("findings, coverage and
exit code equal the source .pptx") are asserted here. Undocumented scenarios
(extension/content-type mismatches, macro-enabled .pptm/.potm/.ppsm checking)
are deliberately omitted so tests do not lock in accidental behaviour.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pytest
from lxml import etree

from conftest import ROOT, repack, run_cli
from ooxml_integrity import ERROR, check, check_pptx, verify
from ooxml_integrity.anonymize import anonymize as run_anonymize
from ooxml_integrity.fix import FixUsageError, fix as run_fix
from ooxml_integrity.mcp_server import Server

CT_PRESENTATION = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.presentation.main+xml"
)
CT_TEMPLATE = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.template.main+xml"
)
CT_SLIDESHOW = (
    b"application/vnd.openxmlformats-officedocument."
    b"presentationml.slideshow.main+xml"
)

DECK_KINDS = [
    pytest.param(".potx", CT_TEMPLATE, id="potx"),
    pytest.param(".ppsx", CT_SLIDESHOW, id="ppsx"),
]

P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
ACTION = ROOT / "action.yml"


@pytest.fixture(scope="session")
def source_deck() -> Path:
    p = ROOT / "corpus" / "deck.pptx"
    if not p.exists():
        pytest.skip("corpus/deck.pptx is missing")
    return p


def _make_clean_pptx(src: Path, dst: Path) -> Path:
    """Build a valid, text-bearing clean .pptx control from corpus/deck.pptx."""
    edits: dict[str, bytes] = {}
    with zipfile.ZipFile(src) as z:
        for name in z.namelist():
            if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                root = etree.fromstring(z.read(name))
                sp_tree = root.find(f".//{P_NS}spTree")
                assert sp_tree is not None
                for sp in list(sp_tree.findall(f"{P_NS}sp")):
                    nv = sp.find(f".//{P_NS}cNvPr")
                    shape_name = nv.get("name", "") if nv is not None else ""
                    if not shape_name.startswith("FIT_") or "unknown" in shape_name:
                        sp_tree.remove(sp)
                edits[name] = etree.tostring(
                    root, xml_declaration=True, encoding="UTF-8", standalone=True,
                )
    return repack(src, dst, edits)


def _retype_deck(src: Path, dst: Path, content_type: bytes) -> Path:
    """Copy a deck to dst, changing only the main presentation Override content type."""
    with zipfile.ZipFile(src) as z:
        ct_xml = z.read("[Content_Types].xml")
    assert CT_PRESENTATION in ct_xml
    return repack(src, dst, {"[Content_Types].xml": ct_xml.replace(CT_PRESENTATION, content_type)})


def _finding_sig(findings) -> list[tuple[str, str, str, str]]:
    """Stable semantic signature of findings (without brittle message wording)."""
    out = []
    for f in findings:
        if isinstance(f, dict):
            out.append((f["code"], f["severity"], f.get("where", ""), f.get("part", "")))
        else:
            out.append((f.code, f.severity.value, f.where, f.part))
    return out


def _coverage_sig(cov) -> list[tuple[str, str, int | None]]:
    items = cov["items"] if isinstance(cov, dict) else [i.as_dict() for i in cov.items]
    return [(item["id"], item["status"], item.get("count")) for item in items]


def _run_action_check_step(workdir: Path, inputs: dict[str, str]) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    bash = shutil.which("bash")
    if os.name == "nt" and (git := shutil.which("git")):
        git_bash = Path(git).resolve().parents[1] / "bin" / "bash.exe"
        if git_bash.is_file():
            bash = str(git_bash)
    if bash is None:
        pytest.skip("the composite Action check step requires bash")

    lines = ACTION.read_text(encoding="utf-8").splitlines()
    blocks: list[str] = []
    for i, line in enumerate(lines):
        if line != "      run: |":
            continue
        body: list[str] = []
        for nested in lines[i + 1:]:
            if nested and not nested.startswith("        "):
                break
            body.append(nested[8:] if nested else "")
        blocks.append("\n".join(body))

    manifest = ACTION.read_text(encoding="utf-8")
    declared = manifest.split("\ninputs:\n", 1)[1].split("\noutputs:", 1)[0]
    check_section = manifest.split("    - name: Check documents\n", 1)[1]
    env = os.environ.copy()
    for var, name in re.findall(r"(OOXML_\w+): \$\{\{ inputs\.([\w-]+) \}\}", check_section):
        field = re.search(rf"^  {re.escape(name)}:\n((?:    [^\n]*\n)*)", declared, re.M)
        assert field is not None, name
        default = re.search(r"^    default: (.*)$", field[1], re.M)
        env[var] = inputs.get(name, default[1].strip("\"'") if default else "")
    env.update(
        PATH=str(Path(sys.executable).parent) + os.pathsep + env["PATH"],
        PYTHONPATH=str(ROOT / "src"),
        GITHUB_ACTION_PATH=str(ROOT),
        GITHUB_STEP_SUMMARY="step-summary.md",
        GITHUB_OUTPUT="step-output",
    )
    script = next(block for block in blocks if "GITHUB_STEP_SUMMARY" in block)
    result = subprocess.run([bash, "-c", script], env=env, cwd=workdir, capture_output=True, text=True)
    outputs = dict(
        line.split("=", 1)
        for line in (workdir / "step-output").read_text(encoding="utf-8").splitlines()
    )
    return result, outputs


# ------------------------------------------------------------------ Python API

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_check_pptx_path_and_bytes_match_source_pptx(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
    for label, base in (("defective", source_deck), ("clean", clean_pptx)):
        variant = _retype_deck(base, tmp_path / f"{label}{suffix}", content_type)
        expected = _finding_sig(check_pptx(base))
        assert _finding_sig(check_pptx(variant)) == expected
        assert _finding_sig(check_pptx(variant.read_bytes())) == expected


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_verify_path_and_bytes_match_source_pptx(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
    for label, base in (("defective", source_deck), ("clean", clean_pptx)):
        variant = _retype_deck(base, tmp_path / f"{label}{suffix}", content_type)
        ref = verify(base)
        for rep in (verify(variant), verify(variant.read_bytes())):
            assert rep.exit_code == ref.exit_code
            assert rep.passed == ref.passed
            assert _finding_sig(rep.findings) == _finding_sig(ref.findings)
            assert _coverage_sig(rep.coverage) == _coverage_sig(ref.coverage)


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_docx_check_reports_pkg006_on_potx_and_ppsx(tmp_path, source_deck, suffix, content_type):
    """DOCX check() reports PKG006 ERROR for non-w:document main parts (support-matrix.md)."""
    variant = _retype_deck(source_deck, tmp_path / f"sample{suffix}", content_type)
    for target in (variant, variant.read_bytes()):
        pkg006 = [f for f in check(target) if f.code == "PKG006"]
        assert [(f.severity, f.part) for f in pkg006] == [(ERROR, "ppt/presentation.xml")]


# ----------------------------------------------------------- Suffix letter case

@pytest.mark.parametrize(
    "suffix,content_type",
    [
        pytest.param(".POTX", CT_TEMPLATE, id="upper-POTX"),
        pytest.param(".PpSx", CT_SLIDESHOW, id="mixed-PpSx"),
    ],
)
def test_uppercase_and_mixed_case_deck_suffixes_route_to_deck_checker(
    tmp_path, source_deck, suffix, content_type,
):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
    for label, base in (("defective", source_deck), ("clean", clean_pptx)):
        variant = _retype_deck(base, tmp_path / f"{label}{suffix}", content_type)
        ref_proc = run_cli("check", str(base), "--no-config", "--json", "--coverage")
        var_proc = run_cli("check", str(variant), "--no-config", "--json", "--coverage")
        assert var_proc.returncode == ref_proc.returncode
        ref_file = json.loads(ref_proc.stdout)["files"][0]
        var_file = json.loads(var_proc.stdout)["files"][0]
        assert var_file["summary"] == ref_file["summary"]
        assert var_file["worst"] == ref_file["worst"]
        assert _finding_sig(var_file["findings"]) == _finding_sig(ref_file["findings"])
        assert _coverage_sig(var_file["coverage"]) == _coverage_sig(ref_file["coverage"])


# ----------------------------------------------- CLI check, JSON, coverage, SARIF

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_check_and_json_coverage_match_source_pptx(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")

    # Defective deck: exit 1 and identical findings + coverage
    defective = _retype_deck(source_deck, tmp_path / f"defective{suffix}", content_type)
    ref_human = run_cli("check", str(source_deck), "--no-config")
    var_human = run_cli("check", str(defective), "--no-config")
    assert ref_human.returncode == 1
    assert var_human.returncode == 1

    ref_json = run_cli("check", str(source_deck), "--no-config", "--json", "--coverage")
    var_json = run_cli("check", str(defective), "--no-config", "--json", "--coverage")
    assert var_json.returncode == ref_json.returncode == 1
    ref_file = json.loads(ref_json.stdout)["files"][0]
    var_file = json.loads(var_json.stdout)["files"][0]
    assert var_file["summary"] == ref_file["summary"]
    assert var_file["worst"] == ref_file["worst"]
    assert _finding_sig(var_file["findings"]) == _finding_sig(ref_file["findings"])
    assert _coverage_sig(var_file["coverage"]) == _coverage_sig(ref_file["coverage"])

    # Clean control: exit 0 and identical findings + coverage
    clean = _retype_deck(clean_pptx, tmp_path / f"clean{suffix}", content_type)
    ref_clean = run_cli("check", str(clean_pptx), "--no-config", "--json", "--coverage")
    var_clean = run_cli("check", str(clean), "--no-config", "--json", "--coverage")
    assert ref_clean.returncode == 0
    assert var_clean.returncode == 0
    assert _finding_sig(json.loads(var_clean.stdout)["files"][0]["findings"]) == _finding_sig(
        json.loads(ref_clean.stdout)["files"][0]["findings"]
    )
    assert _coverage_sig(json.loads(var_clean.stdout)["files"][0]["coverage"]) == _coverage_sig(
        json.loads(ref_clean.stdout)["files"][0]["coverage"]
    )


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_sarif_matches_source_pptx(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")

    for label, base, expected_rc in (("defective", source_deck, 1), ("clean", clean_pptx, 0)):
        variant = _retype_deck(base, tmp_path / f"{label}{suffix}", content_type)
        ref_sarif = tmp_path / f"{label}_ref.sarif"
        var_sarif = tmp_path / f"{label}_var.sarif"

        ref_proc = run_cli("check", str(base), "--no-config", "--sarif", str(ref_sarif))
        var_proc = run_cli("check", str(variant), "--no-config", "--sarif", str(var_sarif))
        assert ref_proc.returncode == expected_rc
        assert var_proc.returncode == expected_rc

        ref_doc = json.loads(ref_sarif.read_text(encoding="utf-8"))
        var_doc = json.loads(var_sarif.read_text(encoding="utf-8"))
        assert var_doc["version"] == "2.1.0"
        ref_pairs = Counter((r["ruleId"], r["level"]) for r in ref_doc["runs"][0]["results"])
        var_pairs = Counter((r["ruleId"], r["level"]) for r in var_doc["runs"][0]["results"])
        assert var_pairs == ref_pairs


# --------------------------------------------------- --against and --introduced

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_against_emits_fid000_and_runs_layout_checks(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
    clean_variant = _retype_deck(clean_pptx, tmp_path / f"clean{suffix}", content_type)
    defective_variant = _retype_deck(source_deck, tmp_path / f"defective{suffix}", content_type)

    # Clean control with --against still fails closed with FID000 ERROR.
    proc_clean = run_cli(
        "check", str(clean_variant), "--against", str(clean_variant),
        "--no-config", "--json", "--coverage",
    )
    assert proc_clean.returncode == 1
    file_clean = json.loads(proc_clean.stdout)["files"][0]
    assert [(f["code"], f["severity"]) for f in file_clean["findings"] if f["code"] == "FID000"] == [
        ("FID000", "error"),
    ]
    fid_cov = next(i for i in file_clean["coverage"]["items"] if i["id"] == "pptx.fidelity.source")
    assert fid_cov["status"] == "unsupported"

    # Defective deck with --against keeps all layout findings plus FID000 ERROR.
    ref_base = _finding_sig(check_pptx(source_deck))
    proc_def = run_cli(
        "check", str(defective_variant), "--against", str(source_deck),
        "--no-config", "--json", "--coverage",
    )
    assert proc_def.returncode == 1
    findings_def = json.loads(proc_def.stdout)["files"][0]["findings"]
    assert [(f["code"], f["severity"]) for f in findings_def if f["code"] == "FID000"] == [
        ("FID000", "error"),
    ]
    non_fid = [f for f in findings_def if f["code"] != "FID000"]
    assert _finding_sig(non_fid) == ref_base


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_against_introduced_keeps_fid000_and_suppresses_inherited_layout(
    tmp_path, source_deck, suffix, content_type,
):
    variant = _retype_deck(source_deck, tmp_path / f"same{suffix}", content_type)
    proc = run_cli(
        "check", str(variant), "--against", str(variant),
        "--introduced", "--no-config", "--json",
    )
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report.get("introduced") is True
    entry = report["files"][0]
    assert [(f["code"], f["severity"]) for f in entry["findings"]] == [("FID000", "error")]
    assert len(entry["suppressed"]) == len(check_pptx(source_deck))


# -------------------------------------------------------- Baseline v3 roundtrip

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_baseline_v3_roundtrip_and_new_finding(tmp_path, source_deck, suffix, content_type):
    variant = _retype_deck(source_deck, tmp_path / f"deck{suffix}", content_type)
    baseline = tmp_path / "baseline.json"

    write_proc = run_cli("check", str(variant), "--no-config", "--write-baseline", str(baseline))
    assert write_proc.returncode == 0
    doc = json.loads(baseline.read_text(encoding="utf-8"))
    assert doc["version"] == 3
    assert sum(doc["findings"].values()) == len(check_pptx(source_deck))

    # Clean control: re-checking the exact same file with baseline suppresses everything -> exit 0.
    same_proc = run_cli("check", str(variant), "--no-config", "--baseline", str(baseline), "--json")
    assert same_proc.returncode == 0
    same_entry = json.loads(same_proc.stdout)["files"][0]
    assert same_entry["findings"] == []
    assert len(same_entry["suppressed"]) == len(check_pptx(source_deck))

    # Adding a new package defect (uncovered part -> PKG005 ERROR) must fail with exit 1.
    repack(variant, variant, {"ppt/extra.unknownext": b"extra"})
    new_proc = run_cli("check", str(variant), "--no-config", "--baseline", str(baseline), "--json")
    assert new_proc.returncode == 1
    new_findings = json.loads(new_proc.stdout)["files"][0]["findings"]
    assert [(f["code"], f["severity"]) for f in new_findings] == [("PKG005", "error")]


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_cli_baseline_never_absorbs_fid000_on_deck(tmp_path, source_deck, suffix, content_type):
    variant = _retype_deck(source_deck, tmp_path / f"deck{suffix}", content_type)
    baseline = tmp_path / "baseline.json"

    write_proc = run_cli(
        "check", str(variant), "--against", str(variant),
        "--no-config", "--write-baseline", str(baseline),
    )
    assert write_proc.returncode == 0
    assert not any("::FID000::" in key for key in json.loads(baseline.read_text())["findings"])

    check_proc = run_cli(
        "check", str(variant), "--against", str(variant),
        "--no-config", "--baseline", str(baseline), "--json",
    )
    assert check_proc.returncode == 1
    kept = json.loads(check_proc.stdout)["files"][0]["findings"]
    assert [(f["code"], f["severity"]) for f in kept] == [("FID000", "error")]


# ------------------------------------------------------------------ MCP server

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_mcp_check_and_compare_match_source_pptx(tmp_path, source_deck, suffix, content_type):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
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

    for label, base in (("defective", source_deck), ("clean", clean_pptx)):
        variant = _retype_deck(base, tmp_path / f"{label}{suffix}", content_type)
        ref_call = server.call({"name": "check", "arguments": {"path": str(base)}})
        var_call = server.call({"name": "check", "arguments": {"path": str(variant)}})
        assert ref_call["isError"] is False
        assert var_call["isError"] is False

        ref_sc = ref_call["structuredContent"]
        var_sc = var_call["structuredContent"]
        assert var_sc["exit_code"] == ref_sc["exit_code"]
        ref_file = ref_sc["report"]["files"][0]
        var_file = var_sc["report"]["files"][0]
        assert var_file["summary"] == ref_file["summary"]
        assert _finding_sig(var_file["findings"]) == _finding_sig(ref_file["findings"])
        assert _coverage_sig(var_file["coverage"]) == _coverage_sig(ref_file["coverage"])

    # MCP compare on .potx/.ppsx: FID000 ERROR + layout findings + exit_code 1.
    variant = _retype_deck(source_deck, tmp_path / f"cmp{suffix}", content_type)
    cmp_call = server.call({
        "name": "compare",
        "arguments": {"source": str(variant), "edited": str(variant)},
    })
    assert cmp_call["isError"] is False
    cmp_sc = cmp_call["structuredContent"]
    assert cmp_sc["exit_code"] == 1
    cmp_file = cmp_sc["report"]["files"][0]
    assert [(f["code"], f["severity"]) for f in cmp_file["findings"] if f["code"] == "FID000"] == [
        ("FID000", "error"),
    ]
    fid_cov = next(i for i in cmp_file["coverage"]["items"] if i["id"] == "pptx.fidelity.source")
    assert fid_cov["status"] == "unsupported"


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_mcp_fix_refuses_potx_and_ppsx(tmp_path, source_deck, suffix, content_type):
    variant = _retype_deck(source_deck, tmp_path / f"in{suffix}", content_type)
    out = tmp_path / f"out{suffix}"
    server = Server(no_config=True)
    res = server.call({"name": "fix", "arguments": {"path": str(variant), "output": str(out)}})
    assert res["isError"] is True
    assert not out.exists()


# -------------------------------------------- DOCX-only commands: fix, anonymize

@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_fix_refuses_potx_and_ppsx(tmp_path, source_deck, suffix, content_type):
    variant = _retype_deck(source_deck, tmp_path / f"deck{suffix}", content_type)
    out = tmp_path / f"fixed{suffix}"

    proc = run_cli("fix", str(variant), "-o", str(out))
    assert proc.returncode == 2
    assert not out.exists()

    with pytest.raises(FixUsageError):
        run_fix(variant, out)
    assert not out.exists()


@pytest.mark.parametrize("suffix,content_type", DECK_KINDS)
def test_anonymize_refuses_potx_and_ppsx(tmp_path, source_deck, suffix, content_type):
    variant = _retype_deck(source_deck, tmp_path / f"deck{suffix}", content_type)
    out_dir = tmp_path / "anon_out"

    proc = run_cli("anonymize", str(variant), "-o", str(out_dir))
    assert proc.returncode == 2
    assert not out_dir.exists()

    with pytest.raises(ValueError):
        run_anonymize([variant], out_dir)
    assert not out_dir.exists()


# ----------------------------- Report overwrite protection for deck/macro suffixes

@pytest.mark.parametrize("suffix", [".potx", ".ppsx", ".pptm", ".potm", ".ppsm"])
@pytest.mark.parametrize("flag", ["--json-out", "--sarif", "--write-baseline"])
def test_report_destinations_refuse_existing_deck_and_macro_deck_files(
    tmp_path, source_deck, suffix, flag,
):
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean.pptx")
    victim = tmp_path / f"existing{suffix}"
    sentinel = b"do-not-overwrite"
    victim.write_bytes(sentinel)

    proc = run_cli("check", str(clean_pptx), "--no-config", flag, str(victim))
    assert proc.returncode == 2
    assert victim.read_bytes() == sentinel


# -------------------------------------------------- Config [[ignore]] globbing

def test_config_ignore_glob_matches_potx_segment_by_segment(tmp_path, source_deck):
    decks = tmp_path / "decks"
    nested = decks / "nested"
    nested.mkdir(parents=True)

    potx_top = _retype_deck(source_deck, decks / "sample.potx", CT_TEMPLATE)
    pptx_top = shutil.copy(source_deck, decks / "sample.pptx")
    ppsx_top = _retype_deck(source_deck, decks / "sample.ppsx", CT_SLIDESHOW)
    potx_nested = _retype_deck(source_deck, nested / "sample.potx", CT_TEMPLATE)

    cfg = tmp_path / "ooxml.toml"
    cfg.write_text(
        '[[ignore]]\n'
        'code = "PPT001"\n'
        'path = "decks/*.potx"\n'
        'reason = "allow template overflow"\n\n'
        '[[ignore]]\n'
        'code = "PPT003"\n'
        'path = "decks/*.potx"\n'
        'reason = "allow template horizontal overrun"\n',
        encoding="utf-8",
    )

    def _run_in_tmp(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "ooxml_integrity.cli", *args],
            capture_output=True, text=True, cwd=tmp_path,
        )

    # Matching decks/*.potx: PPT001 and PPT003 are suppressed -> exit 0.
    top_proc = _run_in_tmp("check", "decks/sample.potx", "--config", str(cfg), "--json")
    assert top_proc.returncode == 0
    top_entry = json.loads(top_proc.stdout)["files"][0]
    assert not any(f["code"] in ("PPT001", "PPT003") for f in top_entry["findings"])
    assert any(f["code"] == "PPT001" for f in top_entry["suppressed"])

    # Sibling .pptx, sibling .ppsx, and nested decks/nested/sample.potx must NOT match decks/*.potx.
    for rel in ("decks/sample.pptx", "decks/sample.ppsx", "decks/nested/sample.potx"):
        other = _run_in_tmp("check", rel, "--config", str(cfg), "--json")
        assert other.returncode == 1, rel
        other_entry = json.loads(other.stdout)["files"][0]
        assert other_entry["suppressed"] == [], rel
        assert any(f["code"] == "PPT001" for f in other_entry["findings"]), rel

    # Sanity check files were actually used.
    assert potx_top.is_file() and pptx_top.is_file() and ppsx_top.is_file() and potx_nested.is_file()


# -------------------------------------------------------- GitHub Action inputs

def test_action_files_input_handles_potx_glob_and_clean_control(tmp_path, source_deck):
    decks = tmp_path / "decks"
    decks.mkdir()

    defective_pptx = shutil.copy(source_deck, decks / "ref.pptx")
    _retype_deck(source_deck, decks / "sample.potx", CT_TEMPLATE)

    ref_res, ref_out = _run_action_check_step(
        tmp_path, {"files": "decks/ref.pptx", "config": "none"},
    )
    potx_res, potx_out = _run_action_check_step(
        tmp_path,
        {"files": "decks/*.potx", "config": "none", "json-report": "potx.json"},
    )
    assert ref_res.returncode == 1
    assert potx_res.returncode == 1
    assert potx_out["exit-code"] == ref_out["exit-code"] == "1"
    assert potx_out["errors"] == ref_out["errors"]
    assert potx_out["warnings"] == ref_out["warnings"]

    potx_report = json.loads((tmp_path / "potx.json").read_text(encoding="utf-8"))
    assert len(potx_report["files"]) == 1
    assert potx_report["files"][0]["path"].endswith("sample.potx")
    assert _finding_sig(potx_report["files"][0]["findings"]) == _finding_sig(
        check_pptx(defective_pptx)
    )

    # Clean control via Action files input.
    clean_dir = tmp_path / "clean_decks"
    clean_dir.mkdir()
    clean_pptx = _make_clean_pptx(source_deck, tmp_path / "clean_src.pptx")
    _retype_deck(clean_pptx, clean_dir / "ok.potx", CT_TEMPLATE)

    clean_res, clean_out = _run_action_check_step(
        tmp_path, {"files": "clean_decks/*.potx", "config": "none"},
    )
    assert clean_res.returncode == 0
    assert clean_out["exit-code"] == "0"
    assert clean_out["errors"] == "0"
    assert clean_out["warnings"] == "0"
