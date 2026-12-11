# 0.14.1 candidate validation

The candidate was prepared on 2026-12-11 from `533197d` after PRs #167–#170.
The [upgrade notes](../../../docs/releases/0.14.1.md) describe macro-enabled
PowerPoint inputs, coverage and the pre-commit hook. The checks below ran on
macOS 27.2.1 arm64 with Python 3.12.16.

| Check | Local result |
| --- | --- |
| Full Python suite | 3858 passed, 7 skipped in 157.86s. |
| Labelled DOCX producer corpus | 50 sources, 220 pairs and zero label mismatches. At ERROR level, 111 TP, 0 FP and 0 FN. [Producer receipt](docx-beta.json) |
| Revisions and saved outputs | 30 revision pairs and 168 stored editor-output pairs met the current expectations. [Revision receipt](revisions.json) |
| Note references and comment stories | The 28 note pairs produced 52 TP and the four comment-story pairs produced 3 TP, with zero FP or FN in either set. [Note references](../../docx-note-references/README.md) · [Comment stories](../../docx-comment-stories/README.md) |
| Historical checker replay | 16 passed, 122 deselected. |
| Reference deck | All 11 expected findings matched with Calibri available. |
| Templates and slide shows | All 14 synthetic variants matched their source in ordered findings, coverage and CLI exit status. All 14 stored templates and shows saved by PowerPoint matched the ordered findings on the corresponding seven saved presentations. [Inputs and labels](../../pptx-deck-kinds/README.md) · [PowerPoint saves](../../pptx-deck-kinds/powerpoint/README.md) |
| Lint and types | Ruff passed. Mypy found no issues in 34 source files. |
| Suite from the unpacked sdist | 1784 passed, 319 skipped in 80.93s. |
| Fresh installations | The wheel is built from the sdist. Both final archives passed `release_smoke.py --version 0.14.1` in separate environments with lxml 6.2.1 and no fonttools. The smoke checks cover the refusal of a macro-enabled deck by extension, by content type under a `.pptx` name and as bytes, its layout coverage, `FID000` under `--against`, and the findings on ordinary templates and slide shows. |
| Archive metadata | Wheel `METADATA` and sdist `PKG-INFO` matched byte for byte and passed validation with Python's `packaging` library. `twine check --strict` (twine 7.0.0) passed on both final archives. |
| Public corpora, `0.14.0` against the candidate | 2,497 files (1,887 DOCX, 610 decks), no crash. One file changes its findings: `keyframes.pptx` of Apache POI, a macro-enabled deck under a `.pptx` name, from eleven layout findings to one `PKG006`. Five files with a `.pptm` or `.ppsm` name, given by path, go from `PKG006` plus `REL003` to one `PKG006`. [Receipt](public-corpora.json) |
| Browser suite | **not verified locally**. The isolated preview contains the tested wheel. The sandbox denied the loopback listener on port 8766 required by Chromium. The Distributions workflow runs the browser suite on its candidate wheel. |

The [validation record](validation.json) gives the environment and SHA-256
hashes of the archives used for these local checks. The Office measurements
above replay stored files. This candidate run did not open PowerPoint or Word.
