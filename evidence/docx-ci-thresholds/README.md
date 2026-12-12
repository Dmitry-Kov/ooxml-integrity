# When would CI have blocked the edit?

We replayed the [original review-history captures](../review-history-benchmark/README.md)
on 2026-12-12 using the development checkout after 0.14.2 (baseline v4),
CPython 3.12.16 and lxml 6.2.1. Each policy column counts outputs for which
the public Python `verify()` API returned exit code 1 with the specified policy.
Both modes compare against the original. The planned mode also declares
the [requested changes](../../research/review_history_expectations.py) using
the task and its source, including tracked edits and expected paragraph text.

| Original classification | Outputs | Default, error | Default, warn | Planned, error | Planned, warn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Review history damaged | 69 | 39 | 61 | 41 | 69 |
| History preserved, task incomplete | 30 | 4 | 8 | 22 | 26 |
| History preserved, task completed by external tool or agent | 477 | 116 | 116 | 12 | 12 |
| History preserved, task completed by reference implementation | 60 | 14 | 14 | 0 | 0 |

With the planned edits, a job failing on errors would still let 28 damaged
outputs through. Including warnings blocked those outputs. The table counts
blocked attempts regardless of which finding triggered the block.

## Why CI blocked 12 completed edits

Both planned thresholds blocked the same 12 of 477 external attempts
labelled completed and preserved. We matched each
blocked capture by path and SHA-256 to the [recorded Word for Mac
check](../fix-repairs/word-check/README.md). Word refused five files, opened
three without showing the requested reply, and showed no difference in the
tested revision operations for four.

| Captures | Attempts | Errors | Observations in Word for Mac 16.113.4, build 26100421 |
| --- | ---: | --- | --- |
| Codex K5, S1 | 5 | `PKG010`, `CMT005` | Word refused all five. A [single-change test on capture 2](../review-history-benchmark/word-check-content-type/README.md) isolated the wrong content type for `commentsExtended.xml`. Correcting it opened the file. The reply appeared only after anchoring. |
| Codex K5, S2 and OpenCode K5, S1 and S2 | 3 | `CMT005` | Word showed the reply in the repaired copy only. The original linked the reply to its parent but lacked the document anchor. |
| adeu 3.0.6 K4 tracked, S1 and S2 | 4 | `REV001` | Two fragments shared a revision ID. Renumbering preserved the listed revisions and the recorded results of accepting and rejecting each individually. Tools that address revisions by ID may still encounter ambiguity. |

Two of the five refused outputs also had a `STY001` warning. It caused no
additional blocks. The [per-attempt results](reviewed.json) count each code
once per output, so the code counts overlap.

The [frozen protocol](../review-history-benchmark/PROTOCOL.md) checks the
reply's thread link and the new top-level comment's anchor. It does not
require the reply's own anchor, an accepted package content type or unique
revision IDs. Its labels stand. Eight blocks correspond to observed user
impact on this build. The other four warrant review if the workflow depends
on revision IDs. This post-hoc check covers repeated attempts on two
documents and one Word build. It gives no false-positive rate for other
workflows.

## Limits

The unit is an output from one attempt. The 30 tasks use two source contracts.
The 69 damaged outputs contain 39 distinct file hashes. Repeated attempts
are dependent. A block may have an unrelated cause. These counts cannot
establish correct attribution of a defect or accuracy on unseen documents.

The [original protocol](../review-history-benchmark/PROTOCOL.md) and labels
are unchanged. No editor or model ran again. We excluded 132 unsupported and
42 rejected attempts without outputs. Damaged outputs take precedence over
task completion. The reference controls are separate from external successes.
There are no baselines or project overrides.

## Reproduce

Run from a checkout with the development dependencies installed. The
[script](../../research/review_history_thresholds.py) checks the frozen protocol
and captures first. It reads the existing labels and calls the checker for
each output under each policy, including unreadable files. The
[receipt](reviewed.json) identifies the local checker sources, measurement
script, evaluation, task data and
[recorded Word observations](../fix-repairs/word-check/observations.json)
by a combined digest. Use the same revision
with unchanged file bytes when comparing digests. Keep new receipts separate.

```sh
python research/review_history_thresholds.py > local-thresholds.json
git diff --no-index evidence/docx-ci-thresholds/reviewed.json local-thresholds.json
```

For a new workflow, record the edit and review the output independently
[before inspecting the checker report](../../docs/pilot-record.md).
