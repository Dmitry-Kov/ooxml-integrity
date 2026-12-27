# Which item was which

When the source already defines both a bullet and its spelled-out text, `FID019`
asks what each item of the edited file showed before. A third independent review of
[that comparison](../docx-list-marker-matching/README.md) found six cases where it
asked the wrong item, read the wrong text or took a definition nobody sees. All were
reproduced before anything was changed. Nothing was released with them.

| What went wrong | Now |
| --- | --- |
| Another `N/A` was added between two items that read `N/A`. The items were paired in order, and an untouched one was an ERROR. | No finding |
| One of two `N/A` was removed, and the list of the other was escaped. The remaining one was paired with the removed one. Exit 0. | ERROR, 2 items |
| `Price` was moved to the list that always read `&#8226;` and became `Price (USD)`. An untouched item beside it decided for the whole list. Exit 0. | ERROR, 1 item |
| The items stand in the `mc:Fallback` that Word reads. Their text was taken from the first branch and came out empty: a false ERROR in one case, exit 0 in another. | The text comes from the branch the marker comes from. |
| Of two definitions of one list the last leads nowhere. The marker of the first was compared. | The last counts, and there is no marker. |
| A namespace of 2008 was taken for one Word knows. | [Whole namespaces](../word-choice-namespaces/README.md) |

## How an item is found again

[paragraph_matching.py](../../src/ooxml_integrity/paragraph_matching.py) makes pairs
from the most to the least reliable sign.

1. A text that occurs once in both stories.
2. `w14:paraId`, when it occurs once in both. An id is not believed when the texts
   contradict it, for the paragraph or for its nearest neighbours with a text of
   their own, and not at all when both files number their paragraphs 1, 2, 3 and
   their numbers differ. Ids that are missing, repeated or all new leave the other
   signs.
3. Between those, equal texts in order. Of several ways to align repeated texts, the
   one that keeps the items in their lists is preferred.
4. A rewording that keeps half of the words.
5. A place, when as many paragraphs came as went. It counts only if nothing better is
   known about a list.

**Each item speaks for itself.** An item that always read `&#8226;` no longer answers
for the one beside it.

**Which list is which** follows from three explanations: every list kept its id, it
is where most of its items are, or it is the one with the same markers. The one with
the fewest items moved, definitions changed and lists gone is taken. When a list is
known, its own definition says whether it was escaped.

## Random documents

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`7c90090` of the same pull request. In 16,419 synthetic documents most texts come from
a pool of two and repeat. An edit moves items to other lists, rewords, adds and removes some, numbers
the lists again and escapes some of them, so the number of damaged items is known.
The version before did not read ids and gives the same answers in every row.

| Every list shown keeps an item (13,400) | Right count | Wrong count | False ERROR | Damage missed |
| --- | ---: | ---: | ---: | ---: |
| before | 11,457 | 1,150 | 695 | 98 |
| ids kept | 13,319 | 55 | 26 | 0 |
| no ids, or all new | 12,679 | 386 | 242 | 93 |

| A list shown keeps no item (3,019) | Right count | Wrong count | False ERROR | Damage missed |
| --- | ---: | ---: | ---: | ---: |
| before | 2,239 | 433 | 217 | 130 |
| ids kept | 2,663 | 177 | 85 | 94 |
| no ids, or all new | 2,483 | 266 | 145 | 125 |

These documents are small and made to be ambiguous. The numbers compare versions and
say nothing about real documents. Without ids, two items with one text in one list
cannot be told apart. In all 94 documents missed with ids, no item that was there
before changed its marker: the escaped list shows only new items and items that came
from a list that always read `&#8226;`.

## Earlier measurements

The script of the [earlier record](../docx-list-marker-matching/README.md) was run
again ([its output](results-earlier-script.json)).

- Of its 5,000 random documents, 16 got a wrong count because no item of a list was
  left. All 5,000 are right now.
- Everything else is the same: 28 `FID019` in the 636 review-history captures and the
  same decisions, no finding on 1,811 public files compared with themselves or on
  1,787 copies saved by python-docx, all eight kinds of edits to the 327 public files
  with a symbol marker, and 127 of 128 paragraphs read as Word shows them.

## Word for Mac

Word 16.118 showed the markers of both files of every pair above.
[Its answers](word-readings.json) are the review's observations, with a digest of the
parts of each file. Word was not opened again for this change. The number of items
the checker names is right for all 18 pairs.

## Limits

- Without ids, repeated texts in one list stay ambiguous. So does an id that is a
  count when as many paragraphs came as went: the document fails, but the number of
  items can be wrong.
- An item removed and typed again in another list, with the same words and a new id,
  counts as the same item.
- An item with an old id, other words and another list counts as the same item. With
  a new id and other words it counts as a new one.
- Past 1,000 differences between two long runs of repeated texts, they are not
  paired and the definition decides.
- Only the marker is compared, as before.

## Reproduce

```sh
python evidence/docx-list-marker-items/measure.py > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with `--source` naming
the `src` directory of `7c90090`.
