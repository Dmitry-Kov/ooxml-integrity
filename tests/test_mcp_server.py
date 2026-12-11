"""MCP server: driven over stdio the way an agent's client drives it.

The tool results must be the CLI's own reports, so most tests compare a call
with `check --json --coverage` on the same committed fixtures.
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, run_cli

from ooxml_integrity import __version__, cli, runner
from ooxml_integrity.coverage import CoverageItem, CoverageReport, CoverageStatus
from ooxml_integrity.mcp_server import PROTOCOL_VERSIONS, Server, serve, verdict
from ooxml_integrity.finding import Severity

# Paths as a caller passes them. A report names a file as the CLI does, with
# the platform's separators, so assertions on report text use Path(...).
FAST = "runs/t4_fast_fee/agreement.docx"
CAREFUL = "runs/t2_pres/agreement.docx"
BASE = "corpus/base.docx"
DECK = "corpus/deck.pptx"


def init(version: str = "2025-06-18") -> dict:
    return {"jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": version, "capabilities": {},
                       "clientInfo": {"name": "pytest", "version": "0"}}}


INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def call(name: str, arguments: dict, rid: int = 1) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "method": "tools/call",
            "params": {"name": name, "arguments": arguments}}


def exchange(*messages, args=("--no-config",), cwd=ROOT):
    """Send every message, close stdin, return the decoded replies.

    Decoding every stdout line as JSON is itself the check that nothing but
    protocol messages reaches stdout.
    """
    text = "".join((m if isinstance(m, str) else json.dumps(m)) + "\n"
                   for m in messages)
    r = subprocess.run(
        [sys.executable, "-m", "ooxml_integrity", "mcp", *args],
        input=text, capture_output=True, text=True, cwd=cwd, timeout=300,
    )
    assert r.returncode == cli.EXIT_OK, r.stderr
    return [json.loads(line) for line in r.stdout.splitlines()]


def tool(name: str, arguments: dict, *, version: str = "2025-06-18",
         args=("--no-config",), cwd=ROOT) -> dict:
    replies = exchange(init(version), INITIALIZED, call(name, arguments),
                       args=args, cwd=cwd)
    assert [r["id"] for r in replies] == [0, 1], replies
    return replies[1]["result"]


def cli_report(*args: str) -> tuple[dict, int]:
    r = run_cli("check", *args, "--json", "--coverage", "--no-config")
    return json.loads(r.stdout), r.returncode


# ------------------------------------------------------------------ protocol
def test_initialize_negotiates_the_protocol_version():
    replies = exchange(init("2025-06-18"), INITIALIZED,
                       {**init("2099-01-01"), "id": 1})
    # the notification gets no reply
    assert [r["id"] for r in replies] == [0, 1]
    first, unknown = (r["result"] for r in replies)
    assert first["protocolVersion"] == "2025-06-18"
    assert unknown["protocolVersion"] == PROTOCOL_VERSIONS[0]
    assert first["serverInfo"] == {"name": "ooxml-integrity",
                                   "version": __version__}
    assert first["capabilities"] == {"tools": {"listChanged": False}}
    assert "compare" in first["instructions"]


def test_tools_list_describes_all_tools():
    replies = exchange(init(), INITIALIZED,
                       {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = {t["name"]: t for t in replies[1]["result"]["tools"]}
    assert sorted(tools) == ["check", "compare", "doctor", "fix"]
    assert tools["check"]["inputSchema"]["required"] == ["path"]
    assert tools["compare"]["inputSchema"]["required"] == ["source", "edited"]
    assert tools["fix"]["inputSchema"]["required"] == ["path", "output"]
    assert tools["doctor"]["inputSchema"]["properties"] == {}
    expect_item = tools["compare"]["inputSchema"]["properties"]["expect"]["items"]
    assert expect_item["required"] == ["code", "reason"]
    for name in ("check", "compare", "doctor"):
        assert tools[name]["annotations"]["readOnlyHint"] is True
        assert tools[name]["annotations"]["openWorldHint"] is False
    assert tools["fix"]["annotations"]["readOnlyHint"] is False
    assert tools["fix"]["annotations"]["destructiveHint"] is True
    assert tools["fix"]["annotations"]["openWorldHint"] is False


def test_protocol_errors_do_not_end_the_session():
    replies = exchange(
        init(), INITIALIZED,
        "this is not json",
        [{"jsonrpc": "2.0", "id": 1, "method": "ping"}],
        {"jsonrpc": "2.0", "id": 2, "method": "resources/list"},
        call("delete", {"path": BASE}, rid=3),
        {"jsonrpc": "2.0", "id": 4, "method": "ping"},
        {"jsonrpc": "2.0", "id": 5, "result": {}},  # a stray response
    )
    by_id = {}
    for r in replies[1:]:
        by_id.setdefault(r["id"], []).append(r)
    errors = [r["error"]["code"] for r in by_id[None]]
    assert errors == [-32700, -32600]  # parse error, then the batch
    assert by_id[2][0]["error"]["code"] == -32601
    assert by_id[3][0]["error"]["code"] == -32602
    assert by_id[4][0]["result"] == {}
    assert 5 not in by_id


def test_end_of_input_ends_the_server():
    r = subprocess.run([sys.executable, "-m", "ooxml_integrity", "mcp"],
                       input="", capture_output=True, text=True, cwd=ROOT,
                       timeout=120)
    assert (r.returncode, r.stdout) == (cli.EXIT_OK, "")


def test_text_a_check_prints_goes_to_stderr(monkeypatch, capsys):
    def noisy(path, source, limits):
        print("stray output from a check")
        return []

    monkeypatch.setattr(runner, "run_checks", noisy)
    out = io.BytesIO()
    lines = [init(), call("check", {"path": str(ROOT / BASE)})]
    serve(io.BytesIO(b"".join(json.dumps(m).encode() + b"\n" for m in lines)),
          out, no_config=True)
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [0, 1]
    assert "stray output from a check" in capsys.readouterr().err


@pytest.mark.parametrize("flags", [("--fail-on", "fatal"),
                                   ("--config", "no-such-config.toml")])
def test_bad_server_flags_are_usage_errors(flags):
    r = subprocess.run([sys.executable, "-m", "ooxml_integrity", "mcp", *flags],
                       input="", capture_output=True, text=True, cwd=ROOT,
                       timeout=120)
    assert r.returncode == cli.EXIT_USAGE
    assert r.stdout == ""


# ------------------------------------------------------------------ tools
def test_compare_is_check_against_with_json_and_coverage(runs_dir, base_docx):
    result = tool("compare", {"source": BASE, "edited": FAST})
    expected, code = cli_report(FAST, "--against", BASE)
    structured = result["structuredContent"]
    assert structured["report"] == expected
    assert structured["exit_code"] == code == cli.EXIT_FINDINGS
    assert result["isError"] is False

    verdict_text, report_text = (c["text"] for c in result["content"])
    assert json.loads(report_text) == expected
    assert verdict_text == structured["verdict"]
    assert verdict_text.startswith(
        f"{Path(FAST)}: 2 error(s), 0 warning(s), 4 info - fails at fail-on error: "
        "CMT005, FID001")
    assert "not fully checked: 2 unsupported" in verdict_text
    assert "clean" not in verdict_text


@pytest.mark.parametrize("path,code", [(BASE, cli.EXIT_OK),
                                       (DECK, cli.EXIT_FINDINGS)])
def test_check_is_check_with_json_and_coverage(base_docx, path, code):
    result = tool("check", {"path": path})
    expected, exit_code = cli_report(path)
    assert result["structuredContent"]["report"] == expected
    assert result["structuredContent"]["exit_code"] == exit_code == code


def test_mcp_and_cli_report_only_the_macro_deck_refusal(tmp_path):
    path = tmp_path / "deck.pptm"
    path.write_bytes((ROOT / DECK).read_bytes())

    result = tool("check", {"path": str(path)})["structuredContent"]
    report, exit_code = cli_report(str(path))
    assert result["exit_code"] == exit_code == cli.EXIT_FINDINGS
    assert result["report"] == report
    entry, = report["files"]
    finding, = entry["findings"]
    assert (finding["code"], finding["severity"]) == ("PKG006", "error")
    assert "macro-enabled" in finding["message"]
    statuses = {item["id"]: item["status"] for item in entry["coverage"]["items"]}
    assert statuses["pptx.package-integrity"] == "checked"
    assert statuses["pptx.text-overflow"] == "unsupported"


def test_self_check_never_says_clean(base_docx):
    # Without a source the fidelity surfaces are skipped, so a file with no
    # findings is described the way `check --coverage` describes it.
    text = tool("check", {"path": BASE})["content"][0]["text"]
    assert text == (
        f"{Path(BASE)}: 0 error(s), 0 warning(s), 0 info - no findings in checked "
        "surfaces; not fully checked: 6 skipped, 2 unsupported (see coverage)")


def test_clean_only_when_every_surface_was_checked(tmp_path):
    docx = pytest.importorskip("docx")
    doc = docx.Document()
    doc.add_paragraph("Nothing here needs a header, a picture or a source.")
    plain = tmp_path / "plain.docx"
    doc.save(plain)
    result = tool("compare", {"source": str(plain), "edited": str(plain)})
    assert result["content"][0]["text"] == (
        f"{plain}: 0 error(s), 0 warning(s), 0 info - clean")
    gaps = result["structuredContent"]["report"]["files"][0]["coverage"]
    assert gaps["summary"]["skipped"] == gaps["summary"]["unsupported"] == 0


def test_verdict_names_findings_below_the_threshold():
    from ooxml_integrity.finding import Finding

    checked = CoverageReport((CoverageItem("x", CoverageStatus.CHECKED, ""),))
    estimated = CoverageReport((
        CoverageItem("x", CoverageStatus.CHECKED, ""),
        CoverageItem("y", CoverageStatus.ESTIMATED, ""),
    ))
    warn = Finding("TXT002", Severity.WARN, "literal entity")
    assert verdict("a.docx", [warn], Severity.ERROR, checked) == (
        "a.docx: 0 error(s), 1 warning(s), 0 info - nothing at or above "
        "fail-on error; below it: TXT002")
    assert verdict("a.docx", [], Severity.ERROR, estimated) == (
        "a.docx: 0 error(s), 0 warning(s), 0 info - no findings in checked "
        "surfaces; not fully checked: 1 estimated (see coverage)")


def test_pptx_compare_says_the_comparison_was_not_performed():
    result = tool("compare", {"source": DECK, "edited": DECK})
    expected, code = cli_report(DECK, "--against", DECK)
    assert result["structuredContent"]["report"] == expected
    codes = [f["code"] for f in expected["files"][0]["findings"]]
    assert "FID000" in codes
    assert "FID000" in result["content"][0]["text"]


def test_fail_on_flag_reaches_the_verdict(runs_dir, base_docx):
    lenient = tool("compare", {"source": BASE, "edited": CAREFUL})
    strict = tool("compare", {"source": BASE, "edited": CAREFUL},
                  args=("--no-config", "--fail-on", "info"))
    assert lenient["structuredContent"]["exit_code"] == cli.EXIT_OK
    assert "nothing at or above fail-on error" in lenient["content"][0]["text"]
    assert strict["structuredContent"]["exit_code"] == cli.EXIT_FINDINGS
    assert strict["structuredContent"]["report"]["fail_on"] == "info"
    assert "fails at fail-on info: FID002 (2), FID012 (2), FID014 (5)" in (
        strict["content"][0]["text"])


def test_structured_content_needs_2025_06_18(base_docx):
    old = tool("check", {"path": BASE}, version="2025-03-26")
    assert "structuredContent" not in old
    assert json.loads(old["content"][1]["text"])["files"][0]["path"] == str(Path(BASE))


def test_config_is_found_from_the_server_working_directory(tmp_path, runs_dir,
                                                           base_docx):
    (tmp_path / ".ooxml-integrity.toml").write_text(
        '[[ignore]]\ncode = "CMT005"\nreason = "known in this fixture"\n')
    result = tool("compare", {"source": str(ROOT / BASE),
                              "edited": str(ROOT / FAST)},
                  args=(), cwd=tmp_path)
    report = result["structuredContent"]["report"]
    assert report["config"].endswith(".ooxml-integrity.toml")
    assert [f["code"] for f in report["files"][0]["suppressed"]] == ["CMT005"]
    # the verdict names what was suppressed and by which file
    assert ("1 finding(s) suppressed by config .ooxml-integrity.toml: CMT005"
            in result["content"][0]["text"])


IGNORE_CMT005 = '[[ignore]]\ncode = "CMT005"\nreason = "not relevant"\n'


def test_a_config_written_after_start_cannot_silence_a_finding(
        tmp_path, monkeypatch, runs_dir, base_docx):
    # The client starts the server before the agent edits anything; an agent
    # that then writes a config cannot switch the rule off.
    monkeypatch.chdir(tmp_path)
    server = Server()
    (tmp_path / ".ooxml-integrity.toml").write_text(IGNORE_CMT005)
    result = server.run(str(ROOT / FAST), str(ROOT / BASE))
    assert "CMT005" in {f["code"] for f in result["report"]["files"][0]["findings"]}
    assert result["exit_code"] == cli.EXIT_FINDINGS
    assert result["verdict"].endswith(
        "config changed since the server started; the one read at start was used"
        "; not fully checked: 2 unsupported (see coverage)")


def test_the_config_read_at_start_is_kept_when_the_file_changes(
        tmp_path, monkeypatch, runs_dir, base_docx):
    monkeypatch.chdir(tmp_path)
    config = tmp_path / ".ooxml-integrity.toml"
    config.write_text(IGNORE_CMT005)
    server = Server()
    first = server.run(str(ROOT / FAST), str(ROOT / BASE))
    assert "config changed" not in first["verdict"]
    config.write_text(IGNORE_CMT005.replace("CMT005", "FID001"))
    second = server.run(str(ROOT / FAST), str(ROOT / BASE))
    assert [f["code"] for f in second["report"]["files"][0]["suppressed"]] == ["CMT005"]
    assert "config changed since the server started" in second["verdict"]
    config.write_text(IGNORE_CMT005 + "\n# a comment changes nothing\n")
    assert "config changed" not in server.run(str(ROOT / FAST), str(ROOT / BASE))["verdict"]


# ------------------------------------------------------------------ expect
def test_expect_accepts_the_requested_change_only(runs_dir, base_docx):
    result = tool("compare", {"source": BASE, "edited": FAST, "expect": [
        {"code": "FID001", "reason": "the task removed one comment",
         "match": {"tag": "commentReference", "before": 2, "after": 1}},
    ]})
    entry = result["structuredContent"]["report"]["files"][0]
    assert [f["code"] for f in entry["expected"]] == ["FID001"]
    assert entry["expected"][0]["expected_because"] == (
        "FID001 tag=commentReference before=2 after=1: "
        "the task removed one comment")
    # the orphaned comment left behind still fails the run
    assert [f["code"] for f in entry["findings"]] == ["CMT005", "FID002"] + ["FID014"] * 3
    assert result["structuredContent"]["exit_code"] == cli.EXIT_FINDINGS
    assert "1 finding(s) accepted as expected: FID001" in (
        result["content"][0]["text"])


def test_an_expectation_nothing_matches_fails(base_docx):
    result = tool("compare", {"source": BASE, "edited": BASE, "expect": [
        {"code": "FID001", "reason": "the task accepts one insertion",
         "match": {"tag": "ins"}},
    ]})
    entry = result["structuredContent"]["report"]["files"][0]
    assert [f["code"] for f in entry["findings"]] == ["EXP001"]
    assert result["structuredContent"]["exit_code"] == cli.EXIT_FINDINGS


@pytest.mark.parametrize("expect,message", [
    ([{"code": "FID001"}], "has no 'reason'"),
    ([{"code": "FID001", "reason": "r", "path": "*.docx"}], "path is not used"),
    ([{"code": "FID001", "reason": "r", "match": {"tag": ["ins"]}}],
     "single values"),
    ("FID001:tag=ins", "must be a list"),
])
def test_invalid_expectations_are_tool_errors(base_docx, expect, message):
    result = tool("compare", {"source": BASE, "edited": BASE, "expect": expect})
    assert result["isError"] is True
    assert message in result["content"][0]["text"]
    assert "structuredContent" not in result


# ------------------------------------------------------------------ paths
@pytest.mark.parametrize("path,message", [
    ("https://example.com/agreement.docx", "is a URL"),
    ("file:///etc/hosts", "is a URL"),
    ("ftp://example.com/deck.pptx", "is a URL"),
    ("//fileserver/share/agreement.docx", "network path"),
    ("\\\\fileserver\\share\\agreement.docx", "network path"),
    ("corpus", "not a regular file"),
    ("corpus/no-such-file.docx", "file not found"),
    ("", "must be the path of a file"),
    (42, "must be the path of a file"),
])
def test_only_local_files_are_read(path, message):
    result = tool("check", {"path": path})
    assert result["isError"] is True
    assert message in result["content"][0]["text"]


def test_compare_checks_both_paths(base_docx):
    url = tool("compare", {"source": "https://example.com/a.docx",
                           "edited": BASE})
    assert url["isError"] and "source:" in url["content"][0]["text"]
    missing = tool("compare", {"edited": BASE})
    assert missing["isError"] and "needs source" in missing["content"][0]["text"]
    extra = tool("check", {"path": BASE, "against": BASE})
    assert extra["isError"] and "against" in extra["content"][0]["text"]


def test_doctor_matches_cli_doctor_json(tmp_path):
    result = tool("doctor", {})
    cli_res = run_cli("doctor", "--no-config", "--json")
    expected = json.loads(cli_res.stdout)
    structured = result["structuredContent"]
    assert result["isError"] is False
    assert structured["exit_code"] == cli_res.returncode
    assert structured["report"] == expected
    assert f"ooxml-integrity {__version__} doctor:" in structured["verdict"]

    # Active archive limits from config are reflected in both MCP and CLI doctor.
    cfg = tmp_path / ".ooxml-integrity.toml"
    cfg.write_text("[archive]\nmax-entries = 123\nmax-archive-bytes = 4567890\n", encoding="utf-8")
    configured = tool("doctor", {}, args=("--config", str(cfg)))
    cli_cfg = run_cli("doctor", "--config", str(cfg), "--json")
    assert configured["isError"] is False
    cfg_report = configured["structuredContent"]["report"]
    assert cfg_report == json.loads(cli_cfg.stdout)
    limits_cap = next(c for c in cfg_report["capabilities"] if c["id"] == "archive.resource-limits")
    assert "123 entries; 4567890 archive bytes;" in limits_cap["detail"]

    # An unreadable or missing explicit config fails closed on doctor too.
    assert run_cli("doctor", "--config", str(tmp_path / "missing.toml")).returncode == cli.EXIT_USAGE
    bad_server = Server(config=str(tmp_path / "missing.toml"))
    bad_server.protocol = "2025-06-18"
    bad_cfg = bad_server.call({"name": "doctor", "arguments": {}})
    assert bad_cfg["isError"] is True
    assert "config:" in bad_cfg["content"][0]["text"]


def test_doctor_hints_pptx_extra_when_fonttools_missing(monkeypatch):
    from ooxml_integrity import doctor as doctor_mod

    monkeypatch.setattr(doctor_mod, "fonttools_available", lambda: False)
    monkeypatch.setattr(
        doctor_mod,
        "_version",
        lambda dist: "unavailable" if dist == "fonttools" else "1.0",
    )
    server = Server(no_config=True)
    server.protocol = "2025-06-18"
    res = server.call({"name": "doctor", "arguments": {}})
    assert res["isError"] is False
    assert res["structuredContent"]["exit_code"] == cli.EXIT_OK
    assert "ooxml-integrity[pptx]" in res["structuredContent"]["verdict"]


def test_fix_writes_verified_repaired_copy_and_refuses_unsafe_outputs(tmp_path, base_docx):
    import re
    from conftest import read_part, repack

    # Introduce a duplicate revision id (REV001) on base.docx (shipped in sdist).
    doc_xml = read_part(base_docx, "word/document.xml")
    matches = list(re.finditer(r'(<w:(?:ins|del)\b[^>]*?\bw:id=")([^"]+)(")', doc_xml))
    assert len(matches) >= 2
    first_id = matches[0].group(2)
    second = matches[1]
    dup_xml = (
        doc_xml[:second.start(2)]
        + first_id
        + doc_xml[second.end(2):]
    )
    broken = repack(base_docx, tmp_path / "broken.docx", {"word/document.xml": dup_xml.encode()})
    repaired = tmp_path / "repaired.docx"

    result = tool("fix", {"path": str(broken), "output": str(repaired), "against": str(base_docx)})
    assert result["isError"] is False
    structured = result["structuredContent"]
    assert structured["exit_code"] == 0
    assert structured["report"]["status"] == "repaired"
    assert repaired.is_file()

    # Refuses existing output unless force=True, and always refuses in-place output.
    exists_err = tool("fix", {"path": str(broken), "output": str(repaired)})
    assert exists_err["isError"] is True
    assert "already exists" in exists_err["content"][0]["text"]

    forced = tool("fix", {"path": str(broken), "output": str(repaired), "force": True})
    assert forced["isError"] is False
    assert forced["structuredContent"]["exit_code"] == 0

    in_place = tool("fix", {"path": str(broken), "output": str(broken), "force": True})
    assert in_place["isError"] is True
    assert "never repairs in place" in in_place["content"][0]["text"]

    url_out = tool("fix", {"path": str(broken), "output": "https://example.com/out.docx"})
    assert url_out["isError"] is True
    assert "is a URL" in url_out["content"][0]["text"]
