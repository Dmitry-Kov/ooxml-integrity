"""A required edit must not disappear when a caller spells the same path differently."""
from __future__ import annotations

import io
import json
import ntpath
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

import pytest
from conftest import read_part, repack
from test_mcp_server import tool

from ooxml_integrity import (
    ERROR, Expectation, Finding, LoadedPackage, Policy, check, cli, expect, policy, verify,
)
from ooxml_integrity.policy import Ignore, make_baseline

FEE = """\
[[expect]]
code = "FID014"
path = "out/*.docx"
reason = "Raise the fee"
match = { story = "document", change = "changed", before = "EUR 12,000", after = "EUR 14,000" }
"""


@pytest.fixture
def project(tmp_path, base_docx):
    root = tmp_path / "project"
    (root / "out").mkdir(parents=True)
    (root / "out/fee.docx").write_bytes(base_docx.read_bytes())
    (root / ".ooxml-integrity.toml").write_text(FEE, encoding="utf-8")
    return root


@pytest.mark.parametrize("spelling, in_scope", [
    ("out/fee.docx", True), ("./out/fee.docx", True),
    ("out/../out/fee.docx", True), ("absolute", True),
    ("out/nested/fee.docx", False), ("sub/out/fee.docx", False), ("sibling", False),
])
def test_required_edit_in_cli_mcp_and_verify(
    project, base_docx, monkeypatch, capsys, spelling, in_scope,
):
    monkeypatch.chdir(project)
    edited = {"absolute": str(project / "out/fee.docx"),
              "sibling": str(project.parent / "other/out/fee.docx")}.get(spelling, spelling)
    source = str(base_docx)
    if not in_scope:
        Path(edited).parent.mkdir(parents=True)
        Path(edited).write_bytes(base_docx.read_bytes())

        # The fee change is INFO. Make an unexpected one fail too.
        (project / ".ooxml-integrity.toml").write_text('fail-on = "info"\n' + FEE, encoding="utf-8")

    def check_all(done):
        findings = []
        if not done and in_scope:
            findings = [("EXP001", "error")]
        if done and not in_scope:
            findings = [("FID014", "info")]
        code = 1 if findings else 0
        status = cli.main(["check", edited, "--against", source, "--json"])
        report = json.loads(capsys.readouterr().out)
        reply = tool("compare", {"source": source, "edited": edited}, args=(), cwd=project)
        mcp = reply["structuredContent"]
        api = verify(edited, against=source, policy=Policy.load())
        assert (status, mcp["exit_code"], api.exit_code) == (code, code, code)
        assert api.path == edited
        for entry in (report["files"][0], mcp["report"]["files"][0], api.to_cli_file()):
            assert Path(entry["path"]) == Path(edited)
            assert [(f["code"], f["severity"]) for f in entry["findings"]] == findings
            assert [f["code"] for f in entry["expected"]] == (
                ["FID014"] if done and in_scope else [])

    check_all(False)
    part = "word/document.xml"
    xml = read_part(base_docx, part).replace("EUR 12,000", "EUR 14,000")
    repack(base_docx, Path(edited), {part: xml.encode()})
    check_all(True)


def test_working_directory_is_the_only_base_even_with_a_separate_config(project, monkeypatch):
    sub = project / "ci"
    (sub / "out").mkdir(parents=True)
    (sub / "out/fee.docx").write_bytes((project / "out/fee.docx").read_bytes())
    config = sub / "policy.toml"
    config.write_text(FEE, encoding="utf-8")
    monkeypatch.chdir(sub)
    discovered = Policy.load()  # found in the parent
    assert verify(project / "out/fee.docx", policy=discovered).passed
    assert [f.code for f in verify("out/fee.docx", policy=discovered).findings] == ["EXP001"]

    monkeypatch.chdir(project)
    explicit = Policy.load(config)
    assert verify(sub / "out/fee.docx", policy=explicit).passed
    assert [f.code for f in verify(project / "out/fee.docx", policy=explicit).findings] == ["EXP001"]


@pytest.mark.parametrize("required", [True, False])
def test_out_of_scope_files_neither_require_nor_accept_a_change(project, monkeypatch, required):
    monkeypatch.chdir(project)
    loss = Finding("FID001", ERROR, "lost a comment reference")
    scoped = Expectation(loss.code, path="out/**", required=required)
    for name in ("out/../other/e.docx", "sub/out/e.docx", project.parent / "other/out/e.docx"):
        assert expect([], [scoped], str(name)) == ([], [])
        assert expect([loss], [scoped], str(name)) == ([loss], [])
    other = Finding("CMT005", ERROR, "broken comment range")
    kept, accepted = expect([loss, other], [scoped], str(project / "out/e.docx"))
    assert kept == [other] and [f for f, _ in accepted] == [loss]


def test_globs_keep_their_directory_boundaries(project, monkeypatch):
    monkeypatch.chdir(project)
    patterns = ["*", "**", "out/", "out/*", r"out\**\[af]??.docx", "**/fee.docx",
                str(project / "out/*.docx"), "../project/out/*.docx", "out/../out/*.docx",
                "*.docx", "out/*/*.docx"]
    rules = [Expectation("FID014", path=p, reason=p) for p in patterns]
    for spelling in ("out/fee.docx", r"out\fee.docx", "../project/out/fee.docx",
                     str(project / "out/fee.docx")):
        kept, _ = expect([], rules, spelling)
        assert [f.extra["reason"] for f in kept] == patterns[:-2]

    outside = project.parent / "other.docx"
    rules = [Expectation("FID014", path=p, reason=p) for p in ("../*.docx", "*/*.docx", "**")]
    kept, _ = expect([], rules, str(outside))
    assert [f.extra["reason"] for f in kept] == ["../*.docx", "**"]


@pytest.mark.parametrize("name, matching", [
    ("fee.docx", ["*", "**", "./", "./*"]),
    ("out/fee.docx", ["*", "**", "./", "./**/out/*.docx", "**/out/*.docx"]),
    ("../other/out/fee.docx", ["*", "**", "**/out/*.docx"]),
])
def test_explicit_directory_prefixes_constrain_wildcards(project, monkeypatch, name, matching):
    monkeypatch.chdir(project)
    patterns = ["*", "**", "./", "./*", "./**/out/*.docx", "**/out/*.docx", "/*",
                "/out/*.docx", "out/**/../*.docx"]
    rules = [Expectation("FID014", path=p, reason=p) for p in patterns]
    kept, _ = expect([], rules, name)
    assert [f.extra["reason"] for f in kept] == matching


def test_working_directory_name_is_literal(tmp_path, monkeypatch):
    root = tmp_path / "[ab]"
    root.mkdir()
    monkeypatch.chdir(root)
    scoped = Expectation("FID014", path="out/*.docx")
    kept, _ = expect([], [scoped], root / "out/fee.docx")
    assert [f.code for f in kept] == ["EXP001"]
    assert expect([], [scoped], tmp_path / "a/out/fee.docx") == ([], [])


def test_an_unavailable_working_directory_cannot_hide_a_finding(monkeypatch):
    def unavailable():
        raise FileNotFoundError("working directory removed")

    loss = Finding("FID001", ERROR, "lost reference")
    with monkeypatch.context() as patch:
        patch.setattr(Path, "cwd", staticmethod(unavailable))
        kept, accepted = expect([loss], [Expectation("FID001", path="out/*")], "out/fee.docx")
        unscoped, _ = expect([], [Expectation("FID014")], "out/fee.docx")
    assert not accepted
    assert [(f.code, f.severity) for f in kept] == [("FID001", ERROR), ("INT001", ERROR)]
    assert [f.code for f in unscoped] == ["EXP001"]


def test_parent_steps_keep_the_mapped_windows_drive(monkeypatch):
    class MappedPath(PureWindowsPath):
        @classmethod
        def cwd(cls):
            return cls("Z:/project")

        def resolve(self):
            # The final name on disk can use UNC even when the caller used Z:.
            return MappedPath(ntpath.normpath(self).replace("Z:", r"\\server\share"))

        def stat(self):
            raise FileNotFoundError

    monkeypatch.setattr(policy, "Path", MappedPath)
    monkeypatch.setattr(policy, "os", SimpleNamespace(path=ntpath, sep=ntpath.sep))
    scoped = Expectation("FID014", path="out/*.docx")
    sibling = Expectation("FID014", path="../other/*.docx")
    for file, rule in (("out/../out/fee.docx", scoped), ("../other/fee.docx", sibling)):
        kept, _ = expect([], [rule], file)
        assert [(f.code, f.severity) for f in kept] == [("EXP001", ERROR)]
    assert expect([], [scoped], "C:/project/out/fee.docx") == ([], [])


def test_symlinks_keep_project_names_and_parent_steps_follow_the_filesystem(project, monkeypatch):
    monkeypatch.chdir(project)
    alias = project.parent / (project.name + "-alias")
    (project / "elsewhere/nested").mkdir(parents=True)
    try:
        alias.symlink_to(project, target_is_directory=True)
        (project / "out/link").symlink_to("../elsewhere/nested", target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"cannot create directory symlinks: {exc}")
    scoped = Expectation("FID014", path="out/**")
    for name in (alias / "out/fee.docx", "out/link/fee.docx"):
        kept, _ = expect([], [scoped], name)
        assert [f.code for f in kept] == ["EXP001"]
    (project / "elsewhere/fee.docx").touch()
    through_link = Path("out/link/../fee.docx")
    kept, _ = expect([], [scoped], through_link)
    # Compare with the actual file selected by the host filesystem.
    wanted = ["EXP001"] if through_link.samefile("out/fee.docx") else []
    assert [f.code for f in kept] == wanted
    by_name = Expectation("FID014", path="**/project-alias/out/*.docx")
    kept, _ = expect([], [by_name], alias / "out/fee.docx")
    assert [f.code for f in kept] == ["EXP001"]

    # Absolute globs written through a link must survive both a change
    # of cwd and a '..' step that expands the link in the input.
    for cwd in (project, project.parent):
        monkeypatch.chdir(cwd)
        for base in (project, alias):
            rule = Expectation("FID014", path=str(base / "out/*.docx"))
            for path in (project / "out/fee.docx", alias / "out/fee.docx",
                         alias / "out/../out/fee.docx"):
                kept, _ = expect([], [rule], path)
                assert [(f.code, f.severity) for f in kept] == [("EXP001", ERROR)]
            assert expect([], [rule], project.parent / "other/out/fee.docx") == ([], [])


def test_only_real_paths_are_resolved(project, monkeypatch):
    monkeypatch.chdir(project)
    path = project / "out/fee.docx"
    policy = Policy.load()
    assert verify(LoadedPackage.open(path), label="elsewhere.docx", policy=policy).exit_code == 1
    raw = path.read_bytes()
    for source in (raw, io.BytesIO(raw), LoadedPackage.open(raw)):
        assert verify(source, policy=policy).passed
        assert verify(source, label=str(path), policy=policy).passed
        assert [f.code for f in verify(source, label="out/fee.docx", policy=policy).findings] == [
            "EXP001"]


def test_expectations_do_not_change_ignore_or_baseline_identity(project, runs_dir, monkeypatch):
    monkeypatch.chdir(project)
    path = project / "out/fee.docx"
    path.write_bytes((runs_dir / "t4_fast_fee/agreement.docx").read_bytes())
    found = check(path)
    assert [(f.code, f.severity) for f in found] == [("CMT005", ERROR)]
    policy = Policy.load()
    policy.ignores.append(Ignore("CMT005", path="out/*.docx", reason="known range"))
    relative = make_baseline({str(Path("out/fee.docx")): found})["findings"]
    absolute = make_baseline({str(path): found})["findings"]

    report = verify(path, policy=policy, baseline=relative)
    assert [(f.code, f.severity) for f in report.findings] == [("CMT005", ERROR), ("EXP001", ERROR)]
    assert not report.suppressed
    accepted = verify(path, policy=policy, baseline=absolute)
    assert [f.code for f in accepted.findings] == ["EXP001"]
    assert [(s.finding.code, s.reason) for s in accepted.suppressed] == [("CMT005", "in baseline")]
    ignored = verify("out/fee.docx", policy=policy)
    assert [f.code for f in ignored.findings] == ["EXP001"]
    assert [s.finding.code for s in ignored.suppressed] == ["CMT005"]
