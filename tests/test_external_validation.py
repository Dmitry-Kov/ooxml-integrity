"""The dated public record and the lists shipped to Pages must agree offline."""

from __future__ import annotations

import csv
from collections import Counter
from hashlib import sha256
import runpy

import pytest

from conftest import ROOT, needs_evidence

pytestmark = needs_evidence
SNAPSHOT = ROOT / "evidence/external-validation/2026-12-21"
PAGE = ROOT / "demo/adoption/index.html"


def records(name: str) -> list[dict[str, str]]:
    with (SNAPSHOT / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def test_dated_discussions_distinguish_contributor_and_outcome():
    rows = records("threads.csv")
    assert len(rows) == len({row["url"] for row in rows}) == 53
    assert len({row["url"].rsplit("/", 2)[0] for row in rows}) == 22
    authored = [row for row in rows if row["opened_by"] == "Dmitry-Kov"]
    assert sum("/issues/" in row["url"] for row in authored) == 18
    proposals = [row for row in authored if "/pull/" in row["url"]]
    assert Counter(row["status"] for row in proposals) == {
        "merged": 5,
        "open": 2,
        "closed_unmerged": 1,
    }
    (closed,) = [row for row in proposals if row["status"] == "closed_unmerged"]
    assert closed["url"] == "https://github.com/jgm/pandoc/pull/12240"
    assert all(bool(row["merge_commit"]) == (row["status"] == "merged") for row in rows)
    assert all(bool(row["closed_utc"]) == (row["status"] != "open") for row in rows)
    assert sum(int(row["discussion_comments"]) for row in rows) == 85
    ids = [row["Dmitry-Kov_comment_ids"].split() for row in rows]
    assert sum(map(bool, ids)) == 14
    assert sum(map(len, ids)) == len({cid for group in ids for cid in group}) == 24
    assert all(
        len(group) <= int(row["discussion_comments"]) for row, group in zip(rows, ids)
    )


def test_adeu_index_identifies_the_local_inputs_and_derivatives():
    rows = records("adeu.csv")
    assert len(rows) == len({row["adeu_path"] for row in rows}) == 10
    assert sum(row["author_renames"] == "0" for row in rows) == 7
    for row in rows:
        corpus = ROOT / row["corpus_path"]
        digest = sha256(corpus.read_bytes()).hexdigest()
        assert digest == row["corpus_sha256"]
        assert (digest == row["adeu_sha256"]) == (int(row["author_renames"]) == 0)


def test_adoption_page_matches_both_csv_files():
    render = runpy.run_path(str(SNAPSHOT / "render.py"))["render"]
    page = PAGE.read_text(encoding="utf-8")
    assert render(page) == page
    # A changed attribution or missing fixture link must fail the comparison.
    for original, replacement in (
        ('data-role="pr"', 'data-role="related"'),
        ("shared/fixtures/base.docx", "missing.docx"),
    ):
        changed = page.replace(original, replacement, 1)
        assert changed != page
        assert render(changed) == page
    with pytest.raises(ValueError, match="Missing page boundary"):
        render(page.replace("<tbody>", ""))
