# 0.14.0 candidate validation

The candidate was prepared on 2026-12-10 from `c027377` after PRs #159,
#161, #163 and #164. The [upgrade notes](../../../docs/releases/0.14.0.md)
describe the endnote checks, note ID handling and baseline v3 migration.
The receipts below recheck stored inputs with the candidate on Python 3.12.16
and macOS 27.2.1 arm64.

| Check | Local result |
| --- | --- |
| Full Python suite | 3,720 passed and 7 skipped. Six skips cover unavailable-font scenarios where the font is installed. One requires the optional local macOS agent runtime. |
| Labelled DOCX producer corpus | 50 sources, 220 pairs, zero label mismatches. At ERROR level, 111 TP, 0 FP and 0 FN. [Producer receipt](docx-beta.json) |
| Revisions and saved outputs | 30 revision pairs and 168 stored editor-output pairs passed the current expectation declaration. [Revision receipt](revisions.json) |
| Note references | All 28 labelled pairs matched, with 52 TP, 0 FP and 0 FN across the note, fidelity and package rules. [Dataset and labels](../../docx-note-references/README.md) |
| Comment stories | Four pairs, 3 TP, 0 FP and 0 FN. |
| Historical checker replay | 16 passed, 122 deselected. |
| Reference deck | All 11 expected findings matched, with Calibri available for measurement. |
| Lint and types | Ruff passed. Mypy reported no issues in 34 source files. |
| Tests from the unpacked sdist | 1,662 passed and 319 skipped with the sdist's own `src/` on `PYTHONPATH`. |
| Fresh installations | The wheel was built from the sdist. Both installed in separate environments with lxml 6.2.1 and passed `release_smoke.py --version 0.14.0`, including the new note and baseline controls. [Local archive hashes and checks](validation.json) |
| Archive metadata | Wheel `METADATA` and sdist `PKG-INFO` matched byte for byte and passed validation with Python's `packaging` library. `twine check --strict` (twine 7.0.0) passed on both archives. |
| Browser suite | **not verified locally**. The candidate wheel preview was generated. The environment denied the suite's loopback listener and could not reach the Pyodide CDN. The pull request's Distributions workflow runs the candidate wheel in Chromium. |

The [Word for Mac check](../../docx-note-references/word-check/README.md)
belongs to the note-reference dataset. The packaging checks used the stored
files. The pinned [public corpora](../../../docs/real-world-corpora.md) were
unavailable locally and were not rechecked for 0.14.0.

## Added after publication

The text above is the record of the candidate and is left as it was written.

On 2026-12-11 the public corpora were fetched at the pinned commits and
scanned with `0.13.1` and `0.14.0`, both installed from public PyPI:
2,497 files (1,887 DOCX, 610 decks), no crash, 2,150 findings on 443 files
with each version, and no file whose findings differ. The endnote check
evaluated 572 DOCX files (coverage item `docx.endnotes` is `checked`), 17 of
them with endnote references in the main document; none has an
`END001`–`END003` finding. Of the 578 files with an endnotes part, five are
Strict Open XML and were not read (`PKG009`), one of them with endnote
references, and one has endnotes only in its glossary. Nothing was opened in
Word and no comparison with a source was run. [Receipt](public-corpora.json).
