"""Review risks visible in a single Transitional Word package."""
from __future__ import annotations

import json

import pytest

from conftest import ROOT, needs_evidence, run_cli
from test_anonymize import NS, REL, package
from test_repeated_comment_markers import _text_box
from ooxml_integrity import (
    ERROR, WARN, CoverageStatus, check, coverage_for, introduced, verify,
)
from ooxml_integrity.fix import EXIT_NOTHING, fix
from ooxml_integrity.policy import fingerprint
from ooxml_integrity.sarif import RULE_METADATA

MAIN = "word/document.xml"
FILES = ROOT / "examples/docx-redlines-320"
CODES = {"TXT003", "REV005", "REV006", "REV007"}


def findings(path):
    result = check(path)
    assert not any(f.code == "INT001" for f in result)
    return [f for f in result if f.code in CODES]


def deleted(text, *, space="", parent="", ident="11"):
    return (f'<w:del w:id="{ident}" w:author="Writer"{parent}><w:r>'
            f'<w:delText{space}>{text}</w:delText></w:r></w:del>')


def start(side="moveFrom", ident="8", name="privatemove"):
    return f'<w:{side}RangeStart w:id="{ident}" w:name="{name}" w:author="Writer"/>'


def end(side="moveFrom", ident="8"):
    return f'<w:{side}RangeEnd w:id="{ident}"/>'


def run(side="moveFrom", ident="9"):
    return (f'<w:{side} w:id="{ident}" w:author="Writer"><w:r><w:t>Clause</w:t></w:r>'
            f'</w:{side}>')


SOURCE = start() + run() + end()
TARGET = start("moveTo", "5") + run("moveTo", "6") + end("moveTo", "5")
KEEP = ' xml:space="preserve"'
RESET = ' xml:space="default"'


@pytest.mark.parametrize("text", [
    " old", "old ", "  ", "&#x9;", "&#xD;old", "old&#xA;", "old<!--note--> ",
    "<?split here?> old", "<![CDATA[old ]]>",
])
def test_unprotected_deletion_warns_at_the_text_without_quoting_it(tmp_path, text):
    body = f'<w:p><w:ins w:id="10" w:author="First">{deleted(text)}</w:ins></w:p>'
    path = package(tmp_path / "nested.docx", body)
    f, = check(path)
    assert (f.code, f.severity, f.part) == ("TXT003", WARN, MAIN)
    assert f.where.endswith("/w:ins/w:del/w:r/w:delText")
    assert 'xml:space="preserve"' in f.message and "reject" in f.message
    assert "old" not in f.message and "Writer" not in f.message
    assert check(package(tmp_path / "safe.docx", body.replace("<w:p>", f"<w:p{KEEP}>"))) == []


@pytest.mark.parametrize("text", [
    "", "old", "two words", "\u00a0old\u00a0", "\u2003old", "one <!--x-->two",
    "one<?split x?> two", "<!-- space -->", "old<!-- -->",
])
def test_only_xml_whitespace_at_outer_edges(tmp_path, text):
    assert check(package(tmp_path / "plain.docx", f"<w:p>{deleted(text)}</w:p>")) == []


def test_nearest_space_declaration_wins_and_ordinary_text_keeps_its_rule(tmp_path):
    body = (f'<w:p{KEEP}>{deleted("one ", space=RESET)}'
            f'{deleted("two ", parent=RESET, space=KEEP, ident="12")}'
            f'{deleted("three ", ident="13")}</w:p>'
            '<w:p><w:r><w:t>four </w:t></w:r></w:p>')
    result = check(package(tmp_path / "spaces.docx", body))
    assert sorted(f.code for f in result) == ["TXT001", "TXT003"]
    assert "/w:p[1]/w:del[1]/" in next(f.where for f in result if f.code == "TXT003")


def test_moved_deletion_and_large_shared_ids(tmp_path):
    source = SOURCE.replace("<w:t>Clause</w:t>", "<w:delText>clause </w:delText>")
    path = package(tmp_path / "move.docx", f"<w:p>{source}{TARGET}</w:p>")
    f, = check(path)
    assert f.code == "TXT003" and "/w:moveFrom/" in f.where
    runs = "<w:r><w:delText> </w:delText></w:r>" * 50
    body = f'<w:p><w:del w:id="{"1" * 6000}">{runs}</w:del></w:p>'
    hits = check(package(tmp_path / "large.docx", body))
    assert len(hits) == 50 and all(len(f.message) < 200 for f in hits)
    assert hits[-1].where.endswith("/w:r[50]/w:delText")


def test_moves_can_start_in_a_paragraph_and_end_in_the_body(tmp_path):
    # Destination before source. Independent signed range, mark and run IDs.
    body = ('<w:p><w:pPr><w:rPr><w:moveTo w:id="4"/></w:rPr></w:pPr>'
            + TARGET.replace(end("moveTo", "5"), "") + '</w:p>' + end("moveTo", "+005")
            + '<w:p><w:pPr><w:rPr><w:moveFrom w:id="7"/></w:rPr></w:pPr>'
            + start(ident="-08") + run() + '</w:p><w:p>' + run(ident="10")
            + '</w:p>' + end(ident=" -8 "))
    assert check(package(tmp_path / "complete.docx", body)) == []


@pytest.mark.parametrize("side, count", [
    (start() + run(), 1), (run() + end(), 1), (end() + run() + start(), 1),
    (SOURCE + end(ident="+08"), 1), (start(ident="008") + SOURCE, 1),
    (start() + run() + end(ident="5"), 2), (start(ident="bad") + end(), 2),
    (start().replace(' w:id="8"', "") + end(ident=""), 2),
    (start(ident="٨") + end(ident="٨"), 2),
])
def test_boundary_ids_are_unique_ordered_decimal_and_directional(tmp_path, side, count):
    path = package(tmp_path / "ends.docx", f"<w:p>{TARGET}{side}</w:p>")
    found = findings(path)
    damaged = [f for f in found if f.code == "REV005"]
    assert len(damaged) == count
    assert all(f.part == MAIN and f.severity == ERROR and "Range" in f.where for f in damaged)
    assert not any(f.code == "REV007" for f in found)


def test_only_range_boundaries_share_ids_and_extreme_decimal_padding_is_safe(tmp_path):
    side = start(ident="+" + "0" * 6000 + "5") + run() + end(ident="5")
    assert check(package(tmp_path / "ids.docx", f"<w:p>{side}{TARGET}</w:p>")) == []


@pytest.mark.parametrize("body, count", [
    (SOURCE, 1), (TARGET, 1), (SOURCE + TARGET.replace("privatemove", "other"), 2),
    (SOURCE + TARGET.replace(' w:name="privatemove"', ""), 2),
    (SOURCE + TARGET.replace("privatemove", " "), 2),
    (SOURCE + TARGET + start(ident="20") + end(ident="20"), 1),
])
def test_same_name_must_link_one_source_to_one_destination(tmp_path, body, count):
    found = findings(package(tmp_path / "names.docx", f"<w:p>{body}</w:p>"))
    assert [f.code for f in found] == ["REV006"] * count
    for f in found:
        assert "w:name" in f.message and f.severity == ERROR
        assert "privatemove" not in json.dumps(f.as_dict()) + fingerprint("file", f)


def test_ranges_cannot_be_inferred_from_the_number_or_order_of_runs(tmp_path):
    path = package(tmp_path / "no-ranges.docx", f'<w:p>{run()}{run("moveTo", "6")}</w:p>')
    assert [f.code for f in check(path)] == ["REV007", "REV007"]
    outside = TARGET + start() + end() + run()
    extra = start(ident="50", name="other") + SOURCE + end(ident="50")
    other = start("moveTo", "60", "other") + end("moveTo", "60")
    for body in (outside, extra + TARGET + other):
        f, = check(package(tmp_path / "runs.docx", f"<w:p>{body}</w:p>"))
        assert (f.code, f.severity) == ("REV007", ERROR)
        assert f.where.endswith("/w:moveFrom")


def test_broken_range_does_not_mask_an_independent_orphan_run(tmp_path):
    # Missing end can account for the trailing runs, never the preceding one.
    broken = TARGET + start() + run() + run(ident="10")
    source = package(tmp_path / "source.docx", f"<w:p>{broken}</w:p>")
    changed = package(tmp_path / "edited.docx", f'<w:p>{run(ident="11")}{broken}</w:p>')
    kept, inherited = introduced(check(changed), source)
    assert [f.code for f in kept] == ["REV007"]
    assert [f.code for f, _ in inherited] == ["REV005"]
    # With a missing start, the uncertainty is on the other side of the end.
    body = TARGET + run() + end() + run(ident="10")
    found = findings(package(tmp_path / "no-start.docx", f"<w:p>{body}</w:p>"))
    orphan, = [f for f in found if f.code == "REV007"]
    assert orphan.where.endswith("/w:moveFrom[2]")


def test_boundary_must_not_cut_through_a_move_wrapper(tmp_path):
    moved = run().replace("</w:moveFrom>", end() + "<w:r><w:t>outside</w:t></w:r></w:moveFrom>")
    path = package(tmp_path / "split.docx", f"<w:p>{TARGET}{start()}{moved}</w:p>")
    f, = check(path)
    assert f.code == "REV007" and f.where.endswith("/w:moveFrom")


def test_alternate_content_does_not_double_count_or_supply_a_missing_side(tmp_path):
    one = f'<w:p>{TARGET}{deleted("exposed ")}</w:p>'
    fallback = f'<w:p>{SOURCE}{deleted("other ")}</w:p>'
    path = package(tmp_path / "box.docx", _text_box(one, fallback))
    found = findings(path)
    assert [f.code for f in found] == ["REV006", "TXT003"]
    assert all("mc:Choice" in f.where for f in found)
    items = {c.id: c for c in coverage_for(path, found).items}
    assert items["docx.move-ranges"].count == 3
    assert items["docx.deleted-whitespace"].count == 1
    assert items["docx.text-whitespace"].count == 2
    path = package(tmp_path / "separate.docx", _text_box(one, one) + fallback)
    assert [f.code for f in findings(path)] == ["REV006"] * 2 + ["TXT003"] * 2


@pytest.mark.parametrize("kind,root", [
    ("header", "hdr"), ("footer", "ftr"), ("footnotes", "footnotes"), ("endnotes", "endnotes"),
])
def test_related_stories_are_resolved_and_do_not_lend_boundaries(tmp_path, kind, root):
    part = "other/edits.data"
    inner = f'<w:p>{SOURCE}{deleted("word ")}</w:p>'
    if kind.endswith("notes"):
        unit = kind[:-1]
        inner = (f'<w:{unit} w:id="1">{inner}</w:{unit}>'
                 f'<w:{unit} w:id="2"><w:p>{TARGET}</w:p></w:{unit}>')
    content = f"<w:{root} {NS}>{inner}</w:{root}>"
    path = package(tmp_path / "stories.docx", f"<w:p>{TARGET}</w:p>",
                   parts={part: content, "word/header7.xml": content},
                   rels=f'<Relationship Id="rId2" Type="{REL}/{kind}" Target="/{part}"/>',
                   overrides=f'<Override PartName="/{part}" ContentType="application/vnd.'
                   f'openxmlformats-officedocument.wordprocessingml.{kind}+xml"/>')
    hits = [(f.code, f.part) for f in findings(path)]
    assert hits == ([("REV006", MAIN), ("REV006", part)]
                    + ([("REV006", part)] if kind.endswith("notes") else [])
                    + [("TXT003", part)])


def test_invalid_related_part_does_not_crash_coverage(tmp_path):
    def build(xml):
        return package(tmp_path / "bad.docx", "", parts={"word/header1.xml": xml},
                       rels=f'<Relationship Id="rId2" Type="{REL}/header" Target="header1.xml"/>')

    report = verify(build(f'<w:moveTo {NS} w:id="5"/>'))
    assert "REV007" in {f.code for f in report.findings}
    path = build("<broken>")
    items = {c.id: c for c in coverage_for(path, check(path)).items}
    assert items["docx.deleted-whitespace"].status == CoverageStatus.SKIPPED
    assert items["docx.move-ranges"].status == CoverageStatus.SKIPPED
    assert any(f.code == "XML001" and f.severity == ERROR for f in check(path))


@pytest.mark.parametrize("helper,surface", [
    ("move_findings", "docx.move-ranges"),
    ("deleted_whitespace", "docx.deleted-whitespace"),
])
def test_incomplete_check_fails_closed(tmp_path, monkeypatch, helper, surface):
    def fail(*args):
        raise ValueError("cannot inspect the story")

    monkeypatch.setattr("ooxml_integrity.inspector." + helper, fail)
    path = package(tmp_path / "safe.docx", f"<w:p>{TARGET}{SOURCE}</w:p>")
    issue, = check(path)
    assert (issue.code, issue.severity) == ("INT001", ERROR)
    item = next(i for i in coverage_for(path, [issue]).items if i.id == surface)
    assert item.status == CoverageStatus.SKIPPED


def test_cli_gates_sarif_inheritance_baseline_and_fix(tmp_path):
    path = package(tmp_path / "single.docx", f'<w:p>{deleted("secret ")}</w:p>')
    assert run_cli("check", str(path)).returncode == 0
    assert run_cli("check", str(path), "--fail-on", "warn").returncode == 1
    changed = package(tmp_path / "changed.docx", f'<w:p>{TARGET}{deleted("secret ")}</w:p>')
    kept, inherited = introduced(check(changed), path)
    assert [f.code for f in kept] == ["REV006"]
    assert [f.code for f, _ in inherited] == ["TXT003"]
    sarif = tmp_path / "report.sarif"
    result = run_cli("check", str(changed), "--json", "--sarif", str(sarif))
    assert result.returncode == 1
    raw = sarif.read_text(encoding="utf-8")
    assert "secret" not in raw + result.stdout and "privatemove" not in raw + result.stdout
    assert [(r["ruleId"], r["level"]) for r in json.loads(raw)["runs"][0]["results"]] == [
        ("REV006", "error"), ("TXT003", "warning"),
    ]
    assert all(RULE_METADATA[c][0] == (WARN if c == "TXT003" else ERROR) for c in CODES)
    output = tmp_path / "repaired.docx"
    report = fix(changed, output)
    assert report.exit_code == EXIT_NOTHING and not output.exists()
    assert {f.finding.code for f in report.not_repaired} == {"REV006", "TXT003"}


@needs_evidence
@pytest.mark.parametrize("name,codes", [
    ("inputs/word-body", []), ("inputs/move-target", []), ("controls/pay-space", []),
    ("api-3.2.0/pay-comment", ["TXT003"]), ("api-3.2.0/word-body", ["TXT003"]),
    ("cli-17.2.0/word-body", ["REV005", "REV005", "TXT003"]),
    ("controls/word-ends", ["TXT003"]), ("controls/word-space", []),
    ("api-3.2.0/move-edit", ["REV006"]), ("api-3.2.0/move-spacer-edit", []),
    ("api-3.2.0/heading", ["REV006", "TXT003"]), ("word/heading-resave", ["REV006"]),
    ("word/word-320-resave", []),
])
def test_examples_opened_in_word(name, codes):
    assert [f.code for f in findings(FILES / (name + ".docx"))] == codes
