"""Keep the static Pyodide adapter faithful to the installed CLI contract."""
from contextlib import redirect_stdout
import hashlib
import io
from io import StringIO
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]

import pytest

import demo_worker
import ooxml_integrity
from ooxml_integrity.cli import main
from ooxml_integrity import fonts

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
pytestmark = pytest.mark.skipif(not (DEMO / "bridge.py").is_file(),
                                reason="static demo is not shipped in the PyPI sdist")

#: The release the public demo installs. Its bridge predates verify(), and
#: `_run_check_0_11` in demo/bridge.py keeps that adapter for it.
PINNED = "0.11.0"


@pytest.fixture
def bridge():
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


def _case(case, path, source=None, **files):
    """A request and the files it finds: `files` maps a path to what it holds."""
    listed = [{"path": name, "link": holds[5:]} if holds.startswith("link:")
              else {"path": name, "holds": holds.replace("unreadable ", ""),
                    "unreadable": holds.startswith("unreadable ")}
              for name, holds in files.items()]
    return {"id": case, "path": path, "source": source, "files": listed}


def _upload(case, name, holds, source=None):
    """What the worker does with one upload, or with two of the same name."""
    files = {f"input/{name}": holds}
    if source:
        files[f"source/{name}"] = source
    return _case(case, f"input/{name}", f"source/{name}" if source else None, **files)


#: Uploaded names that could be read as an option, a pattern or a home directory.
NAMES = {
    "help-option": "--help.docx", "fail-on-option": "--fail-on=warn.docx",
    "json-option-and-brackets": "--json [1].docx", "dash-and-cyrillic": "-учёт.docx",
    "brackets": "[ab].docx", "star": "*.docx", "question-mark": "x?.docx",
    "tilde": "~.docx", "at-sign": "@something.docx", "hidden": ".hidden.docx",
    "decomposed-accent": "отчёт é.DOCX",
}

REQUESTS = [
    # What the page can send: the worker writes the uploads, then asks.
    _upload("clean", "clean.docx", "clean"),
    _upload("defect", "edited.docx", "edited"),
    _upload("pair-under-one-name", "same.docx", "edited", source="clean"),
    _upload("deck", "deck.pptx", "deck"),
    _upload("broken-document", "broken.docx", "broken"),
    _upload("broken-deck", "broken.pptx", "broken"),
    _upload("broken-source", "edited.docx", "clean", source="broken"),
    _upload("both-broken", "broken.docx", "broken", source="broken"),
    _upload("deck-named-docx", "deck.docx", "deck"),
    _upload("document-named-pptx", "base.pptx", "clean"),
    _upload("unsupported-extension", "hello.pdf", "clean"),
    _upload("deck-with-a-source", "deck.pptx", "deck", source="clean"),
    *(_upload(f"name-{case}", name, "edited", source="clean") for case, name in NAMES.items()),
    # What only a direct call of the bridge can ask for.
    _case("missing-source", "input/edited.docx", "source/absent.docx",
          **{"input/edited.docx": "clean"}),
    _case("broken-document-missing-source", "input/broken.docx", "source/absent.docx",
          **{"input/broken.docx": "broken"}),
    _case("missing-document", "input/absent.docx"),
    _case("missing-deck", "input/absent.pptx"),
    _case("missing-directory", "no-directory/missing.docx"),
    _case("missing-name-in-brackets", "input/absent[1].docx"),
    _case("pattern-beside-a-match", "input/invoic?.docx", **{"input/invoice.docx": "clean"}),
    _case("star-pattern-beside-matches", "input/a*.docx",
          **{"input/agreement.docx": "edited", "input/another.docx": "clean"}),
    _case("directory-as-document", "input/directory.docx", **{"input/directory.docx": "directory"}),
    _case("directory-as-source", "input/edited.docx", "source/directory.docx",
          **{"input/edited.docx": "clean", "source/directory.docx": "directory"}),
    _case("unreadable-document", "input/private.docx", **{"input/private.docx": "unreadable clean"}),
    _case("unreadable-source", "input/edited.docx", "source/private.docx",
          **{"input/edited.docx": "clean", "source/private.docx": "unreadable clean"}),
    # The document's directory is a link: `source/` beside it is another directory.
    _case("linked-directory", "linked/base.docx", "source/original.docx",
          **{"real/deep/base.docx": "clean", "real/source/original.docx": "clean",
             "source/original.docx": "broken", "linked": "link:real/deep"}),
    _case("source-named-like-an-option", "real/base.docx", "real/--original.docx",
          **{"real/base.docx": "clean", "real/--original.docx": "clean"}),
]


def _check_the_worker(results, version):
    """The page starts and checks documents: what both checkers have to give."""
    startup = results["startup"]
    assert startup["doctor"]["exit_code"] == 0, startup["doctor"]["human"]
    assert startup["doctor"]["status"] == "ready"
    assert startup["version"] == startup["installed"] == version

    def report(case, coverage=True, name=None):
        answer = results["answers"][case]["coverage" if coverage else "no-coverage"]["worker"]
        result = answer["result"]
        assert result["json"]["version"] == version
        (file,) = result["json"]["files"]
        # The name, without the worker's directory.
        name = name or next(r["path"] for r in REQUESTS if r["id"] == case).split("/")[-1]
        assert file["path"] == name and result["human"].startswith(f"{name}: ")
        errors = {f["code"] for f in file["findings"] if f["severity"] == "error"}
        return result["exit_code"], errors, file

    code, errors, file = report("clean")
    assert (code, file["findings"]) == (0, [])
    assert file["coverage"]["items"]
    assert "coverage" not in report("clean", coverage=False)[2]

    assert report("defect")[:2] == (1, {"CMT005"})
    # The edited file and its source arrive under one name, as two uploads do.
    assert report("pair-under-one-name")[:2] == (1, {"CMT005", "FID001"})
    assert report("pair-under-one-name", coverage=False)[:2] == (1, {"CMT005", "FID001"})
    # A name that reads like an option or a pattern is still that one file.
    assert report("name-json-option-and-brackets")[:2] == (1, {"CMT005", "FID001"})

    code, errors, _ = report("deck")
    assert code == 1 and errors and all(c.startswith("PPT") for c in errors)
    code, errors, _ = report("broken-document")
    assert code == 1 and errors and all(c.startswith("PKG") for c in errors)
    # A source that cannot be read, or is not there, is an error in the
    # report: not a comparison that passed, and not a failed request.
    assert report("broken-source")[:2] == (1, {"FID000"})
    assert report("missing-source")[:2] == (1, {"FID000"})
    # A document that is not there is reported under the name asked for,
    # whatever lies beside it that the name could match as a pattern. Windows
    # has no such name to ask for.
    if sys.platform != "win32":
        code, errors, _ = report("pattern-beside-a-match")
        assert code == 1 and errors and all(c.startswith("PKG") for c in errors)

    refused = results["answers"]["unsupported-extension"]["coverage"]["worker"]
    assert refused["raised"].startswith("ValueError: Unsupported file")


def test_worker_steps_on_the_checkout(browser_fonts, tmp_path):
    """What demo/worker.js does once the checker is installed, in Python, with
    the package of this checkout, as the wheel preview installs it. The
    worker reads `__version__` from the bridge, which once no longer had it."""
    worker = demo_worker.worker_python(DEMO)
    # The names the worker needs from the bridge. A new one belongs here too.
    assert worker[1:] == [
        """dispatch('{"action":"doctor"}')""", "__version__", "dispatch(_demo_request)"]

    before = Path.cwd()
    results = demo_worker.run(DEMO, tmp_path / "work", REQUESTS)
    assert Path.cwd() == before
    assert results["startup"]["verify"] is True
    _check_the_worker(results, ooxml_integrity.__version__)


def test_bridge_starts_without_verify(browser_fonts, monkeypatch):
    """The release the public demo pins has no verify(). The bridge imported
    it unconditionally, which stopped the page at startup. Shown here with
    this checkout's package stripped of it; the tests below use the release."""
    monkeypatch.delattr(ooxml_integrity, "verify")
    monkeypatch.delattr(ooxml_integrity, "runner")
    monkeypatch.setitem(sys.modules, "ooxml_integrity.runner", None)
    _, doctor, version, request = demo_worker.worker_python(DEMO)
    py = {"__name__": "__main__"}

    demo_worker.run_python((DEMO / "bridge.py").read_text(encoding="utf-8"), py)
    assert py["verify"] is None
    assert json.loads(demo_worker.run_python(doctor, py))["exit_code"] == 0
    assert demo_worker.run_python(version, py) == ooxml_integrity.__version__

    # A check then goes to the adapter kept for that release, and only there.
    asked = []
    py["_run_check_0_11"] = lambda *args: asked.append(args) or {"exit_code": 0}
    py["_demo_request"] = json.dumps({"action": "check", "coverage": True,
                                      "path": "input/a.docx", "source": "source/a.docx"})
    assert json.loads(demo_worker.run_python(request, py)) == {"exit_code": 0}
    assert asked == [(Path("input/a.docx"), Path("source/a.docx"), True)]


def test_the_adapter_for_the_pinned_release_goes_when_the_pin_moves():
    pinned = re.search(r'^const CHECKER_VERSION = "([^"]+)";$',
                       (DEMO / "worker.js").read_text(encoding="utf-8"), re.M)[1]
    assert pinned == PINNED, (
        f"worker.js now pins {pinned}. If that release has verify(), delete "
        "_run_check_0_11 from demo/bridge.py and the tests of the pinned release here.")


@pytest.fixture(scope="module")
def pinned_release(tmp_path_factory):
    """The worker's steps on the sources of the pinned release, taken from its
    tag, with every request also put to the bridge as that release shipped it."""
    tag = f"v{PINNED}"
    git = shutil.which("git")
    if git is None:
        pytest.skip(f"pinned release test skipped: git is not available to extract tag {tag}")
    in_repo = subprocess.run(
        [git, "-C", str(ROOT), "rev-parse", "--git-dir"], capture_output=True)
    if in_repo.returncode != 0:
        pytest.skip(
            f"pinned release test skipped: {ROOT} is not a Git repository, so tag {tag} "
            f"cannot be extracted ({in_repo.stderr.decode(errors='replace').strip()})"
        )
    has_tag = subprocess.run(
        [git, "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}"],
        capture_output=True,
    )
    if has_tag.returncode != 0:
        pytest.skip(
            f"pinned release test skipped: Git tag {tag} is not present in this checkout "
            f"(shallow or tagless checkouts such as default CI skip this test; fetch {tag} to run it)"
        )
    archive = subprocess.run(
        [git, "-C", str(ROOT), "archive", "--format=tar", tag,
         "src/ooxml_integrity", "demo/bridge.py", "pyproject.toml"], capture_output=True)
    assert archive.returncode == 0, (
        f"git archive failed for existing tag {tag}: "
        + archive.stderr.decode(errors="replace").strip()
    )
    release = tmp_path_factory.mktemp("pinned-release").resolve()
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(release, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))

    # Provide distribution metadata from the tag's own pyproject.toml on PYTHONPATH
    # so worker.js's importlib.metadata.version() reads the pinned tag rather than
    # the ambient checkout environment (which may already be a newer candidate).
    with (release / "pyproject.toml").open("rb") as fh:
        dist_version = tomllib.load(fh)["project"]["version"]
    dist_info = release / "src" / f"ooxml_integrity-{dist_version}.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: ooxml-integrity\nVersion: {dist_version}\n",
        encoding="utf-8",
    )

    spec = release / "spec.json"
    spec.write_text(json.dumps({
        "demo": str(DEMO), "work": str(release / "work"), "cases": REQUESTS,
        "released_bridge": str(release / "demo" / "bridge.py"),
        "results": str(release / "results.json"),
    }), encoding="utf-8")
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(release / "src"), environment.get("PYTHONPATH")]))
    ran = subprocess.run([sys.executable, demo_worker.__file__, str(spec)],
                         env=environment, cwd=release, capture_output=True, text=True)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    results = json.loads((release / "results.json").read_text(encoding="utf-8"))
    if Path(results["startup"]["package"]) != release / "src" / "ooxml_integrity":
        pytest.skip(f"the installed package cannot be replaced by the sources of {tag} "
                    f"here: it was imported from {results['startup']['package']}")
    assert Path(results["startup"]["distribution"]) == release / "src"
    return results


def test_worker_steps_on_the_pinned_release(pinned_release):
    """The same steps with the release itself, which has no verify()."""
    assert pinned_release["startup"]["verify"] is False
    _check_the_worker(pinned_release, PINNED)


@pytest.mark.parametrize("case", [request["id"] for request in REQUESTS])
def test_bridge_answers_on_the_pinned_release_as_its_own_bridge_did(pinned_release, case):
    """With the pinned release the demo has to behave as it did before
    verify(): every answer, or the exception in its place, is the same as
    from the bridge that release shipped, in every field."""
    answers = pinned_release["answers"][case]
    if "skipped" in answers:
        pytest.skip(answers["skipped"])
    for coverage in ("coverage", "no-coverage"):
        assert answers[coverage]["worker"] == answers[coverage]["released"]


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
    monkeypatch.setitem(bridge["run_check"].__globals__, "verify", broken)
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
