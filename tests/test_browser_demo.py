"""Keep the static Pyodide adapter faithful to the installed CLI contract."""
import ast
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import re
import runpy
import sys

import pytest

import ooxml_integrity
from ooxml_integrity.cli import main
from ooxml_integrity import fonts

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
pytestmark = pytest.mark.skipif(not (DEMO / "bridge.py").is_file(),
                                reason="static demo is not shipped in the PyPI sdist")


@pytest.fixture(params=["checkout", "release-without-verify"])
def checker(request, monkeypatch):
    """The package the worker installed: this checkout, as in the wheel
    preview, or a release that predates `verify()` and `runner.py`, as the
    0.11.0 that the public demo pins."""
    if request.param == "release-without-verify":
        monkeypatch.delattr(ooxml_integrity, "verify")
        monkeypatch.delattr(ooxml_integrity, "runner")
        monkeypatch.setitem(sys.modules, "ooxml_integrity.runner", None)
    return request.param


@pytest.fixture
def bridge(checker):
    return runpy.run_path(str(DEMO / "bridge.py"))


@pytest.fixture
def browser_fonts(monkeypatch):
    """As in the browser: only the bundled fonts, no system fonts or fc-match."""
    cached = [fonts._index_font_dirs, fonts.resolve_face, fonts.load_metrics]
    for func in cached:
        func.cache_clear()
    monkeypatch.setattr(fonts, "FONT_DIRS", (DEMO / "fonts",))
    monkeypatch.setattr(fonts, "_fc_match", lambda *args: None)
    yield
    for func in cached:
        func.cache_clear()


def _worker_python():
    """The Python that demo/worker.js runs with `py.runPython`, in file order."""
    worker = (DEMO / "worker.js").read_text(encoding="utf-8")
    # A JavaScript string in either quote; these read the same as Python ones.
    literal = "|".join(rf"{quote}(?:[^{quote}\\]|\\.)*{quote}" for quote in "\"'")
    return [ast.literal_eval(code)
            for code in re.findall(rf"py\.runPython\(({literal})\)", worker)]


def _run_python(code, namespace):
    """`py.runPython`: run `code`, return the value of its last expression."""
    *body, last = ast.parse(code).body
    exec(compile(ast.Module(body, type_ignores=[]), "<worker.js>", "exec"), namespace)
    if isinstance(last, ast.Expr):
        return eval(compile(ast.Expression(last.value), "<worker.js>", "eval"), namespace)
    exec(compile(ast.Module([last], type_ignores=[]), "<worker.js>", "exec"), namespace)
    return None


def test_worker_startup_and_requests(checker, browser_fonts, tmp_path, monkeypatch):
    """What demo/worker.js does once the checker is installed, in Python.

    With either checker the page starts and checks documents. The same
    bridge once failed both ways: its import of `verify` stopped startup on
    the pinned release, and the checkout wheel stopped at the worker's read
    of `__version__`, which the bridge no longer had.
    """
    installed, doctor, version, request = _worker_python()
    # The names the worker needs from the bridge. A new one belongs here too.
    assert (doctor, version, request) == (
        """dispatch('{"action":"doctor"}')""", "__version__", "dispatch(_demo_request)")

    work = tmp_path / "work"
    for directory in ("input", "source"):
        (work / directory).mkdir(parents=True)
    monkeypatch.chdir(work)                       # py.FS.chdir("/work")
    py = {"__name__": "__main__"}
    installed_version = _run_python(installed, py)
    _run_python((DEMO / "bridge.py").read_text(encoding="utf-8"), py)
    assert ("verify" in vars(ooxml_integrity)) == (checker == "checkout")

    started = json.loads(_run_python(doctor, py))
    assert started["exit_code"] == 0, started["human"]
    assert started["json"]["status"] == "ready"
    assert _run_python(version, py) == installed_version == ooxml_integrity.__version__

    def check(name, document, source=None, coverage=True):
        message = {"action": "check", "coverage": coverage, "path": f"input/{name}"}
        (work / message["path"]).write_bytes(document)
        if source is not None:
            message["source"] = f"source/{name}"
            (work / message["source"]).write_bytes(source)
        py["_demo_request"] = json.dumps(message)
        try:
            result = json.loads(_run_python(request, py))
        finally:
            del py["_demo_request"]
            for written in ("path", "source"):
                if written in message:
                    (work / message[written]).unlink()
        # Later requests name their files from the same directory.
        assert Path.cwd().samefile(work)
        assert result["json"]["version"] == installed_version
        (report,) = result["json"]["files"]
        assert report["path"] == name
        assert result["human"].startswith(f"{name}: ")
        return result["exit_code"], report

    def errors(report):
        return {f["code"] for f in report["findings"] if f["severity"] == "error"}

    example = {p.name: p.read_bytes() for p in (DEMO / "examples").iterdir()}

    code, report = check("clean.docx", example["base.docx"])
    assert (code, report["findings"]) == (0, [])
    assert report["coverage"]["items"]

    # The edited file and its source arrive under one name, as two uploads do.
    code, report = check("same.docx", example["agreement.docx"], example["base.docx"])
    assert (code, errors(report)) == (1, {"CMT005", "FID001"})
    code, report = check("same.docx", example["agreement.docx"], coverage=False)
    assert (code, errors(report)) == (1, {"CMT005"})
    assert "coverage" not in report

    code, report = check("deck.pptx", example["deck.pptx"])
    assert code == 1 and errors(report)
    assert all(c.startswith("PPT") for c in errors(report))

    # A name that reads like an option or a glob is still one file.
    code, report = check("--json [1].docx", example["agreement.docx"])
    assert (code, errors(report)) == (1, {"CMT005"})

    # A source that cannot be read is an error, not a comparison that passed.
    code, report = check("edited.docx", example["base.docx"], b"not a ZIP")
    assert (code, errors(report)) == (1, {"FID000"})
    code, report = check("broken.docx", b"not a ZIP")
    assert code == 1 and errors(report)
    assert all(c.startswith("PKG") for c in errors(report))


def test_cli_usage_error_is_not_an_empty_report(tmp_path, monkeypatch):
    """Without verify() the report comes from the CLI. Exit 2 prints no
    report, so it has to surface as an error, with the directory restored."""
    run_cli = runpy.run_path(str(DEMO / "bridge.py"))["_run_cli"]
    (tmp_path / "input").mkdir()
    monkeypatch.chdir(tmp_path)
    # A glob that matches nothing is a usage error; the name is not a file.
    with pytest.raises(RuntimeError, match=re.escape("missing[1].docx")):
        run_cli(Path("input/missing[1].docx"), None, True)
    assert Path.cwd().samefile(tmp_path)


@pytest.mark.parametrize("coverage", [False, True])
@pytest.mark.parametrize("example,source", [
    ("base.docx", None), ("deck.pptx", None), ("agreement.docx", "base.docx"),
])
def test_cli_parity(bridge, example, source, coverage, monkeypatch):
    path = DEMO / "examples" / example
    original = DEMO / "examples" / source if source else None
    result = bridge["run_check"](path, original, coverage)
    # The browser report displays the filename, just like this CLI invocation.
    monkeypatch.chdir(path.parent)
    args = ["check", path.name, "--no-config"]
    if original:
        args += ["--against", str(original)]
    if coverage:
        args += ["--coverage"]
    human, machine = StringIO(), StringIO()
    with redirect_stdout(human):
        code = main(args)
    with redirect_stdout(machine):
        json_code = main(args + ["--json"])
    assert code == json_code == result["exit_code"]
    assert human.getvalue() == result["human"]
    assert json.loads(machine.getvalue()) == result["json"]


def test_fidelity_example(bridge):
    result = bridge["run_check"](DEMO / "examples/agreement.docx", DEMO / "examples/base.docx")
    assert {"CMT005", "FID001"} <= {f["code"] for f in result["json"]["files"][0]["findings"]}
    assert result["exit_code"] == 1


@pytest.mark.parametrize("filename", ["agreement.docx", "input-agreement.docx", "Договор 2026.docx"])
def test_display_name_keeps_same_named_source_separate(bridge, tmp_path, filename):
    edited = tmp_path / "input" / filename
    source = tmp_path / "source" / filename
    edited.parent.mkdir()
    source.parent.mkdir()
    edited_bytes = (DEMO / "examples/agreement.docx").read_bytes()
    source_bytes = (DEMO / "examples/base.docx").read_bytes()
    edited.write_bytes(edited_bytes)
    source.write_bytes(source_bytes)

    result = bridge["run_check"](edited, source)
    assert result["human"].startswith(f"{filename}: 2 error(s)")
    assert "input/" not in result["human"]
    assert result["json"]["files"][0]["path"] == filename
    assert {"CMT005", "FID001"} <= {f["code"] for f in result["json"]["files"][0]["findings"]}
    assert edited.read_bytes() == edited_bytes
    assert source.read_bytes() == source_bytes


@pytest.mark.parametrize("original,copy", [
    ("corpus/base.docx", "base.docx"), ("corpus/deck.pptx", "deck.pptx"),
    ("runs/t4_fast_fee/agreement.docx", "agreement.docx"),
])
def test_examples_are_identical(original, copy):
    assert (ROOT / original).read_bytes() == (DEMO / "examples" / copy).read_bytes()


@pytest.mark.parametrize("path,source", [("bad.pdf", None), ("deck.pptx", "base.docx"), ("base.docx", "bad.pdf")])
def test_invalid_extensions_are_not_silently_ignored(bridge, path, source):
    with pytest.raises(ValueError):
        bridge["run_check"](path, source)


def test_corrupt_docx_is_reported(bridge, tmp_path):
    path = tmp_path / "broken.docx"
    path.write_bytes(b"not a zip")
    result = bridge["run_check"](path)
    assert result["exit_code"] == 1
    assert result["json"]["files"][0]["summary"]["error"] > 0


def test_python_exception_is_not_swallowed(bridge, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("simulated parser failure")
    # The checker is reached through verify(), or through the CLI without it.
    entry = "verify" if bridge["verify"] is not None else "main"
    monkeypatch.setitem(bridge["run_check"].__globals__, entry, broken)
    with pytest.raises(RuntimeError, match="simulated parser failure"):
        bridge["run_check"]("file.docx")


def test_font_checksums_and_licenses():
    folder = DEMO / "fonts"
    lines = (folder / "SHA256SUMS").read_text().splitlines()
    names = set()
    for line in lines:
        digest, name = line.split(maxsplit=1)
        names.add(name)
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    assert len([name for name in names if name.endswith(".ttf")]) == 20
    assert {p.name for p in folder.glob("*.ttf")} <= names
    for family in ("Carlito", "Caladea", "Liberation"):
        assert "SIL OPEN FONT LICENSE" in (folder / f"{family}-OFL.txt").read_text()


def test_browser_fonts_without_fontconfig(bridge, browser_fonts):
    for family in ("Calibri", "Cambria", "Arial", "Times New Roman", "Courier New"):
        for bold, italic in ((False, False), (True, False), (False, True), (True, True)):
            face = fonts.resolve_face(family, bold, italic)
            assert face.match == "metric"
            style = ("Bold" if bold else "") + ("Italic" if italic else "") or "Regular"
            assert face.path.name.endswith(f"-{style}.ttf")
    result = bridge["run_doctor"]()
    assert result["exit_code"] == 0
    assert result["json"]["status"] == "ready"
    assert "doctor: ready" in result["human"]
