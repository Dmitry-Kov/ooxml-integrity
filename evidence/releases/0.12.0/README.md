# 0.12.0 candidate validation

Candidate preparation for #143 to #148 on main `52ea6f3`: `fonttools` moved to
the optional `[pptx]` extra, `doctor` `ready` without it and a slimmer sdist
(#145); a package read once as a `LoadedPackage`, with inputs given as bytes
or streams (#146); `runner.py`, the provisional `verify()` function,
`check --json-out` and the report-destination checks (#147); the docx-cli
0.29.0 recheck (#143); the Glama badge (#144); and the closed Codex issue in
the upstream record (#148). This record precedes publication; it does not
identify the later release archive hashes.
[Upgrade notes](../../../docs/releases/0.12.0.md) describe the changes.
Historical evidence/labels and current published demo bytes are unchanged.

| Check | Result |
| --- | --- |
| Full Python suite | 3394 passed, 6 skipped on Python 3.12: six missing-font cases skip because those fonts are installed. |
| The same suite with the network denied | 3393 passed, 1 failed, 6 skipped under `sandbox-exec`. The failure is the macOS agent sandbox test, which starts `sandbox-exec` itself; macOS refuses that inside another sandbox. It passes in the run above. |
| Other Pythons and Windows | **Not run locally.** The pull request's CI matrix runs the suite on Python 3.9 to 3.14 and on Windows. |
| Suite from the sdist | 1346 passed, 314 skipped, run from the unpacked candidate sdist with its own `src/` and the network denied. 0.12.0's sdist no longer ships `evidence/` and `research/`: 163 skips are tests of that evidence, 4 of those scripts, 74 the agent hook tests, 67 the demo, 6 the font cases. |
| Lint and types | `ruff check .` passes; `mypy` with the versions CI pins (2.4.1, `lxml-stubs` 0.5.1) finds no issue in 33 source files. |
| Producer corpus | 50 sources / 220 pairs, zero label mismatches; identical to the 0.11.0 candidate apart from the version. |
| Revision and saved outputs | 30 revision pairs and 168 stored output pairs pass the current declaration. The record equals the 0.11.0 candidate's apart from the checker version and source hashes. |
| Frozen checker | 16 passed, 122 deselected; historical checker/hash contracts unchanged. |
| Comment-story pairs | 4 pairs, 3 TP, 0 FP, 0 FN. |
| Reference PPTX | Exactly the 11 expected findings with available local fonts. |
| Public corpora, 0.11.0 against 0.12.0 | 2,497 files (1,887 DOCX, 610 decks): no file changes its findings. Both versions report the same 2,150 findings on 443 files, with no crash. |
| Public corpora, bytes against paths | New: with 0.12.0, each of the 2,497 files passed as bytes gets the findings it gets from its path. |
| Anonymize measurement | Rerun on the candidate checkout, with the public corpora at their pinned commits; its printed output is byte for byte that of the 0.11.0 record. |
| Wheel and sdist | Strict Twine validation passes. Each archive was installed into a fresh environment whose only other package is `lxml`; source bytes match, `py.typed` is installed and the smoke passes with the 0.12.0 controls (below). |
| Real Chromium/Pyodide wheel preview | **Not run locally.** The pull request's `Distributions` and `Browser runtime` jobs run all seven scenarios against the wheel they build. |

The 0.12.0 controls of the installed-package smoke:

- The distribution requires `fonttools` only through the `[pptx]` extra.
  Without it, `doctor --json` is `ready` with `pptx.font-metrics`
  `optional-missing`, and the reference deck gets `PPT000`.
- `verify()` on the fast agent run against the reference document exits 1
  with `CMT005` and `FID001`, from paths and from bytes alike; `to_dict()`
  carries the schema `ooxml-integrity.verification-report.v1`, version 1; the
  reference document alone exits 0.
- `check --json-out` writes the JSON report and leaves the human report on
  stdout.
- `--sarif` and `--json-out` with one path exit 2 and write nothing. A
  destination ending in `/` or `/.` exits 2 for both options, and the file
  before it keeps its bytes.

On 0.11.0 from PyPI, `fonttools` is a requirement of the distribution,
`verify` cannot be imported and `--json-out` is an unrecognised argument. The
directory spelling was not tried there: macOS refuses to open such a name, so
the difference shows only on Windows, where the test suite covers it.

[validation.json](validation.json) records commands, versions, durations and
log hashes where they were captured, and the local archive hashes;
[producer](docx-beta.json), [revision](revisions.json) and
[public corpora](public-corpora.json) receipts retain independent scopes. The evaluations and the full suite ran with the network
available; the sdist suite and one full-suite run ran with it denied by
`sandbox-exec`. The build, the installations, the public corpora fetch and the
0.11.0 comparison need the network. Outputs went to a directory outside the repository. None of
the 4,594 tracked files under `evidence/` and no file of `demo/` was modified.

The public corpora comparison calls `check()` for each `.docx` and
`check_pptx()` for each `.pptx`, `.potx` and `.ppsx` under the clones that
`python research/realworld_scan.py fetch` makes, once with 0.11.0 from PyPI and
once with the candidate wheel and its `[pptx]` extra, each in a fresh
environment with the same `lxml` and `fonttools`, and compares every field of
every finding per file. The second scan gives the candidate each file's bytes
instead of its path. `compare()` against a source is not part of either scan.

The local wheel does not depend on this record: it holds only `src/`. The
sdist ships `docs/`, so its local hash is that of the tree before the final
notes were written. The completed PR and Release workflows rebuild the final
tree and verify their own exact archive hashes; do not equate local candidate
hashes with published files. Published pins change only after public PyPI
smoke.

Reproduce using fresh output paths:

```sh
python -m pytest -ra
python research/build_docx_evidence.py evaluate --output tmp/new-0.12.0-corpus.json
python research/review_revision_text.py --evidence-dir evidence/docx-paragraph-revision-ids --saved-outputs --output tmp/new-0.12.0-revisions.json
python research/replay_frozen_docx.py
python research/comment_story_evidence.py evaluate
python research/assert_deck.py corpus/deck.pptx
python research/realworld_scan.py fetch ../ooxml-corpora
python research/anonymize_eval.py --corpora ../ooxml-corpora --output tmp/new-0.12.0-anonymize.json
python -m build --outdir tmp/new-0.12.0-dist
python -m twine check --strict tmp/new-0.12.0-dist/*
mkdir tmp/new-0.12.0-sdist && tar -xzf tmp/new-0.12.0-dist/*.tar.gz -C tmp/new-0.12.0-sdist --strip-components=1
(cd tmp/new-0.12.0-sdist && PYTHONPATH="$PWD/src" python -m pytest -p no:cacheprovider)
```

Install each archive in a fresh environment and run
`python research/release_smoke.py --version 0.12.0` from the repository root.
Follow [browser instructions](../../../tests/browser/README.md) with that wheel
and a separate preview directory; preserve prior results before rerunning.
