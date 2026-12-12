"""Decimal IDs must denote the same review item across check, compare and fix."""
from __future__ import annotations

import pytest

from conftest import read_part
from test_anonymize import NS, REL, package
from test_repeated_comment_markers import _text_box

from ooxml_integrity import ERROR, check, compare, coverage_for, introduced
from ooxml_integrity.comments import W
from ooxml_integrity.fix import EXIT_NOTHING, EXIT_REPAIRED, fix
from ooxml_integrity.xmlutil import fromstring


DOC = "word/document.xml"
COMMENTS = "word/comments.xml"
CT = "application/vnd.openxmlformats-officedocument.wordprocessingml."
META = 'w:author="Reviewer" w:date="2026-09-20T12:00:10Z"'


def _attr(value):
    return '' if value is None else f' w:id="{value}"'


def _ins(value):
    return f'<w:p><w:ins{_attr(value)} {META}><w:r><w:t>Edit</w:t></w:r></w:ins></w:p>'


def _anchor(start, end, ref, text="Clause"):
    return (f'<w:p><w:commentRangeStart{_attr(start)}/><w:r><w:t>{text}</w:t></w:r>'
            f'<w:commentRangeEnd{_attr(end)}/><w:r><w:commentReference{_attr(ref)}/></w:r></w:p>')


def _comment(value, para, author):
    return (f'<w:comment{_attr(value)} w:author="{author}"><w:p w14:paraId="{para}">'
            f'<w:r><w:t>{author}</w:t></w:r></w:p></w:comment>')


def _doc(path, body, definitions, *, parent=None, part=COMMENTS):
    parts = {part: (f'<w:comments {NS} xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
                    f'{definitions}</w:comments>')}
    rels = f'<Relationship Type="{REL}/comments" Target="/{part}" Id="rId2"/>'
    overrides = f'<Override PartName="/{part}" ContentType="{CT}comments+xml"/>'
    if parent:
        parts["word/commentsExtended.xml"] = (
            f'<w15:commentsEx {NS}><w15:commentEx w15:paraId="{parent}"/>'
            f'<w15:commentEx w15:paraId="33333333" w15:paraIdParent="{parent}"/></w15:commentsEx>')
        rels += ('<Relationship Type="http://schemas.microsoft.com/office/2011/relationships/'
                 'commentsExtended" Target="commentsExtended.xml" Id="rId3"/>')
        overrides += (f'<Override PartName="/word/commentsExtended.xml" '
                      f'ContentType="{CT}commentsExtended+xml"/>')
    return package(path, body, parts=parts, rels=rels, overrides=overrides)


def _ids(path, tag):
    root = fromstring(read_part(path, DOC).encode())
    return [el.get(W + "id") for el in root.iter(W + tag)]


@pytest.mark.parametrize("value,alias", [("1", " +001 "), ("0", "-0"), ("-7", "-0007")])
def test_aliases_match_and_repeated_markers_are_counted(tmp_path, value, alias):
    definition = _comment(value, "11111111", "Alpha")
    body = _anchor(alias, value, alias)
    assert check(_doc(tmp_path / "ok.docx", body, definition)) == []
    repeated = _doc(tmp_path / "twice.docx", body + _anchor(value, value, value), definition)
    [finding] = check(repeated)
    assert (finding.code, finding.severity, finding.extra["item"]) == ("CMT007", ERROR, {"id": value})


@pytest.mark.parametrize("value", [None, "", "invalid", "\u00a01", "١"])
def test_invalid_ids_do_not_match_even_when_identical(tmp_path, value):
    src = _doc(tmp_path / "invalid.docx", _anchor(value, value, value) + _ins(value),
               _comment(value, "11111111", "Alpha"))
    findings = check(src)
    assert sorted(f.code for f in findings) == ["CMT009"] * 4 + ["REV004"]
    assert all(f.severity == ERROR for f in findings)
    assert {f.part for f in findings} == {DOC, COMMENTS}
    output = tmp_path / "out.docx"
    assert fix(src, output).exit_code == EXIT_NOTHING
    assert not output.exists()


def test_repeated_invalid_revisions_cannot_be_renumbered(tmp_path):
    src = package(tmp_path / "invalid.docx", _ins("bad") * 2)
    assert sorted(f.code for f in check(src)) == ["REV001", "REV004", "REV004"]
    output = tmp_path / "out.docx"
    assert fix(src, output).exit_code == EXIT_NOTHING
    assert not output.exists()


def test_numeric_aliases_keep_the_same_inherited_finding(tmp_path):
    source = _doc(tmp_path / "a.docx", "<w:p/>", _comment("1", "11111111", "Alpha"))
    edited = _doc(tmp_path / "b.docx", "<w:p/>", _comment(" +01 ", "11111111", "Alpha"))
    new, inherited = introduced(check(edited), source)
    assert not new and [f.code for f, _ in inherited] == ["CMT005"]


def test_swap_with_noncanonical_markers_is_visible_only_when_compared(tmp_path):
    definitions = _comment("1", "11111111", "Alpha") + _comment("2", "22222222", "Beta")
    src = _doc(tmp_path / "a.docx", _anchor("1", "1", "1") + _anchor("2", "2", "2", "Fee"),
               definitions)
    dst = _doc(tmp_path / "b.docx", _anchor("+2", "02", "2") + _anchor("1", "01", "+1", "Fee"),
               definitions)
    assert check(src) == check(dst) == []
    assert [f.code for f in compare(src, dst)] == ["FID017"]


@pytest.mark.parametrize("duplicate", ["1", "+01"])
def test_ambiguous_parent_fails_even_when_para_id_selects_one_definition(tmp_path, duplicate):
    definitions = (_comment("1", "11111111", "Alpha") + _comment(duplicate, "22222222", "Beta")
                   + _comment("2", "33333333", "Reply"))
    src = _doc(tmp_path / "a.docx", _anchor("1", "1", "1"), definitions, parent="22222222")
    assert sorted((f.code, f.part, f.severity) for f in check(src)) == [
        ("CMT005", COMMENTS, ERROR), ("CMT008", COMMENTS, ERROR)]
    out = tmp_path / "fixed.docx"
    report = fix(src, out)
    assert report.exit_code == EXIT_NOTHING and not out.exists()
    [refusal] = [r for r in report.not_repaired if r.repair == "anchor-replies"]
    assert "defined more than once" in refusal.reason


def test_numeric_aliases_survive_reply_recheck(tmp_path):
    definitions = _comment("1", "11111111", "Alpha") + _comment("+002", "33333333", "Reply")
    src = _doc(tmp_path / "a.docx", _anchor("01", "+1", "1"), definitions, parent="11111111")
    assert [f.code for f in check(src)] == ["CMT005"]
    out = tmp_path / "fixed.docx"
    report = fix(src, out)
    assert report.exit_code == EXIT_REPAIRED and report.verification.passed
    assert check(out) == []
    assert _ids(out, "commentRangeStart") == ["01", "2"]
    assert read_part(src, COMMENTS) == read_part(out, COMMENTS)


@pytest.mark.parametrize("first,second", [("1", "1"), ("+01", " 1 "), ("-0", "00")])
def test_renumber_skips_occupied_positive_ids_and_preserves_first_spelling(tmp_path, first, second):
    src = package(tmp_path / "a.docx", _ins(first) + _ins(second) + _ins("+2"))
    [collision] = check(src)
    assert (collision.code, collision.severity) == ("REV001", ERROR)
    out = tmp_path / "fixed.docx"
    assert fix(src, out).exit_code == EXIT_REPAIRED
    assert _ids(out, "ins") == [first, "3", "+2"]
    assert check(out) == [] and compare(src, out) == []


def test_renumber_reserves_ids_in_renamed_comments_part(tmp_path):
    src = _doc(tmp_path / "a.docx", _anchor("19", "19", "19") + _ins("1") * 2,
               _comment("19", "11111111", "Alpha") + _comment("+99", "22222222", "Beta"),
               part="word/review.data")
    out = tmp_path / "fixed.docx"
    assert fix(src, out).exit_code == EXIT_REPAIRED
    assert _ids(out, "ins") == ["1", "100"]


def test_whole_paragraph_pair_is_not_split_on_aliases(tmp_path):
    body = (f'<w:p><w:pPr><w:rPr><w:ins w:id="+007" {META}/></w:rPr></w:pPr>'
            f'<w:ins w:id="7" {META}><w:r><w:t>Paragraph</w:t></w:r></w:ins></w:p>')
    assert check(package(tmp_path / "pair.docx", body)) == []
    src = package(tmp_path / "three.docx", body + _ins("07"))
    assert [f.code for f in check(src)] == ["REV001"]
    assert fix(src, tmp_path / "out.docx").exit_code == EXIT_NOTHING


@pytest.mark.parametrize("fallback", ["1", "01"])
def test_text_box_fallback_is_not_a_second_revision(tmp_path, fallback):
    box = _text_box(_ins("1"), _ins(fallback))
    single = package(tmp_path / "box.docx", box)
    assert check(single) == []
    coverage = next(c for c in coverage_for(single, []).items if c.id == "docx.revisions")
    assert coverage.count == 2 and "primary" in coverage.reason
    src = package(tmp_path / "two.docx", box + _ins("1"))
    assert [f.code for f in check(src)] == ["REV001"]
    out = tmp_path / "fixed.docx"
    assert fix(src, out).exit_code == EXIT_NOTHING and not out.exists()


def test_ambiguous_parent_does_not_prevent_an_independent_repair(tmp_path):
    definitions = (_comment("1", "11111111", "Alpha") + _comment("01", "22222222", "Beta")
                   + _comment("2", "33333333", "Reply"))
    src = _doc(tmp_path / "a.docx", _anchor("1", "1", "1") + _ins("1") * 2,
               definitions, parent="22222222")
    out = tmp_path / "fixed.docx"
    report = fix(src, out)
    assert report.exit_code == EXIT_REPAIRED and report.verification.passed
    assert [r.repair for r in report.repaired] == ["renumber-revisions"]
    assert _ids(out, "commentReference") == ["1"]
    assert sorted(f.code for f in check(out)) == ["CMT005", "CMT008"]


def test_decimal_ids_do_not_depend_on_python_integer_string_limits(tmp_path):
    large = "9" * 4400
    src = package(tmp_path / "a.docx", _ins("3") + _ins("003") + _ins(large))
    out = tmp_path / "fixed.docx"
    assert fix(src, out).exit_code == EXIT_REPAIRED
    assert _ids(out, "ins") == ["3", "1" + "0" * len(large), large]
    assert check(out) == []
