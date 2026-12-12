"""Saved outputs retain all earlier findings and only declared additions."""
from copy import deepcopy
from pathlib import Path

import pytest

from research import review_revision_text as gate

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/docx-first-addition"
FIRST_ADDITIONS = {"word/source-control", "word/adeu-shared-id", "word/unique-id-control"}


def test_current_saved_outputs_match_declared_diagnostics():
    result = gate.review(saved_outputs=True, evidence_dir=EVIDENCE)
    assert result["saved_outputs"]["output_pairs"] == 168
    changed = result["saved_outputs"]["changed_pairs"]
    assert FIRST_ADDITIONS <= set(changed)
    assert len(changed) == 40 + len(FIRST_ADDITIONS)
    assert result["saved_outputs"]["not_evaluated_no_output"] == 45
    assert result["saved_outputs"]["declared_added_findings"] == {
        "FID002": 3, "FID012": 80, "FID014": 95,
    }


def test_only_declared_added_findings_are_tolerated(monkeypatch):
    result = deepcopy(gate.review_fid001_fix.review())
    case = next(c for c in result["cases"] if any(f["code"] == "FID012" for f in c["after"]))
    next(f for f in case["after"] if f["code"] == "FID012")["severity"] = "warn"
    monkeypatch.setattr(gate.review_fid001_fix, "review", lambda: result)
    with pytest.raises(ValueError, match="Saved output drift"):
        gate.review(saved_outputs=True, evidence_dir=EVIDENCE)


@pytest.mark.parametrize("field,value", [
    ("code", "REV099"), ("severity", "error"), ("message", "Unapproved wording"),
    ("part", "word/another.xml"), ("extra", {"before": 100, "after": 101}),
])
def test_saved_output_gate_rejects_undeclared_drift(monkeypatch, field, value):
    result = deepcopy(gate.review_fid001_fix.review())
    case = next(c for c in result["cases"] if any(f["code"] == "FID002" for f in c["after"]))
    finding = next(f for f in case["after"] if f["code"] == "FID002")
    finding[field] = value
    monkeypatch.setattr(gate.review_fid001_fix, "review", lambda: result)
    with pytest.raises(ValueError, match="Saved output drift"):
        gate.review(saved_outputs=True, evidence_dir=EVIDENCE)


def test_historical_contract_does_not_silently_allow_new_wording():
    old = EVIDENCE.parent / "docx-note-revisions"
    with pytest.raises(ValueError, match="Saved output drift"):
        gate.review(saved_outputs=True, evidence_dir=old)


def test_previous_contract_rejects_first_additions():
    old = EVIDENCE.parent / "docx-paragraph-revision-ids"
    with pytest.raises(ValueError, match="Saved output drift: word/source-control"):
        gate.review(saved_outputs=True, evidence_dir=old)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "extra_field", "wrong_count", "other_case"])
def test_first_additions_are_required_exactly_once_and_only_where_declared(monkeypatch, mutation):
    saved = gate.review_fid001_fix.review()
    cases = {case["id"]: case["after"] for case in saved["cases"]}
    after = cases["word/source-control"]
    if mutation == "missing":
        after.clear()
    elif mutation == "duplicate":
        after.append(after[0])
    elif mutation == "extra_field":
        after[0]["part"] = "word/document.xml"
    elif mutation == "wrong_count":
        after[0]["extra"]["after"] = 2
    elif mutation == "other_case":
        other = next(ident for ident in cases if ident not in FIRST_ADDITIONS)
        cases[other].append(after[0])
    monkeypatch.setattr(gate.review_fid001_fix, "review", lambda: saved)
    with pytest.raises(ValueError, match="Saved output drift"):
        gate.review(saved_outputs=True, evidence_dir=EVIDENCE)
