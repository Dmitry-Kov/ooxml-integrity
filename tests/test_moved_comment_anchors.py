"""FID021 follows identifiable notes between preserved selections in the main text."""
from __future__ import annotations

import json

import pytest

from conftest import read_part, repack, run_cli
from test_review_ids import COMMENTS, DOC, _doc

from ooxml_integrity import ERROR, Expectation, LoadedPackage, check, compare, verify
from ooxml_integrity.policy import fingerprint

W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
CLAUSES = ("Payment due", "Renewal date", "Notice period", "Governing law", "Delivery")
NOTES = ("Confirm the fee", "Check the term", "Ask the owner", "Review venue", "Send a copy")


def _run(text):
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def _selection(text, *ids):
    starts = "".join(f'<w:commentRangeStart w:id="{i}"/>' for i in ids)
    ends = "".join(f'<w:commentRangeEnd w:id="{i}"/>' for i in reversed(ids))
    refs = "".join(f'<w:r><w:commentReference w:id="{i}"/></w:r>' for i in ids)
    return starts + _run(text) + ends + refs


def _definition(cid=1, text=NOTES[0], author="Sam"):
    return (f'<w:comment w:id="{cid}" w:author="{author}"><w:p>{_run(text)}</w:p>'
            '</w:comment>')


def _write(path, paragraphs, *, definitions=None, para_ids=(), part=COMMENTS):
    body = []
    for i, content in enumerate(paragraphs):
        attr = f' xmlns:w14="{W14}" w14:paraId="{para_ids[i]}"' if para_ids else ""
        body.append(f"<w:p{attr}>{content}</w:p>")
    return _doc(path, "".join(body), definitions or _definition(), part=part)


def _layout(path, positions, *, ids=None, prefix=(), clauses=CLAUSES, **kwargs):
    """positions[i] selects the clause that carries the i-th reviewer's note."""
    ids = ids or range(1, len(positions) + 1)
    definitions = "".join(_definition(cid, text) for cid, text in zip(ids, NOTES))
    paragraphs = [_run(text) for text in prefix]
    for i, clause in enumerate(clauses):
        here = [cid for cid, position in zip(ids, positions) if position == i]
        paragraphs.append(_selection(clause, *here))
    return _write(path, paragraphs, definitions=definitions, **kwargs)


def _moves(source, edited):
    return [f for f in compare(source, edited) if f.code == "FID021"]


def test_only_comment_needs_a_source_and_no_paragraph_ids(tmp_path):
    source = _layout(tmp_path / "source.docx", [0])
    edited = _layout(tmp_path / "edited.docx", [1], ids=[91], part="review/notes.data")
    assert check(source) == check(edited) == []
    for load in (lambda p: p, lambda p: p.read_bytes(), LoadedPackage.open):
        old, new = load(source), load(edited)
        finding, = compare(old, new)
        assert (finding.code, finding.severity, finding.part) == ("FID021", ERROR, DOC)
        info = finding.as_dict()["extra"]
        assert (info["comment"], info["author"]) == (NOTES[0], "Sam")
        assert (info["before"], info["after"]) == CLAUSES[:2]
        assert (info["before_paragraph"], info["after_paragraph"]) == (1, 2)
        assert "item" not in info
        assert all(t in finding.message for t in (NOTES[0], *CLAUSES[:2]))
        report = verify(new, against=old, introduced=True)
        assert report.exit_code == 1 and report.findings == (finding,)


@pytest.mark.parametrize("before,after,swaps,moved", [
    ((0, 1), (1, 0), 1, ()),
    ((0, 1, 2), (1, 2, 0), 0, (0, 1, 2)),
    ((0, 1, 2, 3), (2, 3, 1, 0), 0, (0, 1, 2, 3)),
    ((0, 1), (1, 2), 0, (0, 1)),
    ((0, 1, 2), (1, 0, 3), 1, (2,)),
    ((0, 1, 2, 3, 4), (1, 0, 3, 4, 2), 1, (2, 3, 4)),
    ((0, 1), (1, 1), 0, (0,)),
    ((0, 0), (0, 1), 0, (1,)),
    ((0, 0), (0, 0), 0, ()),
], ids=["swap", "cycle", "four-cycle", "chain", "swap-and-move", "swap-and-cycle",
        "join-range", "leave-range", "unchanged-shared-range"])
def test_one_error_per_move_without_double_counting_swaps(tmp_path, before, after, swaps, moved):
    src = _layout(tmp_path / "s.docx", before)
    dst = _layout(tmp_path / "e.docx", after)
    findings = compare(src, dst)
    assert [f.code for f in findings] == ["FID017"] * swaps + ["FID021"] * len(moved)
    assert all(f.severity == ERROR for f in findings)
    assert {(f.extra["comment"], f.extra["before"], f.extra["after"])
            for f in findings[swaps:]} == {
        (NOTES[i], CLAUSES[before[i]], CLAUSES[after[i]]) for i in moved
    }


def test_insertions_renumbering_and_reordering_alone_are_not_moves(tmp_path):
    source = _layout(tmp_path / "s.docx", [1])
    path = tmp_path / "e.docx"
    assert not compare(source, _layout(path, [1], ids=["+009"]))
    assert not _moves(source, _layout(path, [1], prefix=("New title",)))
    assert not _moves(source, _layout(path, [3], clauses=tuple(reversed(CLAUSES))))
    # A real move can leave the number of the marked paragraph unchanged.
    moved = _layout(path, [0], ids=[41], prefix=("New title",))
    finding, = _moves(source, moved)
    assert (finding.extra["before_paragraph"], finding.extra["after_paragraph"]) == (2, 2)
    assert (finding.extra["before"], finding.extra["after"]) == (CLAUSES[1], CLAUSES[0])


@pytest.mark.parametrize("after,expected", [
    ("payment", True), ("date", True), ("payment date", True),
    ("the fee", False), ("fee paid", False), ("fee", False),
    ("the fee paid", False), ("paid on payment", False),
])
def test_require_disjoint_selections_within_a_paragraph(tmp_path, after, expected):
    text = "Check the fee paid on payment date."

    def document(name, selection):
        left, right = text.split(selection)
        content = _run(left) + _selection(selection, 1) + _run(right)
        return _write(tmp_path / name, [content])

    src = document("s.docx", "fee paid")
    dst = document("e.docx", after)
    assert [(f.extra["before"], f.extra["after"]) for f in _moves(src, dst)] == (
        [("fee paid", after)] if expected else [])


@pytest.mark.parametrize("defect", [
    "duplicate-paragraph", "duplicate-comment", "duplicate-selection", "changed-paragraph",
    "missing-paragraph", "field", "revision", "revised-comment", "changed-author",
    "duplicate-id", "extra-marker", "empty", "point", "two-paragraphs",
])
@pytest.mark.parametrize("reverse", [False, True])
def test_either_file_can_make_the_move_inconclusive(tmp_path, defect, reverse):
    source = _layout(tmp_path / "s.docx", [0])
    paragraphs = [_run(CLAUSES[0]), _selection(CLAUSES[1], 1), *map(_run, CLAUSES[2:])]
    definitions = _definition()
    if defect == "duplicate-paragraph":
        paragraphs.append(_run(CLAUSES[0]))
    elif defect == "duplicate-comment":
        definitions += _definition(2, author="Another")
    elif defect == "duplicate-selection":
        paragraphs[1] += _run(" or " + CLAUSES[1])
        source = _layout(source, [0], clauses=(CLAUSES[0], CLAUSES[1] + " or " + CLAUSES[1]))
    elif defect == "changed-paragraph":
        paragraphs[0] += _run(" next week")
    elif defect == "missing-paragraph":
        paragraphs.pop(0)
    elif defect == "field":
        paragraphs[0] = f'<w:fldSimple w:instr=" TITLE ">{paragraphs[0]}</w:fldSimple>'
    elif defect == "revision":
        paragraphs[0] = f'<w:ins w:id="8" w:author="A">{paragraphs[0]}</w:ins>'
    elif defect == "revised-comment":
        definitions = _definition(text="Confirm the rate")
    elif defect == "changed-author":
        definitions = _definition(author="Ann")
    elif defect == "duplicate-id":
        definitions += _definition("+01", "Other note")
    elif defect == "extra-marker":
        paragraphs[0] += '<w:r><w:commentReference w:id="001"/></w:r>'
    elif defect == "empty":
        paragraphs[1] = _selection("", 1) + _run(CLAUSES[1])
    elif defect == "point":
        paragraphs[1] = _run(CLAUSES[1]) + '<w:r><w:commentReference w:id="1"/></w:r>'
    elif defect == "two-paragraphs":
        start = '<w:commentRangeStart w:id="1"/>'
        paragraphs[0] = start + paragraphs[0]
        paragraphs[1] = paragraphs[1].replace(start, "")
    edited = _write(tmp_path / "e.docx", paragraphs, definitions=definitions)
    assert not (_moves(edited, source) if reverse else _moves(source, edited))


@pytest.mark.parametrize("ids", [(), ("00000001", "00000002", "00000003", "00000004")])
def test_rolling_labels_can_look_like_a_move_when_the_text_changed_in_place(tmp_path, ids):
    old = tuple(f"Year {n}" for n in range(2020, 2024))
    new = tuple(f"Year {n}" for n in range(2021, 2025))
    source = _layout(tmp_path / "s.docx", [1], clauses=old, para_ids=ids)
    edited = _layout(tmp_path / "e.docx", [1], clauses=new, para_ids=ids)
    assert not _moves(source, edited)


@pytest.mark.parametrize("labels,form", [
    (("Article 1", "Article 2", "Article 3", "Article 4"), "body"),
    (("ARTICLE I", "ARTICLE II", "ARTICLE III", "ARTICLE IV"), "body"),
    (("1", "2", "3", "4"), "table"),
    (("Article 1", "Article 2", "Article 3", "Article 4"), "labels"),
    (("ARTICLE I", "ARTICLE II", "ARTICLE III", "ARTICLE IV"), "labels"),
    (("Exhibit A", "Exhibit B", "Exhibit C", "Exhibit D"), "labels"),
    (("A Schedule", "B Schedule", "C Schedule", "D Schedule"), "labels"),
    (("I Teil", "II Teil", "III Teil", "IV Teil"), "labels"),
    (("Section One", "Section Two", "Section Three", "Section Four"), "labels"),
    (("Глава первая", "Глава вторая", "Глава третья", "Глава четвёртая"), "labels"),
    (("2a", "2b", "2c", "2d"), "labels"),
    (("2021", "2022", "2023", "2024"), "labels"),
])
@pytest.mark.parametrize("identity", ["absent", "follows-section", "follows-label"])
def test_inserted_and_renumbered_articles_can_keep_the_note_on_its_section(
        tmp_path, labels, form, identity):
    def build(name, inserted):
        # The second heading marks the term. Inserting a new section at
        # the top makes the term the third section, still with the note.
        sections = [1, 2, 3]
        if inserted:
            sections.insert(0, 4)
        rows = []
        for number, section in enumerate(sections, 1):
            pid = number if identity == "follows-label" else section
            attr = (f' xmlns:w14="{W14}" w14:paraId="{pid:08X}"'
                    if identity != "absent" else "")
            label = labels[number - 1]
            heading = _selection(label, 1) if section == 2 else _run(label)
            title = f"<w:p{attr}>{heading}</w:p>"
            text = f"<w:p>{_run(CLAUSES[section - 1])}</w:p>"
            if form == "table":
                rows.append(f"<w:tr><w:tc>{title}</w:tc><w:tc>{text}</w:tc></w:tr>")
            else:
                rows.append(title + (text if form == "body" else ""))
        content = "".join(rows)
        if form == "table":
            content = ("<w:tbl><w:tblPr/><w:tblGrid><w:gridCol/><w:gridCol/></w:tblGrid>"
                       f"{content}</w:tbl>")
        return _doc(tmp_path / name, content, _definition())

    source, edited = build("s.docx", False), build("e.docx", True)
    for a, b in ((source, edited), (edited, source)):
        moves = _moves(a, b)
        if identity == "follows-label":
            finding, = moves
            assert finding.severity == ERROR
            assert {finding.extra["before"], finding.extra["after"]} == set(labels[1:3])
        else:
            assert not moves


def test_heading_added_above_rolling_years_can_mask_the_shift(tmp_path):
    src = _layout(tmp_path / "s.docx", [1], clauses=("2020", "2021", "2022", "2023"))
    dst = _layout(tmp_path / "e.docx", [2], clauses=("Years", "2021", "2022", "2023", "2024"))
    assert not _moves(src, dst)


def test_replacing_one_section_can_leave_all_heading_numbers_in_place(tmp_path):
    old = ("Article 1", "Fees", "Article 2", "Term", "Article 3", "Law")
    new = ("Article 1", "Notice", "Article 2", "Fees", "Article 3", "Term")
    src = _layout(tmp_path / "s.docx", [2], clauses=old)
    dst = _layout(tmp_path / "e.docx", [4], clauses=new)
    assert not _moves(src, dst)


@pytest.mark.parametrize("ids", [(), ("00000001", "00000002", "00000003", "00000004")])
def test_swapped_and_rewritten_sections_need_independent_confirmation(tmp_path, ids):
    old = ("Article 1", "Fees", "Article 2", "Term")
    new = ("Article 1", "Renewal term", "Article 2", "Revised fees")
    src = _layout(tmp_path / "s.docx", [2], clauses=old, para_ids=ids)
    dst = _layout(tmp_path / "e.docx", [0], clauses=new, para_ids=ids)
    assert len(_moves(src, dst)) == int(bool(ids))


def test_numbered_titles_with_distinct_subjects_remain_identifiable(tmp_path):
    old = ("Article 1: Fees", "Article 2: Term")
    new = (*old, "Article 3: Renewal")
    src = _layout(tmp_path / "s.docx", [0], clauses=old)
    dst = _layout(tmp_path / "e.docx", [1], clauses=new)
    finding, = _moves(src, dst)
    assert (finding.extra["before"], finding.extra["after"]) == old


def test_numbered_clauses_remain_distinguishable_when_the_series_did_not_change(tmp_path):
    clauses = ("Article 1", "Article 2", "Article 3")
    src = _layout(tmp_path / "s.docx", [0], clauses=clauses)
    for prefix in ((), ("New title",)):
        dst = _layout(tmp_path / "e.docx", [1], clauses=clauses, prefix=prefix)
        finding, = _moves(src, dst)
        assert (finding.extra["before"], finding.extra["after"]) == clauses[:2]


def test_conflicting_paragraph_ids_do_not_prove_a_move(tmp_path):
    ids = ("00000001", "00000002")
    source = _layout(tmp_path / "s.docx", [0], clauses=CLAUSES[:2], para_ids=ids)
    # The paragraphs could have traded texts while the note stayed with its paragraph.
    edited = _layout(tmp_path / "e.docx", [1], clauses=CLAUSES[:2], para_ids=ids[::-1])
    assert not _moves(source, edited)


def test_preserved_ids_can_locate_a_move_beside_other_edits(tmp_path):
    ids = ("0000000a", "0000000b", "0000000c")
    source = _layout(tmp_path / "s.docx", [0], clauses=CLAUSES[:3], para_ids=ids)
    edited = _layout(tmp_path / "e.docx", [0], clauses=(CLAUSES[1], CLAUSES[0], "Updated"),
                     para_ids=("0000000B", "0000000A", "0000000C"))
    finding, = _moves(source, edited)
    assert (finding.extra["before"], finding.extra["after"]) == CLAUSES[:2]


@pytest.mark.parametrize("pid", ["", "00000000", "reused", "00000001"])
def test_unreliable_ids_cannot_resolve_reordered_and_rewritten_text(tmp_path, pid):
    ids = (pid, pid, pid) if pid else ()
    source = _layout(tmp_path / "s.docx", [0], clauses=CLAUSES[:3], para_ids=ids)
    edited = _layout(tmp_path / "e.docx", [0], clauses=(CLAUSES[1], CLAUSES[0], "Updated"),
                     para_ids=ids)
    assert not _moves(source, edited)


def test_unrelated_rewording_keeps_a_move_at_fixed_positions_visible(tmp_path):
    source = _layout(tmp_path / "s.docx", [0], clauses=CLAUSES[:3])
    edited = _layout(tmp_path / "e.docx", [1], clauses=(*CLAUSES[:2], "Updated"))
    finding, = _moves(source, edited)
    assert (finding.extra["before"], finding.extra["after"]) == CLAUSES[:2]


def test_run_splitting_and_whitespace_do_not_change_a_selection(tmp_path):
    source = _layout(tmp_path / "s.docx", [0])
    text = read_part(source, DOC)
    split = text.replace(_run(CLAUSES[0]), _run("Payment") + "<w:r><w:tab/></w:r>" + _run("due"))
    assert split != text
    edited = repack(source, tmp_path / "e.docx", {DOC: split.encode()})
    assert not _moves(source, edited)


def test_rename_main_and_comment_parts(tmp_path):
    from test_real_world_false_positives import _moved_main_part

    source = _layout(tmp_path / "s.docx", [0])
    before = _layout(tmp_path / "before.docx", [1], part="review/notes.data")
    edited = _moved_main_part(before, tmp_path / "e.docx", "word/body")
    finding, = compare(source, edited)
    assert (finding.code, finding.part) == ("FID021", "word/body")


@pytest.mark.parametrize("kind", ["ins", "drawing", "txbxContent"])
def test_a_paragraph_in_a_complex_wrapper_cannot_prove_a_move(tmp_path, kind):
    source = _layout(tmp_path / "s.docx", [0])
    before = _layout(tmp_path / "before.docx", [1])
    paragraph = f"<w:p>{_run(CLAUSES[0])}</w:p>"
    doc = read_part(before, DOC)
    assert paragraph in doc
    changed = doc.replace(paragraph, f"<w:{kind}>{paragraph}</w:{kind}>")
    edited = repack(before, tmp_path / "e.docx", {DOC: changed.encode()})
    assert not _moves(source, edited)
    assert not _moves(edited, source)


def test_alternate_content_uses_only_the_primary_selection(tmp_path):
    def make(name, primary, fallback):
        def choice(slot):
            return "".join(f"<w:p>{_selection(t, 1) if slot == i else _run(t)}</w:p>"
                           for i, t in enumerate(CLAUSES[:2]))

        body = ('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/'
                'markup-compatibility/2006">'
                f'<mc:Choice Requires="w15">{choice(primary)}</mc:Choice>'
                f'<mc:Fallback>{choice(fallback)}</mc:Fallback></mc:AlternateContent>')
        return _doc(tmp_path / name, body, _definition())

    source = make("source.docx", 0, 0)
    assert not _moves(source, make("backup.docx", 0, 1))
    finding, = _moves(source, make("primary.docx", 1, 0))
    assert (finding.extra["before"], finding.extra["after"]) == CLAUSES[:2]


def test_baseline_uses_both_passages_even_when_the_quoted_words_are_identical(tmp_path):
    def doc(path, position, *, author="Sam", text=NOTES[0], shift=False):
        parts = [_run("Introduction")] if shift else []
        for i, label in enumerate(("Fee", "Renewal", "Option")):
            term = _selection("Effective Date", 1) if i == position else _run("Effective Date")
            parts.append(_run(label + " starts on the ") + term)
        return _write(path, parts, definitions=_definition(1, text, author))

    def key(before, after, **kwargs):
        a = doc(tmp_path / "s.docx", before, **kwargs)
        b = doc(tmp_path / "e.docx", after, **kwargs)
        finding, = compare(a, b)
        assert finding.code == "FID021"
        assert finding.extra["before"] == finding.extra["after"] == "Effective Date"
        return fingerprint("edited.docx", finding)

    original = key(0, 1)
    assert original == key(0, 1, shift=True)
    assert len({original, key(0, 2), key(2, 1), key(1, 0), key(0, 1, author="Jo"),
                key(0, 1, text="Check start date")}) == 6
    assert all(word not in original for word in ("Sam", NOTES[0], "Fee", "Effective Date"))


def test_cycle_expectation_accepts_only_the_requested_move(tmp_path):
    source = _layout(tmp_path / "s.docx", [0, 1, 2])
    edited = _layout(tmp_path / "e.docx", [1, 2, 0])
    intended = Expectation("FID021", {"comment": NOTES[0], "before": CLAUSES[0],
                                      "after": CLAUSES[1]}, reason="Review the renewal")
    report = verify(edited, against=source, expect=[intended])
    assert report.exit_code == 1
    assert {f.extra["comment"] for f in report.findings} == set(NOTES[1:3])
    unexpected = _layout(tmp_path / "wrong.docx", [2])
    original = _layout(tmp_path / "one.docx", [0])
    wrong = verify(unexpected, against=original, expect=[intended])
    assert {f.code for f in wrong.findings} == {"FID021", "EXP001"}


def test_cli_mcp_sarif_and_baseline_preserve_move_identity(tmp_path):
    from test_mcp_server import tool

    source = _layout(tmp_path / "s.docx", [0])
    edited = _layout(tmp_path / "e.docx", [1])
    sarif = tmp_path / "report.sarif"
    baseline = tmp_path / "baseline.json"
    args = ("check", str(edited), "--against", str(source), "--no-config", "--json", "--coverage")
    result = run_cli(*args, "--sarif", str(sarif))
    mcp = tool("compare", {"source": str(source), "edited": str(edited)})["structuredContent"]
    assert result.returncode == mcp["exit_code"] == 1
    assert json.loads(result.stdout) == mcp["report"]
    entry, = mcp["report"]["files"]
    finding, = entry["findings"]
    assert (finding["code"], finding["severity"]) == ("FID021", "error")
    run, = json.loads(sarif.read_text())["runs"]
    issue, = run["results"]
    assert (issue["ruleId"], issue["level"]) == ("FID021", "error")
    rule, = [r for r in run["tool"]["driver"]["rules"] if r["id"] == "FID021"]
    assert rule["defaultConfiguration"]["level"] == "error"
    assert run_cli(*args, "--write-baseline", str(baseline)).returncode == 0
    assert all(word not in baseline.read_text() for word in ("Sam", NOTES[0], *CLAUSES))
    assert run_cli(*args, "--baseline", str(baseline)).returncode == 0
    _layout(edited, [2])
    changed = run_cli(*args, "--baseline", str(baseline))
    assert changed.returncode == 1
    new, = json.loads(changed.stdout)["files"][0]["findings"]
    assert new["code"] == "FID021" and new["extra"]["after"] == CLAUSES[2]
