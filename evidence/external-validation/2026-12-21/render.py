"""Render the two static lists on the adoption page from this dated snapshot."""

from __future__ import annotations

import argparse
import csv
from html import escape
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PAGE = HERE.parents[2] / "demo/adoption/index.html"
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


def load(name):
    with (HERE / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def scenarios():
    for row in load("adeu.csv"):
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


def threads():
    # Show the maintainer's own proposals first. Keep other people's PRs distinct.
    records = load("threads.csv")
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


def render(page):
    for start, end, lines in [
        ('          <div id="scenarios">', "          </div>", scenarios()),
        ("        <tbody>", "        </tbody>", threads()),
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
