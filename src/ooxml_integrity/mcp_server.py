"""Local MCP server, so an agent can check and repair a document before returning it.

`ooxml-integrity mcp` speaks the Model Context Protocol over stdin and stdout:
JSON-RPC 2.0, one message per line. A tool server needs four methods of it -
`initialize`, `ping`, `tools/list` and `tools/call` - and those are small
enough to implement here, so the server adds no dependency and opens no
socket. It acts only on the local files a call names, on this machine; like the
agent's own file tools, it is not confined to the project directory.

Four tools, each matching its CLI command:

    check(path)                      ooxml-integrity check PATH --json --coverage
    compare(source, edited[, expect, introduced])
                                     ooxml-integrity check EDITED --against SOURCE
                                         --json --coverage
    fix(path, output[, against, force])
                                     ooxml-integrity fix PATH -o OUTPUT --json
    doctor()                         ooxml-integrity doctor --json

The checks run through the shared runner (`runner.verify`, applying config,
expectations, coverage and the JSON report through the same path as the CLI),
so the report matches what `--json` prints. A one-line verdict comes first.
Like the CLI it says `clean` only when nothing was found and coverage has no
estimated, skipped or unsupported surface; otherwise `no findings in checked
surfaces`.

The project config is found the way the CLI finds it, from the server's working
directory, or set with `--config` / `--no-config`, and it is read once, when the
server starts: the client starts it before the agent edits anything, so a
config the agent writes or edits afterwards cannot switch a rule off. A changed
config is named in the verdict, and so is every finding a config suppresses. A
call cannot change it either: an agent can declare the change it was asked to
make (`expect`), which is reported and fails when it did not happen.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, BinaryIO

from . import __version__
from .archive import DEFAULT_ARCHIVE_LIMITS
from .doctor import build_report as build_doctor_report
from .expect import Expectation
from .finding import Severity
from .fix import FixUsageError, fix as run_fix
from .paths import names_directory
from .policy import ConfigError, Policy
from .runner import EXIT_FINDINGS, EXIT_OK, format_verdict, verify

verdict = format_verdict

#: Newest first. A client asking for another version gets the newest; tools
#: have the same shape in all of them, except that `structuredContent` arrived
#: in 2025-06-18.
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
STRUCTURED_SINCE = "2025-06-18"

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = (
    -32700, -32600, -32601, -32602, -32603)

INSTRUCTIONS = (
    "Checks .docx and .pptx files on this machine for structural defects and "
    "for review content an edit lost: comments, tracked changes, notes, "
    "headers. After editing a document, call compare with the original as "
    "source and your output as edited, and fix or report what it finds before "
    "returning the file. For uniquely repairable .docx defects (orphaned "
    "comment replies CMT005, duplicate main-document revision ids REV001, mismatched "
    "related content types PKG010), call fix with a new output path. If the "
    "user asked for a change that removes something, such as accepting a "
    "tracked change, declare it in expect. Use check when there is no "
    "original, and doctor to inspect available capabilities and font metrics "
    "(.pptx text measurement requires 'ooxml-integrity[pptx]', e.g. "
    "uvx --from 'ooxml-integrity[pptx]' ooxml-integrity mcp). The verdict "
    "says 'clean' only when nothing was found and every surface was checked; "
    "'no findings in checked surfaces' means part of the file was not "
    "assessed, listed under coverage."
)

_PATH = {"type": "string",
         "description": "path on this machine; absolute, or relative to the "
                        "server's working directory. URLs are rejected"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "check",
        "title": "Check a .docx or .pptx",
        "description": (
            "Self-check one .docx or .pptx: comment anchors, footnotes, styles, "
            "numbering, relationships and tracked-change markup in a document; "
            "text that overflows its box and shapes off the slide in a deck "
            "(.pptx text measurement requires the optional [pptx] extra / "
            "fonttools; without it PPT000 is reported). "
            "Same as `ooxml-integrity check PATH --json --coverage`. Without "
            "the original it cannot see what an edit removed, such as a "
            "deleted comment: use compare when the original is available. "
            "Returns a one-line verdict, then the JSON report; exit_code 1 "
            "means findings at or above fail-on."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"path": _PATH},
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "compare",
        "title": "Check an edited .docx against its original",
        "description": (
            "Everything check does on the edited file, plus what the edit lost "
            "relative to the original: comments, tracked insertions and "
            "deletions, footnotes and endnotes, headers and footers, text. Same "
            "as `ooxml-integrity check EDITED --against SOURCE --json "
            "--coverage`. For a .pptx only the layout checks run and the "
            "comparison is reported as not performed (FID000). If the user "
            "asked for a change that removes something, such as accepting or "
            "rejecting a tracked change or rewriting a header untracked, "
            "declare it in expect: a matching finding is reported as expected "
            "instead of failing, and an expectation nothing matches fails with "
            "EXP001."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {**_PATH, "description": "the original document; "
                           + _PATH["description"]},
                "edited": {**_PATH, "description": "the edited copy; "
                           + _PATH["description"]},
                "expect": {
                    "type": "array",
                    "description": (
                        "changes the edit was asked to make, as [[expect]] "
                        "entries in docs/configuration.md, without path"
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string",
                                     "description": "rule code, e.g. FID001"},
                            "reason": {"type": "string",
                                       "description": "why the change was "
                                                      "requested; required"},
                            "match": {
                                "type": "object",
                                "description": (
                                    "values the finding must carry: part, "
                                    "where, or keys of its extra, e.g. "
                                    '{"tag": "ins", "before": 2, "after": 1}'
                                ),
                            },
                            "required": {
                                "type": "boolean",
                                "description": "false allows the finding "
                                               "without requiring it; default "
                                               "true",
                            },
                        },
                        "required": ["code", "reason"],
                        "additionalProperties": False,
                    },
                },
                "introduced": {
                    "type": "boolean",
                    "description": (
                        "true reports only what the edit introduced: a "
                        "finding the original already has, such as a comment "
                        "an earlier tool orphaned, is listed as suppressed "
                        "instead of failing. Lost content (FID) and anything "
                        "not checked always count. Default false"
                    ),
                },
            },
            "required": ["source", "edited"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "fix",
        "title": "Write a verified repaired copy of a .docx",
        "description": (
            "Write a repaired, re-checked copy of a .docx to output (never in "
            "place). Applies the three deterministic repairs whose result is "
            "unique: anchor-replies (CMT005 on a reply whose parent is "
            "anchored), renumber-revisions (REV001 in the main document only), "
            "and content-type (PKG010 mismatched related Override content "
            "type). Same as `ooxml-integrity fix PATH -o OUTPUT --json`. "
            "Lost content is never invented. Nothing is written unless "
            "exit_code is 0 (repaired)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {**_PATH, "description": "the .docx to repair; "
                         + _PATH["description"]},
                "output": {
                    "type": "string",
                    "description": (
                        "new destination .docx path on this machine (must not "
                        "be path or against; URLs and network paths are "
                        "rejected)"
                    ),
                },
                "against": {
                    **_PATH,
                    "description": (
                        "optional original .docx; also proves the repaired "
                        "copy loses nothing relative to it that path did not; "
                        + _PATH["description"]
                    ),
                },
                "force": {
                    "type": "boolean",
                    "description": (
                        "true replaces an existing output file (never path or "
                        "against). Default false"
                    ),
                },
            },
            "required": ["path", "output"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True,
                        "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "doctor",
        "title": "Report runtime capabilities and .pptx font availability",
        "description": (
            "Inspect local runtime capabilities: safe XML parser settings, "
            "archive resource limits, and whether optional fonttools ([pptx] "
            "extra) and metric-compatible fonts are available for .pptx text "
            "measurement. Same as `ooxml-integrity doctor --json`."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
]


class ToolError(Exception):
    """A call that cannot be run as asked; the agent sees the message."""


class _RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# A scheme of two or more characters, so `C:\docs\a.docx` stays a path.
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")


def _validate_local_spelling(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ToolError(f"{name} must be the path of a file on this machine")
    if "\x00" in value:
        raise ToolError(f"{name} contains a NUL character")
    if _SCHEME.match(value):
        raise ToolError(f"{name}: {value!r} is a URL; only files on this "
                        "machine are read, nothing is downloaded")
    if value.startswith(("\\\\", "//")):
        raise ToolError(f"{name}: {value!r} is a network path; only files on "
                        "this machine are read")
    return value


def local_path(value: Any, name: str) -> Path:
    """A regular file on this machine, or ToolError. Nothing is fetched."""
    spelling = _validate_local_spelling(value, name)
    path = Path(os.path.expanduser(spelling))
    if not path.exists():
        raise ToolError(f"{name}: file not found: {spelling} (relative paths "
                        f"resolve against {os.getcwd()})")
    if not path.is_file():
        raise ToolError(f"{name}: not a regular file: {spelling}")
    return path


def local_output_path(value: Any, name: str) -> Path:
    """A local output file destination (which need not exist yet)."""
    spelling = _validate_local_spelling(value, name)
    if names_directory(spelling):
        raise ToolError(f"{name}: {spelling} names a directory, not a file")
    return Path(os.path.expanduser(spelling))


def _expectations(entries: Any) -> list[Expectation]:
    """`expect` entries, validated as `[[expect]]` tables in a config are."""
    if entries is None:
        return []
    if not isinstance(entries, list):
        raise ToolError("expect must be a list of objects with code and reason")
    for i, entry in enumerate(entries):
        if isinstance(entry, dict) and "path" in entry:
            raise ToolError(f"expect[{i}]: path is not used here; an "
                            "expectation in a call applies to its edited file")
    try:
        return Policy._from_dict({"expect": entries}).expectations
    except ConfigError as e:
        raise ToolError(str(e)) from None


class Server:
    def __init__(self, *, config: str | None = None, no_config: bool = False,
                 fail_on: Severity | None = None) -> None:
        self.config = config
        self.no_config = no_config
        self.fail_on = fail_on
        self.protocol: str | None = None
        # Read once, before the agent edits anything; see the module docstring.
        self.policy, self.config_error = self._load_policy()

    def _load_policy(self) -> tuple[Policy | None, str | None]:
        if self.no_config:
            return Policy(), None
        try:
            return Policy.load(self.config), None
        except ConfigError as e:
            return None, str(e)

    def _config_note(self) -> str:
        """Say so when the config on disk is not the one read at start."""
        if self.no_config or self._load_policy() == (self.policy, self.config_error):
            return ""
        return ("config changed since the server started; the one read at "
                "start was used")

    def _require_policy(self) -> Policy:
        if self.config_error or self.policy is None:
            raise ToolError(f"config: {self.config_error} (read when the server "
                            "started; restart it after fixing the file)")
        return self.policy

    # ------------------------------------------------------------ tools
    def run(self, edited_arg: Any, source_arg: Any = None,
            expect_arg: Any = None, introduced_arg: Any = None, *,
            edited_name: str = "path") -> dict:
        """One verification run on one file; returns verdict, exit_code and report."""
        if introduced_arg is not None and not isinstance(introduced_arg, bool):
            raise ToolError("introduced must be true or false")
        edited = local_path(edited_arg, edited_name)
        source = (local_path(source_arg, "source")
                  if source_arg is not None else None)
        policy = self._require_policy()
        threshold = self.fail_on or policy.fail_on
        report = verify(
            edited,
            against=source,
            fail_on=threshold,
            policy=policy,
            expect=_expectations(expect_arg),
            introduced=bool(introduced_arg) and source is not None,
            coverage=True,
            note=self._config_note(),
        )
        return {
            "verdict": report.verdict,
            "exit_code": report.exit_code,
            "report": report.to_cli_report(),
        }

    def run_doctor(self) -> dict[str, Any]:
        policy = self._require_policy()
        report = (
            build_doctor_report()
            if policy.archive == DEFAULT_ARCHIVE_LIMITS
            else build_doctor_report(limits=policy.archive)
        )
        unavailable = any(
            item["status"] == "unavailable" for item in report["capabilities"]
        )
        exit_code = EXIT_FINDINGS if unavailable else EXIT_OK
        fonttools_ver = report["runtime"]["fonttools"]
        head = (
            f"ooxml-integrity {report['version']} doctor: {report['status']} "
            f"(fonttools {fonttools_ver})"
        )
        if fonttools_ver == "unavailable":
            head += (
                "; install 'ooxml-integrity[pptx]' (or run "
                "uvx --from 'ooxml-integrity[pptx]' ooxml-integrity mcp) "
                "for .pptx text measurement"
            )
        return {
            "verdict": head,
            "exit_code": exit_code,
            "report": report,
        }

    def run_fix_tool(self, args: dict[str, Any]) -> dict[str, Any]:
        force_arg = args.get("force")
        if force_arg is not None and not isinstance(force_arg, bool):
            raise ToolError("force must be true or false")
        policy = self._require_policy()
        path = local_path(args.get("path"), "path")
        output = local_output_path(args.get("output"), "output")
        against = (local_path(args.get("against"), "against")
                   if args.get("against") is not None else None)
        try:
            report = run_fix(
                path,
                output,
                against=against,
                force=bool(force_arg),
                limits=policy.archive,
            )
        except FixUsageError as e:
            raise ToolError(str(e)) from None
        dest = f" -> {output}" if report.status == "repaired" else ""
        return {
            "verdict": f"{path}: {report.status} - {report.reason}{dest}",
            "exit_code": report.exit_code,
            "report": report.as_dict(),
        }

    def _tool(self, name: str, args: dict) -> dict:
        if name == "check":
            return self.run(args.get("path"))
        if name == "compare":
            return self.run(args.get("edited"), args.get("source"),
                            args.get("expect"), args.get("introduced"),
                            edited_name="edited")
        if name == "fix":
            return self.run_fix_tool(args)
        return self.run_doctor()

    def call(self, params: dict) -> dict:
        name = params.get("name")
        if not isinstance(name, str):
            raise _RpcError(INVALID_PARAMS, "tool name must be a string")
        known_names = {t["name"] for t in TOOLS}
        if name not in known_names:
            raise _RpcError(INVALID_PARAMS, f"unknown tool: {name!r}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise _RpcError(INVALID_PARAMS, "arguments must be an object")
        schema = next(t for t in TOOLS if t["name"] == name)["inputSchema"]
        unknown = sorted(set(args) - set(schema["properties"]))
        try:
            if unknown:
                raise ToolError(f"{name} does not take: {', '.join(unknown)}")
            if name == "compare" and args.get("source") is None:
                raise ToolError("compare needs source, the original document")
            if name == "fix" and args.get("output") is None:
                raise ToolError("fix needs output, the destination .docx path")
            outcome = self._tool(name, args)
            report = json.dumps(outcome["report"], indent=2, ensure_ascii=True,
                                allow_nan=False)
            result = {
                "content": [
                    {"type": "text", "text": outcome["verdict"]},
                    {"type": "text", "text": report},
                ],
                "isError": False,
            }
            if self.protocol is not None and self.protocol >= STRUCTURED_SINCE:
                result["structuredContent"] = outcome
            return result
        except ToolError as e:
            return {"content": [{"type": "text", "text": str(e)}],
                    "isError": True}
        except Exception as e:  # a checker bug must not end the session
            return {"content": [{"type": "text", "text":
                                 f"internal error: {type(e).__name__}: {e}"}],
                    "isError": True}

    # ------------------------------------------------------------ protocol
    def initialize(self, params: dict) -> dict:
        asked = params.get("protocolVersion")
        self.protocol = (asked if asked in PROTOCOL_VERSIONS
                         else PROTOCOL_VERSIONS[0])
        return {
            "protocolVersion": self.protocol,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "ooxml-integrity", "version": __version__},
            "instructions": INSTRUCTIONS,
        }

    def handle(self, message: Any) -> dict | None:
        """The reply to one decoded message, or None for a notification."""
        if isinstance(message, list):
            return _error(None, INVALID_REQUEST, "batches are not supported")
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error(None, INVALID_REQUEST, "not a JSON-RPC 2.0 message")
        method, rid = message.get("method"), message.get("id")
        if not isinstance(method, str) and ("result" in message or "error" in message):
            return None  # a response; this server sends no requests
        if not _valid_id(rid):
            return _error(None, INVALID_REQUEST, "invalid request id")
        if not isinstance(method, str):
            return _error(rid, INVALID_REQUEST, "method must be a string")
        if "id" not in message:
            return None  # notifications/initialized, cancelled, ...
        params = message.get("params") or {}
        if not isinstance(params, dict):
            return _error(rid, INVALID_PARAMS, "params must be an object")
        try:
            if method == "initialize":
                result = self.initialize(params)
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                result = self.call(params)
            else:
                raise _RpcError(METHOD_NOT_FOUND, f"method not found: {method}")
        except _RpcError as e:
            return _error(rid, e.code, e.message)
        return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": code, "message": message}}


def _valid_id(value: Any) -> bool:
    # JSON booleans are not numbers, even though bool subclasses int.
    return (value is None or type(value) in (str, int)
            or isinstance(value, float) and math.isfinite(value))


def _finite_number(token: str) -> float:
    # parse_constant catches NaN and Infinity, parse_float catches 1e999.
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("expected a finite JSON number")
    return value


def serve(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None,
          **options: Any) -> int:
    """Answer messages from `stdin` until it closes."""
    stdin = stdin if stdin is not None else sys.stdin.buffer
    out = stdout if stdout is not None else sys.stdout.buffer
    server = Server(**options)
    # Only protocol messages may reach stdout; anything printed during a
    # check goes to stderr, which clients show as the server's log.
    saved, sys.stdout = sys.stdout, sys.stderr
    try:
        for raw in stdin:
            if not raw.strip():
                continue
            reply: dict | None
            try:
                message = json.loads(raw, parse_constant=_finite_number,
                                     parse_float=_finite_number)
            except (ValueError, RecursionError) as e:
                reply = _error(None, PARSE_ERROR, f"parse error: {e}")
            else:
                reply = server.handle(message)
            if reply is not None:
                try:
                    text = json.dumps(reply, ensure_ascii=True, allow_nan=False)
                except (TypeError, ValueError, OverflowError, RecursionError):
                    # Only the validated request id is safe to echo on failure.
                    rid = reply.get("id")
                    error = _error(rid if _valid_id(rid) else None, INTERNAL_ERROR,
                                   "cannot encode JSON response")
                    text = json.dumps(error, ensure_ascii=True, allow_nan=False)
                out.write(text.encode("ascii") + b"\n")
                out.flush()
    finally:
        sys.stdout = saved
    return EXIT_OK
