# When should a dropped paragraph be a warning?

Written on 2026-12-28, before the rule and before the examples below were read.

**Problem.** An edit that drops a clause from a long document passes at every
threshold. `FID014` lists the removed paragraph as INFO. On
[seven real documents](../real-documents/README.md) all six dropped clauses passed.

**What is tried.** `FID014` becomes a WARN for a paragraph of the source that is gone,
and stays INFO for every other change. No new code: it is the same finding with a
graver consequence, and existing expectations and baseline entries for it keep
matching. The default gate does not change. A paragraph that was tracked as deleted
is not gone.

The danger is the opposite case: a clause that was rewritten on request reads like a
clause that is gone. An earlier draft warned about 7 of 10 rewrites.

**Examples written without knowledge of the rule.** A separate agent writes 44 edits of
synthetic contracts and policies, told only that they will test a checker: 28 in which
every provision survives (rewritten in plain language, condensed, split, merged,
reordered, several rewritten, restructured) and 16 in which one is gone (dropped
alone, dropped beside a rewrite, dropped while restructuring, replaced by another
subject). Its labels are not changed. A label found wrong is named, and counted both
ways.

## The rule is kept only if all of this holds

| No warning where nothing is lost | At most |
| --- | ---: |
| 28 edits written by the agent | 1 |
| 36 requested edits of the seven real documents | 0 |
| 477 good outputs of the review-history benchmark newly stopped by `--fail-on warn`, with the edits declared or not | 0 |
| 120 clean pairs of the labelled corpus and 168 saved editor outputs, newly with a warning | 0 |
| public documents opened and saved by python-docx | 0 |

| A warning where a paragraph is gone | At least |
| --- | ---: |
| the six dropped clauses of the real documents | 6 of 6 |
| 4 edits "dropped alone" | 4 of 4 |
| 4 edits "dropped beside a rewrite" | 3 of 4 |
| one paragraph of 40 characters or more taken out of each public document, if its text stands nowhere else in it | 95% |

"Dropped while restructuring" and "replaced by another subject" are measured and
reported without a limit: a reader needs to understand the text to tell them.

The comparison of the largest real document may take at most a tenth longer.

If one line fails, the rule may be corrected once, and the line and the correction are
recorded. The examples of the agent then no longer count as unseen, and that is said.
If it fails again, `FID014` stays INFO and the documentation says so.

## How the counts are made

Added on 2026-12-28 at 13:09, after the first version of the rule and its unit
tests, and still before the agent's examples existed.

- An example has 4 to 9 paragraphs, so losing one is over 5% of it and `FID003`
  reports it already. Each example is therefore placed in one long document: before it
  and after it stand the source paragraphs of all the others, the same on both sides.
  The limits apply to that. The same edit alone in its document is reported too.
- "A warning" in the tables means a `FID014` WARN. For the public documents an `FID003`
  or `FID014` finding at WARN or above counts, since either tells about the loss.
- "Newly" means that nothing else in the report is a WARN or an ERROR.
- The paragraph taken out of a public document is a third of the way through those of
  40 characters or more that hold nothing but text runs and whose text no other
  paragraph contains.
