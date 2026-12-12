# Local record for a DOCX trial

Keep this worksheet with the document owner. A blank worksheet or a run on
the example contract contributes no independent evidence. Use the
[pilot guide](pilot.md) for installation and the check command.

## Before checking

Choose one new document from a template family that was not used to develop
the rules. For example, try a phrase or a table cell with an existing
comment, as in tasks K1 and K2 of the
[review-history protocol](../evidence/review-history-benchmark/PROTOCOL.md#tasks).
Keep the original and output locally. Use a separate copy for inspecting
accepted and rejected changes.

| Record locally | Your notes |
| --- | --- |
| Case ID, template family, editor or generator and version | |
| Intended edit, location, deliberately accepted or rejected revisions | |
| Comment, pending change or note that must survive | |
| Checker version or commit, configuration and failure threshold chosen in advance | |

Inspect the result **before reading the checker report**. Record yes, no,
unknown or inapplicable for each question. A second reviewer can record a
separate assessment before comparing notes.

- Did the requested change occur at the intended location?
- Does the comment still select the right words or cell?
- Can you still accept or reject the existing revisions individually?
- Do the expected notes and their references still correspond?

Save the assessment and the method you used. Record disagreements separately.

## After checking

| Record locally | Your notes |
| --- | --- |
| Did the comparison complete? Record exit code, relevant rule codes and coverage gaps. | |
| Which independently observed defects did the corresponding rules identify or miss? | |
| Which findings were unrelated, false alarms or still unclear? | |
| Did the threshold block this result? What action did you take? | |
| Setup and review time, repeated on a new pair after 7 or 28 days | |

A block for an unrelated reason does not establish detection of the defect.
Count an incomplete comparison separately. Keep repeated edits of the same
source grouped together. After tuning a rule on this pair, use it for
regression testing and choose a fresh family for the next independent check.
