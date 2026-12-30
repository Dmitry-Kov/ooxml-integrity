"""Revision markup and numeric IDs in related WordprocessingML parts."""
from __future__ import annotations

import json

import pytest

from conftest import repack, run_cli
from test_anonymize import NS, REL, package
from test_repeated_comment_markers import _text_box

from ooxml_integrity import ERROR, LoadedPackage, check, introduced, verify
from ooxml_integrity.archive import read_package
from ooxml_integrity.fix import EXIT_NOTHING, EXIT_REPAIRED, fix
from ooxml_integrity.policy import fingerprint

MAIN = "word/document.xml"
RELS = "word/_rels/document.xml.rels"
ROOTS = {"header": "hdr", "footer": "ftr", "footnotes": "footnotes", "endnotes": "endnotes"}
META = 'w:author="Writer" w:date="2020-01-01T00:00:00Z"'


def change(kind="ins", tag="t", rid="7"):
    ident = f' w:id="{rid}"' if rid is not None else ""
    return (f'<w:{kind}{ident} {META}><w:r><w:{tag}>Clause</w:{tag}></w:r>'
            f'</w:{kind}>')


def story_doc(path, *stories, body="", extra=None, more_rels=""):
    """One (relationship kind, part name, paragraphs) tuple per distinct part."""
    parts = dict(extra or {})
    rels, types, refs = [], [], []
    for i, (kind, part, content) in enumerate(stories, 1):
        root = ROOTS[kind]
        if kind.endswith("notes"):
            unit = kind[:-1]
            entries = content if isinstance(content, list) else [content]
            content = ""
            for ident, entry in enumerate(entries, 1):
                body += f'<w:p><w:r><w:{unit}Reference w:id="{ident}"/></w:r></w:p>'
                content += f'<w:{unit} w:id="{ident}">{entry}</w:{unit}>'
        else:
            variant = "first" if i > 1 else "default"
            refs.append(f'<w:{kind}Reference w:type="{variant}" r:id="r{i}"/>')
        parts[part] = f'<w:{root} {NS}>{content}</w:{root}>'
        rels.append(f'<Relationship Id="r{i}" Type="{REL}/{kind}" Target="/{part}"/>')
        types.append(f'<Override PartName="/{part}" ContentType="application/vnd.'
                     f'openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>')
    if refs:
        body += "<w:sectPr>" + "".join(refs) + "</w:sectPr>"
    return package(path, body, parts=parts, overrides="".join(types),
                   rels="".join(rels) + more_rels)


def coverage(report):
    return {item.id: item for item in report.coverage.items}


@pytest.mark.parametrize("story", ROOTS)
@pytest.mark.parametrize("kind,bad,good,code", [
    ("del", "t", "delText", "REV002"), ("ins", "delText", "t", "REV003"),
])
def test_wrong_text_element_names_its_part(tmp_path, story, kind, bad, good, code):
    part = "custom/tracked.data"

    def make(tag):
        paragraph = f"<w:p>{change(kind, tag)}</w:p>"
        return story_doc(tmp_path / "story.docx", (story, part, paragraph))

    assert check(make(good)) == []
    path = make(bad)
    for source in (path, path.read_bytes(), LoadedPackage.open(path)):
        report = verify(source)
        finding, = report.findings
        assert (finding.code, finding.severity, finding.part) == (code, ERROR, part)
        assert finding.where.endswith(f"/w:{kind}/w:r/w:{bad}")
        assert report.exit_code == 1
        assert "Clause" not in finding.message


@pytest.mark.parametrize("story", ROOTS)
def test_nested_changes_follow_the_nearest_revision(tmp_path, story):
    part = "review/side.xml"
    body = ('<w:p><w:del w:id="1">' + change() + '</w:del>'
            '<w:ins w:id="2">' + change("del", "delText", "3") + '</w:ins></w:p>')
    assert check(story_doc(tmp_path / "nested.docx", (story, part, body))) == []
    bad = body.replace("w:delText", "w:t")
    f, = check(story_doc(tmp_path / "wrong.docx", (story, part, bad)))
    assert (f.code, f.part) == ("REV002", part)


@pytest.mark.parametrize("kind", ROOTS)
def test_revision_ids_are_numeric_and_scoped_to_each_part(tmp_path, kind):
    part = "elsewhere/redlines.xml"
    paragraph = f"<w:p>{change(rid='01')}{change('del', 'delText', '+1')}</w:p>"
    doc = story_doc(tmp_path / "dup.docx", (kind, part, paragraph),
                    body=f"<w:p>{change(rid='1')}</w:p>")
    f, = check(doc)
    assert (f.code, f.severity, f.part) == ("REV001", ERROR, part)
    assert f.extra["item"] == {"id": "1"}
    assert "item" not in f.as_dict().get("extra", {})


@pytest.mark.parametrize("kind", ROOTS)
def test_missing_and_invalid_ids_stay_visible(tmp_path, kind):
    part = "other/review.xml"
    markup = change(rid=None) + change(rid="bad") + change(rid="bad")
    path = story_doc(tmp_path / "bad-id.docx", (kind, part, f"<w:p>{markup}</w:p>"))
    findings = check(path)
    assert [(f.code, f.severity, f.part) for f in findings] == [
        ("REV004", ERROR, part), ("REV004", ERROR, part), ("REV004", ERROR, part),
        ("REV001", ERROR, part),
    ]
    assert all(f.where for f in findings if f.code == "REV004")


@pytest.mark.parametrize("kind", ["footnotes", "endnotes"])
def test_two_notes_in_one_part_share_the_id_space(tmp_path, kind):
    part = "other/notes.xml"
    notes = [f"<w:p>{change()}</w:p>", f"<w:p>{change(rid='+007')}</w:p>"]
    f, = check(story_doc(tmp_path / "notes.docx", (kind, part, notes)))
    assert (f.code, f.severity, f.part) == ("REV001", ERROR, part)


def test_independent_parts_can_reuse_ids_and_unrelated_parts_are_ignored(tmp_path):
    paragraph = f"<w:p>{change()}</w:p>"
    bad = f'<w:hdr {NS}><w:p>{change("del", "t", None)}</w:p></w:hdr>'
    stories = [(kind, f"custom/{kind}.xml", paragraph) for kind in ROOTS]
    path = story_doc(tmp_path / "shared.docx", *stories, body=paragraph,
                     extra={"word/header1.xml": bad, "word/footnotes.xml": bad})
    assert check(path) == []


def test_markup_compatibility_checks_both_texts_and_only_primary_ids(tmp_path):
    part = "word/footer9.xml"
    primary = f"<w:p>{change()}</w:p>"
    backup = f'<w:p>{change(rid="07")}{change("del", "t", None)}</w:p>'
    path = story_doc(tmp_path / "boxes.docx", ("footer", part, _text_box(primary, backup)))
    f, = check(path)
    assert (f.code, f.part) == ("REV002", part)
    assert "Fallback" in f.where
    both = _text_box(primary + primary, primary)
    f, = check(story_doc(tmp_path / "choice.docx", ("footer", part, both)))
    assert (f.code, f.part) == ("REV001", part)


@pytest.mark.parametrize("kind", ROOTS)
@pytest.mark.parametrize("tag,text_tag", [("ins", "t"), ("del", "delText")])
def test_paragraph_pair_exception_stays_narrow(tmp_path, kind, tag, text_tag):
    mark = f'<w:{tag} w:id="+007" {META}/>'
    content = change(tag, text_tag)
    pair = f"<w:p><w:pPr><w:rPr>{mark}</w:rPr></w:pPr>{content}</w:p>"

    def collisions(markup):
        path = story_doc(tmp_path / "pair.docx", (kind, "custom/changes.xml", markup))
        return [f.part for f in check(path) if f.code == "REV001"]

    assert collisions(pair) == []
    for other in (pair.replace("Writer", "Other", 1), pair + f"<w:p>{content}</w:p>",
                  f"<w:tbl><w:tr><w:tc>{pair}</w:tc></w:tr></w:tbl>"):
        assert collisions(other) == ["custom/changes.xml"]


def test_deleting_a_drawing_does_not_delete_text_inside_the_box(tmp_path):
    valid = "<w:p><w:r><w:t>Label</w:t></w:r></w:p>"
    invalid = f'<w:p>{change("del", "t")}</w:p>'

    def build(choice):
        drawing = _text_box(choice, valid).removeprefix("<w:p>").removesuffix("</w:p>")
        markup = f'<w:p><w:del w:id="42" {META}>{drawing}</w:del></w:p>'
        return story_doc(tmp_path / "box.docx", ("header", "custom/top.xml", markup))

    assert check(build(valid)) == []
    f, = check(build(invalid))
    assert (f.code, f.part) == ("REV002", "custom/top.xml")
    assert "Choice" in f.where


@pytest.mark.parametrize("kind", ROOTS)
def test_coverage_distinguishes_absent_empty_checked_and_unreadable(tmp_path, kind):
    part = "other/redlines.data"
    key = "docx." + kind.removesuffix("s") + "-revisions"
    decoy = f'<w:hdr {NS}><w:p>{change("del", "t")}</w:p></w:hdr>'
    none = story_doc(tmp_path / "none.docx", extra={"word/header1.xml": decoy})
    items = coverage(verify(none))
    assert (items[key].status.value, items[key].count) == ("not-present", 0)
    assert items["docx.header-footer-semantics"].status.value == "not-present"

    empty = story_doc(tmp_path / "empty.docx", (kind, part, "<w:p/>"))
    items = coverage(verify(empty))
    assert (items[key].status.value, items[key].count) == ("checked", 0)
    if kind in ("header", "footer"):
        hf = items["docx.header-footer-semantics"]
        assert (hf.status.value, hf.count) == ("unsupported", 1)

    present = story_doc(tmp_path / "present.docx", (kind, part, f"<w:p>{change()}</w:p>"))
    items = coverage(verify(present))
    assert (items[key].status.value, items[key].count) == ("checked", 1)
    assert (items["docx.revisions"].status.value, items["docx.revisions"].count) == (
        "not-present", 0)
    broken = repack(present, tmp_path / "broken.docx", {part: b"<w:broken"})
    report = verify(broken)
    items = coverage(report)
    assert any(f.code == "XML001" and f.part == part for f in report.findings)
    assert not any(f.code in {"REV008", "INT001"} for f in report.findings)
    assert items[key].status.value == "skipped" and part in items[key].reason
    assert items["docx.revisions"].status.value == "not-present"
    if kind in ("header", "footer"):
        assert items["docx.header-footer-semantics"].status.value == "skipped"


def test_multiple_links_to_one_header_count_it_once(tmp_path):
    another = f'<Relationship Id="again" Type="{REL}/header" Target="../Aux/Top%20A.xml"/>'
    part = "aux/top A.xml"
    text = f'<w:p>{change("del", "t")}</w:p>'
    path = story_doc(tmp_path / "repeat.docx", ("header", part, text), more_rels=another)
    report = verify(path)
    hits = [f for f in report.findings if f.code.startswith("REV")]
    assert [(f.code, f.part) for f in hits] == [("REV002", part)]
    items = coverage(report)
    assert items["docx.header-footer-semantics"].count == 1
    assert items["docx.header-revisions"].count == 1


def test_multiple_links_to_one_wrong_root_report_it_once(tmp_path):
    part = "custom/top.xml"
    another = f'<Relationship Id="again" Type="{REL}/header" Target="/{part}"/>'
    path = story_doc(tmp_path / "repeat.docx", ("header", part, "<w:p/>"), more_rels=another)
    broken = repack(path, tmp_path / "bad.docx", {part: f"<w:ftr {NS}/>".encode()})
    report = verify(broken)
    finding, = [f for f in report.findings if f.severity == ERROR]
    assert (finding.code, finding.severity, finding.part) == ("REV008", ERROR, part)
    assert coverage(report)["docx.header-revisions"].status.value == "skipped"


@pytest.mark.parametrize("header_first", [True, False])
def test_ambiguous_header_id_is_reported_once_in_either_order(tmp_path, header_first):
    markup = f'<w:p>{change("del", "t")}</w:p>'
    before = story_doc(tmp_path / "before.docx", ("header", "word/top.xml", markup))
    rels = read_package(before)[RELS]
    link = (f'<Relationship Id="r1" Type="{REL}/hyperlink" TargetMode="External" '
            'Target="https://example.org"/>').encode()
    marker = b"</Relationships>" if header_first else b'<Relationship Id="r1"'
    path = repack(before, tmp_path / "ambiguous.docx", {RELS: rels.replace(marker, link + marker)})
    report = verify(path)
    finding, = report.findings
    assert (finding.code, finding.severity, finding.part) == ("REL004", ERROR, RELS)
    assert coverage(report)["docx.header-revisions"].status.value == "skipped"


def test_reused_id_in_different_headers_is_not_a_collision(tmp_path):
    p = f"<w:p>{change()}</w:p>"
    path = story_doc(tmp_path / "two.docx", ("header", "other/a.xml", p),
                     ("header", "other/b.xml", p))
    report = verify(path)
    assert not report.findings
    items = coverage(report)
    assert items["docx.header-revisions"].count == 2
    assert items["docx.header-footer-semantics"].count == 2


def test_wrong_relationship_type_and_unlinked_files_are_not_stories(tmp_path):
    fake = '<Relationship Id="link" Type="https://example.org/header" Target="header1.xml"/>'
    header = f'<w:hdr {NS}><w:p>{change("del", "t")}</w:p></w:hdr>'
    path = story_doc(tmp_path / "fake.docx", extra={"word/header1.xml": header}, more_rels=fake)
    report = verify(path)
    assert not any(f.code.startswith("REV") for f in report.findings)
    assert coverage(report)["docx.header-revisions"].status.value == "not-present"
    assert coverage(report)["docx.header-footer-semantics"].status.value == "not-present"


@pytest.mark.parametrize("defect", ["missing", "external", "wrong-root", "duplicate-id",
                                    "broken-rels", "missing-reference", "wrong-type"])
def test_unresolvable_header_cannot_look_absent_or_hide_footer(tmp_path, defect):
    part = "review/top.xml"
    path = story_doc(tmp_path / "before.docx", ("header", part, "<w:p/>"),
                     ("footer", "bottom.xml", f'<w:p>{change("del", "t")}</w:p>'))
    parts = read_package(path)
    rels = parts[RELS]
    edits = {}
    if defect == "missing":
        rels = rels.replace(b"/review/top.xml", b"/missing.xml")
    elif defect == "external":
        rels = rels.replace(b'Id="r1"', b'Id="r1" TargetMode="External"')
    elif defect == "wrong-root":
        edits[part] = f'<w:body {NS}><w:p>{change("ins", "delText")}</w:p></w:body>'.encode()
    elif defect == "duplicate-id":
        extra = f'<Relationship Id="r1" Type="{REL}/header" Target="/{part}"/>'.encode()
        rels = rels.replace(b"</Relationships>", extra + b"</Relationships>")
    elif defect == "broken-rels":
        rels = b"<broken"
    elif defect == "missing-reference":
        edits[MAIN] = parts[MAIN].replace(b'r:id="r1"', b'r:id="missing"')
    elif defect == "wrong-type":
        rels = rels.replace(b"/header\"", b"/hyperlink\"")
    report = verify(repack(path, tmp_path / "bad.docx", {RELS: rels, **edits}))
    items = coverage(report)
    assert items["docx.header-revisions"].status.value == "skipped"
    assert items["docx.header-footer-semantics"].status.value == "skipped"
    assert not any(f.code in ("INT001", "REV003") for f in report.findings)
    if defect == "broken-rels":
        assert items["docx.footer-revisions"].status.value == "skipped"
    else:
        assert items["docx.footer-revisions"].status.value == "checked"
        assert any(f.code == "REV002" and f.part == "bottom.xml" for f in report.findings)
    if defect in ("wrong-root", "external", "wrong-type"):
        assert any(f.code == "REV008" and f.severity == ERROR for f in report.findings)
    else:
        assert not any(f.code == "REV008" for f in report.findings)


def test_distinct_header_findings_stay_distinct_in_baselines_and_introduced(tmp_path):
    p = f'<w:p>{change("del", "t")}</w:p>'
    one, two = ("header", "one.xml", p), ("header", "two.xml", p)
    source = story_doc(tmp_path / "source.docx", one)
    edited = story_doc(tmp_path / "edited.docx", one, two, body=p)
    main, first, second = check(edited)
    assert main.code == first.code == second.code == "REV002"
    assert main.part == "" and main.where.startswith("/w:document/")
    assert first.where == second.where and (first.part, second.part) == ("one.xml", "two.xml")
    assert len({fingerprint("input", f) for f in (main, first, second)}) == 3
    kept, suppressed = introduced([main, first, second], source)
    assert kept == [main, second] and [f for f, _ in suppressed] == [first]


@pytest.mark.parametrize("kind", ROOTS)
@pytest.mark.parametrize("main_uses", [0, 1, 2])
def test_fix_never_renumbers_a_related_part_or_its_namesake(tmp_path, kind, main_uses):
    part = "elsewhere/redlines.data"
    inline = change()
    side = f"<w:p>{inline}{inline}{change(rid='80')}</w:p>"
    doc = story_doc(tmp_path / "input.docx", (kind, part, side),
                    body=f"<w:p>{inline * main_uses}</w:p>")
    out = tmp_path / "output.docx"
    report = fix(doc, out)
    refusal, = report.not_repaired
    assert (refusal.finding.code, refusal.finding.part) == ("REV001", part)
    assert part in refusal.reason and "main document" in refusal.reason
    if main_uses != 2:
        assert report.exit_code == EXIT_NOTHING and not out.exists()
    else:
        assert report.exit_code == EXIT_REPAIRED and report.verification.passed
        assert report.verification.changed_parts == [MAIN]
        repaired, = report.repaired
        assert repaired.finding.part == MAIN
        remaining, = check(out)
        assert remaining == refusal.finding
        parts = read_package(out)
        assert parts[part] == read_package(doc)[part]
        assert b'w:id="81"' in parts[MAIN]


def test_renamed_main_and_related_targets_use_their_own_relationships(tmp_path):
    from test_real_world_false_positives import _moved_main_part

    part = "other/edits.data"
    markup = f"<w:p>{change('del', 't')}</w:p>"
    path = story_doc(tmp_path / "before.docx", ("footer", part, markup))
    moved = _moved_main_part(path, tmp_path / "after.docx", "word/body")
    report = verify(moved)
    f, = report.findings
    assert (f.code, f.part) == ("REV002", part)
    assert coverage(report)["docx.footer-revisions"].count == 1


def test_unreadable_revisions_do_not_become_an_accepted_baseline(tmp_path):
    from ooxml_integrity.policy import make_baseline

    part = "custom/top.xml"
    before = story_doc(tmp_path / "original.docx", ("header", part, "<w:p/>"))
    path = repack(before, tmp_path / "wrong-root.docx", {part: f"<w:ftr {NS}/>".encode()})
    issue, = check(path)
    assert (issue.code, issue.part, issue.severity) == ("REV008", part, ERROR)
    assert make_baseline({"test.docx": [issue]})["findings"] == {}
    assert introduced([issue], path) == ([issue], [])


def test_failed_revision_check_skips_the_affected_coverage(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError("part unavailable")

    monkeypatch.setattr("ooxml_integrity.inspector.Inspector._check_part_revisions", fail)
    doc = story_doc(tmp_path / "check.docx", ("header", "custom/h.xml", "<w:p/>"))
    report = verify(doc)
    failure, = report.findings
    assert (failure.code, failure.severity) == ("INT001", ERROR)
    items = coverage(report)
    for item in ["docx.revisions", "docx.footnote-revisions", "docx.endnote-revisions",
                 "docx.header-revisions", "docx.footer-revisions"]:
        assert items[item].status.value == "skipped" and "INT001" in items[item].reason


def test_cli_and_mcp_report_the_same_story_and_refuse_unsafe_repair(tmp_path):
    from test_mcp_server import tool

    part = "review/top.xml"
    markup = f"<w:p>{change()}{change()}</w:p>"
    path = story_doc(tmp_path / "header.docx", ("header", part, markup))
    cli = run_cli("check", "--no-config", "--json", "--coverage", str(path))
    assert cli.returncode == 1
    entry, = json.loads(cli.stdout)["files"]
    finding, = entry["findings"]
    assert (finding["code"], finding["severity"], finding["part"]) == ("REV001", "error", part)
    items = {c["id"]: c for c in entry["coverage"]["items"]}
    assert items["docx.header-revisions"]["count"] == 2
    out = tmp_path / "out.docx"
    result = run_cli("fix", str(path), "-o", str(out), "--json")
    assert result.returncode == EXIT_NOTHING and not out.exists()
    server = tool("fix", {"path": str(path), "output": str(out)})["structuredContent"]
    assert server["exit_code"] == EXIT_NOTHING and not out.exists()
    assert json.loads(result.stdout)["not_repaired"] == server["report"]["not_repaired"]


@pytest.mark.parametrize("kind", ROOTS)
@pytest.mark.parametrize("side", ["moveFrom", "moveTo"])
def test_inline_move_ids_share_the_part_scope_with_insertions(tmp_path, kind, side):
    from test_revision_integrity import SOURCE, TARGET

    part = "review/tracked.xml"
    rid = "9" if side == "moveFrom" else "6"
    moves = SOURCE + TARGET

    def ids(markup):
        doc = story_doc(tmp_path / "moves.docx", (kind, part, f"<w:p>{markup}</w:p>"))
        return [(f.code, f.part) for f in check(doc)]

    assert ids(moves) == []
    assert ids(moves + change(rid=rid)) == [("REV001", part)]
    assert ids(moves.replace(f'w:id="{rid}"', 'w:id="bad"')) == [("REV004", part)]


def test_a_broken_header_does_not_hide_a_sibling_or_let_its_ids_collide(tmp_path):
    p = f'<w:p>{change("del", "t")}</w:p>'
    path = story_doc(tmp_path / "two.docx", ("header", "bad.xml", p),
                     ("header", "readable.xml", p))
    broken = repack(path, tmp_path / "broken.docx", {"bad.xml": b"<unreadable"})
    report = verify(broken)
    assert [(f.code, f.part) for f in report.findings] == [
        ("XML001", "bad.xml"), ("REV002", "readable.xml")]
    assert coverage(report)["docx.header-revisions"].status.value == "skipped"


def test_related_note_part_cannot_be_substituted_when_ambiguous(tmp_path):
    part = "footnotes.xml"
    more = f'<Relationship Id="extra" Type="{REL}/footnotes" Target="/{part}"/>'
    paragraph = f'<w:p>{change("del", "t")}</w:p>'
    path = story_doc(tmp_path / "a.docx", ("footnotes", part, paragraph), more_rels=more)
    report = verify(path)
    assert [f.code for f in report.findings] == ["FTN003"]
    assert coverage(report)["docx.footnote-revisions"].status.value == "skipped"
