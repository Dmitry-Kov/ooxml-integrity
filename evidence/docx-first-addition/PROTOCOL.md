# First additions in the main DOCX story

This development check reuses stored pairs with their existing hashes and
labels. It measures the change in diagnostics for the same files. No editor
or model was run again.

Keep the [previous contract](../docx-paragraph-revision-ids/PROTOCOL.md)
with its [declared allowances](../docx-paragraph-revision-ids/expectations.json).
The only additional change is one required `FID002` INFO for the first
character style reference in each of the following stored Word outputs.

- `word/source-control`
- `word/adeu-shared-id`
- `word/unique-id-control`

Each of these three pairs previously had an empty finding list. Require the
complete ordered list for each pair, including the exact message, tag
`rStyle`, counts 0 and 1, and absence of additional fields. The
[declaration](expectations.json) specifies these additions by pair. The
other pairs retain the prior checks on all `FID002` findings. The earlier
contract must still reject these additions.

The three differences were identified by comparing the current checker
with the saved outputs before writing this declaration. They are informational
count changes. They give no evidence of lost content or incorrect edits.
Missing outputs remain unevaluated.

Run from the checkout with the development package active.

```sh
python research/review_revision_text.py --evidence-dir evidence/docx-first-addition --saved-outputs
python research/build_docx_evidence.py evaluate
python research/replay_frozen_docx.py
python -m pytest tests/test_first_addition.py tests/test_paragraph_revision_gate.py
```
