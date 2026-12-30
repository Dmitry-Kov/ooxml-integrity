"""Expectation values must survive every report format and the next MCP call."""
from __future__ import annotations

import io
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import read_part, repack
from test_mcp_server import INITIALIZED, call, exchange, init

from ooxml_integrity import ERROR, Expectation, Finding, Policy, cli, verify
from ooxml_integrity.mcp_server import Server, serve
from ooxml_integrity.policy import ConfigError


def strict_loads(text):
    # Python's decoder accepts bare NaN and +/-Infinity by default.
    def reject(token):
        pytest.fail(f"non-JSON constant {token}")

    return json.loads(text, parse_constant=reject)


def config_file(tmp_path, match, required=True):
    config = tmp_path / "policy.toml"
    config.write_text(
        '[[expect]]\ncode = "FID011"\nreason = "edit a pending insertion"\n'
        f'required = {str(required).lower()}\nmatch = {{ {match} }}\n',
        encoding="utf-8",
    )
    return config


@pytest.mark.parametrize("required", [True, False])
@pytest.mark.parametrize("value, hint", [
    ("2026-01-31", "quote"), ("13:00:00", "quote"),
    ("2026-01-31T13:00:00", "quote"), ("2026-01-31T13:00:00Z", "quote"),
    ("nan", "finite"), ("+inf", "finite"), ("-inf", "finite"), ("1e999", "finite"),
])
def test_invalid_match_fails_before_writing_reports(tmp_path, base_docx, capsys,
                                                    value, hint, required):
    config = config_file(tmp_path, f"date = {value}", required)
    with pytest.raises(ConfigError) as exc:
        Policy.load(config)
    assert "expect[0].match.date" in str(exc.value)
    assert hint in str(exc.value).lower()
    report, sarif = tmp_path / "report.json", tmp_path / "report.sarif"
    for path in (report, sarif):
        path.write_bytes(b"previous")
    status = cli.main(["check", str(base_docx), "--config", str(config), "--json",
                       "--json-out", str(report), "--sarif", str(sarif)])
    output = capsys.readouterr()
    assert status == cli.EXIT_USAGE and output.out == ""
    assert "expect[0].match.date" in output.err
    assert report.read_bytes() == sarif.read_bytes() == b"previous"


def session(request, *, version="2025-06-18", config=None):
    """Send a possibly malformed request, then ping the same server."""
    messages = [init(version), INITIALIZED, request,
                {"jsonrpc": "2.0", "id": 2, "method": "ping"}]
    raw = "".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in messages)
    out = io.BytesIO()
    assert serve(io.BytesIO(raw.encode()), out, config=config, no_config=config is None) == 0
    hello, reply, pong = [strict_loads(line) for line in out.getvalue().splitlines()]
    assert hello["result"]["protocolVersion"] == version
    assert pong == {"jsonrpc": "2.0", "id": 2, "result": {}}
    return reply


def test_quoted_timestamp_and_finite_values_keep_their_types(tmp_path, base_docx, capsys):
    stamp = "2026-01-31T13:00:00.000Z"
    config = config_file(tmp_path, f'date = "{stamp}", count = 2, rate = 0.5, '
                         'lost = true, author = "NaN"')
    match = {"date": stamp, "count": 2, "rate": 0.5, "lost": True, "author": "NaN"}
    policy = Policy.load(config)
    rule, = policy.expectations
    assert rule.matches(Finding("FID011", ERROR, "edit", extra=match))
    assert not rule.matches(Finding("FID011", ERROR, "edit", extra={
        **match, "date": "2026-01-31T13:00:00+00:00"}))

    dest = tmp_path / "report.json"
    assert cli.main(["check", str(base_docx), "--config", str(config), "--json",
                     "--json-out", str(dest)]) == cli.EXIT_FINDINGS
    report = strict_loads(capsys.readouterr().out)
    assert strict_loads(dest.read_bytes()) == report
    result = session(call("check", {"path": str(base_docx)}), config=str(config))["result"]
    assert not result["isError"]
    mcp = strict_loads(result["content"][1]["text"])
    assert mcp == result["structuredContent"]["report"]
    api = strict_loads(verify(base_docx, policy=policy).to_json())
    for entry in (api, report["files"][0], mcp["files"][0]):
        finding, = entry["findings"]
        assert (finding["code"], finding["severity"]) == ("EXP001", "error")
        assert finding["extra"]["match"] == match


def test_python_match_keeps_text_semantics_and_reports_non_json_values(base_docx):
    values = {"date": date(2026, 1, 31), "amount": Decimal("2.00"), "path": Path("a"),
              "a": float("nan"), "b": float("inf"), "c": float("-inf")}
    text = {key: str(value) for key, value in values.items()}
    rule = Expectation("FID011", {**values, "tags": [1, 2]})
    assert rule.matches(Finding("FID011", ERROR, "edit", extra={**text, "tags": [1, 2]}))
    report = verify(base_docx, expect=[rule])
    finding, = strict_loads(report.to_json())["findings"]
    assert (finding["code"], finding["severity"]) == ("EXP001", "error")
    assert finding["extra"]["match"] == {**text, "tags": [1, 2]}
    assert rule.match["date"] is values["date"]


def test_python_report_rejects_nonfinite_checker_output(base_docx):
    bad = Finding("FID011", ERROR, "edit", extra={"bad": float("inf")})
    with pytest.raises(ValueError):
        replace(verify(base_docx), findings=(bad,)).to_json()


def test_bad_config_at_mcp_startup_and_in_an_embedded_server(tmp_path, base_docx, capsys):
    config = str(config_file(tmp_path, "date = 2026-01-31"))
    assert cli.main(["mcp", "--config", config]) == cli.EXIT_USAGE
    output = capsys.readouterr()
    assert output.out == "" and "expect[0].match.date" in output.err
    result = session(call("check", {"path": str(base_docx)}), config=config)["result"]
    assert result["isError"] and "expect[0].match.date" in result["content"][0]["text"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_nonfinite_mcp_input_cannot_leak_into_replies(base_docx, value):
    request = call("compare", {"source": str(base_docx), "edited": str(base_docx),
                               "expect": [{"code": "FID011", "reason": "edit",
                                           "match": {"date": "TOKEN"}}]})
    for message in (request, {"jsonrpc": "2.0", "id": "TOKEN", "method": "ping"}):
        reply = session(json.dumps(message).replace('"TOKEN"', value))
        assert reply["id"] is None and reply["error"]["code"] == -32700


def test_mcp_null_is_still_a_json_scalar(base_docx):
    request = call("compare", {"source": str(base_docx), "edited": str(base_docx),
                               "expect": [{"code": "FID011", "reason": "edit",
                                           "match": {"date": None}}]})
    result = session(request)["result"]
    assert not result["isError"]
    finding, = result["structuredContent"]["report"]["files"][0]["findings"]
    assert finding["code"] == "EXP001" and finding["extra"]["match"] == {"date": None}


def test_mcp_recovers_after_deep_input_or_an_invalid_id():
    # Some parsers can decode this depth, then the server rejects the batch.
    reply = session("[" * 20000 + "]" * 20000)
    assert reply["error"]["code"] in (-32700, -32600)
    for bad_id in ([1], {"bad": 1}, True):
        reply = session({"jsonrpc": "2.0", "method": "ping", "id": bad_id})
        assert reply["id"] is None and reply["error"]["code"] == -32600


def test_mcp_ignores_stray_responses_even_with_a_malformed_id():
    server = Server(no_config=True)
    for key in ("result", "error"):
        assert server.handle({"jsonrpc": "2.0", "id": [], key: {}}) is None


def test_mcp_rejects_a_non_string_tool_name_without_formatting_nested_data():
    # Even when the caller already decoded the message, repr(name) can recurse.
    request = call("check", {})
    request["params"]["name"] = ["private content"]
    reply = session(request)
    assert reply["error"]["code"] == -32602
    assert "private content" not in reply["error"]["message"]


def test_mcp_can_match_a_real_revision_after_a_bad_call(base_docx, tmp_path):
    part = "word/document.xml"
    xml = read_part(base_docx, part).replace("indemnity insurance.",
                                            "indemnity insurance and liability.")
    edited = repack(base_docx, tmp_path / "edited.docx", {part: xml.encode()})
    stamp = "2026-08-14T16:20:00Z"

    def compare_request(value, rid):
        return call("compare", {"source": str(base_docx), "edited": str(edited),
                                "expect": [{"code": "FID011", "reason": "extend clause",
                                            "match": {"date": value}}]}, rid)

    _, bad, pong, good = exchange(init(), INITIALIZED, compare_request([stamp], 1),
                                  {"jsonrpc": "2.0", "id": 2, "method": "ping"},
                                  compare_request(stamp, 3))
    assert bad["result"]["isError"] and pong["result"] == {}
    entry = strict_loads(good["result"]["content"][1]["text"])["files"][0]
    accepted, = entry["expected"]
    assert (accepted["code"], accepted["severity"], accepted["extra"]["date"]) == (
        "FID011", "warn", stamp)
    assert "EXP001" not in {f["code"] for f in entry["findings"]}


@pytest.mark.parametrize("bad", [object(), float("nan"), float("inf"), float("-inf")])
def test_mcp_recovers_from_an_unencodable_report_or_reply(monkeypatch, bad):
    outcome = {"verdict": "checked", "report": {"bad": bad}}
    monkeypatch.setattr(Server, "_tool", lambda *args: outcome)
    request = call("doctor", {})
    for version in ("2024-11-05", "2025-06-18"):
        result = session(request, version=version)["result"]
        assert result["isError"] and "structuredContent" not in result
    # A failure elsewhere in structuredContent is caught by the outer encoder.
    outcome.update(report={}, bad=bad)
    reply = session(request)
    assert reply["id"] == 1 and reply["error"]["code"] == -32603


@pytest.mark.parametrize("bad", [object(), float("nan")])
@pytest.mark.parametrize("option", ["--json", "--json-out", "--sarif", "--write-baseline"])
def test_cli_encoding_failure_preserves_stdout_and_existing_files(
    tmp_path, base_docx, monkeypatch, capsys, bad, option,
):
    dest = tmp_path / "report.json"
    dest.write_bytes(b"previous")
    output = {"findings": {}, "bad": bad}
    builder = {"--write-baseline": "make_baseline", "--sarif": "build_sarif"}.get(
        option, "json_payload")
    monkeypatch.setattr(cli, builder, lambda *a, **kw: output)
    args = [option] if option == "--json" else [option, str(dest)]
    assert cli.main(["check", str(base_docx), "--no-config", *args]) == cli.EXIT_USAGE
    streams = capsys.readouterr()
    assert streams.out == "" and option in streams.err
    assert dest.read_bytes() == b"previous"


@pytest.mark.parametrize("builder", ["json_payload", "build_sarif"])
def test_all_requested_reports_are_encoded_before_the_first_write(
    tmp_path, base_docx, monkeypatch, capsys, builder,
):
    report, sarif = tmp_path / "report.json", tmp_path / "report.sarif"
    for path in (report, sarif):
        path.write_bytes(b"previous")
    monkeypatch.setattr(cli, builder, lambda *a, **kw: {"bad": float("inf")})
    status = cli.main(["check", str(base_docx), "--no-config", "--json",
                       "--json-out", str(report), "--sarif", str(sarif)])
    assert status == cli.EXIT_USAGE and capsys.readouterr().out == ""
    assert report.read_bytes() == sarif.read_bytes() == b"previous"
