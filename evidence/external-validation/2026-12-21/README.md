# Public sources checked on 21 December 2026

[External validation and upstream contributions](../../../docs/upstream.md)
explains the results. This snapshot records what could be checked in public
repositories on that date. It adds no observations to the frozen benchmark.

## Which documents did Adeu reuse?

We compared the DOCX files in [Adeu at `9410a26`](https://github.com/dealfluence/adeu/tree/9410a26e760eb626d537b2e663abe8b07fd34ec8/shared)
with [this corpus at `e07ee5c`](https://github.com/Dmitry-Kov/ooxml-integrity/tree/e07ee5cdb1993786aff293e7799e62d32c2f04bd).
The source files also match the [checkout used for this audit](https://github.com/Dmitry-Kov/ooxml-integrity/tree/f4d947286cbc36bdec4b794d2b8852a5b2f10797).
[adeu.csv](adeu.csv) records both paths, SHA-256 digests of the entire files
and the number of revision author labels changed in each copy.

| File or scenario in Adeu | Source and contribution | Comparison |
| --- | --- | --- |
| `shared/fixtures/base.docx` | [Adeu committed the reported input](https://github.com/dealfluence/adeu/commit/0b725fd6248e7e77525ac4f03abbb958dfca0ff3) | Identical bytes |
| 03–05 | [Dmitrii Kovalev's PR #138](https://github.com/dealfluence/adeu/pull/138) supplied LibreOffice and Word comment examples | Identical bytes |
| 06–07 | [Git-Uzair added the Word Online cases](https://github.com/dealfluence/adeu/commit/e611bb1995954539e093964044da6d9e270a2f89) from [issue #139](https://github.com/dealfluence/adeu/issues/139) | Identical input bytes |
| 08–11 | [Kovalev's PR #140](https://github.com/dealfluence/adeu/pull/140) supplied revision and accept/reject examples | 10 is identical. In 08, 09 and 11 only the revision author label changed in the uncompressed parts. |

This gives seven exact matches and three documented derivatives. The unit is
an upstream input file. Some come from the same synthetic contract. We did
not compare editor outputs, replay the Adeu test suite or infer how often
any document was used. In particular, 06–07 are the **before** files. The
scenario descriptions also include hashes of the Word Online saves.

### Repeat the comparison

Use this repository's [development environment](../../../CONTRIBUTING.md#development-setup)
and an Adeu source tree at the commit above. Only its listed files are
needed. From this repository's root, supply that tree as the argument below.
The comparison reads both trees without installing Adeu or running its code.

```sh
python - /path/to/adeu <<'PY'
import csv
import sys
from hashlib import sha256
from pathlib import Path

from ooxml_integrity.archive import read_package

index = Path("evidence/external-validation/2026-12-21/adeu.csv")
with index.open(encoding="utf-8", newline="") as file:
    rows = list(csv.DictReader(file))
if len(rows) != 10 or len({row["adeu_path"] for row in rows}) != 10:
    raise SystemExit("Expected ten distinct Adeu inputs")
for row in rows:
    path = row["adeu_path"]
    src = Path(row["corpus_path"]).read_bytes()
    dst = (Path(sys.argv[1]) / path).read_bytes()
    if sha256(src).hexdigest() != row["corpus_sha256"] or sha256(dst).hexdigest() != row["adeu_sha256"]:
        raise SystemExit(f"Unexpected file bytes for {path}")
    count = int(row["author_renames"])
    if count == 0:
        match = src == dst
    else:
        parts = read_package(src)
        xml = parts["word/document.xml"]
        old = b'w:author="Claude"'
        parts["word/document.xml"] = xml.replace(old, b'w:author="Agent"')
        match = xml.count(old) == count and parts == read_package(dst)
    if not match:
        raise SystemExit(f"Unexpected difference for {path}")
    print(path, count, "author labels changed")
PY
```

## How to check the public record

[threads.csv](threads.csv) indexes 53 GitHub discussions across 22 repositories.
We looked for public issues and pull requests involving `Dmitry-Kov` outside
this repository, then followed related fixes and checked the projects'
default branches. Rows include other people's work. Topic labels summarize
the part relevant to this project. `opened_by` identifies the author of the
issue or PR. For a contribution in an existing discussion,
append `#issuecomment-` and one of the space-separated IDs in the last column
to the URL. Conversation counts include bots and exclude reviews and inline
code comments. A zero means no ordinary comments were visible on that thread.
The 85 discussion comments include 24 from `Dmitry-Kov` on 14 threads.

Of the pull requests in this index, eight have `Dmitry-Kov` in `opened_by`.
Adeu merged four contributions, two for fixtures and two for checker tests.
Awesome MCP Servers merged a directory listing. The python-docx and Lawgent
proposals were open. Pandoc closed the remaining PR without merging it.
Kovalev also opened 18 issues. Of the 27 discussions opened by other
people or bots, 10 contain comments by Kovalev. The remaining 17 provide
context for the reports and changes.

To check a status, open the linked conversation and look for later activity.
The index uses the issue closure reason and the PR's merge status. A PR
has a merge commit here only if GitHub recorded a merge. An issue closed as
`completed` can still have limits or related open cases. Use the linked
releases, tests and independent reproductions on the [documentation page](../../../docs/upstream.md)
to assess the behavior. The selection cannot establish how many people use
or endorse the checker.

## Check the public index

The [Adoption page](https://dmitry-kov.github.io/ooxml-integrity/adoption/#records)
contains links to all ten Adeu inputs, every listed discussion and each of
Kovalev's comments. The role filter groups each thread by who opened it
first. A comment on one's own issue stays with that issue. The page shows
the eight proposals first and offers the full index without JavaScript.

From the repository root, run the following offline check with Python 3.9
or later. It compares the two lists in the HTML with the CSV files.

```sh
python evidence/external-validation/2026-12-21/render.py
```

Use `--write` to regenerate those lists when preparing the snapshot.
The check does not query GitHub or establish any later status.
