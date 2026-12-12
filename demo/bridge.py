"""Browser adapter, not a fork of the package. Kept importable for CLI parity tests."""
from __future__ import annotations

from base64 import b64encode
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

# worker.js reads `__version__` from these globals when startup ends and
# compares it with the installed distribution.
from ooxml_integrity import __version__, verify  # noqa: F401
from ooxml_integrity.cli import main

# Only this pair from evidence/docx-review-examples/SHA256SUMS can be repaired.
BEFORE_REPLY_SHA256 = "330e6a473b342542fefa97a9b39b96e3530ce042942279955091fa88e152ee62"
SOURCE_SHA256 = "0bd42d877a5cbb7a41324a00ab744c6eb512a2338492bce02ff27f90bb7cfb60"


def run_check(path, source=None, include_coverage=True, *, introduced=False, expect=()):
    path = Path(path)
    source = Path(source) if source else None
    if path.suffix.lower() not in (".docx", ".pptx"):
        raise ValueError("Unsupported file: choose a .docx or .pptx file.")
    if source and (source.suffix.lower() != ".docx" or path.suffix.lower() != ".docx"):
        raise ValueError("Fidelity comparison requires two .docx files. Remove the source for PPTX checks.")

    # Default CLI archive limits, no configuration or baseline suppressions.
    # Hide virtual-FS directories in the report, not in the paths used to check.
    report = verify(
        path,
        against=source,
        coverage=include_coverage,
        label=path.name,
        introduced=introduced,
        expect=expect,
    )
    return {
        "human": report.to_text(show_suppressed=introduced),
        "json": report.to_cli_report(),
        "exit_code": report.exit_code,
    }


def run_review(path, source, mode):
    if mode not in ("plain", "introduced", "reject-one"):
        raise ValueError("Unknown review mode.")
    if Path(path).suffix.lower() != ".docx":
        raise ValueError("Review examples require a .docx file.")
    if mode != "plain" and not source:
        raise ValueError("This review mode requires a source document.")
    return run_check(
        path, source, include_coverage=False,
        introduced=mode == "introduced",
        expect=("FID001:tag=ins,before=2,after=1",) if mode == "reject-one" else (),
    )


def repair_reply(path, source):
    from ooxml_integrity.fix import fix

    if (not source or Path(path).name != "before-reply.docx" or Path(source).name != "source.docx"
            or sha256(Path(path).read_bytes()).hexdigest() != BEFORE_REPLY_SHA256
            or sha256(Path(source).read_bytes()).hexdigest() != SOURCE_SHA256):
        raise ValueError("Repair is available only for the original reply example and its source.")
    with TemporaryDirectory() as directory:
        output = Path(directory) / "repaired.docx"
        # The private directory is empty. Use rename instead of a hard link on MEMFS.
        repaired = fix(path, output, against=source, force=True)
        if repaired.status != "repaired":
            raise RuntimeError(f"Could not repair the example: {repaired.reason}")
        result = run_check(output, source, include_coverage=False)
        if result["exit_code"]:
            raise RuntimeError("The repaired example failed comparison with its source.")
        # The JSON bridge returns this small, fixed example before removing the copy.
        result["repaired"] = b64encode(output.read_bytes()).decode("ascii")
        return result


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
    elif request["action"] == "review":
        result = run_review(request["path"], request.get("source"), request.get("mode"))
    elif request["action"] == "repair-reply":
        result = repair_reply(request["path"], request.get("source"))
    else:
        raise ValueError("Unknown action")
    return json.dumps(result, ensure_ascii=False)
