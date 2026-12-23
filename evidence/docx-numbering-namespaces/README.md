# List references in the branch Word really reads

`NUM001`–`NUM004` follow a list through `mc:AlternateContent` as
[an earlier record](../docx-numbering-branches/README.md) describes. That version
knew a namespace by how it starts, and a third independent review found two of 2008
for which Word reads the other branch. A list that is broken where Word reads it
passed, and one that is broken only where Word does not look failed the file.
Nothing was released with this. The checker now compares
[whole namespaces, each with a record of Word](../word-choice-namespaces/README.md).

Coverage was also wrong when a paragraph has list properties but names its list only
in a branch Word skips, or not at all. The reference was not checked, and
`docx.numbering` counted it. It now counts what `NUM001`–`NUM004` look at.

## Public documents

Measured on 2026-12-23 with the development checkout after 0.15.0. "Before" is commit
`af533ad` of the same pull request.

In 188 public Word files a paragraph of the text names a list. The script puts each
of these references into both branches and breaks it in one, for three namespaces.
`NUM002` has to name the broken list when Word reads that branch, and otherwise
the findings have to stay as they were.

| The choice requires | Word reads | Broken branch | Files | Right before | Right now |
| --- | --- | --- | ---: | ---: | ---: |
| shapes of 2010 | choice | choice | 188 | 188 | 188 |
| shapes of 2010 | choice | fallback | 188 | 188 | 188 |
| shapes or drawings of 2008 | fallback | choice | 188 | 0 | 188 |
| shapes or drawings of 2008 | fallback | fallback | 188 | 0 | 188 |

The 1,743 structural findings of the 1,903 public Word files are the same, with an
equal digest over all of them. Coverage counts 2,219 list references instead of
2,220, in the same 202 files. The measurement of the earlier record gives the same
numbers again.

## Limits

- One build of Word for Mac was asked, and a namespace without a record counts as
  unknown.
- `NUM002` says that numbering disappears. Word may show a made-up `1.` instead.
- The two rows of 2008 cover two namespaces. A file is right only if it is right for
  both.

## Reproduce

```sh
python research/realworld_scan.py fetch corpora/
python evidence/docx-numbering-namespaces/measure.py corpora/ > NEW_PATH.json
```

[results.json](results.json) is the run described here, and
[results-before.json](results-before.json) is the same script with
`--source` naming the `src` directory of `af533ad`.
