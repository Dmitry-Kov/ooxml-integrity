# A paragraph that is gone is a warning

An edit that drops a clause from a long document used to pass at every threshold:
the loss is below the 5% of `FID003`, and `FID014` listed it as INFO. `FID014` is now a
WARN for such a paragraph, so `--fail-on warn` stops the edit. The default gate does not
change.

Measured on 28 December 2026 with Python 3.12.16 and lxml 6.2.1, on the unreleased code
after 0.16.0. The [protocol](PROTOCOL.md) with the limits was written before the rule.
[results.json](results.json) has the counts.

## The rule

A paragraph of the main text gets the warning when all of this holds:

- it has 40 characters or more, and its text stands nowhere in the edited file, alone,
  inside another paragraph or as a tracked deletion;
- fewer new paragraphs stand in its place than were taken out;
- neither the new text in its place nor any one new paragraph elsewhere holds a quarter
  of its words, where a word counts more the fewer source paragraphs have it;
- `FID003` does not already report lost text.

Text that was only proposed, as someone's pending insertion, is left to `FID001` and
`FID002`. Headers, footers and notes have [their own rules](../docx-story-rewording/README.md).

## Results against the protocol

| No warning where nothing is lost | Limit | Warnings |
| --- | ---: | ---: |
| 28 edits written by an agent | 1 | 0 |
| 36 requested edits of [seven real documents](../real-documents/README.md) | 0 | 0 |
| 477 good outputs of the review-history benchmark, edits declared or not | 0 | 0 |
| 120 clean pairs and 168 saved editor outputs | 0 | 0 |
| 1,819 public documents opened and saved by python-docx | 0 | 0 |

| A warning where a paragraph is gone | Limit | Reported |
| --- | ---: | ---: |
| dropped clauses of the real documents | 6 of 6 | 6 of 6 |
| "dropped alone" | 4 of 4 | 4 of 4 |
| "dropped beside a rewrite" | 3 of 4 | 4 of 4 |
| one paragraph taken out of a public document | 95% | 308 of 309 |
| "dropped while restructuring" | none | 4 of 4 |
| "replaced by another subject" | none | **0 of 4** |

Comparing the largest real document, of 417,000 characters, takes as long as before:
1.9 to 2.1 seconds with either code, in three alternating runs of three edits.

Read the public documents with care. Most are short, so `FID003` reported 232 of the 309
losses. The new rule decided 77 and named the right paragraph in 76. The one it left as
INFO has 40 characters only with its leading spaces.

## What it does not do

- **It compares words, not meaning.** A clause replaced by one about another subject
  stands one for one in its place and stays INFO.
- **The margin is small.** On the 44 edits the share of a quarter could be 0.30 with the
  same result. At 0.35 two of the 28 harmless edits get a warning, at 0.20 one of the
  eight required losses is missed. The share was set before the edits existed and was
  not changed.
- **It can name one paragraph too many.** In one of the restructured procedures it named
  the lost rule and also one that was rewritten very freely.
- **A long removed section gives one warning for each paragraph.**
- In a short document an ordinary rewrite can lose 5% of the text. `FID003` then reports
  it, as before: 10 of the 28 harmless edits, each alone in its document.

## The examples

[edits.json](edits.json) (SHA-256 `f9b03cd8…`) was written and labelled by one agent, with
no second reader, and not changed. It was told only that the edits would test a
checker. It reported that it had also seen the project's instructions, recent commit
titles and a few lines of the conversation, which say that a warning about lost
paragraphs was being drafted but not how it works. All texts are synthetic and in
English.

After the examples had been read, one thing changed: a pending insertion that an edit
rejects no longer gets this warning on top of `FID001`. No limit had failed, and no count
changed.

Nothing was opened in Word.

```sh
python evidence/docx-lost-paragraphs/measure.py --real DIRECTORY --corpora DIRECTORY > results.json
```
