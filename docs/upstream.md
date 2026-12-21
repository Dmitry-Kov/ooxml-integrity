# External validation and upstream contributions

**21 December 2026, 12:10 UTC** · [Package adoption](#in-use-upstream) ·
[Corpus reuse](#reuse-of-the-research-corpus) ·
[Fixes and retests](#fixes-and-retests) ·
[Open work](#open-work) ·
[Search the public record](https://dmitry-kov.github.io/ooxml-integrity/adoption/#records) ·
[Source records](../evidence/external-validation/2026-12-21T1210Z/README.md)

Adeu uses `ooxml-integrity` in its [automated tests](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/tests/test_cross_platform_integrity.py#L75-L87).
Lawgent includes its findings in [DOCX edit reports](https://github.com/WenzhuoXu/lawgent/blob/070f1a08d6d300ee532d7c019371978f2b9ad0e8/legal_helper/tools/documents.py#L803-L814).
The linked code establishes how each integration works. Deployment, usage
frequency and accuracy on customer documents are unknown.

The [dated index](../evidence/external-validation/2026-12-21T1210Z/threads.csv)
covers **56 discussions in 22 repositories**, including related work by others.
[Dmitrii Kovalev](https://github.com/Dmitry-Kov) opened 21 issues and 8 pull
requests and wrote 26 comments across 14 discussions. Of his issues, 14 were
open, 6 were completed and one closed as not planned. Adeu merged four of his
pull requests. Awesome MCP Servers merged a directory listing. Two proposals
were open and Pandoc closed one without a merge.

## In use upstream

### Adeu runs the checker after edits

Adeu's [development dependencies](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/pyproject.toml#L54-L70)
pin `ooxml-integrity==0.13.0`. Its [Python CI workflow](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/.github/workflows/ci.yml#L35-L53)
installs that group and runs pytest. The [7 December job](https://github.com/dealfluence/adeu/actions/runs/47878109614/job/146835179401)
installed this version and completed the test step.
[Dependabot PR #216](https://github.com/dealfluence/adeu/pull/216)
proposes 0.15.0 and was still open at the time of this check.

- [PR #156](https://github.com/dealfluence/adeu/pull/156) added `check()` and
  `compare()` to the shared scenarios that write a document. Error-level
  findings fail the test.
- [PR #161](https://github.com/dealfluence/adeu/pull/161) added `expect()`.
  A test that accepts a revision can now [declare the expected drop in revision counts](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/tests/test_cross_platform_integrity.py#L46-L71)
  while still failing on another error or a missing count change.
- Adeu also calls the checker in [text box tests](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/tests/test_textbox_editing.py#L342-L354)
  and [tests of commented edits](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/python/tests/test_repro_commented_word_granularity.py#L207-L221).
  Its [adoption report](https://github.com/dealfluence/adeu/blob/9410a26e760eb626d537b2e663abe8b07fd34ec8/docs/adoption-report-2026-11-05.md#L149)
  credits this project's maintainer, [Dmitrii Kovalev](https://github.com/Dmitry-Kov),
  for the fixtures and test contributions. Both test PRs merged.

**Windows pilot.** An Adeu maintainer [ran a pilot](https://github.com/dealfluence/adeu/pull/140#issuecomment-5661945776)
on a public handbook and [repeated it after checker fixes](https://github.com/dealfluence/adeu/pull/140#issuecomment-5678356678).
The second report showed complete redirected JSON and no whitespace warnings.
A remaining false alarm on a paragraph mark and its tracked text prompted a
[separate correction](paragraph-revision-ids.md). The [local probes](../evidence/adeu-pilot-followup/README.md)
used synthetic documents. The Windows observations belong to the participant.

### Lawgent reports integrity alongside the edit

Lawgent lists [`ooxml-integrity>=0.5,<0.6`](https://github.com/WenzhuoXu/lawgent/blob/070f1a08d6d300ee532d7c019371978f2b9ad0e8/pyproject.toml#L12-L43)
as a project dependency. Its [text editing tool](https://github.com/WenzhuoXu/lawgent/blob/070f1a08d6d300ee532d7c019371978f2b9ad0e8/legal_helper/tools/documents.py#L455-L467)
returns a report with each successful edit. The [document comparison](https://github.com/WenzhuoXu/lawgent/blob/070f1a08d6d300ee532d7c019371978f2b9ad0e8/legal_helper/documents/integrity.py#L105-L184)
uses `compare()` and checks both files to distinguish existing findings from
new ones. It falls back to internal counts if import fails. Kovalev's
[issue #1](https://github.com/WenzhuoXu/lawgent/issues/1) and
[PR #2](https://github.com/WenzhuoXu/lawgent/pull/2) propose an upgrade and a
way to avoid duplicate findings. Both remain open without a public reply.

## Reuse of the research corpus

**Adeu has ten inputs from this project.** Seven match byte for byte. In the
other three, the only difference in the uncompressed parts is a revision author
label. [Compare the files and verify their SHA-256 hashes](../evidence/external-validation/2026-12-21/README.md#which-documents-did-adeu-reuse).

- Adeu [fixed a missing comment style in 3.0.3 and kept the reproducer](https://github.com/dealfluence/adeu/issues/137#issuecomment-5587533685)
  as `shared/fixtures/base.docx`.
- Kovalev contributed comment examples from LibreOffice and Word for Mac
  and Windows in [PR #138](https://github.com/dealfluence/adeu/pull/138), then
  nested revisions and selective acceptance and rejection in
  [PR #140](https://github.com/dealfluence/adeu/pull/140). Both merged.
- During that work, [issue #139](https://github.com/dealfluence/adeu/issues/139)
  showed that different namespace declaration positions broke a comparison
  between Python and TypeScript output. Adeu [confirmed the fix](https://github.com/dealfluence/adeu/issues/139#issuecomment-5600057909).
  Its maintainer [added the Word Online cases alongside the fix](https://github.com/dealfluence/adeu/commit/e611bb1995954539e093964044da6d9e270a2f89)
  for [3.0.4](https://github.com/dealfluence/adeu/releases/tag/v3.0.4).

**Other projects used examples to investigate reports.** JSv4 [checked the
two review contracts](https://github.com/JSv4/Python-Redlines/pull/50) and
[documented a reproduction with `word-review.docx`](https://github.com/JSv4/Docxodus/issues/1992).
The [Python regression tests](https://github.com/JSv4/Python-Redlines/blob/f6514f60375e362a1970c195ab8228066fb7cb38/tests/test_pending_revisions.py#L349-L391)
build their own examples.
The author of [anthropics/skills PR #1734](https://github.com/anthropics/skills/pull/1734#issuecomment-5624977799)
tested the attached orphan-comment example. Neither report establishes a
dependency on the package.

## Fixes and retests

A maintainer report describes upstream testing. For an **independent retest**,
we run the named build in this project separately from the tool's developers.
Results apply only to the cited operations and files. A retest can cover a
branch before it ships.

### Python-Redlines and Docxodus

Kovalev [reported silent acceptance of pending revisions in Python-Redlines 3.0.0](https://github.com/JSv4/Python-Redlines/issues/41).
JSv4 [explained the default behavior](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7381678491)
and added a [Python warning](https://github.com/JSv4/Python-Redlines/pull/43)
and a [Docxodus CLI flag](https://github.com/JSv4/Docxodus/pull/1897).

Kovalev [retested Docxodus 17.2.0 in Word for Mac 16.115.3](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7659064800).
With preservation enabled, a change in XML whitespace could still erase
earlier revisions in `base.docx`. In `word-review.docx`, the comparison kept
the earlier insertions and deletions, yet Word showed the moved clause as a
deletion and an insertion. JSv4 [reproduced the missing move ends](https://github.com/JSv4/Docxodus/issues/1992)
and [fixed them in #1993](https://github.com/JSv4/Docxodus/pull/1993).

JSv4 had already opened the [whitespace](https://github.com/JSv4/Docxodus/issues/1938)
and [list formatting](https://github.com/JSv4/Docxodus/issues/1939) issues while
working through the original example. [Python-Redlines 3.2.0](https://github.com/JSv4/Python-Redlines/releases/tag/v3.2.0)
bundles [Docxodus 17.3.0](https://github.com/JSv4/Docxodus/releases/tag/v17.3.0).
JSv4 closed #41 after [checking the output XML on Linux](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7888838464)
with `preserve_input_revisions=True`. By default the engine still accepts pending
changes with a warning. Even with the option, editing the same paragraph can
accept an earlier change.

**Independent retest.** With `preserve_input_revisions=True`, the
[date edit in 3.2.0 and 17.3.0](../evidence/docx-redlines-320/README.md)
kept all three earlier text revisions in `base.docx` and
all eight in `word-review.docx`. Word for Mac 16.118 showed both move
entries after saving and reopening. The single line feed no longer
erased an insertion. Kovalev [confirmed both fixes in the closed Python-Redlines
issue #41](https://github.com/JSv4/Python-Redlines/issues/41#issuecomment-7911246051)
and linked two [separate reports about Reject All](#reports-from-the-december-retests).

### ibisOffice

On [masanork's report](https://github.com/ibisjp/ibis-office/issues/419),
Kovalev [supplied three cases on `3eb7355f`](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7650262148)
where the comment count survived but Word for Mac 16.115.3 showed no comment.
A paragraph break fell inside or before the range, or a plain Markdown paragraph preceded
the annotated one. The [maintainer confirmed the fix](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7847447178)
in [0.8.13](https://github.com/ibisjp/ibis-office/releases/tag/v0.8.13) and
reported checking marker positions, Markdown exported after reopening and
visibility in Word. The [updated writer](https://github.com/ibisjp/ibis-office/blob/8a651269b02cf44772925dcaaadf5a8f4f20ff0e/crates/ibis-formats/src/save/docx.rs#L3924-L3968)
distinguishes copied markers from new ones. The [earlier local experiment](../evidence/docx-review-examples/README.md#ibisoffice)
tested the reporter's proposed patch.

**Independent retest.** We [rebuilt both Rust engines](../evidence/docx-ibis-0813/README.md).
The expected anchors survived 3 of 12 direct saves in the earlier build and
12 of 12 in 0.8.13, including all three reported failures. Word for Mac
16.118 displayed the expected messages in all 12 new files. Export after
reopening kept the comment tokens. Kovalev [confirmed the fix in the closed
issue #419](https://github.com/ibisjp/ibis-office/issues/419#issuecomment-7911362470).
A separate import of the exported Markdown changed the selected text in
three of four cases. The [footnote report](#reports-from-the-december-retests)
reproduces without comments.

Both December retests used synthetic documents and Word's native controls
through macOS accessibility. The [Redlines procedure](../evidence/docx-redlines-320/REPLAY.md)
included Word saves. The [ibisOffice procedure](../evidence/docx-ibis-0813/REPLAY.md)
checked visibility and selections without a further save in Word.

### Pandoc

In [EwoutH's issue #12223](https://github.com/jgm/pandoc/issues/12223),
Kovalev [reproduced an unclosed comment in the DOCX writer](https://github.com/jgm/pandoc/issues/12223#issuecomment-7655772487)
and [proposed tracking open IDs](https://github.com/jgm/pandoc/issues/12223#issuecomment-7668797627).
His [PR #12240](https://github.com/jgm/pandoc/pull/12240) **closed without merge**.
John MacFarlane [had already prepared a fix](https://github.com/jgm/pandoc/pull/12240#issuecomment-7679253848).
[His implementation](https://github.com/jgm/pandoc/commit/644a4f664834bdb4e65f286bc17cd3058bb54388)
shipped in [Pandoc 3.15](https://github.com/jgm/pandoc/releases/tag/3.15).

Kovalev [verified the warning on a development build](https://github.com/jgm/pandoc/pull/12240#issuecomment-7689529989)
and reported a nested case that [the maintainer declined to pursue](https://github.com/jgm/pandoc/pull/12240#issuecomment-7707952909).
The [reference-only point comment](../evidence/docx-comment-transfer/README.md)
in the 3.14 reader experiment is a separate case.

### WordCraft

On [open PR #10248](https://github.com/storytold/wordcraft/pull/10248), Kovalev
[verified direct replies and isolated an older-file failure](https://github.com/storytold/wordcraft/pull/10248#issuecomment-7649995925).
On [`4924cea8`](https://github.com/storytold/wordcraft/commit/4924cea839e6997ef995be0c40681ebde3ba8b7a),
he [confirmed in Word for Mac 16.115.3](https://github.com/storytold/wordcraft/pull/10248#issuecomment-7656153841)
that replying to an unanchored child restored the missing anchors up the
parent chain. Word kept those texts after save and reopen but flattened the
nested replies under the root. A different unanchored reply outside the chain
could still vanish. The test used the engine API.

### docx-cli

The [post-release reruns](../evidence/review-history-recheck/README.md#what-changed)
verified specific fixes on the same synthetic contracts used in the benchmark.

| Kovalev's report | Upstream change | First version verified here |
| --- | --- | --- |
| [Literal character references instead of bullets](https://github.com/kklimuk/docx-cli/issues/12) | [PR #14](https://github.com/kklimuk/docx-cli/pull/14) | 0.27.0 |
| [Wrong author or span for a tracked replacement](https://github.com/kklimuk/docx-cli/issues/13) | [#19](https://github.com/kklimuk/docx-cli/pull/19) and [#20](https://github.com/kklimuk/docx-cli/pull/20) | 0.27.0 |
| [Wrong span for an untracked replacement](https://github.com/kklimuk/docx-cli/issues/22) | [Existing PR #21 also fixed this case](https://github.com/kklimuk/docx-cli/pull/21#issuecomment-6112423334) | 0.28.0 |

## Open work

### Reports from the December retests

Kovalev opened all three issues with minimal examples. Each was open with
no public comments at the [time of the check](../evidence/external-validation/2026-12-21T1210Z/README.md).
The observations below come from his reports. Upstream confirmation is pending.

| Report | What happened | Control and reproduction |
| --- | --- | --- |
| [Docxodus #1998](https://github.com/JSv4/Docxodus/issues/1998) | The comparison kept the trailing space in deleted text but dropped `xml:space="preserve"`. Reject All in Word produced “Pay oldfees.” | Restoring only the attribute gave “Pay old fees.” [Deletion ZIP](https://github.com/user-attachments/files/36649167/docxodus-deleted-space-17.3.0.zip) |
| [Docxodus #1999](https://github.com/JSv4/Docxodus/issues/1999) | A punctuation edit immediately after a move source left only the destination in the comparison. Reject All restored the punctuation but left the clause in the wrong position. | Adding an unchanged paragraph between the source and the edit restored the expected order. [Move ZIP](https://github.com/user-attachments/files/36649237/docxodus-adjacent-move-17.3.0.zip) |
| [ibisOffice #492](https://github.com/ibisjp/ibis-office/issues/492) | Reading a DOCX with one footnote triggered a debug assertion on a separator in the 0.8.13 Rust reader. | The same test passed on `3eb7355f` and with `--release` on 0.8.13. [Footnote ZIP](https://github.com/user-attachments/files/36649302/ibis-office-v0.8.13-footnote-repro.zip) |

Both Docxodus cases used 17.3.0 and Python-Redlines 3.2.0 with revision
preservation enabled. The [Word for Mac 16.118 saves](../evidence/docx-redlines-320/word-saves.csv)
record the results after reopening. The ibisOffice case uses a Rust test.
[Publication times and ZIP checksums](../evidence/external-validation/2026-12-21T1210Z/publications.csv)
are available for verification.

### Reproductions on other people's issues

These reports include comparisons in Word for Mac 16.115.3. Each issue
remained open without a later reply to Kovalev's comment at the [audit date](../evidence/external-validation/2026-12-21T1210Z/threads.csv).

| Project and reproduction | What the control showed |
| --- | --- |
| [docxcompose #65](https://github.com/4teamwork/docxcompose/issues/65#issuecomment-7655773259) · 2.2.0 | Appending a document lost a comment definition even with distinct IDs. Restoring just the missing definition let Word open the file and show both comments. |
| [docxcompose #101](https://github.com/4teamwork/docxcompose/issues/101#issuecomment-7655455171) · 2.2.0 and `b8bac82` | Import order changed the namespace of a core property. A local prefix-map change restored the bytes of the control's parts. |
| [docx-editor #112](https://github.com/pablospe/docx-editor/issues/112#issuecomment-7655749831) · `13d99d2` | A cross-run rewrite moved an earlier deletion. The current view looked right. Word's Original view exposed the error. The reporter's patch passed the local cases. |
| [ReSTAgent #4](https://github.com/YIinGit/ReSTAgent/issues/4#issuecomment-7655773936) · `5028fde` | Exporting the same comment twice duplicated its markers. Word offered to recover the file. Locally reloading the original before export preserved one comment. |

**Jubarte.** In [issue #2510](https://github.com/jandira-tech/jubarte/issues/2510#issuecomment-7650384624),
Kovalev tested `0.21.0+e90681c` and could not reproduce an orphan when the
anchor was wholly inside a rejected insertion. By default the thread disappeared with the insertion, as
in Word. [The optional preservation mode](../evidence/docx-review-examples/README.md#jubarte)
kept the thread at an empty anchor. The broader issue remains open.

### Proposals and responses

- **python-docx.** Kovalev [reported detached comments and footnotes](https://github.com/python-openxml/python-docx/issues/1604)
  and [tested the first patch](https://github.com/python-openxml/python-docx/pull/1605#issuecomment-5590322325).
  After its [author closed it](https://github.com/python-openxml/python-docx/pull/1605#issuecomment-6733971975),
  Kovalev's [open PR #1645](https://github.com/python-openxml/python-docx/pull/1645)
  proposed retaining comment markers around the replacement. Footnotes and
  revisions remain outside that proposal.
- **anthropics/skills.** Kovalev's [validator report](https://github.com/anthropics/skills/issues/1733)
  and [another contributor's PR](https://github.com/anthropics/skills/pull/1734)
  are open. The discussion also [exposed a header-only false alarm in this checker](https://github.com/anthropics/skills/pull/1734#issuecomment-5634228585),
  now [covered by regression cases](../evidence/docx-comment-stories/README.md).
- **publisher-docx-skill.** A [participant reproduced the footnote loss](https://github.com/wjgoarxiv/publisher-docx-skill/issues/1#issuecomment-7461373416)
  after clearing runs. The issue is open.
- **Pilot proposals.** [SuperDoc acknowledged the offer](https://github.com/superdoc/docx-editor/issues/4017#issuecomment-5781286834).
  The [sontanon/docx-mcp fixture offer](https://github.com/sontanon/docx-mcp/issues/4)
  had no public reply. Neither thread documents a completed pilot.

### Reports without a public reply

These issues remained open with no comments in the [dated index](../evidence/external-validation/2026-12-21T1210Z/threads.csv).
The observations come from the reports.

| Issue | Reported behavior |
| --- | --- |
| [python-docx #1609](https://github.com/python-openxml/python-docx/issues/1609) | Adding a comment references a missing character style. |
| [docxengine #1](https://github.com/ruwadgroup/docxengine/issues/1) | A comment uses an undeclared `w14` prefix. Word reports unreadable content. |
| [docxengine #2](https://github.com/ruwadgroup/docxengine/issues/2) and [SecurityRonin/docx-mcp #21](https://github.com/SecurityRonin/docx-mcp/issues/21) | Word does not display a reply without an anchor in the document. |
| [knorq-ai/docx-mcp-server #15](https://github.com/knorq-ai/docx-mcp-server/issues/15) | Replying can leave both an undeclared prefix and an unanchored reply. |

## Other outcomes

[Codex #53077](https://github.com/openai/codex/issues/53077) closed as
**not planned**. The [closing response from Codex](https://github.com/openai/codex/issues/53077#issuecomment-7250999624)
confirmed the wrong content type and missing reply anchor in the generated
edit. The [Word controls](../evidence/review-history-benchmark/word-check-content-type/README.md)
separate opening the file from displaying the reply.

[Awesome MCP Servers merged a directory listing](https://github.com/punkpeye/awesome-mcp-servers/pull/19095).
A listing establishes visibility only.

## Reproduce a review edit

[Try the DOCX examples](https://dmitry-kov.github.io/ooxml-integrity/review/)
or [run them locally](../examples/docx-review/README.md). The [capture record](../evidence/docx-review-examples/README.md)
identifies the earlier builds behind those files. The examples stay tied to
their original measurements when an upstream fix ships.
