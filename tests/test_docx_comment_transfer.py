"""The published comment comparison is bound to recorded synthetic inputs."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
import runpy

import pytest

from conftest import ROOT, needs_evidence
from ooxml_integrity import ERROR, verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

pytestmark = needs_evidence
BASE = ROOT / "evidence" / "docx-comment-transfer"
FILES = ROOT / "examples" / "docx-comment-transfer"


@pytest.fixture(scope="module")
def evaluation():
    return runpy.run_path(str(BASE / "evaluate.py"))


def test_checksums_cover_exactly_the_samples_and_records():
    expected = {p for p in FILES.rglob("*") if p.is_file()} | {BASE / "word.json", BASE / "results.json"}
    lines = (BASE / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    for line in lines:
        digest, name = line.split("  ")
        path = ROOT / name
        assert path in expected and path.resolve() == path
        expected.remove(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        if path.suffix == ".docx":
            parts = read_package(path)
            assert not any("vbaproject" in entry.lower() or "/embeddings/" in entry for entry in parts)
            for part, content in parts.items():
                if part.endswith(".rels"):
                    assert all(rel.get("TargetMode") != "External" for rel in fromstring(content))
    assert not expected


def test_word_and_checker_observations_remain_separate(evaluation):
    rows = evaluation["observations"]()
    recorded = json.loads((BASE / "results.json").read_text(encoding="utf-8"))
    assert recorded["checker"] == "0.15.0"
    assert rows.keys() == recorded["results"].keys()
    counts = Counter()
    for name, outcome in rows.items():
        result = recorded["results"][name]
        assert outcome["word"] == result["word"], name
        counts[result["word"], result["check"]["exit"], result["against"]["exit"]] += 1
    assert counts == {
        ("kept", 0, 0): 30, ("missing", 1, 1): 3, ("missing", 0, 1): 2,
        ("collapsed", 1, 1): 1, ("recovery", 1, 1): 4,
    }


def test_word_scope_position_matters_even_for_a_point(evaluation):
    samples = json.loads((BASE / "word.json").read_text(encoding="utf-8"))["samples"]
    point, reference = (samples[f"{case}/source.docx"] for case in ("point", "reference"))
    assert point["comments"] == reference["comments"]
    changed = deepcopy(reference)
    changed["comments"][1]["before"] = "Please confirm Friday.\nBook Room"
    with pytest.raises(ValueError, match="Unclassified"):
        evaluation["outcome"](changed, "reference", "source")


def test_same_point_different_ooxml(evaluation):
    point, reference = (evaluation["snapshot"](FILES / case / "source.docx")
                        for case in ("point", "reference"))
    assert point[0] == reference[0] and point[2] == reference[2]
    assert point[1][-3:] == [
        (1, 12, "commentRangeStart", "1"), (1, 12, "commentRangeEnd", "1"),
        (1, 12, "commentReference", "1"),
    ]
    assert point[1][:-3] + point[1][-1:] == reference[1]


@pytest.mark.parametrize("name,standalone,against", [
    ("point/pandoc-markdown", [], []),
    ("reference/pandoc-markdown", [], ["FID001", "FID004"]),
    ("reference/pandoc-direct", [], ["FID001", "FID004"]),
    ("range/python-run", [], []),
    ("range/python-paragraph", ["CMT005"], ["CMT005", "FID001"]),
    ("span/python-paragraph", ["CMT002"], ["CMT002"]),
    ("span/editor-rewrite", [], []),
    ("span/compose-master", [], []),
    ("span/compose-append", ["CMT004", "CMT004"], ["CMT004", "CMT004", "FID000"]),
])
def test_current_error_gate_on_representative_outputs(name, standalone, against):
    path = FILES / (name + ".docx")
    for source, expected in [(None, standalone), (path.parent / "source.docx", against)]:
        report = verify(path, against=source, coverage=False)
        assert sorted(f.code for f in report.findings if f.severity == ERROR) == expected
        assert report.exit_code == int(bool(expected))
