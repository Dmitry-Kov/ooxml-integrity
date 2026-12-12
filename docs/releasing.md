# Release procedure

A release publishes a tested package and its tag. Capability claims should
continue to reflect the documented evidence: publishing a version does not
establish that every public-beta adoption gate has been met. Keep capability
scope fixed while preparing a release.

## Prepare

1. Update `pyproject.toml`, `src/ooxml_integrity/__init__.py`, both `version`
   fields of `server.json` (the server's and its PyPI package's), the changelog,
   and versioned release notes with the new Action example. Add new codes to
   the [rule tables](rules.md) and point their "These tables describe" line at
   the new release notes. Keep working public
   examples on the existing tag until publication, and historical evidence
   unchanged. Explain every incompatible change, including baseline migration.
   Apply the [compatibility policy](compatibility.md): describe finding and
   severity changes even when report formats remain compatible. Review its
   format-version table and the maintained release in [SECURITY.md](../SECURITY.md).
2. Update the public Action pins in `.github/workflows/release.yml` to the new
   tag. These jobs test the same pinned ref a consumer would use, with no
   source/version override. They must not resolve to a local working copy or
   the current PyPI version.
3. Run `python research/build_docx_evidence.py evaluate --output NEW_PATH.json`
   to save current corpus metrics separately (the destination parent must exist).
   Do not use `--write` to relabel historical metrics with a new checker version.
   Existing receipts, documents and labels remain immutable. Re-evaluate the
   saved revision/benchmark pairs with the current expectation declaration, e.g.
   `python research/review_revision_text.py --evidence-dir evidence/docx-paragraph-revision-ids --saved-outputs --output ANOTHER_NEW_PATH.json`.
   These are rechecks of stored outputs, not new editor runs.
   Run all tests and the reference-deck assertion.
   Build wheel and sdist; validate with `twine check --strict`; install each in a
   fresh environment and run `research/release_smoke.py --version VERSION`.
   Run the [real browser suite](../tests/browser/README.md) against that candidate
   wheel in an isolated preview. Keep the public demo on the existing published
   version; the preview generator must not change `demo/worker.js`.
4. Commit and open a PR. `Distributions` runs the same reusable workflow that
   the release will use: wheel built from sdist, strict metadata validation,
   both fresh installations and the real browser suite against that exact
   wheel. The `python-package` artifact contains both archives and SHA-256
   checksums; `distribution-browser-SHA` contains browser receipts with the
   tested wheel hash. These are candidate artifacts, not a published version.
5. After the PR checks pass and it is merged, wait for all jobs in `CI` on the
   exact `main` commit to be tagged. A PR run checks GitHub's merge checkout;
   it does not replace the release's source-commit gate. Creating/pushing the
   tag is the publication step, separate from candidate preparation.

## One-time publisher setup

Configure a PyPI Trusted Publisher for project `ooxml-integrity`:

- Owner: `Dmitry-Kov`
- Repository: `ooxml-integrity`
- Workflow: `release.yml`
- GitHub environment: `pypi`

The environment should permit release tags only. The publish job alone receives
`id-token: write`; the build and pinned-Action jobs do not receive PyPI credentials.
The separate GitHub Release job receives `contents: write` only after publication.
The official [PyPI publisher setup](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
and [publishing guide](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
describe this token-free workflow. Never put API tokens in the repository or logs.

## Publish and verify

1. Confirm the version does not already exist on PyPI and the tag is absent.
2. Create an annotated `vVERSION` tag on the tested commit and push that tag.
3. `Release` requires matching package/tag versions and green source CI. It calls
   `Distributions` to build once, check both fresh installations and run the
   exact wheel in Pyodide, with checksums verified before and after testing.
   It also exercises the remote pinned Action's clean/findings/usage-error/
   JSON/SARIF/baseline paths. The candidate PR cannot test a tag that does not
   yet exist; this consumer-ref check remains a required publication gate.
4. Only after both verification jobs pass, upload those exact files to PyPI with
   Trusted Publishing and attestations. Then create a GitHub Release containing
   the same wheel, sdist and SHA-256 checksums.
5. Check the published PyPI metadata and hashes, then install the exact version
   from public PyPI into a fresh environment and run the smoke test once more.
   Verify the GitHub Release points to the tested tag and contains both files.
6. Update current README/configuration/landing-page Action examples to the new
   public tag. Update `CHECKER_VERSION` in `demo/worker.js` in a separate PR after
   the package is available. Use branch `release/VERSION-public-pins` for this PR.
   The release browser job on these branches also installs the exact version
   from public PyPI into a fresh Python environment and runs the installed-package
   smoke test. Keep the tagged Python sources unchanged for this comparison.
   The default browser suite must now install that exact version
   from public PyPI and pass, as must the checkout-wheel preview suite. Record
   the package/runtime/browser versions and page revision in `demo/VALIDATION.md`.
   Merge the pin update only after those checks pass; Pages repeats both suites
   on the deployed commit before uploading the public demo.
7. List the version in the [MCP Registry](https://registry.modelcontextprotocol.io/),
   from a checkout of the release tag, with the registry's
   [`mcp-publisher`](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/quickstart.mdx):
   `mcp-publisher validate`, `mcp-publisher login github` as `Dmitry-Kov`, then
   `mcp-publisher publish`. This can only follow the PyPI upload: the registry
   fetches `https://pypi.org/pypi/ooxml-integrity/VERSION/json` and refuses the
   entry unless that README has the `mcp-name:` line and `server.json` names
   the same version. `tests/test_mcp_registry_metadata.py` checks both before
   the release. An entry is immutable, like a PyPI version; a correction to the
   metadata alone needs a new `version` in `server.json`. A failure here does
   not affect the published package and can be retried.

Do not overwrite a published tag or attempt to reuse a PyPI version. A failure
before upload can be retried after correcting its prerequisite. If upload
succeeded and only GitHub Release creation failed, rerun that failed job; do not
re-upload. Manual workflow dispatch must select the release tag, not `main`.
An incorrect published package needs a new version. Where justified, the faulty
release can be yanked after explicit review; do not delete or silently replace it.
