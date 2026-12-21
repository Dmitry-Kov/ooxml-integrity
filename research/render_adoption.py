"""Render the public adoption index from the selected discussion and fixture records."""

from __future__ import annotations

import argparse
import csv
from html import escape
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/external-validation"
FIXTURES = EVIDENCE / "2026-12-21/adeu.csv"
DISCUSSIONS = EVIDENCE / "2026-12-21T1210Z/threads.csv"
PAGE = ROOT / "demo/adoption/index.html"
ADEU = (
    "https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/"
)
STATUS = {
    "open": "Open",
    "merged": "Merged",
    "completed": "Completed",
    "closed_unmerged": "Closed without merge",
    "not_planned": "Not planned",
}
AUTHOR = "Dmitry-Kov"


def load(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def scenarios():
    for row in load(FIXTURES):
        path = row["adeu_path"]
        if not re.fullmatch(
            r"shared/(fixtures/base|cross_platform_tests/\d\d_\w+/input)\.docx", path
        ):
            raise ValueError(path)
        label = "Base" if path.endswith("base.docx") else path.split("/")[2][:2]
        changed = int(row["author_renames"])
        detail = f"{changed} author labels changed" if changed else "Exact bytes"
        style = "changed" if changed else "exact"
        yield (
            f'            <a class="{style}" href="{ADEU}{path}" '
            f'aria-label="Adeu {label}, {detail}" title="{detail}">{label}</a>'
        )


def threads(records):
    # Show the maintainer's own proposals first. Keep other people's PRs distinct.
    for row in sorted(
        records, key=lambda r: not ("/pull/" in r["url"] and r["opened_by"] == AUTHOR)
    ):
        url, author, state = row["url"], row["opened_by"], row["status"]
        match = re.fullmatch(
            r"https://github\.com/([\w.-]+/[\w.-]+)/(pull|issues)/(\d+)", url
        )
        if match is None:
            raise ValueError(url)
        repo, kind, number = match.groups()
        ids = row["Dmitry-Kov_comment_ids"].split()
        if not all(re.fullmatch("[0-9]+", cid) for cid in ids):
            raise ValueError(ids)
        if author == AUTHOR:
            role = "pr" if kind == "pull" else "issue"
        else:
            role = "comment" if ids else "related"
        comments = ""
        if ids:
            links = " ".join(
                f'<a href="{url}#issuecomment-{cid}" aria-label="Kovalev comment {i} on {repo} #{number}">{i}</a>'
                for i, cid in enumerate(ids, 1)
            )
            comments = f'<span class="comments">Kovalev comments {links}</span>'
        label = "PR" if kind == "pull" else "Issue"
        yield (
            f'          <tr data-role="{role}" data-status="{state}">\n'
            f'            <th scope="row"><a href="{url}">{repo} · {label} #{number}</a>'
            f"<span>{escape(row['topic'])}</span>{comments}</th>\n"
            f'            <td class="author">{escape(author)}</td>'
            f'<td><span class="state">{STATUS[state]}</span></td>\n'
            "          </tr>"
        )


def render(page, index=DISCUSSIONS):
    records = load(index)
    own = [r for r in records if r["opened_by"] == AUTHOR]
    counts = {
        "discussions": len(records),
        "repositories": len({r["url"].rsplit("/", 2)[0] for r in records}),
        "issues": sum("/issues/" in r["url"] for r in own),
        "proposals": sum("/pull/" in r["url"] for r in own),
        "comments": sum(len(r["Dmitry-Kov_comment_ids"].split()) for r in records),
    }
    for key, value in counts.items():
        tag = f'<span data-total="{key}">'
        page, matches = re.subn(f"{tag}[0-9]+</span>", f"{tag}{value}</span>", page)
        if matches != (2 if key == "discussions" else 1):
            raise ValueError(f"Missing or duplicate total for {key}")

    for start, end, lines in [
        ('          <div id="scenarios">', "          </div>", scenarios()),
        ("        <tbody>", "        </tbody>", threads(records)),
    ]:
        head, marker, rest = page.partition(start + "\n")
        _, close, tail = rest.partition(end + "\n")
        if not marker or not close:
            raise ValueError(f"Missing page boundary for {start.strip()}")
        page = head + marker + "\n".join(lines) + "\n" + close + tail
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Update the checked-in HTML"
    )
    args = parser.parse_args()
    current = PAGE.read_text(encoding="utf-8")
    rendered = render(current)
    if args.write:
        PAGE.write_text(rendered, encoding="utf-8")
    elif rendered != current:
        raise SystemExit("The adoption page differs from the two CSV files.")
    print("The public index matches the dated records.")
