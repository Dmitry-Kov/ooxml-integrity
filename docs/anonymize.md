# Masking DOCX content for local troubleshooting

**Do not post confidential files or their processed copies in a public issue.**
Use a synthetic example or a description. Hidden data can survive a successful
scan. Reports may themselves include sensitive part names and locations.

`ooxml-integrity anonymize` writes local copies with supported content
replaced. It checks whether the findings reproduce and whether data bindings
select the same node positions as before.

This page describes the development checkout. Versions through 0.15.0 keep
several of the values listed here, among them hidden copies of shapes:
[what their copies can hold](../SECURITY.md#anonymized-copies).

```sh
ooxml-integrity anonymize original.docx edited.docx -o share/
```

```
anonymized 2 file(s) into share: source.docx, edited.docx
  replaced 347 word(s) (132 distinct), 2 author(s), 10 date(s); 2 picture(s) and embedded workbook(s) became placeholders
  findings reproduced (source 0, edited 3)
  no residual words detected by the scan
Sensitive data may remain in hidden fields, metadata and part names. Use a synthetic example for public reports.
```

Give the source first and the edited copy second, in one run: a word becomes
the same replacement in both files only within a run, and that is what keeps
the comparison meaningful. One file on its own works too (`document.docx`).
The copies get generic names, because a file name can say what it holds.

| Exit | Meaning |
| --- | --- |
| `0` | Findings reproduce, no changed binding selection was detected and the scan found no residual words. |
| `1` | Copies were written. A finding or binding selection changed, or the scan found a match or a kept value to look at. |
| `2` | Invalid arguments, unreadable input or a [refusal](#what-is-refused). |

The CLI requires `--force` to overwrite existing copies and refuses to
overwrite an input. With `--json`, `passed` corresponds to exit 0.

## What is replaced

| content | becomes |
|---|---|
| text: body, headers and footers, notes, comments, text boxes, deleted text, field instructions, equations, chart labels and values | each word a random word of the same length and character classes (capitals, lower case, digits); spaces and punctuation stay |
| authors of revisions and comments, who reacted to a comment, and the people part | `Author 1`, `Author 2`, ...; a comment's initials follow its author (`A2`) |
| dates of revisions, comments and reactions, document dates | moved by one random offset, so order and the gaps between dates survive |
| document properties: title, subject, keywords, company, manager, custom properties | words replaced, including signed 32-bit integers (`vt:i4`) in custom properties. Structural counts in extended properties stay unchanged. |
| hyperlink and other external addresses, template paths, the file a linked picture came from | the scheme (`https://`, `file:`) kept, the rest replaced |
| a firm's own schemas: the namespace URIs, element and attribute names of custom XML data and SharePoint columns | replaced the same way everywhere, so the bindings still resolve |
| an attribute in a firm's namespace, in any part (`<w:p a:client="...">`) | its value replaced like text |
| custom XML markup and smart tags written into the document, in a firm's namespace or in none (`<w:customXml w:element="ClientName">` around runs, paragraphs, table rows or cells; `w:smartTag`) | element and attribute names renamed as the same names are in the firm's custom XML data, so the markup still names its elements; attribute values and placeholder text replaced like text |
| the settings that go with them: smart tag types, the schema library, the transform a document is saved through | a firm's smart tag names and namespaces as above; recognizer addresses and schema locations like external addresses; the transform's identifier like text |
| namespace prefixes bound to a firm's namespace (`<Acme:Contract xmlns:Acme=...>`), also in markup compatibility lists | a generic name, `ns0`, `ns1`, ...; a prefix that already is one is kept |
| data binding paths into custom XML data | step names and prefixes renamed as their elements are (a step whose prefix the binding does not declare too); string literals (`[@name='...']`) replaced the way the values they compare with are, with a separate check for changed selections |
| field instructions | arguments including Windows paths replaced, the field type (`HYPERLINK`, `MERGEFIELD`) and switches (`\h`, `\* MERGEFORMAT`) kept, since LibreOffice does not open a document with a made-up field type |
| numbering formats (`Article %1.`) | the words replaced, the level placeholders kept |
| names: custom styles and every reference to them, aliases of any style, bookmarks, content control titles, tags, list entries and last selected values, form fields, document variables, building blocks with their category and description, lists, caption labels, macros, shape names and alternative text, theme names and colours, mail merge source, query and record keys | words replaced, the same way at every use |
| a signature line: the suggested signer, title, e-mail address and instructions | words replaced |
| the embed code of an online video, the text a number format quotes (`0 "units"`) | words replaced, the codes of the format kept |
| custom XML data, sensitivity labels, any part in a namespace this tool does not know | every text and attribute value replaced |
| pictures and thumbnails, SVG included | a 1x1 picture of the same format |
| embedded workbooks | an empty workbook |
| other embedded objects, macros, printer settings | emptied |

An embedded font is kept only when its content type is
`application/vnd.openxmlformats-officedocument.obfuscatedFont`. A binary under
`word/fonts/` or with a font extension but any other content type is not kept
as a font; it is replaced or emptied like any other binary.

Two kinds of attributes are taken out, because their content cannot be read
word by word:

- **A second copy of a shape or an equation.** Next to a VML shape Word can
  store the same shape as an encoded ZIP file (`o:gfxdata`), with its name,
  alternative text, pictures, and a chart's data and workbook. An equation
  picture can hold the equation as XML (`equationxml`). The VML shape stays.
  In [a check with Word for Mac](../evidence/anonymize-attributes/word-check/README.md)
  such copies opened normally, with their shapes and charts in place.
- **The password of a protected document**: its hash, salt and algorithm in
  `w:documentProtection` and `w:writeProtection`. The kind of protection and
  whether it is enforced stay, so the copy is protected without a password.

A word is read across runs, so a word split by a comment anchor or a change of
formatting is still one word. Inside a paragraph with tracked changes, the
words are read as the paragraph reads with the new changes rejected, which is
what the checker compares with the source; text inserted by an edit is
replaced on its own.

## What is refused

Nothing is written in these cases (exit `2`):

- An output that is an input, or is linked to one: the same path, a symbolic
  or hard link, another spelling of the name on a case-insensitive disk. Each
  output is compared with each input, so the edited copy of a pair is not
  written over its source either. `--force` does not change this.
- A data binding path whose replacement could select other data. A path may
  use steps on any axis but `namespace`, name and node type tests, positions
  (`[1]`, `[last()]`, `position() < last() - 1`), tests that a node exists,
  `not()`, `and`, `or`, and comparisons of nodes and string literals with `=`
  and `!=`. The binding check looks for changed selections after replacement.
  Other functions (`name()`, `contains()`, `substring()`, ...),
  ordering values (`[@amount > 100]`), comparing a value with a number,
  arithmetic on values, unions and variables are refused: the message names
  what the path uses. Removing the content control's binding in a copy of the
  document, then anonymizing that copy, works around it.
- A binding that selects a node outside the custom XML store root, such
  as a comment before the document element. The copy cannot preserve the
  position of that node.
- An invalid custom `vt:i4` value, a custom integer that could not be
  replaced with a distinct value or a collision between renamed attributes.
- A deck, a file that is not a WordprocessingML package, or Strict Open XML
  (see [limits](#limits)).

## What is kept

- The structure: every element, id and relationship, every attribute except
  those [taken out](#what-is-replaced), and the order of everything.
- Part names. Word names its parts generically (`word/media/image1.png`); a
  tool that names a part after its content keeps that name, and the leak scan
  reports a part name that holds a word of the text.
- Names the format and Office define: built-in style names, element names in
  Office's own namespaces (SharePoint's `properties`), the prefixes bound to
  those namespaces, field types and switches, language tags, the ids Word
  generates for shapes. Office's own smart tags keep their names (`City`,
  `PersonName`, `ProductID` in `urn:schemas-microsoft-com:office:smarttags`,
  and `GivenName`, `Sn` in `urn:schemas:contacts`, Exchange's contact schema,
  which its person name smart tag writes): they say what kind of word was
  tagged, and the tagged words and attribute values are replaced.
- Font names, embedded fonts declared as Word's obfuscated fonts, the page
  setup, picture sizes, and cell references in chart formulas (their sheet
  names are replaced).
- Paragraph and revision ids (`w14:paraId`, `w:rsid*`). Two copies of
  documents edited in the same Word session can share them.
- The document statistics Word stores (pages, words, characters) and the
  identity provider recorded for a reviewer (`AD`, `Windows Live`).

## What a reader can still learn

The shape of the text: how long each word is, where the capitals, digits and
punctuation are, which words repeat. A name keeps its length and capital
letters, an amount its number of digits. Also how many comments, revisions,
authors and pictures there are, which built-in styles and fonts are used, and
the order and spacing of the dates.

So this is not for a document whose shape alone gives it away, such as a
well-known form, and it does not replace looking at the copies before sharing
them.

## How the result is checked

Every check runs on the copies before they are moved into the output
directory, and the originals are read first.

- **Findings.** Each file is checked and the edited copy compared with the
  source, as the `check` command does. The findings of the originals and of
  the copies are compared by code, severity, part and location (messages hold
  text and are left out). A difference is listed as lost or gained.
- **Data bindings.** Each content control's data binding is evaluated against
  the data it names, in the original and in the copy, independently of how
  the path was replaced. The comparison uses the store, document order and
  node kind, including attribute slots and text following child elements.
  Switching from one record to another fails the run even when the counts
  match. Paths that fail evaluation on both sides can still compare equal.
- **Leak scan.** The copies are searched for words of the original text.
  The scan includes text after XML comments and processing instructions.
  It checks custom `vt:i4` values against the original numeric tokens.
  For regular text it looks for words of four or more characters without
  digits. It checks element text, part names, custom schema names, prefixes
  and values, binding literals, external addresses (excluding schemes), and
  attributes such as bookmark names, tooltips and form field names.
  Other Office attributes often hold keywords such as `left`, `auto` or
  `Normal`. There the scan looks for two consecutive words. The report
  identifies the file, part and location without quoting the matched value.
- **Kept values.** The words a rule misses are often missing from the text
  too, so the scan also looks at the form of a value no rule covers. It
  reports one that reads like an address, a path, markup, encoded data or two
  words, or has letters beyond ASCII. Such a report is a question, not proof
  of a leak: look at the value before you share the copy. The JSON report
  marks its place with `(kept, no rule)`.

[The measurement](../evidence/anonymize/README.md) runs this on every
labelled pair in this repository and on the public corpora, and opens a
sample of copies in Word. [A later one](../evidence/anonymize-attributes/README.md)
covers the attributes that are taken out and the check of kept values.

## Limits

- The scan depends on its vocabulary. A short token, an alphanumeric ID, a
  value that is also a replacement, or an unfamiliar kind of markup can
  evade detection. One word in an attribute no rule covers is not reported.
  Opening a document does not reveal all its XML parts.
- **Known to stay, without a report:**
  - the name and id of a style that is not marked as custom
    (`w:customStyle`), which some generators leave out, or that is defined in
    a part not named `styles.xml`, and a reference to a style the document
    does not define;
  - in chart formulas, a sheet name with parentheses, commas or apostrophes,
    a defined name and a table reference;
  - in a field, a word in capitals right after a nested field, and letters
    written as `&#1047;` in the text;
  - the program an embedded object belongs to (`ProgID`), the frame a link
    opens in, and relationship ids and types a tool invented.

- The number a `LISTNUM` field shows can change, because the digits in its
  arguments are replaced. Word can then list a numbering change that the
  original does not have.
- `.docx` only. A deck is not anonymized: replacing words changes the widths
  the layout checks measure. Strict Open XML is refused, as the checker does
  not read it either.
- A finding that depends on the exact text can fail to come back, for
  example a tracked change inside a word that the edit accepted. The report
  then lists it; the copies are still written.
- The replacements are random in every run. Anonymizing the same pair twice
  gives different words.
- A package the checker cannot open (a broken ZIP, an encrypted file) cannot
  be anonymized either. A part that is not well-formed XML is rewritten as
  text, its markup unchanged, so it stays broken in the same way; the report
  lists such parts. Its character data, the attributes the rules above name
  (found by their local names, since the prefixes cannot be resolved) and
  the attribute values in a firm's namespace are replaced; other attribute
  values, and a firm's element names and prefixes, stay as written. A data
  binding path there is replaced, or refused, as in a well-formed part, but
  not checked: a binding in a part that is not well-formed cannot be
  evaluated. Text in `CDATA`, processing instructions, entity definitions and
  angle brackets, and a value with `>` in it, stay in such a part without a
  report. The leak scan reads such a part and reports words of the text
  it finds there (single words in a firm's names and values, in external
  addresses and in attributes replaced as text, two consecutive words
  elsewhere). It does not look at the form of kept values there.
- Embedded fonts declared with Word's obfuscated-font content type are kept as
  they are; a custom corporate font keeps its name. Other binaries are
  replaced even when their path or extension looks like a font.

## From Python

```python
from ooxml_integrity.anonymize import anonymize

report = anonymize(["original.docx", "edited.docx"], "share/")
print(report.passed, report.reproduced, report.changed_bindings, report.leaks,
      report.differences())
```
