"""Browser adapter, not a fork of the package. Kept importable for CLI parity tests."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path

# worker.js reads `__version__` from these globals when startup ends and
# compares it with the installed distribution.
from ooxml_integrity import __version__  # noqa: F401
from ooxml_integrity.cli import main

try:
    from ooxml_integrity import verify
except ImportError:
    # Only the release worker.js pins, 0.11.0, has no verify(): `_run_check_0_11`.
    verify = None


def run_check(path, source=None, include_coverage=True):
    path = Path(path)
    source = Path(source) if source else None
    if path.suffix.lower() not in (".docx", ".pptx"):
        raise ValueError("Unsupported file: choose a .docx or .pptx file.")
    if source and (source.suffix.lower() != ".docx" or path.suffix.lower() != ".docx"):
        raise ValueError("Fidelity comparison requires two .docx files. Remove the source for PPTX checks.")
    if verify is None:
        return _run_check_0_11(path, source, include_coverage)

    # Default CLI archive limits, no configuration or baseline suppressions.
    # Hide virtual-FS directories in the report, not in the paths used to check.
    report = verify(
        path,
        against=source,
        coverage=include_coverage,
        label=path.name,
    )
    return {
        "human": report.to_text(),
        "json": report.to_cli_report(),
        "exit_code": report.exit_code,
    }


def _run_check_0_11(path, source, include_coverage):
    """Compatibility with the pinned release. Delete this function, and the
    `verify = None` above, when CHECKER_VERSION in worker.js moves to a
    release that has verify().

    This is the adapter as it was before verify(), kept as it was: one pass,
    the same calls, so the public demo answers as it did. It needs names that
    are internal to 0.11.0. That release no longer changes, and no other
    package reaches this function.
    """
    from ooxml_integrity import (
        check, check_pptx, compare, coverage_for,
        ArchiveLimits, Finding, Severity, summarize, worst,
    )
    from ooxml_integrity.cli import _print_coverage, _print_human

    # Default CLI archive limits, no configuration or baseline suppressions.
    limits = ArchiveLimits()
    findings = check_pptx(path, limits=limits) if path.suffix.lower() == ".pptx" else check(path, limits=limits)
    unreadable = any(f.code in {"PKG000", "PKG001", "PKG002", "PKG007", "PKG008"} for f in findings)
    if source and not unreadable:
        try:
            findings += compare(source, path, limits=limits)
        except Exception as exc:
            # Same explicit comparison-failure finding as the CLI.
            findings.append(Finding("FID000", Severity.ERROR,
                                    f"comparison was NOT performed against {source}: {exc}"))
    coverage = coverage_for(path, findings, source=source, limits=limits) if include_coverage else None
    out = StringIO()
    # Hide virtual-FS directories in the report, not in the paths used to check.
    display_path = Path(path.name)
    _print_human(display_path, findings, Severity.ERROR, False, out, coverage)
    if coverage is not None:
        _print_coverage(coverage, details=False, out=out)

    # cli.main serializes this inline; there is no separate JSON formatter.
    item = {
        "path": str(display_path), "summary": summarize(findings),
        "worst": worst(findings).value if findings else None,
        "findings": [finding.as_dict() for finding in findings], "suppressed": [],
    }
    if coverage is not None:
        item["coverage"] = coverage.as_dict()
    payload = {"version": __version__, "fail_on": "error", "config": None,
               "baseline": None, "files": [item]}
    return {"human": out.getvalue(), "json": payload,
            "exit_code": int(any(f.severity >= Severity.ERROR for f in findings))}


def run_doctor():
    human, machine = StringIO(), StringIO()
    with redirect_stdout(human):
        code = main(["doctor"])
    with redirect_stdout(machine):
        main(["doctor", "--json"])
    return {"human": human.getvalue(), "json": json.loads(machine.getvalue()), "exit_code": code}


def dispatch(request_json):
    request = json.loads(request_json)
    if request["action"] == "doctor":
        result = run_doctor()
    elif request["action"] == "check":
        result = run_check(request["path"], request.get("source"), request["coverage"])
    else:
        raise ValueError("Unknown action")
    return json.dumps(result, ensure_ascii=False)
