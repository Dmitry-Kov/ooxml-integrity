"""Contracts for the composite GitHub Action.

Run its check step with local fixtures, using the declared input defaults and
environment bindings. The manifest's indentation lets us extract those and
the shell blocks without adding a YAML dependency.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import FAST_RUNS, run_cli


ACTION = Path(__file__).resolve().parent.parent / "action.yml"
INPUT_EXPRESSION = re.compile(r"\$\{\{[^}]*\binputs(?:\.|\[)")


def _run_blocks() -> list[str]:
    lines = ACTION.read_text(encoding="utf-8").splitlines()
    blocks: list[str] = []
    for i, line in enumerate(lines):
        if line != "      run: |":
            continue
        body: list[str] = []
        for nested in lines[i + 1:]:
            if nested and not nested.startswith("        "):
                break
            body.append(nested[8:] if nested else "")
        blocks.append("\n".join(body))
    assert blocks, "action.yml contains no composite run blocks"
    return blocks


def test_inputs_are_not_interpolated_into_shell_source():
    for block in _run_blocks():
        assert INPUT_EXPRESSION.search(block) is None


def test_default_install_uses_the_selected_action_ref():
    install = next(block for block in _run_blocks()
                   if "python -m pip install" in block)
    assert 'python -m pip install --quiet "${GITHUB_ACTION_PATH}[pptx]"' in install
    assert 'python -m pip install --quiet "ooxml-integrity[pptx]==$OOXML_VERSION"' in install


def test_marketplace_metadata_limits():
    """GitHub Marketplace rejects an Action whose description is 125+ characters."""
    lines = ACTION.read_text(encoding="utf-8").splitlines()
    name = ""
    description = ""
    branding: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            raw = line.split(":", 1)[1].strip()
            if raw in (">-", ">", "|", "|-"):
                folded: list[str] = []
                i += 1
                while i < len(lines) and (not lines[i] or lines[i].startswith("  ")):
                    folded.append(lines[i].strip())
                    i += 1
                joiner = " " if raw.startswith(">") else "\n"
                description = joiner.join(p for p in folded if p)
                continue
            description = raw.strip("\"'")
        elif line == "branding:":
            i += 1
            while i < len(lines) and lines[i].startswith("  "):
                key, val = lines[i].strip().split(":", 1)
                branding[key.strip()] = val.strip().strip("\"'")
                i += 1
            continue
        i += 1

    assert 0 < len(name) <= 50, f"Action name length {len(name)} out of range"
    assert 0 < len(description) < 125, (
        f"GitHub Marketplace requires action.yml description < 125 chars, got {len(description)}"
    )
    assert branding.get("icon") and branding.get("color")


def _check_step(workdir, inputs):
    bash = shutil.which("bash")
    if os.name == "nt" and (git := shutil.which("git")):
        # GitHub's Windows runner uses Git Bash, even if WSL bash is on PATH.
        git_bash = Path(git).resolve().parents[1] / "bin" / "bash.exe"
        if git_bash.is_file():
            bash = str(git_bash)
    if bash is None:
        pytest.skip("the composite check step requires bash")

    manifest = ACTION.read_text(encoding="utf-8")
    declared = manifest.split("\ninputs:\n", 1)[1].split("\noutputs:", 1)[0]
    check = manifest.split("    - name: Check documents\n", 1)[1]
    env = os.environ.copy()
    for var, name in re.findall(r"(OOXML_\w+): \$\{\{ inputs\.([\w-]+) \}\}", check):
        field = re.search(rf"^  {re.escape(name)}:\n((?:    [^\n]*\n)*)", declared, re.M)
        assert field is not None, name
        default = re.search(r"^    default: (.*)$", field[1], re.M)
        env[var] = inputs.get(name, default[1].strip("\"'") if default else "")
    env.update(PATH=str(Path(sys.executable).parent) + os.pathsep + env["PATH"],
               PYTHONPATH=str(ACTION.parent / "src"), GITHUB_ACTION_PATH=str(ACTION.parent),
               GITHUB_STEP_SUMMARY="step-summary.md", GITHUB_OUTPUT="step-output")
    script = next(block for block in _run_blocks() if "GITHUB_STEP_SUMMARY" in block)
    result = subprocess.run([bash, "-c", script], env=env, cwd=workdir,
                            capture_output=True, text=True)
    outputs = dict(line.split("=", 1) for line in
                   (workdir / "step-output").read_text(encoding="utf-8").splitlines())
    return result, outputs


@pytest.fixture
def one_warning(tmp_path, root):
    source = root / "evidence/review-history-benchmark/captures/docx-cli-1/K1-S1-plain.docx"
    if not source.is_file():
        pytest.skip("evidence/ corpus is not shipped in the PyPI sdist")
    return shutil.copy(source, tmp_path / "edited.docx")


@pytest.mark.parametrize("override, expected_exit", [(None, 1), ("error", 0), ("warn", 1)])
def test_action_uses_the_same_threshold_as_cli(tmp_path, one_warning, override, expected_exit):
    config = tmp_path / ".ooxml-integrity.toml"
    config.write_text('fail-on = "warn"\n', encoding="utf-8")
    inputs = {"files": one_warning.name, "json-report": "report.json", "sarif": "report.sarif"}
    cli_args = ["check", str(one_warning), "--config", str(config), "--json"]
    if override is not None:
        inputs["fail-on"] = override
        cli_args.extend(["--fail-on", override])

    cli = run_cli(*cli_args)
    assert cli.returncode == expected_exit, cli.stdout + cli.stderr
    result, outputs = _check_step(tmp_path, inputs)
    assert result.returncode == cli.returncode, result.stdout + result.stderr
    assert outputs["exit-code"] == str(expected_exit)
    assert outputs["reports-ready"] == "true"
    assert (outputs["errors"], outputs["warnings"]) == ("0", "1")
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["fail_on"] == json.loads(cli.stdout)["fail_on"]
    assert [f["code"] for f in report["files"][0]["findings"]] == ["TXT002"]
    sarif = json.loads((tmp_path / "report.sarif").read_text(encoding="utf-8"))
    assert [f["ruleId"] for f in sarif["runs"][0]["results"]] == ["TXT002"]


def test_clean_action_summary_uses_the_config_threshold(tmp_path, tmp_docx):
    (tmp_path / ".ooxml-integrity.toml").write_text('fail-on = "warn"\n', encoding="utf-8")
    result, outputs = _check_step(tmp_path, {"files": tmp_docx.name})
    assert result.returncode == 0, result.stdout + result.stderr
    assert outputs["reports-ready"] == "true"
    assert "`warn`" in (tmp_path / "step-summary.md").read_text(encoding="utf-8")


def test_info_only_action_failure_reports_total_and_effective_threshold(tmp_path, root):
    (tmp_path / ".ooxml-integrity.toml").write_text('fail-on = "info"\n', encoding="utf-8")
    for name in ("t1_bare", "t1_pres"):
        shutil.copy(root / "runs" / name / "agreement.docx", tmp_path / f"{name}.docx")
    result, outputs = _check_step(tmp_path, {
        "files": "t1_bare.docx t1_pres.docx", "against": str(root / "corpus/base.docx"),
        "json-report": "report.json",
    })
    assert result.returncode == 1, result.stdout + result.stderr
    assert (outputs["errors"], outputs["warnings"]) == ("0", "0")
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    count = sum(file["summary"]["info"] for file in report["files"])
    assert count > 0
    heading = (tmp_path / "step-summary.md").read_text(encoding="utf-8").split("```", 1)[0]
    assert "`info`" in heading and f"{count} info" in heading


def test_ci_requires_both_fast_failures_and_their_error_codes(tmp_path, root):
    workflow = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    fast, assertion = workflow.split("        id: fast\n", 1)[1].split(
        "      - name: Assert the fast runs were caught\n", 1)
    assert "json-report: fast.json" in fast
    assert "FAST_EXIT_CODE: ${{ steps.fast.outputs.exit-code }}" in assertion
    assert "shell: python" in assertion
    script = textwrap.dedent(assertion.split("        run: |\n", 1)[1].split("\n      - ", 1)[0])
    paths = [f"runs/{name}/agreement.docx" for name in FAST_RUNS]
    cli = run_cli("check", *paths, "--against", "corpus/base.docx", "--no-config", "--json")
    assert cli.returncode == 1, cli.stdout + cli.stderr
    report = tmp_path / "fast.json"

    def accepted(code):
        result = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, capture_output=True,
                                env={**os.environ, "FAST_EXIT_CODE": code})
        return result.returncode == 0

    assert not accepted("1")  # absent report
    report.write_text(cli.stdout, encoding="utf-8")
    assert accepted("1")
    for code in ("", "0", "2"):
        assert not accepted(code)
    data = json.loads(cli.stdout)
    for index, code in enumerate(("CMT005", "FID001")):
        findings = data["files"][index]["findings"]
        finding = next(f for f in findings if f["code"] == code)
        finding["severity"] = "warn"
        report.write_text(json.dumps(data), encoding="utf-8")
        assert not accepted("1")
        finding["severity"] = "error"
    data["files"][1] = data["files"][0]
    report.write_text(json.dumps(data), encoding="utf-8")
    assert not accepted("1")


def test_action_runs_checker_in_a_single_pass(tmp_path, one_warning, monkeypatch):
    # Count how many times the Action invokes `check` on documents (ignoring the
    # `--help` capability probe). With `--json-out`, human output, JSON counts,
    # and optional SARIF come from one single pass.
    counter = tmp_path / "check-calls.log"
    setup = tmp_path / "count-calls.bash"
    setup.write_text(
        'python() {\n'
        '  if [[ "$1" == "-m" && "$2" == "ooxml_integrity" && "$3" == "check" && "$4" != "--help" ]]; then\n'
        f'    echo call >> "{counter.name}"\n'
        '  fi\n'
        '  command python "$@"\n'
        '}\n', encoding="utf-8")
    monkeypatch.setenv("BASH_ENV", setup.name)
    result, outputs = _check_step(tmp_path, {
        "files": one_warning.name, "fail-on": "warn",
        "json-report": "report.json", "sarif": "report.sarif",
    })
    assert result.returncode == 1, result.stdout + result.stderr
    assert (outputs["exit-code"], outputs["warnings"]) == ("1", "1")
    assert counter.read_text(encoding="utf-8").splitlines() == ["call"]
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert set(report) == {"version", "fail_on", "config", "baseline", "files"}
    assert [f["code"] for f in report["files"][0]["findings"]] == ["TXT002"]
    sarif = json.loads((tmp_path / "report.sarif").read_text(encoding="utf-8"))
    assert [f["ruleId"] for f in sarif["runs"][0]["results"]] == ["TXT002"]


def test_action_falls_back_to_two_passes_for_older_checker(
    tmp_path, tmp_docx, one_warning, monkeypatch,
):
    # Emulate an older checker release (0.11.0 or earlier) that does not accept
    # `--json-out`: strip `--json-out` from `check --help`, reject any actual
    # `--json-out` call with exit 2, and verify the two-pass fallback succeeds
    # and still fails the step if findings appear on the second pass.
    counter = tmp_path / "fallback-calls.log"
    setup = tmp_path / "older-checker.bash"
    setup.write_text(
        'python() {\n'
        '  if [[ "$1" == "-m" && "$2" == "ooxml_integrity" && "$3" == "check" ]]; then\n'
        '    if [[ "$4" == "--help" ]]; then\n'
        '      command python "$@" | grep -v -- "--json-out"\n'
        '      return 0\n'
        '    fi\n'
        '    for arg in "$@"; do\n'
        '      if [[ "$arg" == "--json-out" ]]; then\n'
        '        echo "ooxml-integrity: error: unrecognized arguments: --json-out" >&2\n'
        '        return 2\n'
        '      fi\n'
        '    done\n'
        f'    echo call >> "{counter.name}"\n'
        f'    if [[ "${{!#}}" == "--json" ]]; then cp "{one_warning.name}" "{tmp_docx.name}"; fi\n'
        '  fi\n'
        '  command python "$@"\n'
        '}\n', encoding="utf-8")
    monkeypatch.setenv("BASH_ENV", setup.name)
    result, outputs = _check_step(tmp_path, {
        "files": tmp_docx.name, "fail-on": "warn",
        "json-report": "report.json", "sarif": "report.sarif",
    })
    assert result.returncode == 1, result.stdout + result.stderr
    assert (outputs["exit-code"], outputs["warnings"]) == ("1", "1")
    assert counter.read_text(encoding="utf-8").splitlines() == ["call", "call"]
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert [f["code"] for f in report["files"][0]["findings"]] == ["TXT002"]
    sarif = json.loads((tmp_path / "report.sarif").read_text(encoding="utf-8"))
    assert [f["ruleId"] for f in sarif["runs"][0]["results"]] == ["TXT002"]


@pytest.mark.parametrize("previous", [False, True], ids=["new-json", "existing-json"])
def test_action_reports_failure_to_write_sarif(tmp_path, one_warning, previous):
    (tmp_path / "directory").mkdir()
    report = tmp_path / "report.json"
    if previous:
        report.write_text('{"previous":true}', encoding="utf-8")
    result, outputs = _check_step(tmp_path, {"files": one_warning.name, "fail-on": "error",
                                             "json-report": "report.json", "sarif": "directory"})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2"
    assert "reports-ready" not in outputs
    assert "--sarif" in result.stderr
    if previous:
        assert report.read_text(encoding="utf-8") == '{"previous":true}'
    else:
        assert not report.exists()
    assert "No findings at or above" not in (tmp_path / "step-summary.md").read_text(encoding="utf-8")


def test_action_reports_failure_to_publish_json(tmp_path, one_warning):
    destination = tmp_path / "directory"
    destination.mkdir()
    result, outputs = _check_step(tmp_path, {"files": one_warning.name,
                                             "json-report": destination.name, "sarif": "report.sarif"})
    assert result.returncode == 2, result.stdout + result.stderr
    assert outputs["exit-code"] == "2"
    assert "reports-ready" not in outputs
    assert list(destination.iterdir()) == []
