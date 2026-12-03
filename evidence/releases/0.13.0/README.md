# 0.13.0 candidate validation

Candidate preparation on `main` (`4c29f14`, PR #152): lazy presentation font
loading in the browser demo, one-to-one tracked story matching (`FID004`–`FID007`),
swapped review comment anchor detection (`FID017`), footnotes resolved through
the main document's footnotes relationship (`FTN001`–`FTN003`) and primary
`mc:AlternateContent` branch, SARIF rule descriptions and canonical default
levels, SpreadsheetML `PKG006` diagnostic and extended Office report-destination
guard, `fix` and `doctor` tools in `ooxml-integrity mcp`, and three upstream
benchmark reproductions recorded in `docs/upstream.md`.
[Upgrade notes](../../../docs/releases/0.13.0.md) describe the changes.
Historical evidence, labels and current published demo pins remain unchanged.

| Check | Result |
| --- | --- |
| Full Python suite | 3,454 passed, 6 skipped on Python 3.12 (six missing-font cases skip because those fonts are installed; the nested macOS `sandbox-exec` test runs outside an outer sandbox). |
| Suite from the sdist | 1,404 passed, 317 skipped from the unpacked candidate sdist with its own `src/`. |
| Lint and types | `ruff check .` passes; `mypy` finds no issues in 34 source files. |
| Producer corpus | 50 sources / 220 pairs, zero label mismatches ([docx-beta.json](docx-beta.json)). |
| Revision and saved outputs | 30 revision pairs and 168 stored output pairs pass the current declaration ([revisions.json](revisions.json)). |
| Frozen checker | 16 passed, 122 deselected; historical checker/hash contracts unchanged. |
| Comment-story pairs | 4 pairs, 3 TP, 0 FP, 0 FN. |
| Reference PPTX | Reports the 11 expected findings with available local fonts. |
| Public corpora, `0.12.0` against `0.13.0` | 2,497 files (1,887 DOCX, 610 decks): zero files change findings; both versions report 2,150 findings on 443 files with no crash, and all 2,497 files passed as `bytes` match path inputs ([public-corpora.json](public-corpora.json)). |
| Wheel and sdist | Strict `twine check --strict` passes; both fresh installations (`lxml` only) pass `research/release_smoke.py --version 0.13.0` including `0.13.0` controls ([validation.json](validation.json)). |
| Browser runtime / other platforms | Executed by the pull request's `Distributions`, `Browser runtime` and `CI` workflows. |
