# When does a list lose the numbers that a style gives it?

Written on 2026-12-28, after a survey of the documents and before the rules.

**Problem.** A paragraph is an item of a list because it names one (`w:numPr`) or
because its style does. `NUM001`-`NUM003` and the count of `FID001` look at the
paragraph only. A survey of 1,851 readable Word files (1,844 public ones and
seven real documents) found 62 with visible items that only a style numbers: 61 public
ones and one of the seven. In each file the list was broken in fixed ways, and the checker of `main`
(`3c1f810`) was asked:

| What was broken | Files | Nothing above INFO |
| --- | ---: | ---: |
| the definition of the list is gone | 62 | 57 |
| the styles forget their lists | 62 | 62 |
| one item has another style without a list | 57 | 57 |

No recorded editor output shows this damage. That says little: none of the captured
sources of the review-history benchmark has such a list, so no tool could break one.

**What is tried.** Two rules, because two questions are asked.

- `NUM001`-`NUM003` also follow a list that a paragraph style names, if a paragraph with
  text uses the style. It is the same check for another reference, so it keeps the codes
  and the ERROR. One finding for each style and list, not for each paragraph.
- A new `FID020` WARN in the comparison: an item that a style numbered or bulleted in the
  source shows neither in the edited file. WARN, as for `w:numPr` in `FID001`: the text is
  still there, and someone may have asked for it. One finding for each style.

Left to other rules: a list that is not defined (`NUM001`-`NUM003`), an item that named
its list itself (`FID001`), and a format change that is tracked, which a reviewer sees.
Not looked for: an item that shows another number or bullet than before.

Which list a paragraph uses is read by the code of `FID019`. It was compared with Word
for Mac on 128 paragraphs of 55 synthetic documents and agreed on 127
([record](../docx-list-marker-resolution/README.md)). Word is not asked again here.

## The rules are kept only if all of this holds

| No new finding where no list is lost | At most |
| --- | ---: |
| `check` on every public and real document | 0 |
| every public document saved by python-docx, compared with itself before | 0 |
| 1,062 saved outputs of earlier records, unless a list is really lost there | 0 |
| the nine harmless edits below, in every file with such a list | 0 |

| A finding where a list is lost | At least |
| --- | ---: |
| the definition, or the abstract list behind it, is gone: `NUM002`, `NUM003` ERROR | all files |
| the numbering part is no longer related: `NUM001` ERROR | all files |
| the styles forget their lists: `FID020` counts every item | all files |
| one item has another style, or the list number 0: `FID020` names this item and no other | all files |
| one item has another style and one new word | 90% |

The comparison of the largest real document may take at most a tenth longer.

Measured without a limit: a style that names another list of the document than before.

If one line fails, the rule may be corrected once, and the line and the correction are
recorded. If it fails again, the rule is dropped and the gap is documented.

## The harmless edits

Chosen before the rules, made at the item a third of the way through the list:

1. one word of the item changes; 2. the item is removed; 3. a new item with the same
style follows it; 4. one word of the item changes and a plain paragraph follows it;
5. the item trades places with the next one; 6. every list gets another number, in the
text, the styles and the numbering part; 7. every item names its list itself, and the
styles no longer do; 8. the style gets another name everywhere; 9. the item gets another
style, and the change is tracked.
