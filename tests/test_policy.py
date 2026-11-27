"""Config, suppressions, baseline and SARIF.

This is the layer that decides what a project *hears*, so the tests are mostly
about the failure modes of suppression rather than about happy paths: a
suppression that hides more than it was asked to, or a baseline that goes stale
and masks something new, is worse than no suppression at all.
"""
from __future__ import annotations

import errno
import json
import os
import types
import unicodedata
from pathlib import Path

import pytest
from conftest import names_in, one_name, read_part, repack, run_cli

from ooxml_integrity import ERROR, INFO, WARN, Finding, Severity
from ooxml_integrity.policy import (
    ConfigError, Ignore, Policy, apply_baseline, fingerprint, make_baseline,
    read_baseline,
)
from ooxml_integrity.sarif import build as build_sarif

DOC = "word/document.xml"


def F(code="PPT006", sev=WARN, where="slide3/A"):
    return Finding(code, sev, f"{code} happened", where=where)


# ------------------------------------------------------------------- config
def write_cfg(tmp_path, body, name=".ooxml-integrity.toml"):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


def test_defaults_when_there_is_no_config(tmp_path):
    pol = Policy.load(start=tmp_path)
    assert pol.fail_on is Severity.ERROR
    assert pol.severity == {} and pol.ignores == []


def test_a_named_config_that_does_not_exist_is_an_error(tmp_path):
    """Falling back to defaults here would let a project think a rule is off."""
    with pytest.raises(ConfigError, match="not found"):
        Policy.load(tmp_path / "nope.toml")


def test_unknown_keys_are_refused(tmp_path):
    cfg = write_cfg(tmp_path, 'fail-on = "warn"\nfailon = "error"\n')
    with pytest.raises(ConfigError, match="unknown key"):
        Policy.load(cfg)


def test_severity_can_be_lowered_raised_or_turned_off(tmp_path):
    cfg = write_cfg(tmp_path, """
        [severity]
        PPT006 = "info"
        FID002 = "error"
        TXT001 = "off"
    """)
    pol = Policy.load(cfg)
    kept, dropped = pol.apply("deck.pptx", [
        F("PPT006", WARN), F("FID002", INFO), F("TXT001", INFO), F("CMT005", ERROR),
    ])
    got = {f.code: f.severity for f in kept}
    assert got == {"PPT006": Severity.INFO, "FID002": Severity.ERROR,
                   "CMT005": Severity.ERROR}
    assert [f.code for f, _ in dropped] == ["TXT001"]
    assert "off" in dropped[0][1]


def test_an_ignore_without_a_reason_is_refused(tmp_path):
    cfg = write_cfg(tmp_path, """
        [[ignore]]
        code = "PPT006"
        path = "decks/**"
    """)
    with pytest.raises(ConfigError, match="no 'reason'"):
        Policy.load(cfg)


def test_ignores_are_scoped_to_their_path(tmp_path):
    cfg = write_cfg(tmp_path, """
        [[ignore]]
        code = "PPT006"
        path = "decks/marketing/**"
        reason = "shapes overlap by design in these"
    """)
    pol = Policy.load(cfg)

    kept, dropped = pol.apply("decks/marketing/q3.pptx", [F("PPT006")])
    assert kept == [] and "by design" in dropped[0][1]

    kept, dropped = pol.apply("decks/legal/q3.pptx", [F("PPT006")])
    assert len(kept) == 1 and dropped == [], (
        "an ignore scoped to one directory must not cover another"
    )


@pytest.mark.parametrize("pattern,path,covered", [
    ("**", "a/b/c.pptx", True),
    ("decks/*.pptx", "decks/a.pptx", True),
    # the case fnmatch alone gets wrong: * must not cross a separator
    ("decks/*.pptx", "decks/sub/a.pptx", False),
    ("decks/**/*.pptx", "decks/sub/a.pptx", True),
    ("decks/", "decks/sub/a.pptx", True),
    ("out/*.docx", "decks/a.docx", False),
    # `**` is a whole segment matching any number of segments, including none;
    # every other segment matches exactly one. 0.8.0 matched the trailing `*`
    # across the separator.
    ("out/**/accepted/*.docx", "out/a/accepted/nested/file.docx", False),
    ("out/**/accepted/*.docx", "out/accepted/file.docx", True),
    ("out/**/accepted/*.docx", "out/a/b/accepted/file.docx", True),
    ("out/**/accepted/*.docx", "out/a/rejected/file.docx", False),
    ("**/x.docx", "x.docx", True),
    ("**/x.docx", "a/b/x.docx", True),
    ("**/x.docx", "a/bx.docx", False),
    ("a/**", "a/b/c.docx", True),
    ("a/**", "a", False),
    ("a/**", "b/a/c.docx", False),
    ("a/**/b/*.docx", "a/b/x.docx", True),
    ("a/**/b/*.docx", "a/1/2/b/x.docx", True),
    ("a/**/b/*.docx", "a/b/c/x.docx", False),
    ("a/**/b/*.docx", "a/1/b/c/x.docx", False),
    # `**` inside a segment is `*`, as in a shell
    ("**.docx", "x.docx", True),
    ("**.docx", "a/x.docx", False),
    ("**", "x.docx", True),
    ("*", "a/b/c.pptx", True),
    ("out/", "out/a.docx", True),
    ("out/", "out", False),
    ("out/", "outer/a.docx", False),
    ("out/a?.docx", "out/ab.docx", True),
    ("out/[ab].docx", "out/c.docx", False),
    # a leading "./" or "/" anchors nothing, a leading dot is part of the name
    ("./out/*.docx", "out/a.docx", True),
    ("out/*.docx", "./out/a.docx", True),
    ("hidden/*.docx", ".hidden/a.docx", False),
    # Windows separators, in the path or in the pattern
    ("out/**/accepted/*.docx", "out\\a\\accepted\\file.docx", True),
    ("out/**/accepted/*.docx", "out\\a\\accepted\\nested\\file.docx", False),
    ("out\\**\\accepted\\*.docx", "out/a/accepted/file.docx", True),
    ("out\\", "out/a/b.docx", True),
])
def test_path_matching_uses_shell_semantics(pattern, path, covered):
    assert Ignore("X", pattern, "r").covers("X", path) is covered


def test_an_expectation_applies_only_where_its_path_matches():
    from ooxml_integrity import Expectation, expect
    wanted = Expectation("FID001", {"tag": "ins"}, reason="r", path="out/**/accepted/*.docx")
    kept, _ = expect([], [wanted], "out/a/accepted/file.docx")
    assert [f.code for f in kept] == ["EXP001"]
    kept, _ = expect([], [wanted], "out/a/accepted/nested/file.docx")
    assert kept == []


def test_pyproject_section_is_read(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\n\n[tool.ooxml-integrity]\nfail-on = "warn"\n',
        encoding="utf-8")
    assert Policy.load(start=tmp_path).fail_on is Severity.WARN


def test_pyproject_without_our_section_is_not_treated_as_config(tmp_path):
    """Almost every Python repo has a pyproject; most say nothing about us."""
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\n', encoding="utf-8")
    pol = Policy.load(start=tmp_path)
    assert pol.source == "" and pol.fail_on is Severity.ERROR


def test_a_standalone_config_wins_over_pyproject(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ooxml-integrity]\nfail-on = "info"\n', encoding="utf-8")
    write_cfg(tmp_path, 'fail-on = "warn"\n')
    assert Policy.load(start=tmp_path).fail_on is Severity.WARN


# ----------------------------------------------------------------- baseline
def test_baseline_hides_the_recorded_finding_and_nothing_else():
    recorded = [F("CMT005", ERROR, "comment id=1")]
    base = make_baseline({"a.docx": recorded})
    allowance = {k: v for k, v in base["findings"].items()}

    kept, dropped = apply_baseline(
        "a.docx", [F("CMT005", ERROR, "comment id=1"),
                   F("CMT005", ERROR, "comment id=2")], allowance)
    assert [f.where for f in kept] == ["comment id=2"], (
        "a different location is a different finding and must survive"
    )
    assert len(dropped) == 1


def test_baseline_counts_rather_than_sets():
    """Two of the same finding where one was recorded: the second is new."""
    base = make_baseline({"a.pptx": [F()]})
    allowance = dict(base["findings"])
    kept, dropped = apply_baseline("a.pptx", [F(), F()], allowance)
    assert len(kept) == 1 and len(dropped) == 1


def test_fingerprint_ignores_the_message():
    """Messages carry measurements; a baseline keyed on those goes stale."""
    a = Finding("PPT001", ERROR, "text needs 118pt in a 48pt box", "slide1/A")
    b = Finding("PPT001", ERROR, "text needs 121pt in a 48pt box", "slide1/A")
    assert fingerprint("d.pptx", a) == fingerprint("d.pptx", b)


def test_a_missing_baseline_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="--write-baseline"):
        read_baseline(tmp_path / "none.json")


def test_a_file_that_is_not_a_baseline_is_refused(tmp_path):
    p = tmp_path / "b.json"
    p.write_text('{"hello": 1}', encoding="utf-8")
    with pytest.raises(ConfigError, match="not a ooxml-integrity baseline"):
        read_baseline(p)


# --------------------------------------------- input that cannot be read
# Exit 1 means findings. A traceback there made a broken config or baseline
# read as a failing document; each of these was one before.
@pytest.mark.parametrize("body, match", [
    (b"fail-on = [\n", "is not valid TOML"),
    (b"\xff\xfe", "is not UTF-8"),
    (b'severity = ["CMT005"]\n', "severity must be a table"),
    (b'severity = "off"\n', "severity must be a table"),
    (b'ignore = "CMT005"\n', r"ignore must be an array of tables, \[\[ignore\]\]"),
    (b'expect = "FID001"\n', r"expect must be an array of tables, \[\[expect\]\]"),
])
def test_a_config_that_cannot_be_read_is_refused(tmp_path, body, match):
    cfg = tmp_path / "c.toml"
    cfg.write_bytes(body)
    with pytest.raises(ConfigError, match=match):
        Policy.load(cfg)


def test_a_directory_named_as_config_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="cannot read config file"):
        Policy.load(tmp_path)


def test_a_pyproject_section_that_is_not_a_table_is_refused(tmp_path):
    p = write_cfg(tmp_path, '[tool]\nooxml-integrity = "x"\n', "pyproject.toml")
    with pytest.raises(ConfigError, match=r"\[tool.ooxml-integrity\] must be a table"):
        Policy.load(p)


@pytest.mark.parametrize("body", [
    '{"version": 2, "findings": {"x": ',
    '{"version": 2, "findings": []}',
    '{"version": 2, "findings": {"x": "1"}}',
    '{"version": 2, "findings": {"x": -1}}',
    '{"version": 2, "findings": {"x": true}}',
])
def test_a_baseline_that_cannot_be_read_is_refused(tmp_path, body):
    p = tmp_path / "b.json"
    p.write_text(body, encoding="utf-8")
    with pytest.raises(ConfigError, match="not a ooxml-integrity baseline"):
        read_baseline(p)


def test_a_directory_named_as_baseline_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="cannot read baseline"):
        read_baseline(tmp_path)


def test_a_baseline_count_is_kept_as_written(tmp_path):
    p = tmp_path / "b.json"
    p.write_text('{"version": 2, "findings": {"a": 0, "b": 3}}', encoding="utf-8")
    assert read_baseline(p) == {"a": 0, "b": 3}


@pytest.mark.parametrize("option, setup", [
    ("--config", lambda d: (d / "c.toml").write_text("fail-on = [\n") and d / "c.toml"),
    ("--config", lambda d: d),
    ("--baseline", lambda d: (d / "b.json").write_text("{") and d / "b.json"),
    ("--baseline", lambda d: (d / "b.json").write_text('{"version": 2, "findings": []}')
     and d / "b.json"),
    ("--write-baseline", lambda d: d / "missing" / "b.json"),
    ("--sarif", lambda d: d / "missing" / "r.sarif"),
    ("--json-out", lambda d: d / "missing" / "r.json"),
    # Below a regular file: the system refuses to look the destination up.
    ("--write-baseline", lambda d: (d / "plain").write_text("x") and d / "plain" / "b.json"),
    ("--sarif", lambda d: (d / "plain").write_text("x") and d / "plain" / "r.sarif"),
    ("--json-out", lambda d: (d / "plain").write_text("x") and d / "plain" / "r.json"),
])
def test_cli_reports_unreadable_input_as_a_usage_error(tmp_path, base_docx, option, setup):
    r = run_cli("check", str(base_docx), option, str(setup(tmp_path)))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "Traceback" not in r.stderr
    assert r.stderr.startswith("ooxml-integrity: ")


def _os_with_a_failing(call, when):
    """`os` as `ooxml_integrity.paths` is to see it: `call` raises EIO for an
    argument `when` accepts. Patched in there, the failure is in the checks
    of a destination themselves, on every Python, and nowhere else."""
    real = getattr(os, call)

    def failing(target, *rest, **named):
        if when(target):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        return real(target, *rest, **named)

    return types.SimpleNamespace(**{**vars(os), call: failing})


@pytest.mark.parametrize("option, key", [
    ("--sarif", "runs"), ("--json-out", "files"), ("--write-baseline", "findings"),
])
def test_an_os_error_while_comparing_a_destination_with_the_inputs_is_a_usage_error(
        tmp_path, tmp_docx, monkeypatch, capsys, option, key):
    """Whether a destination is one of the inputs is asked of the file system.
    If it cannot answer, the answer is not "another file": exit 2, one line,
    nothing written. Exit 1 would read as a finding."""
    from ooxml_integrity import cli, paths

    report = tmp_path / "report.json"
    args = ["check", str(tmp_docx), "--no-config", option, str(report)]
    with monkeypatch.context() as patch:
        patch.setattr(paths, "os", _os_with_a_failing(
            "stat", lambda path: os.fspath(path) == str(report)))
        assert cli.main(args) == 2
    error = capsys.readouterr().err
    assert error.startswith(f"ooxml-integrity: {option}: ") and str(report) in error
    assert not report.exists()

    # Control: with an answer the same run is clean and writes the report.
    assert cli.main(args) == 0
    assert key in json.loads(report.read_text(encoding="utf-8"))


@pytest.mark.parametrize("failing", ["--sarif", "--json-out"])
def test_an_os_error_while_comparing_two_report_files_is_a_usage_error(
        tmp_path, tmp_docx, monkeypatch, capsys, failing):
    """Both reports are opened and the open files compared. A comparison that
    fails must not pass as "two files": exit 2, and nothing left behind."""
    from ooxml_integrity import cli, paths

    reports = tmp_path / "reports"
    reports.mkdir()
    named = {"--sarif": reports / "report.sarif", "--json-out": reports / "report.json"}
    args = ["check", str(tmp_docx), "--no-config",
            "--sarif", str(named["--sarif"]), "--json-out", str(named["--json-out"])]

    def is_the_failing_report(descriptor):
        return named[failing].exists() and os.path.samestat(
            os.fstat(descriptor), os.stat(named[failing]))

    with monkeypatch.context() as patch:
        patch.setattr(paths, "os", _os_with_a_failing("fstat", is_the_failing_report))
        assert cli.main(args) == 2
    error = capsys.readouterr().err
    assert error.startswith(f"ooxml-integrity: {failing}: ") and str(named[failing]) in error
    assert names_in(reports) == []

    # Control: with an answer the same run writes both reports.
    assert cli.main(args) == 0
    assert "runs" in json.loads(named["--sarif"].read_text(encoding="utf-8"))
    assert "files" in json.loads(named["--json-out"].read_text(encoding="utf-8"))


@pytest.mark.parametrize("unusable", ["--sarif", "--json-out"])
@pytest.mark.parametrize("previous", [False, True], ids=["new", "previous"])
def test_no_report_is_written_when_another_cannot_be_opened(
        tmp_path, tmp_docx, capsys, unusable, previous):
    """Every destination is opened before any report is written, so a second
    destination that turns out unusable does not leave the first one changed."""
    from ooxml_integrity import cli

    usable = "--json-out" if unusable == "--sarif" else "--sarif"
    good, bad = tmp_path / "good.json", tmp_path / "missing" / "report.json"
    if previous:
        good.write_bytes(b"previous report")

    status = cli.main(["check", str(tmp_docx), "--no-config", usable, str(good),
                       unusable, str(bad)])
    error = capsys.readouterr().err
    assert status == 2
    assert error.startswith(f"ooxml-integrity: {unusable}: ") and str(bad) in error
    assert not bad.parent.exists()
    if previous:
        assert good.read_bytes() == b"previous report"
    else:
        assert not good.exists()


@pytest.mark.parametrize("option", ["--sarif", "--write-baseline"])
@pytest.mark.parametrize("input_role", ["checked", "against"])
@pytest.mark.parametrize("alias", ["direct", "symlink", "hardlink"])
def test_report_destination_cannot_overwrite_a_document(
        tmp_path, tmp_docx, option, input_role, alias):
    original = tmp_docx.read_bytes()
    outputs = tmp_path / "edited"
    outputs.mkdir()
    first = outputs / "first.docx"
    last = outputs / "last.docx"
    for document in (first, last):
        document.write_bytes(original)

    # The last of two glob matches and the separate comparison source are
    # both inputs, even if the report's name has a different extension.
    target = last if input_role == "checked" else tmp_docx
    report = target if alias == "direct" else tmp_path / "report.json"
    try:
        if alias == "hardlink":
            os.link(target, report)
        elif alias == "symlink":
            report.symlink_to(target)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"{alias} unavailable: {e}")

    result = run_cli("check", str(outputs / "*.docx"), "--against", str(tmp_docx),
                     "--no-config", option, str(report))
    assert result.returncode == 2, result.stdout + result.stderr
    assert option in result.stderr
    for document in (tmp_docx, first, last, report):
        assert document.read_bytes() == original


@pytest.mark.parametrize("option", ["--sarif", "--write-baseline"])
@pytest.mark.parametrize("name", ["custom.toml", ".ooxml-integrity.toml", "pyproject.toml"])
def test_report_preserves_the_loaded_config(tmp_path, base_docx, monkeypatch, option, name):
    from ooxml_integrity.cli import main

    header = "[tool.ooxml-integrity]\n" if name == "pyproject.toml" else ""
    config = write_cfg(tmp_path, header + 'fail-on = "warn"\n', name)
    original = config.read_bytes()
    project = tmp_path / "nested"
    project.mkdir()
    monkeypatch.chdir(project)
    args = ["--config", str(config)] if name == "custom.toml" else []

    assert main(["check", str(base_docx), *args, option, str(config)]) == 2
    assert config.read_bytes() == original


def test_sarif_can_use_a_path_from_a_disabled_config_option(tmp_path, base_docx):
    report = tmp_path / "report.json"
    result = run_cli("check", str(base_docx), "--config", str(report), "--no-config",
                     "--sarif", str(report))
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(report.read_bytes())["runs"]


@pytest.mark.parametrize("alias", [False, True], ids=["direct", "hardlink"])
def test_sarif_preserves_the_input_baseline(tmp_path, base_docx, alias):
    baseline = tmp_path / "accepted.json"
    original = json.dumps(make_baseline({})).encode()
    baseline.write_bytes(original)
    target = baseline
    if alias:
        target = tmp_path / "report.sarif"
        try:
            os.link(baseline, target)
        except (OSError, NotImplementedError) as e:
            pytest.skip(f"hardlink unavailable: {e}")
    args = ["check", str(base_docx), "--no-config", "--baseline", str(baseline), "--sarif"]
    refused = run_cli(*args, str(target))
    assert refused.returncode == 2, refused.stdout + refused.stderr
    assert baseline.read_bytes() == target.read_bytes() == original

    separate = tmp_path / "separate.sarif"
    allowed = run_cli(*args, str(separate))
    assert allowed.returncode == 0, allowed.stdout + allowed.stderr
    assert json.loads(separate.read_bytes())["runs"]
    assert baseline.read_bytes() == original


def test_write_baseline_can_refresh_the_input_baseline(tmp_path, base_docx):
    baseline = tmp_path / "accepted.json"
    baseline.write_text(json.dumps(make_baseline({"old.docx": [F()]})), encoding="utf-8")
    result = run_cli("check", str(base_docx), "--no-config", "--baseline", str(baseline),
                     "--write-baseline", str(baseline))
    assert result.returncode == 0, result.stdout + result.stderr
    assert read_baseline(baseline) == {}


def test_refresh_preserves_a_baseline_with_a_second_name(tmp_path, base_docx):
    baseline = tmp_path / "accepted.json"
    original = json.dumps(make_baseline({"old.docx": [F()]})).encode()
    baseline.write_bytes(original)
    alias = tmp_path / "previous.json"
    try:
        os.link(baseline, alias)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"hardlink unavailable: {exc}")
    result = run_cli("check", str(base_docx), "--no-config", "--baseline", str(baseline),
                     "--write-baseline", str(baseline))
    assert result.returncode == 2, result.stdout + result.stderr
    assert "--write-baseline" in result.stderr and "hard link" in result.stderr
    assert baseline.read_bytes() == alias.read_bytes() == original


@pytest.mark.parametrize("option", ["--sarif", "--write-baseline"])
def test_report_preserves_a_hardlinked_unselected_document(tmp_path, base_docx, option):
    document = tmp_path / "review-copy.docx"
    original = base_docx.read_bytes()
    document.write_bytes(original)
    report = tmp_path / "report.json"
    try:
        os.link(document, report)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"hardlink unavailable: {exc}")
    result = run_cli("check", str(base_docx), "--no-config", option, str(report))
    assert result.returncode == 2, result.stdout + result.stderr
    assert option in result.stderr and report.name in result.stderr
    assert "hard link" in result.stderr
    assert document.read_bytes() == report.read_bytes() == original


@pytest.mark.parametrize("link", ["symlink", "hardlink"])
def test_write_baseline_preserves_input_baseline_under_a_different_name(tmp_path, base_docx, link):
    baseline = tmp_path / "accepted.json"
    original = json.dumps(make_baseline({"old.docx": [F()]})).encode()
    baseline.write_bytes(original)
    report = tmp_path / "new-baseline.json"
    try:
        if link == "symlink":
            report.symlink_to(baseline)
        else:
            os.link(baseline, report)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"{link} unavailable: {e}")
    result = run_cli("check", str(base_docx), "--no-config", "--baseline", str(baseline),
                     "--write-baseline", str(report))
    assert result.returncode == 2, result.stdout + result.stderr
    assert report.read_bytes() == baseline.read_bytes() == original


@pytest.mark.parametrize("option", ["--sarif", "--write-baseline"])
@pytest.mark.parametrize("extension", ["docx", "DoCx", "PpTx", "PoTx", "PpSx"])
def test_report_destination_cannot_consume_the_first_shell_match(
        tmp_path, base_docx, root, option, extension):
    edited = tmp_path / "edited"
    edited.mkdir()
    first = edited / f"first.{extension}"
    second = edited / "second.docx"
    first_bytes = (base_docx if extension.lower() == "docx"
                   else root / "corpus" / "deck.pptx").read_bytes()
    second_bytes = base_docx.read_bytes()
    first.write_bytes(first_bytes)
    second.write_bytes(second_bytes)

    # As after shell expansion, both names arrive as separate arguments.
    # argparse consumes the first as the report; only the second is positional.
    result = run_cli("check", "--no-config", option, str(first), str(second))
    assert result.returncode == 2, result.stdout + result.stderr
    assert option in result.stderr
    assert first.read_bytes() == first_bytes
    assert second.read_bytes() == second_bytes


#: Pairs that some file systems read as one name and others as two. What a
#: rule over the spelling says is beside the point: APFS reads the Greek pair
#: as one name although its case-folded NFC forms differ, and exFAT keeps
#: `Straße` and `STRASSE` apart although they fold to the same letters.
NAME_PAIRS = [
    pytest.param("Report.json", "report.json", id="case"),
    pytest.param(unicodedata.normalize("NFC", "отчёт.json"),
                 unicodedata.normalize("NFD", "отчёт.json"), id="composed-letter"),
    pytest.param("\u0390.json", "\u0399\u0308\u0301.json", id="greek-case-and-accents"),
    pytest.param("Straße.json", "STRASSE.json", id="sharp-s"),
]


@pytest.mark.parametrize("first, second", NAME_PAIRS)
def test_two_report_names_are_one_file_only_if_the_directory_says_so(
        tmp_path, tmp_docx, capsys, first, second):
    """Neither report exists yet, so no inode says whether they are one file.
    Where they are, the JSON report used to replace the SARIF one, exit 0;
    where they are not, the pair must not be refused."""
    from ooxml_integrity.cli import main

    reports = tmp_path / "reports"
    reports.mkdir()
    one_file = one_name(reports, first, second)
    sarif, machine = reports / first, reports / second
    args = ["check", str(tmp_docx), "--no-config"]

    status = main([*args, "--sarif", str(sarif), "--json-out", str(machine)])
    error = capsys.readouterr().err
    if one_file:
        assert status == 2
        assert "--sarif" in error and "--json-out" in error
        assert names_in(reports) == []
    else:
        assert status == 0
        assert len(names_in(reports)) == 2
        assert "runs" in json.loads(sarif.read_text(encoding="utf-8"))
        assert "files" in json.loads(machine.read_text(encoding="utf-8"))

    # Control: names that are two files everywhere are two reports everywhere.
    sarif, machine = reports / "scan.sarif", reports / "scan.json"
    assert main([*args, "--sarif", str(sarif), "--json-out", str(machine)]) == 0
    assert "runs" in json.loads(sarif.read_text(encoding="utf-8"))
    assert "files" in json.loads(machine.read_text(encoding="utf-8"))


@pytest.mark.parametrize("holder", ["--sarif", "--json-out"])
def test_a_report_under_a_second_name_is_not_written_over(tmp_path, tmp_docx, capsys, holder):
    """One of the two names already holds a report. Where the other name is
    the same file, nothing may be emptied or replaced before that is known."""
    from ooxml_integrity.cli import main

    reports = tmp_path / "reports"
    reports.mkdir()
    one_file = one_name(reports, "Report.json", "report.json")
    named = {"--sarif": reports / "Report.json", "--json-out": reports / "report.json"}
    previous = json.dumps({"previous": "x" * 100_000}).encode()
    named[holder].write_bytes(previous)

    status = main(["check", str(tmp_docx), "--no-config",
                   "--sarif", str(named["--sarif"]), "--json-out", str(named["--json-out"])])
    capsys.readouterr()
    if one_file:
        assert status == 2
        assert [(reports / name).read_bytes() for name in names_in(reports)] == [previous]
    else:
        assert status == 0
        assert "runs" in json.loads(named["--sarif"].read_text(encoding="utf-8"))
        assert "files" in json.loads(named["--json-out"].read_text(encoding="utf-8"))


def test_report_names_in_a_directory_at_the_path_length_limit(
        tmp_path, tmp_docx, monkeypatch, capsys):
    """From inside such a directory short names work, while a lookup by
    absolute path is too long for the system. A check that looked a neighbour
    up that way read the error as "case matters" and let the JSON report
    replace the SARIF one."""
    from ooxml_integrity.cli import main

    try:
        limit = os.pathconf(tmp_path, "PC_PATH_MAX")
    except (AttributeError, ValueError, OSError) as e:
        pytest.skip(f"no path length limit to reach here: {e}")
    room = limit - 94 - len(os.fsencode(tmp_path)) - 1
    if room < 1:
        pytest.skip("the temporary directory is already at the path length limit")
    deep = tmp_path
    while room > 255:
        deep = deep / ("d" * 200)
        deep.mkdir()
        room -= 201
    deep = deep / ("e" * room)
    deep.mkdir()
    monkeypatch.chdir(deep)
    neighbour = Path("Neighbour" + "x" * 150)
    neighbour.touch()
    assert len(os.fsencode(deep / neighbour)) > limit
    one_file = one_name(Path("."), "Report.json", "report.json")

    status = main(["check", str(tmp_docx), "--no-config",
                   "--sarif", "Report.json", "--json-out", "report.json"])
    capsys.readouterr()
    written = [name for name in names_in(Path(".")) if name != neighbour.name]
    if one_file:
        assert (status, written) == (2, [])
    else:
        assert (status, written) == (0, ["Report.json", "report.json"])
        assert "runs" in json.loads(Path("Report.json").read_text(encoding="utf-8"))
        assert "files" in json.loads(Path("report.json").read_text(encoding="utf-8"))
    neighbour.unlink()


def test_same_file_is_answered_by_the_file_system(tmp_path, monkeypatch):
    from ooxml_integrity import paths
    from ooxml_integrity.paths import same_file

    out = tmp_path / "out"
    out.mkdir()
    # Nothing exists: only the same path is the same file. Whether two new
    # names would be one file is not guessed here; `ReportFiles` finds out.
    assert same_file(out / "r.json", out / "r.json")
    assert same_file(out / "r.json", tmp_path / "out" / "." / "r.json")
    assert not same_file(out / "Report.json", out / "report.json")
    assert not same_file(out / "a.json", out / "b.json")

    # One exists: the directory says whether the other name finds it.
    (out / "Report.json").write_text("{}", encoding="utf-8")
    assert same_file(out / "Report.json", out / "report.json") is (out / "report.json").exists()
    assert not same_file(out / "Report.json", out / "other.json")
    # A name below a file, like a missing one, is no file at all.
    assert not same_file(out / "Report.json", out / "Report.json" / "inner.json")

    # "Cannot tell" is an error, never "different".
    monkeypatch.setattr(paths, "os", _os_with_a_failing(
        "stat", lambda path: Path(path).name == "other.json"))
    with pytest.raises(OSError) as refused:
        same_file(out / "Report.json", out / "other.json")
    assert refused.value.errno == errno.EIO


@pytest.mark.parametrize("first, second", NAME_PAIRS)
def test_report_files_are_compared_once_opened(tmp_path, first, second):
    from ooxml_integrity.paths import ReportFiles, SameReportFile, emptied

    one_file = one_name(tmp_path, first, second)
    reports = ReportFiles()
    one = reports.open(tmp_path / first)
    if one_file:
        with pytest.raises(SameReportFile) as refused:
            reports.open(tmp_path / second)
        assert (refused.value.destination, refused.value.other) == (
            tmp_path / second, tmp_path / first)
        # Refused before anything was written: closed, and nothing left.
        assert one.closed
        assert names_in(tmp_path) == []
    else:
        two = reports.open(tmp_path / second)
        for handle, text in ((one, b"first"), (two, b"second")):
            with emptied(handle):
                handle.write(text)
        reports.close()
        assert (tmp_path / first).read_bytes() == b"first"
        assert (tmp_path / second).read_bytes() == b"second"


def test_report_files_leave_what_they_were_not_given(tmp_path):
    from ooxml_integrity.paths import ReportFiles, SameReportFile, emptied

    kept, replaced = tmp_path / "kept.json", tmp_path / "replaced.json"
    kept.write_bytes(b"previous report")
    replaced.write_bytes(b"a previous report that is longer than the new one")
    reports = ReportFiles()
    reports.open(kept)
    handle = reports.open(replaced)
    reports.open(tmp_path / "unwritten.json")
    assert (tmp_path / "unwritten.json").exists()
    with emptied(handle):
        handle.write(b"new report")
    reports.close()
    # Opened is not emptied; emptied is replaced whole; created and never
    # written is removed again.
    assert kept.read_bytes() == b"previous report"
    assert replaced.read_bytes() == b"new report"
    assert not (tmp_path / "unwritten.json").exists()

    # One path given twice is one file, whether or not it exists.
    for path, before in ((kept, b"previous report"), (tmp_path / "new.json", None)):
        reports = ReportFiles()
        reports.open(path)
        with pytest.raises(SameReportFile):
            reports.open(path)
        assert (path.read_bytes() if path.exists() else None) == before


def test_report_files_follow_a_link_to_a_file_that_is_not_there_yet(tmp_path):
    from ooxml_integrity.paths import ReportFiles, SameReportFile

    link, target = tmp_path / "link.json", tmp_path / "target.json"
    try:
        link.symlink_to(target.name)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"symlink unavailable: {e}")
    reports = ReportFiles()
    reports.open(link)
    with pytest.raises(SameReportFile):
        reports.open(target)
    # The file the link led to was created here, and is removed with the refusal.
    assert names_in(tmp_path) == ["link.json"]


@pytest.mark.parametrize("option", ["--sarif", "--json-out", "--write-baseline"])
def test_report_destination_cannot_be_a_document_in_another_case(
        tmp_path, base_docx, option):
    document = tmp_path / "Agreement.docx"
    original = base_docx.read_bytes()
    document.write_bytes(original)
    report = tmp_path / "agreement.DOCX"
    one_file = report.exists()

    result = run_cli("check", str(document), "--no-config", option, str(report))
    assert document.read_bytes() == original
    if one_file:
        assert result.returncode == 2, result.stdout + result.stderr
        assert option in result.stderr
        assert names_in(tmp_path) == ["Agreement.docx"]
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert isinstance(json.loads(report.read_text(encoding="utf-8")), dict)


@pytest.mark.parametrize("explicit", [False, True], ids=["default", "custom-path"])
def test_report_destination_baseline_records_all_positional_documents(
        tmp_path, runs_dir, monkeypatch, explicit):
    from ooxml_integrity.cli import main
    from ooxml_integrity.policy import DEFAULT_BASELINE

    monkeypatch.chdir(tmp_path)
    names = ["fee.docx", "table.docx"]
    for name, case in zip(names, ("t4_fast_fee", "t4_fast_table")):
        (tmp_path / name).write_bytes((runs_dir / case / "agreement.docx").read_bytes())

    if explicit:
        destination = "accepted.snapshot"
        args = ["--write-baseline", destination, *names]
    else:
        destination = DEFAULT_BASELINE
        args = [*names, "--write-baseline"]
    assert main(["check", "--no-config", *args]) == 0
    findings = read_baseline(tmp_path / destination)
    assert {key.split("::", 1)[0] for key in findings} == set(names)


@pytest.mark.parametrize("option, key", [
    ("--sarif", "runs"), ("--json-out", "files"), ("--write-baseline", "findings"),
])
def test_report_destination_can_replace_a_previous_report(tmp_path, tmp_docx, option, key):
    # Longer than any new report, so a replacement that kept the old tail
    # would leave a file that is no longer JSON.
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"previous": "x" * 100_000}), encoding="utf-8")
    original = tmp_docx.read_bytes()
    result = run_cli("check", str(tmp_docx), "--no-config", option, str(report))
    assert result.returncode == 0, result.stdout + result.stderr
    assert key in json.loads(report.read_text(encoding="utf-8"))
    # One line ending per line on every platform, with no doubled carriage return.
    assert b"\r\r" not in report.read_bytes()
    assert tmp_docx.read_bytes() == original


# -------------------------------------------------------------------- SARIF
def test_sarif_is_shaped_as_the_schema_expects():
    doc = build_sarif({"a.docx": [F("CMT005", ERROR, "comment id=1")]})
    assert doc["version"] == "2.1.0"
    run = doc["runs"][0]
    assert run["tool"]["driver"]["name"] == "ooxml-integrity"
    assert [r["id"] for r in run["tool"]["driver"]["rules"]] == ["CMT005"]
    res = run["results"][0]
    assert res["ruleId"] == "CMT005"
    assert res["level"] == "error"
    loc = res["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert loc == "a.docx"


def test_sarif_severity_maps_to_sarif_levels():
    doc = build_sarif({"a": [F("A", ERROR), F("B", WARN), F("C", INFO)]})
    got = {r["ruleId"]: r["level"] for r in doc["runs"][0]["results"]}
    assert got == {"A": "error", "B": "warning", "C": "note"}


def test_sarif_keeps_suppressed_findings_and_says_why():
    """A report that omits what was hidden cannot be audited."""
    doc = build_sarif({"a": []}, {"a": [(F("PPT006"), "ignore: by design")]})
    res = doc["runs"][0]["results"][0]
    assert res["suppressions"][0]["justification"] == "ignore: by design"


# ---------------------------------------------------------------- end to end
def test_cli_config_lowers_a_rule_and_the_run_passes(tmp_path, base_docx, tmp_docx):
    """The scenario the whole module exists for, exercised through the CLI."""
    doc = read_part(tmp_docx, DOC)
    broken = doc.replace('<w:r><w:commentReference w:id="1"/></w:r>', "")
    target = tmp_path / "edited.docx"
    repack(tmp_docx, target, {DOC: broken.encode()})

    r = run_cli("check", str(target), "--against", str(base_docx),
                "--no-config", "--json")
    assert r.returncode == 1, "a detached comment reference should fail by default"
    codes = sorted({f["code"] for f in json.loads(r.stdout)["files"][0]["findings"]
                    if f["severity"] == "error"})
    assert codes, "nothing to suppress, so this proves nothing"

    # The codes come from the run rather than from my memory of which check
    # fires: an earlier version of this test guessed CMT005 and was wrong.
    cfg = tmp_path / ".ooxml-integrity.toml"
    cfg.write_text("[severity]\n"
                   + "".join(f'{c} = "off"\n' for c in codes),
                   encoding="utf-8")
    r = run_cli("check", str(target), "--against", str(base_docx),
                "--config", str(cfg))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "suppressed by config" in r.stdout

    r = run_cli("check", str(target), "--against", str(base_docx),
                "--config", str(cfg), "--show-suppressed")
    for c in codes:
        assert f"[hidden] {c}" in r.stdout


def test_cli_write_then_use_baseline(tmp_path, base_docx, runs_dir):
    fast = runs_dir / "t4_fast_fee" / "agreement.docx"
    if not fast.exists():
        pytest.skip("agent run output missing")
    base = tmp_path / "b.json"

    r = run_cli("check", str(fast), "--against", str(base_docx),
                "--write-baseline", str(base))
    assert r.returncode == 0 and base.exists()
    assert "recorded as accepted" in r.stdout

    r = run_cli("check", str(fast), "--against", str(base_docx),
                "--baseline", str(base))
    assert r.returncode == 0, r.stdout
    assert "suppressed by baseline" in r.stdout


def test_baseline_is_recorded_before_policy_is_applied(tmp_path, base_docx,
                                                      runs_dir):
    """Otherwise the config gets baked into the baseline invisibly.

    A baseline written from post-policy findings would omit whatever the config
    hid. Change or remove that config later and those findings reappear as
    regressions, blamed on a commit that did not cause them.
    """
    fast = runs_dir / "t4_fast_fee" / "agreement.docx"
    if not fast.exists():
        pytest.skip("agent run output missing")
    cfg = tmp_path / ".ooxml-integrity.toml"
    cfg.write_text('[severity]\nCMT005 = "off"\n', encoding="utf-8")
    base = tmp_path / "b.json"

    run_cli("check", str(fast), "--against", str(base_docx),
            "--config", str(cfg), "--write-baseline", str(base))
    recorded = json.loads(base.read_text())["findings"]
    assert any("CMT005" in k for k in recorded), (
        "the baseline must record what the checks saw, not what config allowed"
    )


def test_cli_writes_sarif(tmp_path, base_docx, runs_dir):
    fast = runs_dir / "t4_fast_fee" / "agreement.docx"
    if not fast.exists():
        pytest.skip("agent run output missing")
    out = tmp_path / "r.sarif"
    r = run_cli("check", str(fast), "--against", str(base_docx),
                "--sarif", str(out))
    assert r.returncode == 1
    doc = json.loads(out.read_text())
    assert doc["version"] == "2.1.0"
    assert any(x["ruleId"] == "CMT005" for x in doc["runs"][0]["results"])


def test_the_previous_config_filename_is_still_read(tmp_path):
    """A rename on our side is not a reason for someone's config to stop working."""
    (tmp_path / ".docx-integrity.toml").write_text(
        'fail-on = "warn"\n', encoding="utf-8")
    pol = Policy.load(start=tmp_path)
    assert pol.fail_on is Severity.WARN
    assert pol.source.endswith(".docx-integrity.toml")


def test_the_new_config_filename_wins_over_the_old_one(tmp_path):
    (tmp_path / ".docx-integrity.toml").write_text(
        'fail-on = "info"\n', encoding="utf-8")
    (tmp_path / ".ooxml-integrity.toml").write_text(
        'fail-on = "warn"\n', encoding="utf-8")
    assert Policy.load(start=tmp_path).fail_on is Severity.WARN


def test_the_previous_pyproject_table_is_still_read(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\n\n[tool.docx-integrity]\nfail-on = "warn"\n',
        encoding="utf-8")
    assert Policy.load(start=tmp_path).fail_on is Severity.WARN
