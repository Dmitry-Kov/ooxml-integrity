# Try a DOCX workflow pilot

If your process generates or edits DOCX files before human review, we can spend
30 minutes checking one before/after pair together. The aim is to find a useful
defect or learn where the checker adds noise. You can run it locally and keep
the documents on your machine. The checker source is [MIT licensed](../LICENSE).

To request a session, [describe your workflow](https://github.com/Dmitry-Kov/ooxml-integrity/issues/new?template=docx-pilot.yml)
in general terms. This public form needs only one answer. Keep private
details and documents on your machine. You can also run a trial on your own.

Start with one real editing operation, for example a paragraph replacement, table update,
template merge or agent edit. Keep the exact original and resulting file.
Write down the intended changes before reading the checker report, including
any deliberate acceptance or rejection of existing revisions. Inspect the
edited document in your editor first. The [local worksheet](pilot-record.md)
keeps that assessment separate from what the checker later reports.

## First result

To see an example first, [compare two edits to the same fee](https://dmitry-kov.github.io/ooxml-integrity/comment/).
The walkthrough uses synthetic documents. Use a new pair for your trial.

For a quick trial, use the [browser demo](https://dmitry-kov.github.io/ooxml-integrity/).
Select the edited file and add its original for comparison. Python and fonts
download at startup; selected documents are processed in the tab. Record the
checker version from the footer and whether startup or file selection caused
any trouble. Copy only the report excerpts you choose to discuss.

For a repeatable local run, use Python 3.9+ in a fresh virtual environment.
Create one with `python -m venv .venv`. Activate it using
`source .venv/bin/activate` on macOS/Linux or `.venv\Scripts\activate.bat` in
Windows Command Prompt, then run:

```sh
python -m pip install "ooxml-integrity==0.14.2"
python -m ooxml_integrity --version
python -m ooxml_integrity check edited.docx --against original.docx --no-config --coverage
```

Replace the example filenames with your pair. Quote paths containing spaces.
The first run ignores discovered config files to make the initial result clear.
Record any policy or baseline separately when testing your normal workflow.
Installation needs network access; the installed checker runs without network
access or model calls.

If a machine-readable report would help, keep a local copy:

```sh
python -m ooxml_integrity check edited.docx --against original.docx --no-config --coverage --json > pilot-report.json
```

Exit `0` means no finding reaches the chosen failure threshold, not that the
document is guaranteed correct. Exit `1` means findings reach that threshold;
the report is still available. Exit `2` indicates a usage error. The default
threshold is `error`; `--fail-on warn` includes warnings. JSON and diagnostic
messages can contain filenames and text snippets, so review them before sharing.

## Review together

Use a 30-minute session as a starting point:

| Time | Action | Record |
| --- | --- | --- |
| 0-5 min | Record the intended edit and inspect the output before running the checker | Generator, version and independent observations in the [local worksheet](pilot-record.md) |
| 5-10 min | Run the checker with the original | Version, time to first usable result, startup obstacles |
| 10-20 min | Inspect each actionable finding against the actual document | Confirmed defect, false alarm or unresolved finding, with rule code |
| 20-30 min | Choose a fix or a small CI trial | Concrete next action, setup time and a repeat-run owner |

A missed defect is useful evidence too: describe what disappeared or changed
and how you verified it. An accepted upstream fixture, one successful run, and
ongoing CI use are different outcomes. Record a no-finding run as such; it is
not a measured accuracy score.

The checker has [known limits](support-matrix.md). In particular, `FID001` can
report counts removed by legitimate accept/reject operations. The historical
[existing-revision evidence](../evidence/docx-revisions/README.md) records two
missed cases in `0.4.1`. Both follow-ups are included in
[released `0.4.2`](releases/0.4.2.md):
[FID009](../evidence/docx-revision-text/README.md) detects the recorded
main-document text substitution in a limited plain-text profile, and
[FID010](../evidence/docx-note-revisions/README.md) detects the recorded
note-wrapper removal in matching note text groups. Partial revision removal,
unsupported revision structures and broader identity losses remain gaps.
Keep intended changes and independent document review alongside findings.

## Try it after generation in CI

Once the pair and findings make sense, add this step to an existing GitHub
Actions job after the step that produces the edited document:

```yaml
- name: Check generated DOCX against its original
  uses: Dmitry-Kov/ooxml-integrity@v0.14.2
  with:
    version: "0.14.2"
    files: "out/edited.docx"
    against: input/original.docx
    config: none
    fail-on: error
    json-report: pilot-report.json
```

The example expects those two paths to exist on the runner; adapt them to the
generation step. Use the matching original for each output. Run on a trial
branch first and inspect the job summary. This step fails on error findings.
CI logs and artifacts follow your repository's visibility and retention rules.
Uploading the JSON report is optional; this example does not upload it.

If a finding is expected, first verify the intended document behavior, then
use a scoped ignore with a reason or a reviewed baseline as described in
[configuration](configuration.md). Record fixed and suppressed findings
separately. A suppressed finding is not a confirmed fix.

## Share the result and check whether it lasts

[Open the feedback form](https://github.com/Dmitry-Kov/ooxml-integrity/issues/new?template=checker-feedback.yml)
with your generator/version, checker version, finding codes, intended edit,
expected/actual behavior and how you verified it.

For public issues, attach only synthetic files or files that are already public.
A description of the problem without attachments is enough.
Keep confidential files private, even after running [`anonymize`](anonymize.md#limits).
Review report excerpts for filenames, reviewer names and document text before posting.

After the first useful run, agree whether to check back at 7 and 28 days. Record
whether the checker actually ran again, stayed in CI, was disabled, or remains
untested. Ask which manual review or incident it helped avoid, what was noisy,
and whether the result was worth the setup effort. Discuss ownership and budget
only if the participant wants to continue. Agree separately before publishing
their name, documents or a case study.
