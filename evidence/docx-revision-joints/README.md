# Every joint of a pending revision

A fourth independent review of the change behind
[the spaces at the edges of revisions](../docx-revision-borders/README.md) found two
losses that still passed and one harmless edit that failed. All were reproduced
before anything was changed. Nothing was released with them. This record covers
`FID005`–`FID007` and `FID018`.

| What went wrong | Now |
| --- | --- |
| A pending insertion of one space stands between `now` and `here` and does not change. The ordinary space beside it goes, and a weekday is reworded elsewhere. Rejecting the insertion gives `nowhere`, and the edit was a WARN with exit 0. | ERROR |
| A pending space goes from one sentence to another. A baseline entry for that also hid a space that went to a third sentence. | Each place has its own key. |
| The word between two pending spaces is taken out, and both spaces stay. No words run together in either reading, and the edit was an ERROR. | WARN |

The first was there in the versions before as well. The second and the third came with
the last change.

## What is compared

The version before looked at the gaps between the characters of revisions, and kept
only the names of the revisions that hold a space there. So it did not see an
ordinary space next to a pending one, and two pending spaces that came together
looked like a change.

[revision_borders.py](../../src/ooxml_integrity/revision_borders.py) now compares
joints. A joint is where two characters stand side by side once every revision is
accepted, or once every one is rejected, and a revision ends there, begins there or
was left out between them. The same characters are found again in the edited text:
those of a revision by their number, ordinary ones by the words a reader sees. Each
joint has to separate what it separated. Words typed between two characters, or
taken from between them, are looked at together with the joints they leave.

- A space a revision holds may go to the text beside it, or come from there.
- An ordinary space may come and go with the words around it, but two words may not
  run together where only the reader who rejects the revisions would find out.

**A pending space that moved.** An earlier limit says that a revision that moved as a
whole is a rewording and stays a WARN. That holds for a revision with words of its
own. A pending space has no other meaning than the two words it stands between, so
its move together with a reworded weekday is an ERROR: rejecting changes one
sentence that was right and leaves another one wrong. `FID018` says the same when
nothing was reworded.

## Against an independent reading

The script writes 40,000 random texts whose letters occur once, so it is clear which
character is which. Ordinary words and spaces come and go beside the revisions. A
second function works out whether two characters met or parted where only the reader
who rejects everything sees it.

| Two characters met or parted unseen | Texts | Now | Before |
| --- | ---: | --- | --- |
| no | 33,903 | WARN in all | ERROR in 64 |
| yes | 3,958 | ERROR in all | WARN in 232 |

It also moves one pending space among several sentences to two other places, 6,000
times. Accepting the `FID018` of one move hid the other in all of them before, and
in none now. "Before" is commit `ebdecde` of the same pull request. The texts are
short and artificial, so these are kinds of change, not rates.

## Baseline keys

The format is v4 as before. Only the key of a revision that has a space and no text
of its own beside it changed. In 15,203 random pairs of texts the keys of all
others are the ones `ebdecde` wrote. Version 0.15.0 had no `FID018` for such a
space. A revision that is gone keeps the key of 0.15.0.

## Other measurements

Measured on 2026-12-23 with the development checkout after 0.15.0. The [earlier
script](../docx-revision-borders/measure.py) was run again ([its
output](results-earlier-script.json)), and every answer is the same:

- the 636 review-history captures, at both thresholds, with and without declared
  edits: 57 of 69 damaged and 56 of 477 completed blocked by default, 67 and 12 with
  declared edits. Codes and severities are the same file by file;
- 220 labelled pairs, error level: 95 true positives, 0 false positives, 16 false
  negatives;
- 1,811 public files, unchanged and with one story reworded or emptied, and the
  public headers and notes with pending revisions;
- 80,000 random texts whose spaces cross the borders of revisions;
- 26 synthetic files saved by Word with their revisions pending: `FID008` in 4, a
  known separate defect.

None of the captures and public files contains one of these cases, so this shows
only that nothing else moved.

**Time.** The answers for equal notes are now numbered once and not for every note:
5,000 equal notes, all reworded, take 0.02 seconds instead of 0.43. Different notes
with many revisions take longer than before, because their words are matched: the
most costly case of [the earlier script](../docx-revision-borders/measure.py) went
from 3.5 to about 8 seconds. The limits on the work are the same.

## Word for Mac

Word 16.118 read the files of the review with every revision accepted and with every
revision rejected. [Its texts](word-readings.json) are the review's observations,
with a digest of the parts of each of the 44 files. Word was not opened again for this
change. In 16 of the 34 comparisons they give, rejecting everything in Word runs two
words together or parts them, and those 16 are an ERROR. The other 18 are a WARN.

## Limits

- A space that matters only when neighbouring revisions are decided differently is
  not reported, as before.
- Characters added to a revision are not a loss, as before.
- A word is found again by its spelling. When one was replaced and another typed onto
  it at a revision, an ordinary space that is gone there counts as lost.
- One build of Word for Mac was asked.

## Reproduce

```sh
python evidence/docx-revision-joints/measure.py > NEW_PATH.json
```

This needs the development dependencies. [results.json](results.json) is the run
described here, with `--earlier` naming the `src` directory of `ebdecde`.
