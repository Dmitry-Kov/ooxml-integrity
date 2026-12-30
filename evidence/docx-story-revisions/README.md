# Tracked changes in related DOCX parts

The [regression cases](../../tests/test_story_revisions.py) build synthetic
Transitional Word packages. The checker follows typed relationships from
the main document to headers, footers, footnotes and endnotes. A file with
a conventional name and no matching relationship supplies no revisions.
An unreadable sibling leaves the coverage item for its kind `skipped`.
The checker still reports problems in readable siblings.

## Text and ID checks

- A run with `w:t` inside a deletion gives `REV002` ERROR. A run with
  `w:delText` inside an insertion gives `REV003` ERROR. The inverse
  controls pass. In nested edits the closest insertion or deletion wins.
  These checks include fallback text. In related parts the search stops
  at `w:txbxContent` so a change to a drawing does not apply to the
  text inside. The previous main-document traversal is unchanged.
- Reused decimal revision IDs give `REV001` within an XML part. A missing
  or invalid ID gives `REV004`. Only the primary branch contributes IDs.
  Two notes in a single part share the ID space. The same ID in different
  parts is independent. Automatic renumbering remains limited to the main
  document.
- A header or footer with an external relationship or the wrong XML root
  gives `REV008` ERROR. An unresolved target or malformed part already
  gives a package error. The [coverage items](../../docs/coverage.md#revision-checks-in-related-parts)
  distinguish these gaps from an absent part or a part with no tracked changes.

## Independent ID controls

The local run used macOS arm64, Python 3.12.16, lxml 6.2.1,
[Open XML SDK 3.0.1](https://www.nuget.org/packages/DocumentFormat.OpenXml/3.0.1)
and .NET 8.0.34. For each row below, `OpenXmlValidator.Validate` ran on
the entire package for both `Office2019` and `Microsoft365`. Both targets
gave the same result for each of the 42 files. The SDK checks here address
only ID reuse. No Word or LibreOffice acceptance, rejection, rendering or
save behaviour was measured.

| ID arrangement | Files | SDK result per target | Checker |
| --- | ---: | --- | --- |
| Matching paragraph mark and content, same ID | 10 | No errors | No findings |
| Same pair, unique IDs | 10 | No errors | No findings |
| Independent content revisions with the same ID | 10 | `Sem_UniqueAttributeValue` | `REV001` |
| Same-ID pair and a third use | 10 | `Sem_UniqueAttributeValue` | `REV001` |
| One use per part with the same ID in all parts | 2 | No errors | No findings |

To reproduce the first four rows with `story_doc` and `change` from the
test module, use each of the main document, header, footer, footnote and
endnote with both insertions and deletions. Put the mark directly in
`w:pPr/w:rPr` and its matching run revision directly in the paragraph.
Use ID `7` for content and either `7` or `8` for the mark, with matching
author and date. For the duplicate and third-use cases add another content
paragraph with ID `7`. For the last row use one content paragraph with
ID `7` in every part. The [exception](../../docs/paragraph-revision-ids.md)
also requires matching metadata and a plain paragraph outside a table.
The SDK comparison does not establish those additional restrictions.

## Repository comparison

Run `check()` on each path returned by `git ls-files '*.docx'` at
`9496bea` and with this change. The ordered findings, including the part,
location, severity, message and internal baseline data, agreed on all
1,820 paths (1,167 distinct byte sequences). This comparison excludes
coverage, which gains new items. The synthetic cases supply the positive
controls for the new scope.
