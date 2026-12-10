"""Independent blind labels for evidence/docx-note-references/.

Derived solely from the 14 mutation specifications per note kind (footnote and
endnote), the structure of evidence/review-history-benchmark/sources/review-a.docx,
and the documented rule semantics — without running the checker on mutations or
reading Astra's builder/manifest.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evidence" / "docx-note-references" / "manifest.json"


def _build_independent_labels() -> dict[str, tuple[list[tuple[str, str, int]], str]]:
    """Return pair_id -> ([(code, severity, count), ...], rationale)."""
    labels: dict[str, tuple[list[tuple[str, str, int]], str]] = {}
    for kind, prefix, body_code in (
        ("footnote", "FTN", "FID005"),
        ("endnote", "END", "FID006"),
    ):
        n001 = f"{prefix}001"
        n002 = f"{prefix}002"
        n003 = f"{prefix}003"
        entries: list[tuple[str, list[tuple[str, str, int]], str]] = [
            (
                f"{kind}-control",
                [],
                "Byte-identical copy of review-a.docx; all references, definitions and relationships match.",
            ),
            (
                f"{kind}-renamed-part-control",
                [],
                f"Part moved to notes/{kind}-annotations.xml with updated relationship and Override; text preserved.",
            ),
            (
                f"{kind}-padded-id-control",
                [],
                'Reference w:id="+01" matches definition id="1" canonically; construct counts and bodies unchanged.',
            ),
            (
                f"{kind}-lost-reference",
                [(n002, "error", 1), ("FID001", "error", 1), ("FID001", "warn", 1)],
                (
                    f"Removing the run leaves ordinary {kind} id=1 unreferenced ({n002}), "
                    f"drops the only {kind}Reference (FID001 error), and drops its rStyle run property "
                    "from 5 to 4 (FID001 warn)."
                ),
            ),
            (
                f"{kind}-lost-definition",
                [(n001, "error", 1), (body_code, "error", 1)],
                f"Deleting {kind} id=1 leaves its primary reference dangling ({n001}) and loses its body ({body_code}).",
            ),
            (
                f"{kind}-duplicate-unreferenced",
                [(n002, "error", 2), ("FID001", "error", 1), ("FID001", "warn", 1)],
                (
                    f"Removing the reference run loses {kind}Reference (FID001 error) and its rStyle (FID001 warn); "
                    f"both identical unreferenced id=1 definitions report {n002} (count 2); body text survives."
                ),
            ),
            (
                f"{kind}-missing-id",
                [(n001, "error", 1), (n002, "error", 1)],
                f"Reference without w:id fails ({n001}) and never matches definition id=1 ({n002}); element count stays 1.",
            ),
            (
                f"{kind}-non-decimal-id",
                [(n001, "error", 1), (n002, "error", 1)],
                f'Reference with w:id="x" is non-decimal ({n001}) and leaves definition id=1 unreferenced ({n002}).',
            ),
            (
                f"{kind}-nbsp-id",
                [(n001, "error", 1), (n002, "error", 1)],
                f'Reference with w:id="\\u00a01" (non-XML whitespace) is invalid ({n001}) and leaves id=1 unreferenced ({n002}).',
            ),
            (
                f"{kind}-relationship-duplicate",
                [(n003, "error", 1), ("FID000", "error", 1)],
                f"Two {kind}s relationships are ambiguous in check() ({n003}) and abort compare() (FID000).",
            ),
            (
                f"{kind}-relationship-external",
                [(n003, "error", 1), ("FID000", "error", 1)],
                f"External {kind}s relationship fails internal-target check ({n003}) and aborts compare() (FID000).",
            ),
            (
                f"{kind}-relationship-missing-target",
                [(n003, "error", 1), ("REL002", "error", 1), ("FID000", "error", 1)],
                f"Missing internal target triggers REL002 and {n003} in check() and aborts compare() (FID000).",
            ),
            (
                f"{kind}-wrong-root",
                [(n003, "error", 1), ("FID000", "error", 1)],
                f"Swapping the part root to the other note kind fails root validation in check() ({n003}) and compare() (FID000).",
            ),
            (
                f"{kind}-relationship-removed",
                [(n001, "error", 1), ("FID000", "error", 1)],
                (
                    f"Unlinked word/{kind}s.xml supplies no definitions so the primary reference gives {n001}; "
                    f"compare() fails closed with FID000 when primary {kind}Reference has no relationship."
                ),
            ),
        ]
        for pair_id, expected, rationale in entries:
            labels[pair_id] = (expected, rationale)
    return labels


#: Blind labels: pair_id -> ([(code, severity, count), ...], construction rationale).
INDEPENDENT_LABELS: dict[str, tuple[list[tuple[str, str, int]], str]] = _build_independent_labels()


def _to_multiset(entries: list[tuple[str, str, int]]) -> Counter[tuple[str, str]]:
    counts: Counter[tuple[str, str]] = Counter()
    for code, severity, count in entries:
        counts[(code, severity)] += count
    return counts


def _manifest_multiset(expected_findings: list[dict]) -> Counter[tuple[str, str]]:
    counts: Counter[tuple[str, str]] = Counter()
    for item in expected_findings:
        counts[(item["code"], item["severity"])] += int(item.get("count", 1))
    return counts


def test_independent_label_table_is_complete_and_symmetric():
    assert len(INDEPENDENT_LABELS) == 28
    fn_keys = sorted(k for k in INDEPENDENT_LABELS if k.startswith("footnote-"))
    en_keys = sorted(k for k in INDEPENDENT_LABELS if k.startswith("endnote-"))
    assert len(fn_keys) == 14 and len(en_keys) == 14
    assert [k.removeprefix("footnote-") for k in fn_keys] == [
        k.removeprefix("endnote-") for k in en_keys
    ]

    def _normalize_to_generic(entries: list[tuple[str, str, int]]) -> Counter[tuple[str, str]]:
        mapped = []
        for code, severity, count in entries:
            assert severity in ("error", "warn"), f"non-actionable severity {severity!r}"
            assert isinstance(count, int) and count > 0
            generic = (
                code.replace("FTN", "NOTE")
                .replace("END", "NOTE")
                .replace("FID005", "FID_BODY")
                .replace("FID006", "FID_BODY")
            )
            mapped.append((generic, severity, count))
        return _to_multiset(mapped)

    for suffix in (k.removeprefix("footnote-") for k in fn_keys):
        fn_entries, fn_why = INDEPENDENT_LABELS[f"footnote-{suffix}"]
        en_entries, en_why = INDEPENDENT_LABELS[f"endnote-{suffix}"]
        assert fn_why and en_why
        assert _normalize_to_generic(fn_entries) == _normalize_to_generic(en_entries)


def test_manifest_expected_findings_match_independent_labels():
    if not MANIFEST.exists():
        pytest.skip("evidence/docx-note-references/manifest.json is not present yet")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    pairs = manifest["pairs"]
    manifest_ids = {pair["id"] for pair in pairs}
    assert manifest_ids == set(INDEPENDENT_LABELS), (
        f"pair ID mismatch: extra={sorted(manifest_ids - set(INDEPENDENT_LABELS))}, "
        f"missing={sorted(set(INDEPENDENT_LABELS) - manifest_ids)}"
    )

    mismatches = []
    for pair in pairs:
        pair_id = pair["id"]
        expected, _ = INDEPENDENT_LABELS[pair_id]
        actual_ms = _manifest_multiset(pair["expected_findings"])
        expected_ms = _to_multiset(expected)
        if actual_ms != expected_ms:
            mismatches.append((pair_id, dict(expected_ms), dict(actual_ms)))

    assert not mismatches, "independent label mismatches:\n" + "\n".join(
        f"  {pid}: independent={exp} != manifest={act}" for pid, exp, act in mismatches
    )
