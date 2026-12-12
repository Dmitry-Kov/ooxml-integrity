"""The standalone walkthrough must agree with both the files and the checker."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from conftest import ROOT, run_cli
from ooxml_integrity.archive import read_package
from ooxml_integrity.comments import W
from ooxml_integrity.xmlutil import fromstring

DEMO = ROOT / "demo" / "comment" / "index.html"
pytestmark = pytest.mark.skipif(not (ROOT / "demo").is_dir(), reason="demo is outside the sdist")


def test_comment_walkthrough_matches_real_packages_and_exit_codes():
    html = DEMO.read_text(encoding="utf-8")
    records = json.loads(re.search(r'<script type="application/json" id="cases">(.*?)</script>',
                                   html, re.DOTALL)[1])
    assert [case["path"] for case in records] == [
        "corpus/base.docx", "runs/t4_fast_table/agreement.docx", "runs/t2_bare/agreement.docx",
    ]
    texts = []
    for index, record in enumerate(records):
        path = ROOT / Path(record["path"])
        parts = read_package(path)
        doc = fromstring(parts["word/document.xml"])
        comments = fromstring(parts["word/comments.xml"])
        comment, = [c for c in comments.iter(W + "comment") if c.get(W + "id") == "1"]
        assert comment.get(W + "author") == "M. Reviewer"
        message = "".join(node.text or "" for node in comment.iter(W + "t"))
        assert message and message in html
        texts.append([node.text for node in doc.iter(W + "t")])
        row = next(doc.iter(W + "tbl")).findall(W + "tr")[1].findall(W + "tc")
        assert ["".join(t.text for t in cell.iter(W + "t")) for cell in row] == [
            "Discovery", "2026-09-15", record["fee"],
        ]
        assert record["anchors"] == len(list(doc.iter(W + "commentReference")))
        markers = [node.tag for node in row[2].iter() if node.get(W + "id") == "1"]
        assert markers == ([] if index == 1 else [W + name for name in (
            "commentRangeStart", "commentRangeEnd", "commentReference")])
        args = ["check", str(path), "--no-config", "--json"]
        if index:
            args.extend(["--against", str(ROOT / records[0]["path"])])
        result = run_cli(*args)
        assert result.returncode == record["exit"] == int(index == 1)
        report, = json.loads(result.stdout)["files"]
        assert report["summary"] == {"error": len(record["errors"]), "warn": 0, "info": record["info"]}
        assert [f["code"] for f in report["findings"] if f["severity"] == "error"] == record["errors"]
        if index:
            assert {f["code"] for f in report["findings"] if f["severity"] == "info"} == {"FID014"}
    assert texts[1] == texts[2]
