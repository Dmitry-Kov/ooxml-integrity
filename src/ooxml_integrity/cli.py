"""Command line interface.

Exit codes are the contract with CI:

    0   nothing at or above the --fail-on threshold
    1   findings at or above the threshold
    2   usage error, or a file that could not be read at all

`fix` keeps 0 and 2 and adds 3, so that 0 always means a verified copy was
written (docs/fix.md):

    0   repaired and re-checked; OUT written
    1   nothing written: no finding fix repairs, or every one refused
    2   usage error, or a package fix does not rewrite (unreadable, Strict,
        malformed); nothing written
    3   a repair could not be proved by the re-check; nothing written
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .archive import DEFAULT_ARCHIVE_LIMITS, ArchiveLimits
from .coverage import CoverageReport
from .doctor import build_report as build_doctor_report
from .expect import Expectation
from .finding import Finding, Severity, summarize
from .inspector import open_for_checks
from .introduced import REASON as INHERITED, source_findings
from .package import LoadedPackage
from .paths import check_report_destination, check_report_spelling, same_file
from .policy import (
    BASELINE_EXCLUSION_REASONS, BASELINE_REASON, ConfigError, DEFAULT_BASELINE, Policy,
    make_baseline, read_baseline, requires_explicit_policy,
)
from .runner import (
    EXIT_FINDINGS,
    EXIT_OK,
    EXIT_USAGE,
    apply_policy,
    fails,
    format_coverage,
    format_human,
    json_file,
    json_payload,
    run_checks,
    run_checks_with_coverage,
)
from .sarif import RULE_METADATA, build as build_sarif

# Kept as a thin alias for the SHA-256-pinned research/revision_evidence.py oracle.
_run_one = run_checks

_GLOB_CHARS = "*?["


def _expand(patterns: list[str]) -> tuple[list[Path], list[str]]:
    """Expand globs ourselves so behaviour matches on every shell and OS.

    A named path that does not exist is kept, so it gets reported as a finding
    about that file rather than silently skipped. A *glob* that matches nothing
    is different: there is no file to report on, and "file not found: *.docx"
    would be a nonsense message. Those come back as `empty` for the caller to
    treat as a usage error.
    """
    found: list[Path] = []
    empty: list[str] = []
    for pat in patterns:
        p = Path(pat)
        # Let the inspector report unreadable literal paths. Probe only to
        # distinguish a real name containing glob characters from a pattern.
        if not any(c in pat for c in _GLOB_CHARS) or os.path.exists(p):
            found.append(p)
            continue
        hits = sorted(glob.glob(pat, recursive=True))
        if hits:
            found.extend(Path(h) for h in hits)
        else:
            empty.append(pat)
    return found, empty


def _run_doctor(
    *,
    json_output: bool,
    limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
) -> int:
    report = (
        build_doctor_report()
        if limits == DEFAULT_ARCHIVE_LIMITS
        else build_doctor_report(limits=limits)
    )
    capabilities = report["capabilities"]
    unavailable = any(
        item["status"] == "unavailable" for item in capabilities
    )
    if json_output:
        if not _print_json(report):
            return EXIT_USAGE
        return EXIT_FINDINGS if unavailable else EXIT_OK

    runtime = report["runtime"]
    print(f"ooxml-integrity {report['version']} doctor: {report['status']}")
    print(
        f"  runtime: {runtime['implementation']} {runtime['python']}; "
        f"lxml {runtime['lxml']}; libxml2 {runtime['libxml2']}; "
        f"fonttools {runtime['fonttools']}"
    )
    print("  capabilities:")
    for item in capabilities:
        print(
            f"    [{item['status']}] {item['id']} "
            f"({item['confidence']}): {item['detail']}"
        )
    print("  unavailable checks in this release:")
    for item in report["unavailable_checks"]:
        print(f"    - {item['id']}: {item['reason']}")
    return EXIT_FINDINGS if unavailable else EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ooxml-integrity",
        description="Structural and fidelity checks for .docx files, plus "
                    "layout-risk checks for .pptx files.",
        epilog="exit codes: 0 clean, 1 findings at or above --fail-on, 2 usage error",
    )
    p.add_argument("--version", action="version",
                   version=f"ooxml-integrity {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("check", help="inspect one or more .docx files")
    c.add_argument("files", nargs="+",
                   help="paths or globs, e.g. 'out/**/*.docx'. "
                        ".pptx files get the layout checks instead")
    c.add_argument("--against", metavar="SOURCE", type=Path, default=None,
                   help="also report what was lost relative to SOURCE")
    c.add_argument("--introduced", action="store_true",
                   help="with --against: fail only on what the edit introduced; "
                        "a finding SOURCE already has is suppressed, not "
                        "failing (see --show-suppressed)")
    c.add_argument("--fail-on", metavar="SEVERITY",
                   help="minimum severity that makes the run fail: "
                        "error (default), warn, info")
    c.add_argument("--json", action="store_true",
                   help="machine-readable output on stdout")
    c.add_argument("--summary-only", action="store_true",
                   help="emit one aggregate JSON object on stdout with the gate "
                        "status and counts, omitting paths and finding details")
    c.add_argument("--json-out", metavar="PATH", default=None,
                   help="write the machine-readable JSON report to PATH "
                        "without replacing stdout output")
    c.add_argument("--quiet", "-q", action="store_true",
                   help="print only findings at or above --fail-on")
    c.add_argument("--config", metavar="PATH", default=None,
                   help="config file; by default .ooxml-integrity.toml or a "
                        "[tool.ooxml-integrity] section in pyproject.toml, "
                        "searched upwards from the working directory")
    c.add_argument("--no-config", action="store_true",
                   help="ignore any config file that would otherwise be found")
    c.add_argument("--baseline", metavar="PATH", nargs="?",
                   const=DEFAULT_BASELINE, default=None,
                   help=f"fail only on findings not in this baseline "
                        f"(default file: {DEFAULT_BASELINE})")
    c.add_argument("--write-baseline", metavar="PATH", nargs="?",
                   const=DEFAULT_BASELINE, default=None,
                   help="record the current findings as accepted and exit 0. "
                        "Put this option last to use the default baseline file")
    c.add_argument("--expect", metavar="CODE[:KEY=VALUE,...]", action="append", default=[],
                   help="a finding the edit was asked to cause, e.g. "
                        "FID001:tag=ins,before=2,after=0. A missing match fails "
                        "the run (EXP001). Incomplete checks remain visible. "
                        "Repeat for each change. Put text values in the config")
    c.add_argument("--sarif", metavar="PATH", default=None,
                   help="write a SARIF 2.1.0 report for code-scanning upload")
    c.add_argument("--show-suppressed", action="store_true",
                   help="also print what config, the baseline or --introduced "
                        "hid, and why")
    c.add_argument("--coverage", action="store_true",
                   help="report what was checked, absent, estimated, skipped or "
                        "unsupported for each file")
    c.add_argument("--coverage-details", action="store_true",
                   help="show every coverage item, including checked and absent "
                        "surfaces (implies --coverage)")

    d = sub.add_parser("doctor", help="report parser, runtime and font capability")
    d.add_argument("--config", metavar="PATH", default=None,
                   help="config file; by default found as for check")
    d.add_argument("--no-config", action="store_true",
                   help="ignore any config file that would otherwise be found")
    d.add_argument("--json", action="store_true",
                   help="machine-readable capability report on stdout")

    m = sub.add_parser(
        "mcp",
        help="serve check, compare, fix and doctor for AI agents (MCP over stdio)",
        description="A local Model Context Protocol server on stdin and stdout. "
                    "It offers check, compare, fix and doctor. The fix tool can "
                    "write a repaired DOCX copy to the requested path. "
                    "The server opens no socket. See docs/mcp.md.",
    )
    m.add_argument("--config", metavar="PATH", default=None,
                   help="config file; by default found as for check, from the "
                        "server's working directory")
    m.add_argument("--no-config", action="store_true",
                   help="ignore any config file that would otherwise be found")
    m.add_argument("--fail-on", default=None, metavar="SEVERITY",
                   help="minimum severity a verdict fails on; by default the "
                        "config's, else error")

    a = sub.add_parser(
        "anonymize",
        help="mask supported DOCX content and check whether findings reproduce",
        description="Replace supported content in a local copy or pair. Compare "
                    "findings and data binding selections and scan for residual "
                    "words. Sensitive information may remain even on success. "
                    "Use synthetic files for public reports. An output that "
                    "is, or links to, an input is refused.",
    )
    a.add_argument("files", nargs="+", type=Path, metavar="DOCX",
                   help="one document, or the source followed by the edited copy")
    a.add_argument("-o", "--output-dir", type=Path, required=True, metavar="DIR",
                   help="writes document.docx, or source.docx and edited.docx")
    a.add_argument("--force", action="store_true",
                   help="overwrite those files if they already exist (never an input)")
    a.add_argument("--json", action="store_true",
                   help="machine-readable report on stdout")

    f = sub.add_parser(
        "fix",
        help="write a repaired copy of a .docx: anchor orphaned replies "
             "(CMT005), renumber repeated main-document revision ids (REV001), correct a "
             "related part's content type (PKG010)",
        description="Write a repaired copy of a .docx, never in place. Three "
                    "repairs, each only when its result is unique: "
                    "anchor-replies gives an orphaned reply its parent "
                    "comment's range, as Word writes a thread; "
                    "renumber-revisions gives eligible duplicates in the main "
                    "document fresh ids. Content-type gives a related part's "
                    "Override the content type its relationship type requires. "
                    "Lost content is never restored or invented. The copy is "
                    "checked again before it is written. See docs/fix.md.",
        epilog="exit codes: 0 repaired and re-checked, OUT written; 1 nothing "
               "to repair or every repair refused; 2 usage error or a package "
               "fix does not rewrite; 3 the re-check failed. Nothing is "
               "written unless the exit code is 0",
    )
    f.add_argument("file", type=Path, metavar="IN", help="the .docx to repair")
    f.add_argument("-o", "--output", type=Path, required=True, metavar="OUT",
                   help="where to write the repaired copy; must not be IN")
    f.add_argument("--against", metavar="SOURCE", type=Path, default=None,
                   help="also prove the copy loses nothing relative to SOURCE "
                        "that IN did not")
    f.add_argument("--force", action="store_true",
                   help="replace OUT if it already exists (never IN)")
    f.add_argument("--json", action="store_true",
                   help="machine-readable report on stdout")
    return p


def _run_fix(args) -> int:
    from .fix import FixUsageError, fix

    try:
        report = fix(args.file, args.output, against=args.against,
                     force=args.force)
    except FixUsageError as e:
        print(f"ooxml-integrity: {e}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        if not _print_json(report.as_dict()):
            return EXIT_USAGE
    else:
        print(report.render())
    return report.exit_code


def _run_anonymize(args) -> int:
    from .anonymize import Refused, anonymize, check_outputs, output_names
    from .archive import PackageIssue

    files = args.files
    if len(files) > 2:
        print("ooxml-integrity: anonymize takes one document, or a source and "
              "its edited copy", file=sys.stderr)
        return EXIT_USAGE
    for path in files:
        if not path.is_file():
            print(f"ooxml-integrity: file not found: {path}", file=sys.stderr)
            return EXIT_USAGE
    names = output_names(len(files))
    try:
        # before --force is considered: an input is never overwritten
        check_outputs(files, args.output_dir, names)
    except Refused as e:
        print(f"ooxml-integrity: {e}", file=sys.stderr)
        return EXIT_USAGE
    taken = [n for n in names if (args.output_dir / n).exists()]
    if taken and not args.force:
        print(f"ooxml-integrity: {args.output_dir} already holds "
              f"{', '.join(taken)}; use --force to overwrite", file=sys.stderr)
        return EXIT_USAGE
    try:
        report = anonymize(files, args.output_dir)
    except (ValueError, PackageIssue) as e:
        print(f"ooxml-integrity: cannot anonymize: {e}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        if not _print_json(report.as_dict()):
            return EXIT_USAGE
    else:
        print(report.render(args.output_dir))
    return EXIT_OK if report.passed else EXIT_FINDINGS


def _run_mcp(args) -> int:
    from .mcp_server import serve

    # Settle what the server starts with before the client connects: a typo
    # in --fail-on or a missing config file is a usage error, not a tool
    # error on every call.
    try:
        fail_on = Severity.parse(args.fail_on) if args.fail_on else None
        if not args.no_config:
            Policy.load(args.config)
    except (ValueError, ConfigError) as e:
        print(f"ooxml-integrity: {e}", file=sys.stderr)
        return EXIT_USAGE
    return serve(config=args.config, no_config=args.no_config, fail_on=fail_on)


def _cannot_write(option: str, path: str, error: OSError) -> None:
    print(f"ooxml-integrity: {option}: cannot write {path}: "
          f"{error.strerror or error}", file=sys.stderr)


def _encode_json(doc: object, option: str) -> str | None:
    """Finish encoding before printing anything or truncating an old report."""
    try:
        return json.dumps(doc, indent=2, ensure_ascii=option == "--json", allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError) as e:
        print(f"ooxml-integrity: {option}: cannot encode JSON report ({type(e).__name__})",
              file=sys.stderr)
        return None


def _print_json(doc: object) -> bool:
    text = _encode_json(doc, "--json")
    if text is None:
        return False
    print(text)
    return True


def _write_json(text: str, path: str, option: str, inputs: list[Path]) -> bool:
    """Write a report file; a path that cannot be written is a usage error.

    Exit 1 means findings, so a crash there would read as a failing document.
    """
    try:
        check_report_spelling(path)
        check_report_destination(Path(path), inputs)
        with open(path, "w", encoding="utf-8", errors="backslashreplace") as fh:
            fh.write(text)
            fh.write("\n")
    except ValueError as e:
        print(f"ooxml-integrity: {option}: {e}", file=sys.stderr)
        return False
    except OSError as e:
        _cannot_write(option, path, e)
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    # Redirected Windows streams can use a legacy encoding. Keep that encoding
    # but escape unencodable diagnostic characters instead of truncating output.
    # JSON below uses JSON escapes so decoding restores the exact original text.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    args = build_parser().parse_args(argv)

    if args.command == "anonymize":
        return _run_anonymize(args)
    if args.command == "mcp":
        return _run_mcp(args)
    if args.command == "fix":
        return _run_fix(args)

    if args.command == "check" and args.summary_only:
        for option in ("json", "json_out", "sarif", "write_baseline", "quiet",
                       "coverage", "coverage_details", "show_suppressed"):
            if getattr(args, option) not in (False, None):
                flag = "--" + option.replace("_", "-")
                print(f"ooxml-integrity: --summary-only cannot be used with {flag}",
                      file=sys.stderr)
                return EXIT_USAGE

    try:
        policy = Policy() if args.no_config else Policy.load(args.config)
    except ConfigError as e:
        print(f"ooxml-integrity: {e}", file=sys.stderr)
        return EXIT_USAGE

    if args.command == "doctor":
        return _run_doctor(json_output=args.json, limits=policy.archive)

    # An explicit --fail-on beats the config file; the config sets the default
    # so a project does not have to repeat itself in every CI invocation.
    try:
        threshold = (Severity.parse(args.fail_on) if args.fail_on is not None
                     else policy.fail_on)
    except ValueError as e:
        print(f"ooxml-integrity: {e}", file=sys.stderr)
        return EXIT_USAGE

    try:
        expectations = policy.expectations + [Expectation.parse(x) for x in args.expect]
    except ValueError as e:
        print(f"ooxml-integrity: --expect: {e}", file=sys.stderr)
        return EXIT_USAGE

    if args.introduced and args.against is None:
        print("ooxml-integrity: --introduced needs --against SOURCE: without "
              "the source, no finding can be told apart as already there",
              file=sys.stderr)
        return EXIT_USAGE

    if args.against is not None and not os.path.exists(args.against):
        detail = "" if args.summary_only else f": {args.against}"
        print(f"ooxml-integrity: --against file not found{detail}", file=sys.stderr)
        return EXIT_USAGE

    paths, unmatched = _expand(args.files)
    if unmatched and not paths:
        detail = "" if args.summary_only else ": " + ", ".join(unmatched)
        print(f"ooxml-integrity: no files matched{detail}", file=sys.stderr)
        return EXIT_USAGE
    for pat in unmatched:
        pattern = "a supplied pattern" if args.summary_only else pat
        print(f"ooxml-integrity: warning: no files matched {pattern}", file=sys.stderr)
    if not paths:
        print("ooxml-integrity: nothing to check", file=sys.stderr)
        return EXIT_USAGE

    protected = list(paths)
    if args.against is not None:
        protected.append(args.against)
    if policy.source:
        protected.append(Path(policy.source))
    allowance: dict[str, int] | None = None
    if args.baseline is not None:
        # Validate an explicit input even when refreshing it in place. A
        # legacy baseline must survive a failed migration unchanged.
        try:
            allowance = read_baseline(args.baseline)
        except ConfigError as e:
            print(f"ooxml-integrity: {e}", file=sys.stderr)
            return EXIT_USAGE
        baseline = Path(args.baseline)
        refresh = Path(args.write_baseline) if args.write_baseline else None
        # Refreshing the named baseline is intentional. A different output
        # name might be a symbolic or hard link back to that input.
        if (refresh is None or refresh.name != baseline.name
                or not same_file(refresh.parent, baseline.parent)):
            protected.append(baseline)
    source_pkg = (
        open_for_checks(args.against, policy.archive)
        if args.against is not None else None
    )
    coverage_requested = (args.coverage or args.coverage_details) and not args.write_baseline
    raw: dict[Path, list[Finding]] = {}
    coverage: dict[Path, CoverageReport] = {}
    for path in paths:
        target = open_for_checks(path, policy.archive)
        if coverage_requested:
            raw[path], coverage[path] = run_checks_with_coverage(target, source_pkg, policy.archive)
        else:
            raw[path] = run_checks(target, source_pkg, policy.archive)

    # --write-baseline records what the checks actually saw, before any policy:
    # a baseline built from already-filtered findings would silently bake the
    # config in, and changing the config later would then look like regressions.
    if args.write_baseline:
        doc = make_baseline({str(p): f for p, f in raw.items()})
        text = _encode_json(doc, "--write-baseline")
        if text is None or not _write_json(text, args.write_baseline, "--write-baseline", protected):
            return EXIT_USAGE
        total = sum(doc["findings"].values())
        print(f"wrote {args.write_baseline}: {total} finding(s) from "
              f"{len(raw)} file(s) recorded as accepted")
        omitted = Counter(f.code for findings in raw.values() for f in findings
                          if requires_explicit_policy(f))
        for code, count in sorted(omitted.items()):
            print(f"ooxml-integrity: warning: {count} {code} finding(s) not "
                  f"recorded: {BASELINE_EXCLUSION_REASONS[code]}", file=sys.stderr)
        return EXIT_OK

    # One source for every file, so its own findings are computed once.
    inherited_from = (
        source_findings(source_pkg, limits=policy.archive)
        if args.introduced and isinstance(source_pkg, LoadedPackage) else None
    )

    results: dict[Path, list[Finding]] = {}
    hidden: dict[Path, list[tuple[Finding, str]]] = {}
    matched: dict[Path, list[tuple[Finding, str]]] = {}
    for path, findings in raw.items():
        results[path], hidden[path], matched[path] = apply_policy(
            path, findings, policy, expectations, allowance, inherited_from,
        )

    failed = any(fails(findings, threshold) for findings in results.values())
    if args.summary_only:
        # Build from counts alone. Detailed reports may contain text even in
        # metadata, suppressed findings and successful expectation matches.
        visible = [f for group in results.values() for f in group]
        print(json.dumps({
            "status": "fail" if failed else "pass",
            "file_count": len(results),
            "fail_on": threshold.value,
            "by_severity": summarize(visible),
            "by_code": Counter(f.code if f.code in RULE_METADATA else "other"
                               for f in visible),
        }, sort_keys=True, allow_nan=False))
        return EXIT_FINDINGS if failed else EXIT_OK

    # Validate all requested file outputs before writing any of them.
    report_targets: list[tuple[str, Path]] = []
    for option, dest_str in (("--sarif", args.sarif), ("--json-out", args.json_out)):
        if not dest_str:
            continue
        dest = Path(dest_str)
        # As in `_write_json`: a destination the system refuses to look at is
        # a usage error here, not a traceback that exits like a finding.
        try:
            check_report_spelling(dest_str)
            check_report_destination(dest, protected)
            is_directory = dest.is_dir()
            shared = any(same_file(dest, other) for _, other in report_targets)
        except ValueError as e:
            print(f"ooxml-integrity: {option}: {e}", file=sys.stderr)
            return EXIT_USAGE
        except OSError as e:
            _cannot_write(option, dest_str, e)
            return EXIT_USAGE
        if is_directory:
            print(f"ooxml-integrity: {option}: {dest} is a directory", file=sys.stderr)
            return EXIT_USAGE
        if shared:
            print("ooxml-integrity: --json-out and --sarif must use separate paths",
                  file=sys.stderr)
            return EXIT_USAGE
        report_targets.append((option, dest))

    stdout_text = file_text = None
    if args.json or args.json_out:
        files = [
            json_file(
                p, f, hidden.get(p, []), matched.get(p, []),
                expectations=bool(expectations),
                coverage=coverage[p] if coverage_requested else None,
            )
            for p, f in results.items()
        ]
        payload = json_payload(files, threshold, policy, args.baseline,
                               introduced=args.introduced)
        if args.json:
            stdout_text = _encode_json(payload, "--json")
            if stdout_text is None:
                return EXIT_USAGE
        if args.json_out:
            file_text = _encode_json(payload, "--json-out")
            if file_text is None:
                return EXIT_USAGE

    if args.sarif:
        doc = build_sarif({str(p): f for p, f in results.items()},
                          {str(p): d + matched.get(p, []) for p, d in hidden.items()})
        text = _encode_json(doc, "--sarif")
        if text is None or not _write_json(text, args.sarif, "--sarif", protected):
            return EXIT_USAGE

    if file_text is not None:
        if args.sarif:
            try:
                same_as_sarif = os.path.samefile(args.sarif, args.json_out)
            except FileNotFoundError:
                same_as_sarif = False
            except OSError as e:
                _cannot_write("--json-out", args.json_out, e)
                return EXIT_USAGE
            if same_as_sarif:
                print(
                    f"ooxml-integrity: --json-out: {args.json_out} is the same file as "
                    f"--sarif {args.sarif}; --json-out report was not written",
                    file=sys.stderr,
                )
                return EXIT_USAGE
        if not _write_json(file_text, args.json_out, "--json-out", protected):
            return EXIT_USAGE

    if stdout_text is not None:
        print(stdout_text)
    else:
        for i, (p, f) in enumerate(results.items()):
            if i:
                print()
            sys.stdout.write(format_human(
                p, f, threshold, quiet=args.quiet,
                coverage=coverage[p] if coverage_requested else None,
            ))
            if coverage_requested:
                sys.stdout.write(format_coverage(
                    coverage[p], details=args.coverage_details,
                ))
            for x, why in matched.get(p, []):
                print(f"  [expected] {why}")
            if args.show_suppressed and hidden.get(p):
                for x, why in hidden[p]:
                    print(f"  [hidden] {x.code}  {why}")
        n = sum(len(v) for v in hidden.values())
        if n and not args.show_suppressed:
            inherited_n = sum(why == INHERITED for v in hidden.values() for _, why in v)
            baseline_n = sum(why == BASELINE_REASON for v in hidden.values() for _, why in v)
            config_n = n - inherited_n - baseline_n
            said = []
            if config_n:
                said.append(f"{config_n} finding(s) suppressed by config ({policy.source}).")
            if baseline_n:
                said.append(f"{baseline_n} finding(s) suppressed by baseline ({args.baseline}).")
            if inherited_n:
                said.append(f"{inherited_n} finding(s) already in the source "
                            f"{args.against}, set aside by --introduced.")
            print("\n" + "\n".join(said)
                  + " Re-run with --show-suppressed to see them.")

    return EXIT_FINDINGS if failed else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
