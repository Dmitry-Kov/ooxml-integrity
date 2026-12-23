# New words beside a pending revision

A fifth independent review of the change behind
[every joint of a revision](../docx-revision-joints/README.md) found two losses that
still passed and one harmless edit that failed. All were reproduced before anything
was changed. Nothing was released with them. This record covers `FID005`–`FID007`.

| What went wrong | Now |
| --- | --- |
| `original` is a pending deletion before `contract`. The edit types `sales` between them without a space. Accepting gives `the sales contract`, and rejecting gives `originalsales contract`. The edit was a WARN with exit 0, and so was `signedoriginal` on the other side. | ERROR |
| ` final ` is a pending insertion, and both words around it are replaced. The space before it goes. Accepting gives `our final estimate`, rejecting gives `ourestimate`, and the edit was a WARN. | ERROR |
| A pending space stands between two words. Both are replaced and the space stays, so nothing runs together in either reading. The edit was an ERROR. | WARN |

The first was there in the versions before as well.

## What is compared

[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) still compares
joints: the places where two characters stand side by side once every revision is
accepted, or once every one is rejected, and a revision has to do with it. What
changed is how a joint is found again.

- Words typed between two characters leave two joints. Both have to keep their words
  apart. A space on the far side of the new word no longer stands in for one that is
  gone on the near side.
- A joint is also found by the characters of the revision beside it, and by those
  that were left out in it. So it is compared when both ordinary words around it are
  new.
- A pending space without any words is the one that stands between the same
  characters as before.
- What a reader who accepts everything sees at one joint excuses a loss there, and
  not one at the next joint.

A word typed onto an *insertion*, or into one, shows without rejecting anything. That
is still part of the rewording.

## Against an independent reading

The script writes 50,000 random texts in which every character has a name, so no
matching is needed to know which is which. Words are typed next to revisions and into
them, and the words around a revision are replaced or taken out. A quarter of the
revisions are only a space. A second function works out whether two characters met or
parted where only the reader who rejects everything sees it.

| Two characters met or parted unseen | Texts | Now | Before |
| --- | ---: | --- | --- |
| no | 42,492 | WARN in all | ERROR in 353 |
| yes | 4,844 | ERROR in all | WARN in 1,693 |

"Before" is commit `64c0399` of the same pull request. The other 2,664 texts have no
revision at all. The texts are short and artificial: these are kinds of change, not
rates.

## Earlier measurements

Measured on 2026-12-23 with the development checkout after 0.15.0.

[The script of the last record](../docx-revision-joints/measure.py) was run again
([output](results-joints-script.json)). All 3,958 losses its own reading knows are an
ERROR as before. Of the 33,903 other texts 14 are an ERROR now. In 13 of them two
characters of the rejected reading got a space between them, and a reader who accepts
sees a new space only at another joint nearby. The reading in that script counted the
two as one place. The last one is under Limits.

[The script before it](../docx-revision-borders/measure.py) gave the same answers
([output](results-borders-script.json)):

- the 636 review-history captures, at both thresholds, with and without declared
  edits: 57 of 69 damaged and 56 of 477 completed blocked by default, 67 and 12 with
  declared edits;
- 220 labelled pairs, error level: 95 true positives, 0 false positives, 16 false
  negatives;
- 1,811 public files, unchanged and with one story reworded or emptied, and the
  public headers and notes with pending revisions;
- 80,000 random texts whose spaces cross the borders of revisions;
- 26 synthetic files saved by Word with their revisions pending: `FID008` in 4, a
  known separate defect.

Only the times, the memory and the digest of the checker's code differ. No answer
for a capture or a public file changed, so this shows that nothing else moved and says
nothing about how often these cases occur.

The keys of `FID018` did not change: 15,203 random pairs of texts have the ones
`64c0399` wrote. `fidelity.py` is the same file.

**Time.** A long revision is left out in one joint, and that joint is read once: 128,000
characters under two revisions take 1.6 seconds. The most costly case of the earlier
script, 100 by 100 notes with many revisions, takes about 8.6 seconds, as before.

## Word for Mac

Word 16.118 read the files of the review with every revision accepted and with every
revision rejected. [Its texts](word-readings.json) are the review's observations, with
a digest of the parts of each of the 40 files. Word was not opened again for this
change. In 22 of the 34 comparisons they give, rejecting everything in Word runs two
words together, and those 22 are an ERROR. The other 12 are a WARN.

## Limits

- A space that matters only when neighbouring revisions are decided differently is
  not reported, as before.
- Two ordinary words that already touched deleted text are taken out together with the
  space between them: `LXY`, `s A`, `C` becomes `LXYC` once everything is rejected.
  That is an ERROR when a revision stood in that space, although each of the two
  removals is visible.
- A word is found again by its spelling, as before.
- One build of Word for Mac was asked.

## Reproduce

```sh
python evidence/docx-revision-neighbours/measure.py > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here, with `--earlier` naming the `src` directory of `64c0399`.
