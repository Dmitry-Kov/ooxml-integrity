# 0.15.0 validation

The [publication record](publication.json) links the tag, release jobs,
distribution hashes and demo files to this version. The candidate checks
below were performed before publication.

The [upgrade notes](../../../docs/releases/0.15.0.md) describe the changes
since 0.14.2. These local checks reuse stored documents and labels. They
include no new editor runs or independent assessments of visual layout.

| Check | Result and scope |
| --- | --- |
| [Labelled DOCX corpus](docx-beta.json) | 50 sources and 220 pairs. No label mismatches. At ERROR level there were 111 true positives, no false positives and no false negatives on these pairs. |
| [Revision checks](revisions.json) | 30 revision pairs and 168 saved output pairs met the [declared expectations](../../docx-first-addition/PROTOCOL.md). The three specified Word outputs now have a first-addition `FID002` INFO. Another 45 attempts had no output to evaluate. |
| [Public regression corpora](public-corpora.json) | The 0.14.2 and candidate wheels produced identical ordered single-file findings on 1,887 DOCX paths and 610 presentation paths. Neither scan crashed. These checks used the same local fonts. |

The corpus checks measure raw findings. The baseline tests separately
exercise the decision to retain or suppress a finding. In particular,
they cover loss of the last tracked [text](../../../tests/test_revision_text.py)
or [note revision](../../../tests/test_note_revisions.py), and
[escalating overlap on same-named boxes](../../../tests/test_pptx_baseline_shapes.py).

The [local validation record](validation.json) identifies the candidate
archives and test environment. These checks establish neither publication
nor performance on independent customer documents.
