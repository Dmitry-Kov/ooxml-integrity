"""The dated public record and the lists shipped to Pages must agree offline."""

from __future__ import annotations

import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import runpy

import pytest

from conftest import ROOT, needs_evidence

pytestmark = needs_evidence
ORIGINAL = ROOT / "evidence/external-validation/2026-12-21"
SNAPSHOT = ROOT / "evidence/external-validation/2026-12-21T1210Z"
PAGE = ROOT / "demo/adoption/index.html"


def records(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.mark.parametrize(
    "snapshot, threads, issues, comments, own_comments",
    [(ORIGINAL, 53, 18, 85, 24), (SNAPSHOT, 56, 21, 87, 26)],
)
def test_dated_discussions_distinguish_contributor_and_outcome(
    snapshot, threads, issues, comments, own_comments
):
    rows = records(snapshot / "threads.csv")
    assert len(rows) == len({row["url"] for row in rows}) == threads
    assert len({row["url"].rsplit("/", 2)[0] for row in rows}) == 22
    authored = [row for row in rows if row["opened_by"] == "Dmitry-Kov"]
    outcomes = Counter(row["status"] for row in authored if "/issues/" in row["url"])
    assert outcomes == {"open": issues - 7, "completed": 6, "not_planned": 1}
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
    assert sum(int(row["discussion_comments"]) for row in rows) == comments
    ids = [row["Dmitry-Kov_comment_ids"].split() for row in rows]
    assert sum(map(bool, ids)) == 14
    assert sum(map(len, ids)) == len({cid for group in ids for cid in group}) == own_comments
    assert all(
        len(group) <= int(row["discussion_comments"]) for row, group in zip(rows, ids)
    )


def test_five_publications_add_three_issues_and_two_comments_only():
    expected = {r["url"]: r for r in records(ORIGINAL / "threads.csv")}
    after = {r["url"]: r for r in records(SNAPSHOT / "threads.csv")}
    publications = records(SNAPSHOT / "publications.csv")
    page = PAGE.read_text(encoding="utf-8")
    report = (ROOT / "docs/upstream.md").read_text(encoding="utf-8")
    assert len(publications) == len({p["url"] for p in publications}) == 5
    for publication in publications:
        link = publication["url"]
        url, _, cid = link.partition("#issuecomment-")
        row = after[url]
        # One link in the narrative and another in the static index.
        assert page.count(f'href="{link}"') == 2
        assert f"]({link})" in report
        if cid:
            assert row["status"] == "completed"
            assert not publication["attachment"] and not publication["sha256"]
            previous = expected[url]
            previous["Dmitry-Kov_comment_ids"] += " " + cid
            previous["discussion_comments"] = str(int(previous["discussion_comments"]) + 1)
        else:
            assert url not in expected and row["opened_by"] == "Dmitry-Kov"
            assert row["status"] == "open" and row["discussion_comments"] == "0"
            assert row["opened_utc"] == publication["published_utc"]
            attachment = publication["attachment"]
            assert re.fullmatch(
                r"https://github\.com/user-attachments/files/\d+/[\w.-]+\.zip", attachment
            )
            assert re.fullmatch(r"[0-9a-f]{64}", publication["sha256"])
            assert f'href="{attachment}"' in page and f"]({attachment})" in report
            expected[url] = row
    assert expected == after


def test_adeu_index_identifies_the_local_inputs_and_derivatives():
    rows = records(ORIGINAL / "adeu.csv")
    assert len(rows) == len({row["adeu_path"] for row in rows}) == 10
    assert sum(row["author_renames"] == "0" for row in rows) == 7
    for row in rows:
        corpus = ROOT / row["corpus_path"]
        digest = sha256(corpus.read_bytes()).hexdigest()
        assert digest == row["corpus_sha256"]
        assert (digest == row["adeu_sha256"]) == (int(row["author_renames"]) == 0)


def test_adoption_page_matches_both_csv_files():
    render = runpy.run_path(str(ROOT / "research/render_adoption.py"))["render"]
    page = PAGE.read_text(encoding="utf-8")
    assert render(page) == page
    # Replaying the earlier index must still give the original lists.
    earlier = render(page, ORIGINAL / "threads.csv")
    original_render = runpy.run_path(str(ORIGINAL / "render.py"))["render"]
    assert original_render(earlier) == earlier
    assert render(earlier) == page
    for original, replacement in (
        ('data-role="pr"', 'data-role="related"'),
        ("shared/fixtures/base.docx", "missing.docx"),
        ('data-total="issues">21', 'data-total="issues">18'),
        ('data-total="comments">26', 'data-total="comments">24'),
    ):
        changed = page.replace(original, replacement, 1)
        assert changed != page
        assert render(changed) == page
    with pytest.raises(ValueError, match="Missing page boundary"):
        render(page.replace("<tbody>", ""))
    with pytest.raises(ValueError, match="Missing or duplicate total"):
        render(page.replace('data-total="issues"', 'data-total="comments"'))
