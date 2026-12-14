"""For an unambiguous comment, the range end must not precede its start."""
from __future__ import annotations

import hashlib
import json
import runpy

import pytest

from conftest import ROOT, needs_evidence, read_part, repack, run_cli
from test_repeated_comment_markers import DOC, END, HEADER, HEADER_SOURCE, REFERENCE, START, _text_box
from test_review_ids import _comment, _doc

from ooxml_integrity import ERROR, WARN, check, compare, introduced
from ooxml_integrity.cli import EXIT_FINDINGS
from ooxml_integrity.fix import EXIT_NOTHING, fix

TEXT = "<w:r><w:t>final schedule</w:t></w:r>"
DEFINITION = _comment("1", "11111111", "Reviewer")
ORDERED = START + TEXT + END + REFERENCE
REVERSED = END + TEXT + START + REFERENCE


def _file(path, markers, definitions=DEFINITION):
    return _doc(path, f"<w:p>{markers}</w:p>", definitions)


@pytest.mark.parametrize("markers", [
    TEXT + END + START + REFERENCE,
    TEXT + END + REFERENCE + START,
    REVERSED,
    END + TEXT + "</w:p><w:p>" + START.replace('"1"', '" +001 "') + REFERENCE,
    REFERENCE + END + TEXT + START,
])
def test_unique_reversed_range(tmp_path, markers):
    path = _file(tmp_path / "reversed.docx", markers)
    [finding] = check(path)
    assert (finding.code, finding.severity, finding.part) == ("CMT010", WARN, DOC)
    assert finding.extra["item"] == {"id": "1"}
    output = tmp_path / "repair.docx"
    assert fix(path, output).exit_code == EXIT_NOTHING
    assert not output.exists()


@pytest.mark.parametrize("markers", [
    ORDERED, TEXT + START + END + REFERENCE, TEXT + REFERENCE,
    START + TEXT + "</w:p><w:p>" + END + REFERENCE,
    REFERENCE + START + TEXT + END,  # Reference placement is a separate question.
])
def test_points_and_ordered_bounds(tmp_path, markers):
    assert check(_file(tmp_path / "control.docx", markers)) == []


def test_crossing_ranges_are_ordered_per_id(tmp_path):
    def second(marker):
        return marker.replace('"1"', '"2"')

    body = START + second(START) + TEXT + END + REFERENCE + second(END + REFERENCE)
    definitions = DEFINITION + _comment("2", "22222222", "Peer")
    assert check(_file(tmp_path / "crossing.docx", body, definitions)) == []


@pytest.mark.parametrize("markers,definitions,code", [
    (REVERSED + END, DEFINITION, "CMT007"),
    (REVERSED + START, DEFINITION, "CMT007"),
    (REVERSED + REFERENCE, DEFINITION, "CMT007"),
    (REVERSED, DEFINITION * 2, "CMT008"),
    (REVERSED, "", "CMT004"),
    (END + TEXT + START, DEFINITION, "CMT003"),
    (REVERSED.replace('"1"', '"bad"'), "", "CMT009"),
])
def test_ambiguous_or_incomplete_anchor_keeps_existing_errors(tmp_path, markers, definitions, code):
    findings = check(_file(tmp_path / "broken.docx", markers, definitions))
    assert findings and all(f.severity == ERROR for f in findings)
    assert code in {f.code for f in findings}
    assert all(f.code != "CMT010" for f in findings)


def test_order_uses_only_the_primary_branch(tmp_path):
    forward = f"<w:p>{ORDERED}</w:p>"
    backward = f"<w:p>{REVERSED}</w:p>"
    control = _doc(tmp_path / "control.docx", _text_box(forward, backward), DEFINITION)
    edited = _doc(tmp_path / "edited.docx", _text_box(backward, forward), DEFINITION)
    assert check(control) == []
    assert [(f.code, f.part) for f in check(edited)] == [("CMT010", DOC)]


@pytest.mark.parametrize("outside,inside", [(END, START + REFERENCE), (END + START, REFERENCE)])
def test_markers_in_different_text_flows_do_not_establish_order(tmp_path, outside, inside):
    body = f"<w:p>{outside}</w:p>" + _text_box(f"<w:p>{inside}</w:p>", "")
    path = _doc(tmp_path / "split.docx", body, DEFINITION)
    assert not any(f.code == "CMT010" for f in check(path))


@needs_evidence
def test_reversed_header_range_names_the_header(tmp_path):
    header = read_part(HEADER_SOURCE, HEADER)
    assert header.count(START) == header.count(END) == 1
    swapped = header.replace(START, "").replace(END, END + START)
    path = repack(HEADER_SOURCE, tmp_path / "header.docx", {HEADER: swapped.encode()})
    assert [(f.code, f.severity, f.part) for f in check(path)] == [("CMT010", WARN, HEADER)]


@needs_evidence
def test_replay_reader_inputs(tmp_path):
    evidence = ROOT / "evidence" / "docx-comment-order"
    record = json.loads((evidence / "word.json").read_text(encoding="utf-8"))
    source = ROOT / record["source"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == record["source_sha256"]
    generator = runpy.run_path(str(evidence / "generate.py"))
    generator["generate"](tmp_path)
    assert set(generator["CASES"]) == {row["case"] for row in record["observations"]}
    for row in record["observations"]:
        path = tmp_path / ("oi-lab-" + row["case"] + ".docx")
        expected = [("CMT010", WARN)] if row["case"] in {"swap", "end-start-ref", "end-ref-start"} else []
        assert [(f.code, f.severity) for f in check(path)] == expected
        assert compare(source, path) == []


def test_warning_threshold_and_introduced(tmp_path):
    source = _file(tmp_path / "before.docx", ORDERED)
    edited = _file(tmp_path / "after.docx", REVERSED)
    assert compare(source, edited) == []  # No words, references or messages went missing.
    new, existing = introduced(check(edited), source)
    assert [f.code for f in new] == ["CMT010"] and existing == []
    new, existing = introduced(check(edited), edited)
    assert new == [] and [f.code for f, _ in existing] == ["CMT010"]
    for options, status in [
        ([], 0), (["--against", str(source), "--fail-on", "warn"], EXIT_FINDINGS),
    ]:
        result = run_cli("check", str(edited), "--no-config", "--json", *options)
        assert result.returncode == status, result.stdout + result.stderr
        [finding] = json.loads(result.stdout)["files"][0]["findings"]
        assert (finding["code"], finding["severity"]) == ("CMT010", "warn")
