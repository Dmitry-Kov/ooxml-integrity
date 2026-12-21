# Repeat the Redlines and Docxodus checks

Start in the root of a checkout including `corpus/`, `examples/` and
`evidence/`. All the documents are synthetic. The verification step
needs neither an Office installation nor the comparison engines. Repeating
the native observations separately requires Word.

## 1. Inspect the saved files

These commands use [uv](https://docs.astral.sh/uv/), Python 3.12.16 and
the published checker. After installation the evaluation works offline.

```sh
kit="$PWD/evidence/docx-redlines-320"
work=$(mktemp -d)
echo "$work"
uv venv --python 3.12.16 "$work/check"
py="$work/check/bin/python"
uv pip install --python "$py" ooxml-integrity==0.15.0 lxml==6.1.1
shasum -a 256 -c "$kit/SHA256SUMS"
"$py" -I "$kit/evaluate.py"
```

Expect 38 Reviewing Pane observations, 57 Word saves and 21 archived
comparison outputs. [The evaluator](evaluate.py) checks the hashes,
controlled input differences, archived XML and checker results. A match
includes reproduction of recorded losses. The
[tests](../../tests/test_docx_redlines_retest.py) also check the wording
and order of paragraphs in files that Word wrote and exercise negative
controls for altered authors, ranges and text.

The three existing sources are [base](../../corpus/base.docx),
[word-review](../review-history-benchmark/sources/word-review.docx) and
[review-base](../review-history-benchmark/sources/review-base.docx).
Word for Mac 16.113.2 produced the [earlier revisions](../review-history-benchmark/sources/README.md)
in word-review. Review-base is the clean control.

## 2. Recreate the 180 comparisons

Continue in the same shell on macOS arm64. We used the PyPI distributions
and the GitHub CLI to obtain the upstream releases. The
[engine hashes](engines.json) pin the standalone arm64 executables and
the extracted API host and assemblies. These pins are platform-specific.
The standalone binaries both print `redline 1.1.0` for `--version`.
Use the [17.2.0](https://github.com/JSv4/Docxodus/commit/a6583a35c2bcb904ac6523fcc8e2e1190b48e400)
and [17.3.0](https://github.com/JSv4/Docxodus/commit/5c7a8de440dd9702071713650b4a4ebc2cdb287a)
release assets. [Python-Redlines #50](https://github.com/JSv4/Python-Redlines/pull/50)
identifies the engine in 3.2.0.

```sh
set -eu
mkdir "$work/runs"
for v in 3.0.0 3.1.1 3.2.0; do
    uv venv --python 3.12.16 "$work/venv-$v"
    runner="$work/venv-$v/bin/python"
    uv pip install --python "$runner" \
        "python-redlines[docxodus]==$v" "python-redlines-docxodus==$v" \
        ooxml-integrity==0.15.0 lxml==6.1.1 python-docx==1.2.0 \
        typing-extensions==4.16.0 platformdirs==4.16.0
    "$runner" -I "$kit/capture.py" "$work/runs/api-$v"
done
for v in 17.2.0 17.3.0; do
    folder="$work/cli-$v"
    mkdir "$folder"
    gh release download "v$v" --repo JSv4/Docxodus --dir "$folder" \
        --pattern redline-osx-arm64 --pattern SHA256SUMS
    (cd "$folder" && grep '  redline-osx-arm64$' SHA256SUMS | shasum -a 256 -c -)
    chmod u+x "$folder/redline-osx-arm64"
    "$runner" -I "$kit/capture.py" "$work/runs/cli-$v" --cli "$folder/redline-osx-arm64"
done
"$py" -I "$kit/evaluate.py" "$work"/runs/*
```

[Capture](capture.py) creates a fresh directory on each run. The two
earlier Python versions each have nine default comparisons, plus a
separate check for the unsupported keyword. The current API and each CLI
have 54 comparisons. Every comparison uses separate file paths. Each run
saves the inputs it generated, the outputs, settings, warnings and stderr.
The old Python distributions had identical engine hashes. We did not
assume they contained the separately tested 17.2.0 CLI.

The API call uses `DocxodusEngine.run_redline("Benchmark Editor", left,
right, preserve_input_revisions=True)`. For defaults the keyword is absent.
The CLI uses `--author=Benchmark Editor` as a single argument, with
`--date-time=2026-12-12T19:00:00Z` and, where specified,
`--preserve-input-revisions`. The API used its own default date for new
edits, `2000-01-01T00:00:00Z`. This explains why the two current engines
can have matching observations but different package hashes.

## 3. Read the records

- [observations.csv](observations.csv) has one row per output.
  `before` counts old insertions and deletions. `kept` matches their
  part, kind, author, date, raw text and enclosing kind and author,
  preserving multiplicity. `body`, `header` and `endnotes` split that
  count. `same_position` adds the one-based paragraph ordinal in its
  part and zero-based raw offset, counting the characters in both
  `w:t` and `w:delText`. A removed paragraph can shift later ordinals.
  `same_id` and `same_utc` separately require the same ID and the
  same present `w16du:dateUtc`. `bare_del` counts deleted text nodes
  with boundary whitespace lacking `xml:space="preserve"`.
- `moveTo` and `moveFrom` identify each start and the location of
  its matching end. Empty means neither boundary was found.
  `5-after` means the end with ID 5 immediately follows the paragraph
  in the body. `5-missing` means only its start survives. For complete
  ranges ending immediately after the paragraph, it also checks name, author,
  paragraph, date, enclosed text and text wrappers against the original.
  `move_nodes` counts the wrappers and paragraph marks. `format`
  counts `w:rPrChange` and `w:pPrChange` nodes. Word can group or
  reinterpret these elements.
- `new_edits` records the part, kind and raw text of the new reviewer's
  insertions and deletions. `copy` means byte identity with the original.
  `exit` and `findings` come from
  `verify(output, against=original, coverage=False)` at the default
  error threshold. `warnings` records Python warning categories and
  `notes` counts stderr lines. [notices.json](notices.json) retains an
  example of each distinct nonempty warning and stderr combination
  per build, with the two paths replaced by “original” and “modified”.
- `parts_sha256` hashes the UTF-8 lines
  `<lowercase SHA-256 of the part>  <part name>\n`, with two spaces,
  sorted by part name. This includes every decompressed part. ZIP
  metadata is outside this digest. The [archive manifest](SHA256SUMS)
  separately pins the stored DOCX bytes and measurement files.

## 4. Repeat the Word operations

On Word for Mac 16.118 (16.118.26121439) we used the native UI through
macOS accessibility. The Python scripts never drive Word.

1. Look up a sample in [word.csv](word.csv). Verify the input SHA-256
   and work on disposable copies. Open **Review → Reviewing** with all
   markup visible. Expand the summary and record insertions, deletions,
   moves, formatting changes and comments separately. For a move inspect
   the two entries, their text and the number in brackets.
2. Use one fresh copy per operation listed in [word-saves.csv](word-saves.csv).
   For `accept` or `reject`, select **Accept All Changes** or **Reject
   All Changes**. For `reject-any`, reject just Reviewer B's deletion
   of “any ” inside the inserted sentence. For `resave`, use **File →
   Save As** with a new DOCX name, keeping the markup. A normal Save
   without edits can leave the file untouched.
3. Save, close, reopen and check the panel again, then inspect the
   sentence, clause order, fee, header and endnote as appropriate.
   Check the actual saved paragraphs and ranges in the XML. Do not
   infer what Word will do with an unpaired move from a text projection.

[Saved examples](../../examples/docx-redlines-320/word/) come from Word.
After the UI checks we replaced only the value of `cp:lastModifiedBy`
in `docProps/core.xml` with “Test Operator” and repacked the ZIP. We
verified all other decompressed parts byte for byte. `raw_sha256`
identifies the private capture before redaction. `noncore_sha256` is
the parts digest above excluding only `docProps/core.xml`. Recalculate
the latter from the public file. Another Word run can assign different
IDs and timestamps. Compare the observed behaviour and text.
