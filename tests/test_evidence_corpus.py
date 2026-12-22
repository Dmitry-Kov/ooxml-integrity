"""The committed beta evidence is a labelled corpus, not a screenshot metric."""
from __future__ import annotations

import collections
import hashlib
import json
from pathlib import Path

import pytest

from research.build_docx_evidence import evaluate


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evidence" / "docx-beta" / "manifest.json"


@pytest.fixture(scope="module")
def manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def metrics():
    # evaluate() also checks every committed source/output hash and compares the
    # exact actionable finding multiset for all labelled pairs.
    return evaluate(MANIFEST)


def test_beta_evidence_has_the_declared_automated_denominator(manifest):
    assert manifest["source_count"] == 50
    assert manifest["pair_count"] == 220
    assert len(manifest["sources"]) == manifest["source_count"]
    assert len(manifest["pairs"]) == manifest["pair_count"]
    assert collections.Counter(
        source["category"] for source in manifest["sources"]
    ) == {"contract": 9, "report": 7, "letter": 7, "table": 9,
          "multi-section": 9, "review-heavy": 9}
    assert collections.Counter(
        source["producer"]["id"] for source in manifest["sources"]
    ) == {"python-docx": 10, "libreoffice": 10, "word-mac": 10,
          "word-windows": 10, "word-online": 10}
    assert len({s["sha256"] for s in manifest["sources"]}) == 50
    assert len({p["id"] for p in manifest["pairs"]}) == 220
    assert all(source["synthetic"] for source in manifest["sources"])
    assert not any(source["personal_data"] for source in manifest["sources"])


def test_every_label_and_hash_is_a_regression_gate(metrics):
    assert metrics["sources"] == 50
    assert metrics["pairs"] == 220
    assert metrics["clean_pairs"] == 120
    assert metrics["seeded_defect_pairs"] == 100
    assert metrics["pair_failures"] == []
    # The labels stand: these 16 count as misses at their labelled severity.
    assert metrics["error_level"] == {"tp": 95, "fp": 0, "fn": 16,
                                      "precision": 1.0, "recall": 95 / 111}


def test_only_the_reworded_headers_and_footers_moved_to_a_warning(manifest, metrics):
    seeded = [p for p in manifest["pairs"] if p["mutation"] in ("header-changed", "footer-changed")]
    assert len(seeded) == 16
    assert all(p["expected_findings"] == [{"code": "FID007", "severity": "error", "count": 1}] for p in seeded)
    assert sorted(metrics["severity_changes"]) == sorted(p["id"] for p in seeded)


def test_rule_metrics_are_explicit_about_measured_scope(metrics):
    measured = {
        rule["code"] for rule in metrics["rules"]
        if rule["status"] == "measured"
    }
    assert measured >= {
        "CMT001", "CMT002", "CMT004", "CMT005",
        "FID000", "FID001", "FID003", "FID004", "FID007",
        "REL002", "STY001", "TBL001", "TBL002", "TXT001",
    }
    assert all(
        rule["status"] in {"measured", "not-measured"}
        for rule in metrics["rules"]
    )


def test_missing_external_producers_are_not_presented_as_evidence(manifest):
    gaps = " ".join(manifest["known_evidence_gaps"]).lower()
    assert "no word for windows source" not in gaps
    assert "no word online source" not in gaps
    assert "independently supplied" in gaps
    assert "dual review" in gaps


def test_original_tranche_records_including_all_hashes_and_labels_are_immutable(manifest):
    legacy = {
        "sources": [s for s in manifest["sources"] if s["producer"]["id"] not in {"word-windows", "word-online"}],
        "pairs": [p for p in manifest["pairs"] if not p["id"].startswith(("windows-", "online-"))],
    }
    assert len(legacy["sources"]) == 30
    assert len(legacy["pairs"]) == 120
    # Canonical JSON of those exact records at 594cb6b, independent of Git
    # availability in a source distribution. evaluate() gates their bytes too.
    assert hashlib.sha256(json.dumps(legacy, sort_keys=True).encode()).hexdigest() == (
        "2e7dfbff4f58fa07d613ad4d6adc6785092ed7e971176bf0ce40006803664b35"
    )


def test_entire_pre_web_corpus_records_and_hashes_are_immutable(manifest):
    # Exact source/pair/support records at 3022ac2, including Windows receipts.
    previous = {
        "sources": [s for s in manifest["sources"] if s["producer"]["id"] != "word-online"],
        "pairs": [p for p in manifest["pairs"] if not p["id"].startswith("online-")],
        "supporting_artifacts": [a for a in manifest["supporting_artifacts"]
                                 if not a["path"].startswith("roundtrips/online-")
                                 and a["path"] != "provenance/word-online.json"],
    }
    assert len(previous["sources"]) == 40 and len(previous["pairs"]) == 170
    assert hashlib.sha256(json.dumps(previous, sort_keys=True).encode()).hexdigest() == (
        "cb65c4b4081feadf9e9d7fa98d8a7914d05cb72bdd2ae3a971482c230792f87a"
    )


def test_group_denominators_and_legacy_error_results_are_preserved(metrics):
    groups = metrics["groups"]
    # `reworded`: header and footer edits labelled ERROR that now warn.
    for producer, labelled, reworded in (
            ("python-docx", 23, 4), ("libreoffice", 21, 2), ("word-mac", 21, 4)):
        assert groups[f"producer:{producer}"] == {
            "pairs": 40, "clean_pairs": 20, "tp": labelled - reworded, "fp": 0, "fn": reworded,
            "precision": 1.0, "recall": (labelled - reworded) / labelled,
        }
    assert groups["producer:word-windows"]["tp"] == 23 - 3
    assert groups["producer:word-windows"]["pairs"] == 50
    assert groups["producer:word-online"] == {
        "pairs": 50, "clean_pairs": 30, "tp": 23 - 3, "fp": 0, "fn": 3,
        "precision": 1.0, "recall": 20 / 23,
    }
    assert groups["kind:word-online-edit"] == {
        "pairs": 10, "clean_pairs": 10, "tp": 0, "fp": 0, "fn": 0,
        "precision": None, "recall": None,
    }
    assert groups["kind:word-roundtrip"] == {
        "pairs": 10, "clean_pairs": 10, "tp": 0, "fp": 0, "fn": 0,
        "precision": None, "recall": None,
    }


@pytest.mark.frozen_checker
def test_published_metrics_match_the_immutable_evaluation(metrics):
    assert metrics == json.loads((MANIFEST.parent / "metrics.json").read_text(encoding="utf-8"))


def test_new_receipt_preserves_published_metrics_and_refuses_overwrite(tmp_path, metrics):
    from research.build_docx_evidence import main

    published = MANIFEST.parent / "metrics.json"
    before = published.read_bytes()
    receipt = tmp_path / "candidate.json"
    assert main(["evaluate", "--output", str(receipt)]) == 0
    assert json.loads(receipt.read_text(encoding="utf-8")) == metrics
    receipt.write_text("retain existing receipt", encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["evaluate", "--output", str(receipt)])
    assert error.value.code == 2
    assert receipt.read_text(encoding="utf-8") == "retain existing receipt"
    assert published.read_bytes() == before
