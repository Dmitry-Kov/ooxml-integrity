# Footnote and endnote reference evidence

The candidate matches the construction labels on all 28 synthetic pairs. The
v0.13.1 checker disagrees on 14 pairs. A separate inspection of 986 stored
tool outputs found six orphaned footnotes, each confirmed in the package XML.
Word for Mac then opened the source and the 28 outputs: it refused 18 of the 22
defect files and lists no note of the mutated kind in the other four
([Word check](word-check/README.md)).

## Construction and scoring

The [source copy](sources/review-a.docx) is byte-identical to the
[review-history source](../review-history-benchmark/sources/review-a.docx).
Its main document contains one footnote reference and one endnote reference,
both with ID `1`. Each reaches one ordinary definition with a nonempty body.
Each reference occupies its own run with its character style.

For each kind, the builder writes a byte-identical control, two controls
that preserve the link by renaming the part or changing the reference ID to
`+01`, and eleven mutations. The renamed part is `notes/{kind}-annotations.xml`
at the package root. Its bytes are preserved and both its internal relationship
target and content type override are updated. The duplicate relationship has
a distinct Id and its own target and override. The loss-of-reference mutations
remove the entire run. Mutated packages have fixed ZIP metadata and use stored
members. The [manifest](manifest.json) records the file hashes, mutation and
reason for every label.

Labels were declared before evaluation from the XML construction, the
[rule definitions](../../docs/rules.md) and the
[support matrix](../../docs/support-matrix.md). Scoring follows the
[DOCX beta protocol](../docx-beta/README.md). Each pair combines `check(output)`
with `compare(source, output)`. A comparison that cannot run contributes
`FID000` ERROR. INFO findings are excluded. A match requires the same code
and severity. An occurrence can be matched only once. Additional occurrences
count as false positives and missing ones as false negatives.

## Synthetic results

| Checker | TP | FP | FN | Pairs matching their full label |
| --- | ---: | ---: | ---: | ---: |
| v0.13.1 (`732c8809`) | 30 | 1 | 22 | 14 / 28 |
| Candidate (`cb05eed7`) | 52 | 0 | 0 | 28 / 28 |

The candidate matches all 30 labelled note-rule occurrences and all 22
accompanying fidelity or package findings. The [baseline](baseline.json) and
[candidate](candidate.json) receipts include each finding, totals per rule,
the Git commit, the hash of each checker source file, and the runtime
(Python 3.12.16, lxml 6.2.1, macOS 27.2.1 arm64). Both checkers report the
package version `0.13.1`. The commits identify the two implementations.

All listed findings are ERROR unless marked `(warn)`. A dash means no actionable
findings. Removing a reference run loses the only reference of its kind
(`FID001` ERROR) and one of five main-document character style references
(`FID001` WARN).

| Pair | Construction label | v0.13.1 | Candidate |
| --- | --- | --- | --- |
| `footnote-control` | — | — | — |
| `footnote-renamed-part-control` | — | — | — |
| `footnote-padded-id-control` | — | — | — |
| `footnote-lost-reference` | `FID001`, `FID001` (warn), `FTN002` | `FID001`, `FID001` (warn), `FTN002` | `FID001`, `FID001` (warn), `FTN002` |
| `footnote-lost-definition` | `FID005`, `FTN001` | `FID005`, `FTN001` | `FID005`, `FTN001` |
| `footnote-duplicate-unreferenced` | `FID001`, `FID001` (warn), `FTN002` ×2 | `FID001`, `FID001` (warn), `FTN002` | `FID001`, `FID001` (warn), `FTN002` ×2 |
| `footnote-missing-id` | `FTN001`, `FTN002` | `FTN001`, `FTN002` | `FTN001`, `FTN002` |
| `footnote-non-decimal-id` | `FTN001`, `FTN002` | `FTN001`, `FTN002` | `FTN001`, `FTN002` |
| `footnote-nbsp-id` | `FTN001`, `FTN002` | — | `FTN001`, `FTN002` |
| `footnote-relationship-duplicate` | `FID000`, `FTN003` | `FID000`, `FTN003` | `FID000`, `FTN003` |
| `footnote-relationship-external` | `FID000`, `FTN003` | `FID000`, `FTN003` | `FID000`, `FTN003` |
| `footnote-relationship-missing-target` | `FID000`, `FTN003`, `REL002` | `FID000`, `FTN003`, `REL002` | `FID000`, `FTN003`, `REL002` |
| `footnote-wrong-root` | `FID000`, `FTN003` | `FID000`, `FTN003` | `FID000`, `FTN003` |
| `footnote-relationship-removed` | `FID000`, `FTN001` | `FID000`, `FTN001` | `FID000`, `FTN001` |
| `endnote-control` | — | — | — |
| `endnote-renamed-part-control` | — | `FID006` | — |
| `endnote-padded-id-control` | — | — | — |
| `endnote-lost-reference` | `END002`, `FID001`, `FID001` (warn) | `FID001`, `FID001` (warn) | `END002`, `FID001`, `FID001` (warn) |
| `endnote-lost-definition` | `END001`, `FID006` | `FID006` | `END001`, `FID006` |
| `endnote-duplicate-unreferenced` | `END002` ×2, `FID001`, `FID001` (warn) | `FID001`, `FID001` (warn) | `END002` ×2, `FID001`, `FID001` (warn) |
| `endnote-missing-id` | `END001`, `END002` | — | `END001`, `END002` |
| `endnote-non-decimal-id` | `END001`, `END002` | — | `END001`, `END002` |
| `endnote-nbsp-id` | `END001`, `END002` | — | `END001`, `END002` |
| `endnote-relationship-duplicate` | `END003`, `FID000` | — | `END003`, `FID000` |
| `endnote-relationship-external` | `END003`, `FID000` | — | `END003`, `FID000` |
| `endnote-relationship-missing-target` | `END003`, `FID000`, `REL002` | `REL002` | `END003`, `FID000`, `REL002` |
| `endnote-wrong-root` | `END003`, `FID000` | `FID000` | `END003`, `FID000` |
| `endnote-relationship-removed` | `END001`, `FID000` | — | `END001`, `FID000` |

### Differences from the labels

- On ordinary footnotes, v0.13.1 reported one orphan instead of two for
  duplicate unreferenced definitions. It also accepted a reference padded with
  U+00A0, missing both the invalid reference and the orphaned definition.
- On endnotes, v0.13.1 missed all 15 labelled `END001`–`END003` occurrences.
  It also missed `FID000` for the duplicate, external, missing-target and
  removed relationship. Its one false positive was `FID006` on the renamed
  control, where the related part still contains the original body.
- The candidate has no discrepancies on these labels. The construction labels
  were retained for both evaluations.

## Stored tool outputs

The [capture receipt](captures.json) covers every DOCX under the two
`captures/` directories, counted once per path, including repeated tool runs.
Reference presence is based on main-document XML and the primary branch of
`mc:AlternateContent`. Every output was inspected with the candidate's
`check()` for all six FTN and END rules.

| Capture tree | DOCX | With footnote references | With endnote references | With both | FTN / END findings |
| --- | ---: | ---: | ---: | ---: | ---: |
| review-history-benchmark | 784 | 782 | 409 | 407 | 6 / 0 |
| review-history-recheck | 202 | 202 | 100 | 100 | 0 / 0 |
| Total | 986 | 984 | 509 | 507 | 6 / 0 |

The main documents contain 1,457 footnote references and 509 endnote references.
All six findings were `FTN002` ERROR. Each row below occurred in both
`python-docx-setter-1` and `python-docx-setter-2` in the benchmark tree.
For each file, its unique internal footnotes relationship led to the
definitions shown. The receipt records the path, SHA-256, finding and XML
evidence separately for every occurrence.

| Output in each setter run | Ordinary definition IDs | Main-document reference IDs | Confirmed orphan |
| --- | --- | --- | --- |
| `K1-S1-plain.docx` | 1, 2 | 2 | 1 |
| `K3-S1-plain.docx` | 1, 2 | 1 | 2 |
| `K3-S2-plain.docx` | 1 | none | 1 |

## Scope and limits

The synthetic pairs start from one document and change one kind of note at a
time. They cover invalid reference IDs against a valid definition. Invalid
definition IDs, matching invalid values on both sides, and a broader range of
documents or editing tools remain unmeasured here. The labels and both
receipts were produced without opening Word. The
[Word check](word-check/README.md) that followed used one build of Word for
Mac and read its object model: rendering and note numbering were not
assessed, and Word did not open the 986 stored tool outputs. The capture survey reviews emitted findings. Its six confirmed
findings do not establish recall on the stored outputs or on other documents.

## Reproduce

Run from the repository root in the development environment. The builder and
receipt writer refuse to replace the stored dataset. These commands write new
files under a temporary directory outside the checkout. The historical
evaluation exits with code 1 after writing its receipt because it disagrees
with the labels.

```sh
work=$(mktemp -d)
py=.venv/bin/python
candidate=cb05eed7ede446e549775ff260a4761904fbfda0
mkdir "$work/tag" "$work/candidate"
git archive v0.13.1 src/ooxml_integrity | tar -x -C "$work/tag"
git archive "$candidate" src/ooxml_integrity | tar -x -C "$work/candidate"

"$py" research/note_reference_evidence.py build --directory "$work/rebuilt"
cmp "$work/rebuilt/manifest.json" evidence/docx-note-references/manifest.json
PYTHONPATH="$work/tag/src" "$py" research/note_reference_evidence.py evaluate \
  --checker-ref v0.13.1 --output "$work/baseline.json"
PYTHONPATH="$work/candidate/src" "$py" research/note_reference_evidence.py evaluate \
  --checker-ref "$candidate" --output "$work/candidate.json"
PYTHONPATH="$work/candidate/src" "$py" research/note_reference_evidence.py captures \
  --checker-ref "$candidate" --output "$work/captures.json"
"$py" -m pytest tests/test_note_reference_evidence.py
```
