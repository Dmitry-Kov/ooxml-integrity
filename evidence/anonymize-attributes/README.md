# Values that stayed in attributes of anonymized copies

[`anonymize`](../../docs/anonymize.md) replaced the attributes it had a rule for,
and its leak scan looked in the same places. A value nobody had thought of stayed
in the copy, and the report said that no residual words were found. This record
covers the change that closes the places found so far and lets the scan ask about
the next one. Measured on 28 December 2026 with the development checkout after
0.15.0, Python 3.12.16 and lxml 6.2.1.

| What stayed in a copy that passed | Now |
| --- | --- |
| A shape's second copy (`o:gfxdata`): an encoded ZIP file with its name, alternative text, pictures, chart data and embedded workbook. The same for an equation (`equationxml`). | taken out |
| The password hash and salt of a protected document | taken out, the protection stays |
| An SVG picture with a `DOCTYPE` or broken markup | a 1x1 picture, as for any SVG |
| A signature line's signer, title, e-mail address and instructions | replaced |
| Who reacted to a comment, and the real date | replaced; the date moves with the others |
| Aliases of built-in styles, style ids in the settings, list names, macro names and about twenty rarer places | replaced |

All of them stayed in copies made by 0.5.0, 0.8.1, 0.14.1 and 0.15.0.
`tests/test_anonymize_kept_attributes.py` has a synthetic case for each place, in
a well-formed part and in a broken one.

## The scan and the rules no longer share every blind spot

The scan looks for words of the text. A signer's name is usually not in the text,
so the scan could not see it. It now also reads the form of each value no rule
covers and reports one that looks like an address, a path, markup, encoded data
or two words, or that has letters beyond ASCII.

To test this without the module's own lists, two marker words were put into each
of the 825 string attributes that the schemas of ISO/IEC 29500-4:2016 and
Microsoft's Word extensions from 2010 to 2020 define, in one document:

| | 0.15.0 | Now |
| --- | ---: | ---: |
| replaced or taken out | 183 | 248 |
| kept, and the scan reports it | 0 | 407 |
| kept without a report | 642 | 170 |

The 170 are fonts, languages, relationship ids, colours, sizes, built-in style
names and other values the format defines ([schemas.json](schemas.json),
[0.15.0](schemas-0.15.0.json)). The probe found one real place that reading the
schemas had missed: the settings name the default table style by its id. Running
the scan over the public files found another, the record keys of a mail merge.

## The copies

Every labelled pair in this repository and every public document was anonymized
([results.json](results.json), the script and the seeds of
[the first measurement](../anonymize/README.md)):

| Items | Count | Anonymized | Findings reproduced | Leak reports |
| --- | ---: | ---: | ---: | ---: |
| Pairs in this repository | 1,062 | 1,062 | 1,062 | 0 |
| Public corpora documents | 1,887 | 1,846 | 1,845 | 11 |

**The one that differs.** `fdo72560b.docx` has a link to an undefined style `40`.
A reference to an undefined style is kept, and with this seed another style's id
was drawn as `40`, so the link found a style and `STY002` INFO was lost. The code
before this change does the same: it fails with this seed and with 6 of 200
others.

**The 11 leak reports** are the LibreOffice documents with broken parts that the
first measurement describes. The new check of kept values reports nothing in the
public documents.

A second script compared each public copy with its original without using the
anonymizer's rules ([copies.json](copies.json)). In 1,845 of 1,846 copies the
parts, elements and attributes are the same, except for the attributes that are
taken out. The other is `ExternalEntityInText.docx`: in a part read as raw text,
the word `DOCTYPE` in front of an entity definition was replaced. The part was
unreadable before and stays so. The code before this change does the same.

## How often this occurs

Of the 1,846 public documents, 240 hold an encoded second copy of a shape, but
most of those copies hold only geometry and generic shape names. Nine documents
have alternative text in one, seven a picture, two a chart and one of those a
whole Excel workbook. Six documents hold a protection password, seven an SVG
picture and one a signature line. None holds a reaction to a comment.

## Limits

- These are test documents of other projects. They do not show how often such
  values occur in confidential documents.
- Sixteen copies were [opened in Word for Mac](word-check/README.md), none in
  LibreOffice. The check led to one correction: former list numbers are kept. It
  touches one public document and no pair here, and its row is the same.
- The form of a reaction to a comment was not checked against a real file or the
  schema. Its names are covered with a prefix and without one.
- The probe puts every attribute into the main document and covers one version of
  the schemas. One word alone in an attribute no rule covers is not reported.
- The check of kept values does not read parts that are not well-formed.
- [What is known to stay](../../docs/anonymize.md#limits) is listed with the command.

```sh
python research/anonymize_eval.py --output evidence/anonymize-attributes/results.json
python research/anonymize_attributes.py copies --output evidence/anonymize-attributes/copies.json
python research/anonymize_attributes.py schemas --schemas SCHEMAS --output evidence/anonymize-attributes/schemas.json
```

`SCHEMAS` is a directory with the `.xsd` files, which are not in this repository.
The table's first column adds `--source` with the `src/` directory of 0.15.0.
