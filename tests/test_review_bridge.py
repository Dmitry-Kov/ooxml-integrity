"""Compare the review page's Pyodide requests with the walkthrough commands."""
from __future__ import annotations

from base64 import b64decode
import json
from pathlib import Path
import runpy
import tempfile

import pytest

from conftest import ROOT
from ooxml_integrity.archive import read_package
from ooxml_integrity.cli import main

BRIDGE = ROOT / "demo" / "bridge.py"
FILES = ROOT / "examples" / "docx-review"
BEFORE = "wordcraft/before-reply.docx"
REDLINE = "jubarte/thread-redline.docx"
pytestmark = pytest.mark.skipif(not BRIDGE.is_file(),
                                reason="static demo is not shipped in the PyPI sdist")


@pytest.fixture
def dispatch():
    return runpy.run_path(str(BRIDGE))["dispatch"]


def _assert_cli(result, path, source, args, capsys, monkeypatch):
    monkeypatch.chdir(path.parent)
    options = ["check", path.name, "--no-config", *args]
    if source:
        options += ["--against", str(source)]
    assert main(options) == result["exit_code"]
    assert capsys.readouterr().out == result["human"]
    assert main(options + ["--json"]) == result["exit_code"]
    assert json.loads(capsys.readouterr().out) == result["json"]


@pytest.mark.parametrize("name,source,mode,errors", [
    (BEFORE, None, "plain", ["CMT005"]),
    ("wordcraft/after-reply.docx", None, "plain", []),
    ("wordcraft/old-child.docx", BEFORE, "introduced", ["CMT005"]),
    ("wordcraft/old-root.docx", BEFORE, "introduced", []),
    ("ibisoffice/split.docx", "source.docx", "plain", ["CMT001", "CMT003", "CMT005", "FID001"]),
    ("ibisoffice/split-patched.docx", "source.docx", "plain", []),
    ("jubarte/thread-rejected.docx", None, "plain", []),
    ("jubarte/thread-rejected.docx", REDLINE, "reject-one", ["FID001", "FID004", "FID004"]),
    ("jubarte/thread-kept.docx", REDLINE, "reject-one", []),
    (REDLINE, REDLINE, "reject-one", ["EXP001"]),
])
def test_review_matches_cli(dispatch, name, source, mode, errors, capsys, monkeypatch):
    path = FILES / name
    original = FILES / source if source else None
    result = json.loads(dispatch(json.dumps({
        "action": "review", "path": str(path), "mode": mode, "coverage": True,
        "source": str(original) if original else None,
    })))
    file, = result["json"]["files"]
    assert "coverage" not in file
    assert sorted(f["code"] for f in file["findings"] if f["severity"] == "error") == errors
    assert result["exit_code"] == int(bool(errors))
    flags = {
        "plain": [],
        "introduced": ["--introduced", "--show-suppressed"],
        "reject-one": ["--expect", "FID001:tag=ins,before=2,after=1"],
    }
    _assert_cli(result, path, original, flags[mode], capsys, monkeypatch)


@pytest.mark.parametrize("mode", [None, "unknown", "introduced", "reject-one"])
def test_review_refuses_unknown_modes_and_missing_sources(dispatch, mode):
    with pytest.raises(ValueError):
        dispatch(json.dumps({"action": "review", "path": str(FILES / BEFORE), "mode": mode}))


@pytest.fixture
def reply(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    path, source = tmp_path / "before-reply.docx", tmp_path / "source.docx"
    path.write_bytes((FILES / BEFORE).read_bytes())
    source.write_bytes((FILES / "source.docx").read_bytes())
    return {"action": "repair-reply", "path": str(path), "source": str(source)}


def test_repair_returns_only_the_rechecked_copy(dispatch, reply, tmp_path, capsys, monkeypatch):
    path, source = Path(reply["path"]), Path(reply["source"])
    result = json.loads(dispatch(json.dumps(reply)))
    assert set(tmp_path.iterdir()) == {path, source}
    assert path.read_bytes() == (FILES / BEFORE).read_bytes()
    assert source.read_bytes() == (FILES / "source.docx").read_bytes()
    repaired = tmp_path / "repaired.docx"
    repaired.write_bytes(b64decode(result["repaired"], validate=True))
    before, after = read_package(path), read_package(repaired)
    assert before.keys() == after.keys()
    assert {p for p in before if before[p] != after[p]} == {"word/document.xml"}
    assert result["exit_code"] == 0
    _assert_cli(result, repaired, source, [], capsys, monkeypatch)


@pytest.mark.parametrize("key", ["path", "source"])
def test_repair_rejects_substituted_bytes_even_under_the_right_name(dispatch, reply, key):
    Path(reply[key]).write_bytes((FILES / "wordcraft/after-reply.docx").read_bytes())
    with pytest.raises(ValueError, match="original reply example"):
        dispatch(json.dumps(reply))


def test_failure_during_recheck_removes_the_copy(dispatch, reply, tmp_path, monkeypatch):
    def fail_recheck(path, **kwargs):
        assert path.is_file()
        raise RuntimeError("failed to compare")

    monkeypatch.setitem(dispatch.__globals__, "verify", fail_recheck)
    with pytest.raises(RuntimeError, match="failed to compare"):
        dispatch(json.dumps(reply))
    assert set(tmp_path.iterdir()) == {Path(reply["path"]), Path(reply["source"])}
