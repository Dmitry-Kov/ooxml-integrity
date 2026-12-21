# Browser demo

[Open the demo](https://dmitry-kov.github.io/ooxml-integrity/) or
[compare two edits](https://dmitry-kov.github.io/ooxml-integrity/comment/)
in English or [Russian](https://dmitry-kov.github.io/ooxml-integrity/comment/#ru).
The [standalone walkthrough](comment/index.html) shows recorded results
from synthetic DOCX files. It needs no file selection or runtime download.
[A regression test](../tests/test_comment_walkthrough.py) checks the table,
comment markers and results against the actual packages and CLI.

The [comment comparison](https://dmitry-kov.github.io/ooxml-integrity/transfer/)
is available in [Russian](https://dmitry-kov.github.io/ooxml-integrity/transfer/?lang=ru).
Select a tool operation and an anchor type to compare saved Word observations
with two checker runs. [Files and reproduction steps](../evidence/docx-comment-transfer/README.md).
The comparison loads two local JSON records. DOCX downloads are optional.

The [Adoption page](https://dmitry-kov.github.io/ooxml-integrity/adoption/)
links the two retest replies and the three separate [open reports](https://dmitry-kov.github.io/ooxml-integrity/adoption/#follow-ups)
to their GitHub discussions. Search and filters run locally. The full index
works without JavaScript. From the repository root, run
`python research/render_adoption.py` to check the static lists and totals
against the [dated records](../evidence/external-validation/2026-12-21T1210Z/README.md).

The [interactive DOCX examples](https://dmitry-kov.github.io/ooxml-integrity/review/)
also have a [Russian interface](https://dmitry-kov.github.io/ooxml-integrity/review/?lang=ru).
The illustrations explain [recorded Word observations](../evidence/docx-review-examples/README.md).
The verdicts and reports come from running the checker in this tab. Switch
between saved WordCraft, ibisOffice and Jubarte outputs to repeat the
[CLI comparisons](../examples/docx-review/README.md). The reports stay in English.
Only the earlier WordCraft reply example offers repair. The adapter checks
the names and SHA-256 digests of both inputs, calls `fix` in a temporary
directory and compares the new copy with the original workshop plan before
offering it as a download. This does not enable repair of uploaded files.

The demo is also the project's landing page. It opens with the contract example,
then lets visitors check a file or run a bundled example. Further down are the
DOCX comparison results, PPTX measurement notes, installation examples and
limitations. The landing layout was added after the first browser smoke test in
commits `d77c797`, `19e81df` and `4747ea0`; those changes affected HTML and CSS.
The B1 revision separates the controlled mutation comparison from the eight
agent-run observations, qualifies the renderer/font measurements and links each
numerical comparison to its evidence. The side-by-side contract is an
illustration, not a Word screenshot. [The validation record](VALIDATION.md)
records the inspected HTML/CSS and desktop/narrow viewports.

The page uses plain CSS, JavaScript and a small Python adapter. Document
processing runs in the browser. GitHub Pages serves a copy of `demo/` with
the ten checksum-verified review files staged under `review/files/`.
The comment comparison uses `transfer/data/` for the archived DOCX examples
and JSON records. The staging command verifies their SHA-256 digests.
On relevant pushes to `main` or a manual run,
`.github/workflows/pages.yml` first requires both real-browser suites: the
pinned release and a separate preview of the checkout's wheel. Only then can
its deployment job run. A newer Pages run cancels a superseded run.

## What runs where

- A module Web Worker loads [Pyodide 314.0.6](https://pyodide.org/en/stable/usage/quickstart.html)
  from its official jsDelivr URL (latest stable verified 2026-09-06), then loads
  the built-in `lxml`, `fonttools` and `micropip` packages. `fonttools` is a pure
  Python wheel. Python 3.14 already includes `tomllib`, so it does not need `tomli`.
- `CHECKER_VERSION = "0.15.0"` in `worker.js` supplies the exact
  `ooxml-integrity==0.15.0` requirement to micropip. Startup verifies distribution
  and module versions before enabling checks; the footer shows the installed
  version. A new PyPI release does not change this demo automatically. Updating
  the pin requires the browser suites to pass with that version.
- The first PPTX check or Doctor request downloads the bundled OFL font faces.
  The worker installs the complete set in `/usr/share/fonts/` and runs Doctor
  before checking a deck. Later requests reuse the installed fonts. A DOCX
  check, including comparison and coverage, can run as soon as Python is ready.
- `FileReader` reads selected files into memory. Transferable buffers go to the
  worker, which writes `input/<name>` and `source/<name>`, calls the public
  `verify()` runner, and unlinks both files after every run, including errors.
  No files, filenames or findings are uploaded. Selected `File` objects remain
  until removed; the visible report remains until the next run or the tab is
  closed.
- Human and JSON output come directly from `verify()` (`to_text()` and
  `to_cli_report()`), sharing the same runner and formatters as `check
  --no-config --json [--coverage]`. Report headings and JSON `files[].path`
  show only the filename, not the internal `input/` directory. Tests compare
  both representations with the CLI invoked using that filename; checking still
  uses separate input/source paths, including when both files have the same
  name. Doctor calls `cli.main(["doctor"])` and its JSON variant.

The page has no analytics, cookies, service worker or persistent document
storage. Startup requests go to **cdn.jsdelivr.net**, **pypi.org** and
**files.pythonhosted.org**. Page assets, fonts and example files download from
the same origin as the page; example buttons fetch their fixtures on demand.
External documentation is loaded only when a link is followed.

Once Python is ready, a selected DOCX can be checked offline. To check a deck
offline, first run Doctor while connected so the fonts are installed in the
current tab. If a font download fails, reconnect and retry. Resources come
from the page host, PyPI and the CDN. The check runs locally.

## Voluntary feedback

The link below the results opens a public GitHub issue form in a new tab. It
passes only the fixed template name; files, filenames, findings and document
text are not included. `noreferrer` and `noopener` prevent referrer and opener
sharing. The user chooses what to enter and submit on GitHub. A document
attachment is optional. The link is static and remains available if Python
startup fails; it does not add telemetry or a report-upload endpoint.

The form asks for the generator and checker versions, environment, finding
codes and expected/actual behavior. The [pilot guide](../docs/pilot.md) describes
a local comparison, optional CI trial and agreed follow-up. Public links use
the default-branch form and guide, so those destinations become available when
the PR adding them is merged. No issue or pilot sign-up is created by opening
the link.

## Font caveat

Calibri is measured with Carlito, Cambria with Caladea, Arial with Liberation
Sans, Times New Roman with Liberation Serif, and Courier New with Liberation
Mono. Regular, Bold, Italic and BoldItalic are bundled for each family. These
fonts provide metric-compatible substitutes; they do not reproduce Microsoft's
fonts or Office rendering. Coverage labels substituted measurements `estimated`,
and unknown fonts use a lower-confidence fallback. Doctor reports which checks
the environment can run. See [font sources and licenses](fonts/README.md) and the
[project's limitations](https://github.com/Dmitry-Kov/ooxml-integrity#limitations).

## Examples

| Button | Committed copy | Expected result |
| --- | --- | --- |
| A clean document | `corpus/base.docx` → `examples/base.docx` | No findings; coverage states its limits |
| A deck with text that does not fit | `corpus/deck.pptx` → `examples/deck.pptx` | Overflow, off-canvas and overlap findings |
| A detached comment, with its original | `runs/t4_fast_fee/agreement.docx` → `examples/agreement.docx`, with `base.docx` | **CMT005** orphaned comment and **FID001** lost anchor |

All three are synthetic public fixtures, copied byte-for-byte. Comparison is
DOCX-only, and selecting a PPTX with a source produces an error. Unsupported
extensions, unreadable packages and Python exceptions appear in the output
panel. These errors use JSON of the form `{ "error": "…" }`. Completed checks
retain the normal CLI result format and exit codes (0/1).
The interactive fidelity example uses the fee-edit output. The recorded Word
comparison behind the hero illustration uses the separate table-edit pair,
`t2_pres` / `t4_fast_table`, identified in [the run notes](../runs/README.md).

Files are capped at 25 MiB each and checks at 60 seconds to keep the browser
responsive. The check timer starts after any required font downloads finish.
A timed-out worker is terminated; reload the page to restart it.
The package's default expanded-archive limits still apply. Use the CLI for large
documents. Current Chrome, Firefox and Safari support the required module
workers, WebAssembly, FileReader and transferable buffers; no cross-origin
isolation, SharedArrayBuffer or browser-specific API is required.

Browsers that expose `document.modelContext` also get one optional WebMCP tool,
`run_integrity_example`, using the same three public examples and UI actions.
It replaces the current selection and returns only fixture finding codes and
counts; it cannot inspect a user's previously selected file or report. Browsers
without that optional API keep the full visible interface.

## Run and verify locally

```sh
# From the repository root with Node 24 or later
site="$(mktemp -d)/site"
node research/prepare_review_site.mjs "$site"
python -m http.server 8765 --bind 127.0.0.1 --directory "$site"
# Open http://127.0.0.1:8765/ (file:// does not support this module-worker setup).
```

Click all three example buttons, verify CMT005 and FID001 in the fidelity report,
inspect JSON with coverage both on and off, and run Doctor. Startup progress and
elapsed time are visible. The startup target is about 20 seconds on broadband;
the actual time depends on the connection and device. Browser caching can
speed up repeat visits.

From the repository's development environment:

```sh
python -m pytest tests/test_browser_demo.py tests/test_review_bridge.py
node --check demo/app.js
node --check demo/worker.js
node --check demo/review/review.js
node --check demo/transfer/transfer.js
```

The [browser suite](../tests/browser/README.md) runs real Pyodide in Chromium,
installs the exact public package, and tests the examples, uploads, JSON/coverage,
Doctor, startup failures, delayed downloads and the real 60-second termination
path. It also runs against a built wheel using an isolated generated preview.
The public worker has no URL, local-storage or message override for its package.
The preview generator changes only a copy under `tmp/`. Pages stages the
public worker with the release pin and rejects preview artifacts.

The static demo and browser test dependencies are not included in the PyPI
distribution. Adapter and preview tests skip when run from an sdist without
`demo/`. See [the validation record](VALIDATION.md) for the browser runs,
versions, exact page hashes and test limits.
