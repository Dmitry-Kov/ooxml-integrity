# Follow-up to the 21 December 2026 audit

**GitHub status at 12:10 UTC.** We rechecked the [original selection](../2026-12-21/README.md#how-to-check-the-public-record)
and the five publications below. The [updated index](threads.csv) adds three
discussions and two comments on existing issues. No earlier issue or pull
request changed status. The [original measurements](../../../docs/upstream.md#fixes-and-retests)
still refer to the same builds and documents.

| Publication by Dmitrii Kovalev | Status of the discussion | What it records |
| --- | --- | --- |
| [Python-Redlines #41, retest comment](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7911246051) | Completed | Word recognized the insertion and both move entries. The edited comment links to both Docxodus reports below. |
| [Docxodus #1998](https://github.com/JSv4/Docxodus/issues/1998) | Open, no comments | Rejecting a deletion joined two words. |
| [Docxodus #1999](https://github.com/JSv4/Docxodus/issues/1999) | Open, no comments | An edit next to a move source changed the order after Reject All. |
| [ibisOffice #419, retest comment](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7911362470) | Completed | On masanork's issue, Kovalev confirmed the comment fix in 0.8.13. |
| [ibisOffice #492](https://github.com/ibisjp/ibis-office/issues/492) | Open, no comments | The debug reader failed on a footnote separator. The release build passed. |

[publications.csv](publications.csv) records GitHub creation and update times
in UTC. Each issue links to a separate ZIP. We downloaded those attachments
through the public issue links and compared their SHA-256 digests with the
files submitted. To check a download, run `shasum -a 256 FILE.zip` and compare
the digest with the corresponding row. The [reports and controls](../../../docs/upstream.md#reports-from-the-december-retests)
describe the scope of each reproduction.

## How to count the records

[threads.csv](threads.csv) has one row per issue or pull request, including
related work by others. We checked the author, state, closure and conversation
comments on GitHub. For pull requests we used the PR's own creation time and
merge record. A merge commit appears only for a merged PR. Comment links
append `#issuecomment-` and an ID from the final column to the row URL.

| Measure | [Earlier snapshot](../2026-12-21/threads.csv) | [After publication](threads.csv) |
| --- | ---: | ---: |
| Repositories | 22 | 22 |
| Discussions | 53 | 56 |
| Issues opened by Kovalev | 18 | 21 |
| Pull requests opened by Kovalev | 8 | 8 |
| Conversation comments by Kovalev | 24 | 26 |
| Discussions with those comments | 14 | 14 |
| Conversation comments by all accounts | 85 | 87 |

Of Kovalev's issues, 14 were open, six completed and one closed as not
planned. Adeu merged four contributions. Awesome MCP Servers merged one
directory listing. Two PRs remained open and Pandoc closed one without
merging it. Kovalev commented on ten discussions opened by others.
The remaining 17 discussions supply context. The counts include ordinary
comments by bots and exclude formal reviews and inline code comments.
Editing a comment does not add a comment. This selection measures public
activity and cannot establish package usage frequency.

## Check the index offline

From the repository root with Python 3.9 or later, run

```sh
python research/render_adoption.py
python -m pytest tests/test_external_validation.py
```

The renderer reads this discussion index and the [earlier Adeu comparison](../2026-12-21/adeu.csv).
Use `--write` to regenerate the lists on the [Adoption page](https://dmitry-kov.github.io/ooxml-integrity/adoption/).
The tests also compare the two snapshots and check the five publication links.
The original renderer targets the [page at the first audit](https://github.com/Dmitry-Kov/ooxml-integrity/blob/115c67c6fb222ed9b5439148bf36a96e62019ee1/demo/adoption/index.html).
These offline checks do not query GitHub for later changes.
