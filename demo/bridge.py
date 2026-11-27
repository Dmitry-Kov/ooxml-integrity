"""Browser adapter, not a fork of the package. Kept importable for CLI parity tests."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path

# worker.js reads `__version__` from these globals when startup ends and
# compares it with the installed distribution.
from ooxml_integrity import __version__  # noqa: F401
from ooxml_integrity.cli import main

try:
    from ooxml_integrity import verify
except ImportError:
    # worker.js installs a published release, and 0.11.0 and older have no
    # verify(). `_run_cli` gets the same report from that checker's CLI.
    verify = None


def run_check(path, source=None, include_coverage=True):
    path = Path(path)
    source = Path(source) if source else None
    if path.suffix.lower() not in (".docx", ".pptx"):
        raise ValueError("Unsupported file: choose a .docx or .pptx file.")
    if source and (source.suffix.lower() != ".docx" or path.suffix.lower() != ".docx"):
        raise ValueError("Fidelity comparison requires two .docx files. Remove the source for PPTX checks.")
    if verify is None:
        return _run_cli(path, source, include_coverage)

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


def _run_cli(path, source, include_coverage):
    """The same report from a checker without verify(): `check --no-config`
    once for the human form and once for JSON, as the Action falls back."""
    options = ["check", "--no-config"]
    if source:
        try:
            options += ["--against", os.path.relpath(source, path.parent)]
        except ValueError:  # another drive on Windows
            options += ["--against", os.path.abspath(source)]
    if include_coverage:
        options.append("--coverage")
    # After "--" a name that starts with a dash is still a file.
    target = ["--", path.name]
    human, machine, errors = StringIO(), StringIO(), StringIO()
    # The CLI reports the path it was given, so it runs beside the file: the
    # report then shows the name without the virtual-FS directory.
    cwd = os.getcwd()
    os.chdir(path.parent)
    try:
        with redirect_stdout(human), redirect_stderr(errors):
            code = main(options + target)
        if code not in (0, 1):
            # A usage error has no report; show what the CLI said instead.
            raise RuntimeError(errors.getvalue().strip() or f"check exited with code {code}")
        with redirect_stdout(machine), redirect_stderr(errors):
            main(options + ["--json"] + target)
    finally:
        os.chdir(cwd)
    return {"human": human.getvalue(), "json": json.loads(machine.getvalue()), "exit_code": code}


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
