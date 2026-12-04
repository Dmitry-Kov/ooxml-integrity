# 0.13.1 candidate validation

Candidate preparation on `main` (`8750cf6`, PRs #155, #150, #156): footnotes
resolved through the main document's typed `footnotes` relationship in
`compare()` and `coverage_for()` (`FID005`, `FID010`, `FID012`–`FID016`),
canonical decimal `w:id` comparison for footnotes (`FTN001`, `FTN002`), MCP
`fix` `destructiveHint: true` and active `policy.archive` limits in `doctor`
(MCP and CLI), SARIF `RULE_METADATA` default levels for `CMT001`/`CMT002`/
`PPT004`/`PPT007`, a 30-second `AbortController` font download timeout in the
browser demo, and `action.yml` `description` length kept below GitHub
Marketplace's 125-character limit.
[Upgrade notes](../../../docs/releases/0.13.1.md) describe the changes.
Historical evidence, labels and current published demo pins remain unchanged.

| Check | Result |
| --- | --- |
| Full Python suite | 3,465 passed, 6 skipped on Python 3.12 (six missing-font cases skip because those fonts are installed; the nested macOS `sandbox-exec` test runs outside an outer sandbox). |
| Suite from the sdist | 1,417 passed, 317 skipped from the unpacked candidate sdist with its own `src/`. |
| Lint and types | `ruff check .` passes; `mypy` finds no issues in 34 source files. |
| Producer corpus | 50 sources / 220 pairs, zero label mismatches ([docx-beta.json](docx-beta.json)). |
| Revision and saved outputs | 30 revision pairs and 168 stored output pairs pass the current declaration ([revisions.json](revisions.json)). |
| Frozen checker | 16 passed, 122 deselected; historical checker/hash contracts unchanged. |
| Comment-story pairs | 4 pairs, 3 TP, 0 FP, 0 FN. |
| Reference PPTX | Reports the 11 expected findings with available local fonts. |
| Public corpora, `0.13.0` against `0.13.1` | 2,497 files (1,887 DOCX, 610 decks): zero files change findings; both versions report 2,150 findings on 443 files with no crash, and all 2,497 files passed as `bytes` match path inputs ([public-corpora.json](public-corpora.json)). |
| Wheel and sdist | Strict `twine check --strict` passes; both fresh installations (`lxml` only) pass `research/release_smoke.py --version 0.13.1` including `0.13.1` controls ([validation.json](validation.json)). |
| Browser runtime | 7 passed in Chromium/Pyodide against the local candidate wheel preview; repeated by the pull request's `Distributions` and `Browser runtime` workflows. |
