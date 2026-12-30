# Browser validation

## Published 0.17.0 pin — 2026-12-30 (UTC)

The [release workflow](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/52702460464)
built the distribution from `b2d25bd3d3c5873dbfa22a02231095c13aa6c0ae`.
All 14 scenarios passed on the release wheel in Chromium 159.0.8154.6.
The files downloaded from PyPI and GitHub match the tested archives.

An initial local run timed out during the Russian review example and lost
network access while loading Pyodide. After reconnecting, we ran the full
suite in Chromium 159.0.8154.6 with Pyodide 314.0.6. All 14 scenarios passed
in both modes. The public worker fetched `ooxml-integrity==0.17.0` from
PyPI. The preview used a wheel from this checkout. Updating the README
changed the wheel metadata. The Python package files are byte-identical.

The [publication record](../evidence/releases/0.17.0/publication.json)
identifies the page files and both wheels by SHA-256. The
[Pages workflow](../.github/workflows/pages.yml) runs both suites on the
deployment commit before uploading the site.

## Interactive DOCX review — 2026-12-12 (Asia/Tashkent)

The [review page](review/index.html) uses the [recorded workshop files](../evidence/docx-review-examples/README.md).
In Chromium 159.0.8154.6, a local copy staged under `/ooxml-integrity/`
served all ten DOCX files with their recorded SHA-256 digests. The pinned
0.15.0 checker reproduced the errors and passing controls in the
[walkthrough](../examples/docx-review/README.md). The JSON report for the
downloaded repair matched the public CLI against `source.docx` after
normalizing the path. The Russian page fit viewport widths from 320 to
1280 pixels at the seven widths tested.

The [browser tests](../tests/browser/review.spec.mjs) exercise switching
examples during startup, recovery from an unavailable file and download of
the checked copy. The [adapter tests](../tests/test_review_bridge.py)
compare results with the CLI and reject substituted repair inputs. The
illustrations use the earlier Word observations. This browser run did
not open Word or test a physical mobile device.

## Published 0.16.0 pin — 2026-12-28 (UTC)

The public worker requests `ooxml-integrity==0.16.0`. The
[release workflow](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/52235576490)
tested the wheel and source distribution from `959bb0033b126e495dfd74e84ca9580f14b13665`.
All 14 browser scenarios passed with that exact wheel in Chromium 159.0.8154.6.
A fresh installation from public PyPI passed the installed-package checks.

The suite with the updated page was not run locally. The pull request for this
pin runs it with the public package and with a wheel from the checkout, and the
[Pages workflow](../.github/workflows/pages.yml) repeats both suites on the
deployment commit before uploading the site. The
[publication record](../evidence/releases/0.16.0/publication.json) identifies the
page revision by file hashes.

## Published 0.15.0 pin — 2026-12-12 (UTC)

The public worker requests `ooxml-integrity==0.15.0`. The
[release workflow](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/48958908100)
tested the wheel and source distribution from `bc4da2074ef7f1101059780e4fcc9287013f5f21`.
A fresh installation from public PyPI passed the installed-package checks.

All 8 local scenarios passed with the public package and again with a
wheel from the updated checkout, using Chromium 159.0.8154.6 and
Pyodide 314.0.6. The two wheels contain the same Python sources.
Their README metadata differs. The [publication record](../evidence/releases/0.15.0/publication.json)
identifies the page revision by file hashes and records both test runs.
The [Pages workflow](../.github/workflows/pages.yml) repeats both suites
on the deployment commit before uploading the site.

## Published 0.14.2 pin — 2026-12-12 (UTC)

[Release verification](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/48939307703)
tested the wheel from `d53800d5d6124056f143977c3b8b9ad8581e023c`
in an isolated preview with Pyodide 314.0.6 and Chromium 159.0.8154.6.
The [publication record](../evidence/releases/0.14.2/publication.json) contains
the wheel digest and the six public page file hashes used to identify this revision.

The public worker now requests `ooxml-integrity==0.14.2`. The PR must pass
both Chromium jobs, one with the public PyPI package and one with a checkout
wheel. Pages repeats both on the deployment commit and records the exact
commit, runtime and browser build in the [browser receipts](../tests/browser/README.md).
Neither browser mode ran locally.

## Published 0.14.1 pin — 2026-12-11 (UTC)

Source CI passed on the tagged commit `537aa4137885a6375b61acadf3c9a093f389fd45`.
The published wheel's SHA-256 is `07d51a46a505d719225889702a065dbed55d7391f504b85d7ff0e5a915ea7bad`.
A fresh environment installed `ooxml-integrity==0.14.1` from public PyPI with
the cache disabled and passed `release_smoke.py`. [Publication receipt](../evidence/releases/0.14.1/publication.json).

Both browser checks are pending for this pin update. Before merge,
`Chromium / release` must pass with the published PyPI package and
`Chromium / wheel` must pass with the checkout wheel in an isolated preview.
Neither mode was run locally. Pages repeats both on the deployment commit
before uploading the demo. The CI artifacts record the page revision, checker
and Pyodide versions, and Chromium build. [Browser suite and receipts](../tests/browser/README.md).

## Published 0.14.0 pin — 2026-12-10 (Asia/Tashkent)

Source CI passed on the tagged commit `d11e7b0ea99f7ac5e4908e673909c58665f8c66a`.
The public wheel's SHA-256 is `005f2179bed99a471787873f30273b8d3613069a8b1f9df18807ea506bbe2f36`.
A fresh installation of `ooxml-integrity==0.14.0` from public PyPI with the
cache disabled passed the installed-package smoke test. [Publication receipt](../evidence/releases/0.14.0/publication.json).

Neither browser mode was run locally for this pin update. Before merge,
`Chromium / release` must pass with the package from public PyPI and
`Chromium / wheel` must pass against a checkout wheel in an isolated preview.
Pages repeats both on the deployment commit before uploading the demo. The
`browser-release-<sha>` and `browser-wheel-<sha>` CI artifacts will record
the page revision, checker and Pyodide versions, and observed Chromium build.
[Browser suite and receipts](../tests/browser/README.md).

## Published 0.13.1 pin — 2026-12-04 (Asia/Tashkent)

Version 0.13.1 was published before this pin update. The [publication receipt](../evidence/releases/0.13.1/publication.json)
records green source CI on `732c8809f649f17a78262cd4e28505156de79e3e`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `7fd7c2c5a1661319da3cf5404cd6f3553ac060e17a4f69f442004451b8d0de29`.

Both browser modes (`Chromium / release` installing `ooxml-integrity==0.13.1`
from public PyPI and `Chromium / wheel` against an isolated checkout wheel
preview) enforce all 7 scenarios in the pin pull request and again in the
GitHub Pages deployment workflow, including the 30-second presentation font
download `AbortController` timeout and retry without terminating the Pyodide
worker.

## Published 0.13.0 pin — 2026-12-03 (Asia/Tashkent)

Version 0.13.0 was published before this pin update. The [publication receipt](../evidence/releases/0.13.0/publication.json)
records green source CI on `24a12d5b77182ca96185990f37bcf22b03a4cfac`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `9342bee2cafae8c2aa599e7f1711c9cf0f1e598013e1e827054774eb19a5cca3`.

Both local browser modes passed all 7 scenarios with zero skips or retries:
public PyPI installation and a newly built checkout wheel in an isolated preview,
exercising lazy presentation font downloads (`.docx` checks run with zero font
requests; bundled OFL faces load on the first `.pptx` check or `doctor` request
and can be retried after an HTTP error without blocking `.docx` checks). The
observed footer was **ooxml-integrity 0.13.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.22.1 were used.
[Browser receipt](../evidence/releases/0.13.0/demo-pin.json) records scenario
timings, Doctor capabilities and page-file hashes for both modes.

## Published 0.12.0 pin — 2026-12-02 (Asia/Tashkent)

Version 0.12.0 was published before this pin update. The [publication receipt](../evidence/releases/0.12.0/publication.json)
records green source CI on `f6beaca160756487683a9e499895ad54e98c5828`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `183bf18898f2cf0e8c413a6ab5d56b1cc3f63ce7a26fc728416da84629b362c0`.

With `0.12.0` published and providing `verify()`, the temporary `0.11.0`
fallback adapter (`_run_check_0_11`) was removed from `demo/bridge.py`. Both
local browser modes passed all 7 scenarios with zero skips/retries: public PyPI
installation and a newly built checkout wheel in an isolated preview (an initial
backgrounded preview run hit macOS timer throttling on the 60-second deadline
scenario; rerunning under `caffeinate -i` passed 7 of 7 cleanly). The public
mode requested its wheel from files.pythonhosted.org; the preview used only its
declared local wheel, whose hash differs from the published one because the
wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.12.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.22.1 were used.
[Browser receipt](../evidence/releases/0.12.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. Since Pyodide
loads `fonttools` at worker startup, the page does not exercise the CLI's
DOCX-only installation without `[pptx]`, in-memory `bytes` callers of `verify()`,
or `--json-out`. No user document was uploaded and no feedback issue was
submitted. This is Chromium verification, not physical mobile devices, other
browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.11.0 pin — 2026-11-20 (Asia/Tashkent)

Version 0.11.0 was published before this pin update. The [publication receipt](../evidence/releases/0.11.0/publication.json)
records green source CI on `195020e95705161957e9965aace58ac3389eae3a`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `e30d7b5cd6c93666979a06e8eed6a1989299937fab9043634a9df87315f8b69b`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.11.0 · Pyodide 314.0.6**. Chromium
156.0.8078.4, Playwright 1.64.1 and Node v24.22.1 were used.
[Browser receipt](../evidence/releases/0.11.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. They do not
exercise a Word text box, a footnote numbered 0 or a report path, which the
page has no example or option for. No user document was uploaded and no
feedback issue was submitted. This is Chromium verification, not physical
mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.10.0 pin — 2026-11-10 (Asia/Tashkent)

Version 0.10.0 was published before this pin update. The [publication receipt](../evidence/releases/0.10.0/publication.json)
records green source CI on `3fbfb8f1b14f1ee3afdedc6f833b2b7ba1039e14`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `4c2e81bb8021708fc1297387592328f93bb60f34492026a2d2cd9dd2ce4ba5f3`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.10.0 · Pyodide 314.0.6**. Chromium
156.0.8078.4, Playwright 1.64.1 and Node v24.22.1 were used.
[Browser receipt](../evidence/releases/0.10.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. They do not
exercise `--introduced` or a bookmark or field comparison, which the page has
no example for. No user document was uploaded and no feedback issue was
submitted. This is Chromium verification, not physical mobile devices, other
browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.9.0 pin — 2026-11-02 (Asia/Tashkent)

Version 0.9.0 was published before this pin update. The [publication receipt](../evidence/releases/0.9.0/publication.json)
records green source CI on `79fa478d51852363159d099f2885dec079698154`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `a1a35296edd78361653c4c1e60a2051547bfc36a9eaa203c27d068e554dee907`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.9.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.9.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.8.4 pin — 2026-10-25 (Asia/Tashkent)

Version 0.8.4 was published before this pin update. The [publication receipt](../evidence/releases/0.8.4/publication.json)
records green source CI on `08046c541856b4895b49269b35f76dcb487fbe5e`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `1bdafe515b6745bb9bdfaa96f196364306f8500dcd66e5cd65ab1087a832df4c`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.8.4 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.8.4/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.8.3 pin — 2026-10-24 (Asia/Tashkent)

Version 0.8.3 was published before this pin update. The [publication receipt](../evidence/releases/0.8.3/publication.json)
records green source CI on `a1660f5633ab56033c48115f3cd1819d3119ce36`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `2e51cd137456d347709cb3f621551435800c4945b0e92a66dfd87cc20161e4fe`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.8.3 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.8.3/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.8.2 pin — 2026-10-24 (Asia/Tashkent)

Version 0.8.2 was published before this pin update. The [publication receipt](../evidence/releases/0.8.2/publication.json)
records green source CI on `a7a13059e74bcde8826383ab31497a5594614141`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `e5abe3538b055b6515b86a12575985b0f45c72f7876d4dddf216b0d8fd57f234`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.8.2 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.8.2/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.8.1 pin — 2026-10-12 (Asia/Tashkent)

Version 0.8.1 was published before this pin update. The [publication receipt](../evidence/releases/0.8.1/publication.json)
records green source CI on `7b39cb65628ee5c3a0bd6fd6ff21d9bb663ae228`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `222722d1026834daf8b1ead08fe81d8fd66c4bce4d45a56ad0c08c5d53e58615`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.8.1 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.8.1/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.8.0 pin — 2026-10-11 (Asia/Tashkent)

Version 0.8.0 was published before this pin update. The [publication receipt](../evidence/releases/0.8.0/publication.json)
records green source CI on `72b65fce65c2ecc62cd5b8b093d8c240e37e5048`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `d5b34470d89edb83e32ce8179b8a9c18252e05def9fc15b36ce9895c461c20aa`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.8.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.8.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.7.0 pin — 2026-10-11 (Asia/Tashkent)

Version 0.7.0 was published before this pin update. The [publication receipt](../evidence/releases/0.7.0/publication.json)
records green source CI on `cd0fbe4724f527013af3404f1fef5efd09fd3696`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `8478f8daf6694cbe02b8228c378de5981488c5c8f7ac0a6a944396fae624c810`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.7.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.7.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.6.0 pin — 2026-10-10 (Asia/Tashkent)

Version 0.6.0 was published before this pin update. The [publication receipt](../evidence/releases/0.6.0/publication.json)
records green source CI on `b101e4bc06409842418a89d8045c9f0002cead87`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `7bfde5583054d38ad3d26baa2d0f853a5f97bafa56e928f53c2085f1f065e4ce`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.6.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.6.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.5.3 pin — 2026-10-09 (Asia/Tashkent)

Version 0.5.3 was published before this pin update. The [publication receipt](../evidence/releases/0.5.3/publication.json)
records green source CI on `ebe727972e02eb206b70ce2ae163517b4c08f5ef`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `2221cc642a9451ab0722173d2d3fbb378c2d5ee3a369834b769f1565e18ce248`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.5.3 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.5.3/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.5.2 pin — 2026-10-09 (Asia/Tashkent)

Version 0.5.2 was published before this pin update. The [publication receipt](../evidence/releases/0.5.2/publication.json)
records green source CI on `fd65852b54f8f29768228e05d3a372b0467a12de`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `3ab6ba7c6e879179296236c34bc556972380de5c6144d77c6af0424ee035b9e8`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.5.2 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.5.2/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.5.1 pin — 2026-10-08 (Asia/Tashkent)

Version 0.5.1 was published before this pin update. The [publication receipt](../evidence/releases/0.5.1/publication.json)
records green source CI on `f1daf5090848b8b0b5251e9eb2822c547e4a952a`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `b22a32bde1e286d52ea555beaf9b97b76670bc83697d24b69f7b261b4cdf33d0`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.5.1 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.5.1/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.5.0 pin — 2026-10-06 (Asia/Tashkent)

Version 0.5.0 was published before this pin update. The [publication receipt](../evidence/releases/0.5.0/publication.json)
records green source CI on `0bed3ac2965d70d261cd0121b0ba058c6186e861`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `6b3257014e8ea879ef0ba73419f1cf9ef1dcec0c4f7b9587f7572eb117c22fa5`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.5.0 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.5.0/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.9 pin — 2026-10-05 (Asia/Tashkent)

Version 0.4.9 was published before this pin update. The [publication receipt](../evidence/releases/0.4.9/publication.json)
records green source CI on `f4c792d36ab1a307edb24ebf93b1f07b0d709dcc`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `f63b535e79e696b3068f01a6cfbb2028b6ac853e72388287a7278eaef004691d`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.9 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.9/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.8 pin — 2026-10-03 (Asia/Tashkent)

Version 0.4.8 was published before this pin update. The [publication receipt](../evidence/releases/0.4.8/publication.json)
records green source CI on `c4f3d9c7c496cf823d33bed3cad847dbf736fad7`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `4fea2a4eda3154ce1b75849dd3558d5f25b74d766c7691f3b3eda93979affaa9`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.8 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.8/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.7 pin — 2026-10-02 (Asia/Tashkent)

Version 0.4.7 was published before this pin update. The [publication receipt](../evidence/releases/0.4.7/publication.json)
records green source CI on `495a347d3c815e152d525495ddcf5f073ea5113e`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `89a023e7f263a9991b644f78e841064395fcb188fb25fe54eb96f314c377327c`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.7 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.7/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.6 pin — 2026-09-30 (Asia/Tashkent)

Version 0.4.6 was published before this pin update. The [publication receipt](../evidence/releases/0.4.6/publication.json)
records green source CI on `142a3e3c79afe1083e8914561ffebc0977ce4009`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `7194485c9c8709e255d111f3efca5fc5ad44fa0c93800d4f6f87aba8432eb6de`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.6 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.6/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.5 pin — 2026-09-29 (Asia/Tashkent)

Version 0.4.5 was published before this pin update. The [publication receipt](../evidence/releases/0.4.5/publication.json)
records green source CI on `fc4d646bb42d3840fe62e5d2f45af809a41d5954`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `47674ca3fed5060f811eb3c0d485b48a8c8db0cfc71964de37f74c7591fed3a8`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.5 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.5/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.4 pin — 2026-09-25 (Asia/Tashkent)

Version 0.4.4 was published before this pin update. The [publication receipt](../evidence/releases/0.4.4/publication.json)
records green source CI on `b62f3f930ea54400c1ad2d7edc173af9d01bee68`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `1babb29e96d5f0bc8f0f31673e831a6da72d9fd50f137d2e0c94774acb50db8e`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel, whose hash differs from the published one
because the wheel metadata carries the updated README. The observed footer was
**ooxml-integrity 0.4.4 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.3.0 were used.
[Browser receipt](../evidence/releases/0.4.4/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.3 pin — 2026-09-21 (Asia/Tashkent)

Version 0.4.3 was published before this pin update. The [publication receipt](../evidence/releases/0.4.3/publication.json)
records green source CI on `229f0044e8fc2064d9f239b428c1db81f7a52028`, all release jobs,
matching GitHub/PyPI hashes and the fresh no-cache public installation smoke.
The public wheel SHA-256 is `40001841166065fed8c78c180c6e1cab1f8b574eff5277e6c1d9c5a771208087`.

Both local browser modes passed all 7 scenarios with zero skips/retries:
public PyPI installation and a newly built checkout wheel in an isolated preview.
The public mode requested its wheel from files.pythonhosted.org; the preview
used only its declared local wheel. The observed footer was
**ooxml-integrity 0.4.3 · Pyodide 314.0.6**. Chromium
153.0.8010.12, Playwright 1.63.0 and Node v24.19.0 were used.
[Browser receipt](../evidence/releases/0.4.3/demo-pin.json) includes actual runtime/Doctor
versions, downloads, page-file hashes and separate scenario results for both modes.

These checks cover the existing synthetic examples, JSON/coverage/Doctor,
upload handling, responsive viewports, runtime/font failures, voluntary feedback,
delayed startup and the actual 60-second worker deadline/recovery. No user
document was uploaded and no feedback issue was submitted. This is Chromium
verification, not physical mobile devices, other browsers or Office rendering.

This record describes the branch tested locally. The pin PR must pass its
checks before merge; Pages then repeats both modes before deployment. Only the
public demo directory is deployed. The immutable release tag and archives remain
unchanged.

## Published 0.4.2 pin — 2026-09-15 (Asia/Tashkent)

Package `0.4.2` was published on 2026-09-14 at 20:55 UTC, before changing the
demo pin. Its [release workflow](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/34895403980)
passed on tag `v0.4.2`, commit `ffbf4bb44fb886385300b12e43ff9be2d524809d`,
after all eight source CI jobs passed on that commit. Both release archives,
GitHub checksums and PyPI metadata agree; a fresh no-cache PyPI installation
passed the installed-package smoke. [Publication receipt](../evidence/releases/0.4.2/publication.json).

The local pin update is based on that release commit. The public browser run
requested the following wheel from files.pythonhosted.org, using the exact
micropip requirement without a preview override:

```text
a0c16aaef7c92fa5c79649acd654c065c55c8b956889160305c527a5c75dad87  ooxml_integrity-0.4.2-py3-none-any.whl
```

All seven public-package browser scenarios passed with no skips or retries:
examples/uploads, JSON/coverage/Doctor, runtime/font failures and reload
recovery, voluntary feedback, four-second injected latency, and real 60-second
worker termination with successful recovery. The footer read
**ooxml-integrity 0.4.2 · Pyodide 314.0.6**. Chromium was 153.0.8010.12,
Playwright 1.63.0 and Node 26.8.1 on macOS. Doctor reported CPython 3.14.2 /
Emscripten 5.0.3, lxml 6.0.2.0 / libxml2 2.9.10 and fonttools 4.62.1.

The checkout wheel has SHA-256
`62b391004acf3f89b427152f6e5983d289f4ebb839ed34f682875f12c3225736`.
Its Python module bytes match the published package; only METADATA and RECORD
differ because the README now describes the published release. Its isolated
preview also passed all seven scenarios without skips or retries.
[Browser receipt](../evidence/releases/0.4.2/demo-pin.json) records both modes,
exact page SHA-256 hashes, downloads, runtime versions and scenario results.

The 29 targeted Python tests (demo adapter, preview generator and version
agreement), JavaScript syntax and whitespace checks passed. The 390px table
and feedback screenshots were inspected. These are desktop Chromium viewports,
not physical mobile-device or Office-rendering evidence. All inputs were the
existing synthetic examples; feedback navigation was intercepted locally and
no issue or document was sent to GitHub.

This record describes the branch served locally. The separate pin-update PR
must pass both browser modes in CI; Pages repeats them after merge and deploys
only the public demo directory. The immutable tag/package and earlier validation
records remain unchanged.

## Published 0.4.1 pin — 2026-09-12

Package `0.4.1` was published before changing the demo pin. Its
[release workflow](https://github.com/Dmitry-Kov/ooxml-integrity/actions/runs/34656120855)
passed on tag `v0.4.1`, commit `40dafd28bc060349e02d7907f8f55e6cd36b0902`.
The published PyPI wheel and GitHub Release asset have the same SHA-256;
the browser requested that wheel's public PyPI download URL:

```text
bca21f54297a2c479f2ec385900623c967ff1e528cf29d89fe912096770b53be  ooxml_integrity-0.4.1-py3-none-any.whl
```

The pin update was checked locally on macOS, based on that release commit.
These hashes identify the actual public-page files under test:

```text
97e585f78afaba2dbf631a66c844541e3f5ed0df0378e3e058e965e6c635727f  demo/index.html
0799fcf1b0e68e5edfc3bd75e40642ce803a20f171da19133942fbab6ef6bcee  demo/style.css
3061d0c0ad44c00d6a6edae99d58706d572db20be8714c70e8e1300ff92e7899  demo/app.js
79613ca8efe191af6dfb775fd08f19777bd922c7678256fe6c8f973e04184d90  demo/worker.js
```

The actual footer read **ooxml-integrity 0.4.1 · Pyodide 314.0.6** in
Chromium 153.0.8010.12 / Playwright 1.63.0. Doctor reported CPython 3.14.2,
Emscripten 5.0.3, lxml 6.0.2.0 / libxml2 2.9.10 and fonttools 4.62.1.
The public-pin suite recorded the wheel request from files.pythonhosted.org;
it used the public `micropip` requirement, without a local wheel override.
All six browser scenarios passed, with no skips or retries: examples and
uploads, human/JSON/coverage/Doctor, blocked runtime and font downloads with
reload recovery, injected request latency, and real 60-second worker termination
with a responsive UI and successful reload. Desktop and 390px layout assertions
passed; the narrow-table screenshot was inspected.

The checkout wheel includes the post-publication README and therefore has a
different archive hash from the published package. Its Python module bytes are
identical: only wheel METADATA and RECORD differ. Its SHA-256 is
`efde86b65df9ab35b8ac7216fe43d29cf3daeeb0b67653f8cf2c0328e7e101f2`.
Its isolated-preview suite also passed all six scenarios without skips or retries.
The browser workflow checks both public PyPI and the checkout-wheel preview;
Pages repeats both jobs on main before deployment.

The 29 targeted Python checks (demo adapter, preview generation and release
version agreement), JavaScript syntax and whitespace checks passed. This record
covers the branch served locally; production deployment follows the separate
pin-update PR. It does not add Office renderer observations, physical mobile
tests or a new package release. Earlier records below retain their original
versions and scope.

## Pinned runtime and browser gate — 2026-09-12

The B2 runtime changes were checked locally on macOS with Playwright 1.63.0 /
Chromium 153.0.8010.12. The checkout was based on
`ba7b66d687fbb9cc619be199d1b39791d35602b7`; these hashes identify the changed
runtime files exercised by the runs:

```text
3061d0c0ad44c00d6a6edae99d58706d572db20be8714c70e8e1300ff92e7899  demo/app.js
8502d46bd219e291c15bf80e15547440bc00d5433ebab280a1e22b7d47ca7f82  demo/worker.js
```

The HTML/CSS hashes are unchanged from the B1 record below. The public worker
pins `0.4.0` and verifies distribution/module versions before signalling ready.
All six [browser scenarios](../tests/browser/README.md) passed in both runs:

| Package source | Actual footer version | Result |
| --- | --- | --- |
| PyPI, exact public pin | ooxml-integrity 0.4.0 · Pyodide 314.0.6 | 6 passed, 0 skipped |
| Local candidate wheel in an isolated preview | ooxml-integrity 0.4.1 · Pyodide 314.0.6 | 6 passed, 0 skipped |

The candidate was built from a temporary source copy with only the project and
module version strings changed to `0.4.1`. Its wheel SHA-256 was
`2e2054f4e7ca496193efa0f47fcdd5400fef02469f0fe98319d5daa944a7b730`.
This proves the preview can install a different version without changing the
public site. It is not a published release or final R1 artifact: the tracked
package version is still `0.4.0`. CI builds the actual checkout version rather
than applying this temporary version stamp.

Both runs reported CPython 3.14.2 / Emscripten-5.0.3-wasm32-32bit, lxml 6.0.2.0,
libxml2 2.9.10 and fonttools 4.62.1. Actual network requests recorded the public
wheel from files.pythonhosted.org and the candidate wheel from the loopback
preview server. Checks used the three bundled metric font substitutes reported
by Doctor. The public examples returned the expected clean DOCX, CMT005/FID001
comparison and PPTX findings; JSON and coverage toggles agreed. Same-named
inputs, removal/reselection, corrupt files, invalid extensions and the invalid
PPTX/source combination all produced the expected outcome and recovered.

Blocked runtime and required-font downloads produced visible connection/reload
guidance with checks disabled. Removing each fault and reloading restored a
working check. A four-second delay on the runtime module request kept loading
progress visible and then completed; this was a latency injection, not a
bandwidth-throttling benchmark. For the timeout case, a test-only bridge made
real Python spin while the main-thread UI remained responsive. The production
60-second timer stopped the worker; the observations after asserting the stopped
state were 63.062s and 63.059s from clicking Check. Both runs recovered on reload.

At 1280×900 and 390×900, the document had no horizontal overflow, navigation
reached the intended sections and the narrow table exposed its final column
through internal scrolling. Its captured screenshot was inspected. These are
desktop Chromium viewports, not physical mobile-device tests. No Safari/Firefox
gate or exhaustive slow-network coverage is claimed.

Local Python verification returned **706 passed, 7 skipped**, including 20
adapter tests and six preview-generation checks. JavaScript syntax and actionlint
passed. The browser workflow uploads JSON receipts with the exact checkout,
page hashes, package/runtime/browser versions and observed results; failures also
retain screenshots and traces. Pages now depends on both browser jobs and
uploads only `demo/`. Publication of the final `0.4.1` package and the subsequent
public-PyPI pin change remain part of the release procedure.

## Landing evidence and layout — 2026-09-12

The B1 page was served from `demo/` on `http://127.0.0.1:8765/` in the
in-app browser on macOS. The checkout was based on
`848fb24c7e1f829b3ad7f12924da7d71da39c7bc`, with the B1 changes in this revision.
These SHA-256 hashes identify the exact page files inspected:

```text
abe3f76ec02965d64757aec4e260ee8ab5a7cdeb041b52c1b5ec464693a59cdb  demo/index.html
0799fcf1b0e68e5edfc3bd75e40642ce803a20f171da19133942fbab6ef6bcee  demo/style.css
```

Visual inspection covered the hero illustration, comparison table, measurement
cards, installation examples and limitations at **1280 × 900** and **390 × 844**.
The final page was reloaded after the HTML/CSS changes. At 1280px, document
width was 1280px and the full five-column comparison table fit its 1016px
container. At 390px, document width was 390px; the table scrolled inside a
354px region with 640px of content. Scrolling it to `scrollLeft = 286` exposed
the final findings column. Its visible hint explains the sideways scroll.
The narrow header retained all four navigation links. Long installation code
stayed inside its scrollable blocks instead of widening the page. Try it and
Install navigation reached their corresponding sections.

The runtime footer reported **ooxml-integrity 0.4.0 · Pyodide 314.0.6**.
Doctor reported CPython 3.14.2, lxml 6.0.2.0 / libxml2 2.9.10 and fonttools
4.62.1. The three public examples were run through the page's
`run_integrity_example` tool and updated the visible report:

| Example | Observed result |
| --- | --- |
| Clean DOCX | Exit 0; no findings |
| Detached comment with source | Exit 1; CMT005 + FID001 errors, FID002 informational addition |
| Broken PPTX | Exit 1; 6 errors, 4 warnings, 1 info |

The fidelity JSON tab contained the same findings and a coverage block.
Turning coverage off and rechecking the PPTX removed that block while retaining
the same finding counts. Doctor returned `ready`, XML/archive capabilities
available and 3/3 representative font families usable through substitutes;
fontconfig was not installed. Browser console inspection returned no warnings
or errors. Startup on the observed reload took 1.5 seconds; caches were not
reset, so this is not a cold-start benchmark.

The evidence review distinguishes the following measurements:

- [Six controlled mutations and two controls](../docs/research.md#what-each-verification-approach-catches):
  XML parsing, Word namespace/root/body checks and PDF creation, with no full
  XSD validation or scored visual-review detection rate.
- [Eight agent runs](../runs/README.md): separate observations with varied tasks
  and prompts, not a controlled comparison of tool choice or a damage-frequency estimate.
- [PowerPoint fit](../docs/powerpoint-validation.md#result): 21 non-excluded
  reference shapes in Mac editing view with the same Calibri file; three exclusions.
- [Font measurements](../docs/research.md#how-accurate-is-the-deck-model): a
  six-face LibreOffice line-pitch probe at 12pt/20pt and six Calibri/Carlito
  width samples at 18pt, not general renderer or substitution guarantees.
- [DOCX corpus](../evidence/docx-beta/RESULTS.md): 50 synthetic sources,
  220 pairs (120 clean / 100 seeded), 111 error-level TP, zero FP/FN;
  14 measured rules and 30 unmeasured rules, without customer-document accuracy.

The controlled mutation comparison was also rerun against this checkout using
LibreOfficeDev 26.8.0.0.alpha0 (`2c87e51eeaa2b413ff4ae097b2705eea1995d8e5`).
All eight inputs parsed, passed the root/body check and produced PDFs larger
than 1000 bytes. All six defect cases had ERROR/WARN checker findings; both
controls had none. The research table records the current counts, distinguishing
INFO additions from losses. Local Python 3.9.6 verification returned **662 passed,
7 skipped**, including **20 demo adapter tests**. The 50-source / 220-pair DOCX
evaluation had zero label mismatches; JavaScript syntax and page evidence links
passed their checks.

This is a desktop-browser viewport check, not a test on physical mobile devices
or a repeat of the cross-browser matrix below. The worker and its unpinned PyPI
installation are unchanged. Pinning the package and gating publication on a
broader real-browser suite, including startup failure, slow networking and
timeout recovery, remain separate work. No new Office render observations or
package release are claimed by this page revision.

## Initial browser smoke test — 2026-09-06

The test served `demo/` with `python -m http.server 8765 --bind 127.0.0.1`.
Every browser installed ooxml-integrity 0.4.0 from PyPI in
Pyodide 314.0.6 / Python 3.14.2.

This record covers the initial demo. The landing-page redesign followed in
commits `d77c797`, `19e81df` and `4747ea0`, which changed `index.html` and
`style.css`. The worker and adapter were unchanged, but the browser observations
below do not constitute a visual check of that later layout.

| Browser on macOS | Observed initial ready time | Clean DOCX | Broken PPTX | Fidelity pair |
| --- | --- | --- | --- | --- |
| Chrome 152.0.7977.82 | 10.0 s | exit 0, no findings | exit 1, 6 errors / 4 warnings / 1 info | CMT005 + FID001, exit 1 |
| Safari 26.6.2 | 3.4 s | exit 0, no findings | exit 1, 6 errors / 4 warnings / 1 info | CMT005 + FID001, exit 1 |
| Firefox 153.0.3 | 3.8 s | exit 0, no findings | exit 1, 6 errors / 4 warnings / 1 info | CMT005 + FID001, exit 1 |
| In-app browser | 8.6 s (repeat 1.4 s) | exit 0, no findings | exit 1, 6 errors / 4 warnings / 1 info | CMT005 + FID001, exit 1 |

These timings record the observed page startup. Shared network and OS caches
were not reset, so the numbers cannot be used as a controlled cold-cache
benchmark or a performance guarantee.

Additional UI checks in the in-app browser:

- Doctor: `ready`, XML/archive checks available, all three representative font
  probes usable through metric substitutes, `fontconfig not installed`.
- JSON has version, fail_on, config, baseline, files, findings, summary, worst,
  suppressed and coverage in the CLI shape. Turning coverage off removes its
  block and its human output; findings remain unchanged.
- Selecting a real local PPTX through the file chooser works. PPTX + a DOCX
  source produces an explicit comparison error; removing the source and
  rechecking succeeds with the expected PPTX findings.
- Selecting a Markdown file produces the visible unsupported-file error and
  clears the invalid selection. A subsequent valid selection works.
- The optional WebMCP `run_integrity_example` registered with the advertised
  schema, ran the fidelity example into the visible report and returned CMT005,
  FID001 and FID002. An invalid example was rejected without changing the report.
- Chrome console inspection reported no warnings or errors.

At the time of this smoke test, repository checks returned 546 passed and
7 skipped, including 17 demo tests for
human/JSON parity with the CLI (all examples, coverage on/off), unchanged fixture
bytes, font checksums/licenses, all 20 metric-substitute styles without
fontconfig, corrupt files, invalid extensions and propagated Python exceptions.
JavaScript syntax and the Pages workflow passed their validators.

The test did not cover mobile devices, slow-network throttling, browser memory
exhaustion, the 60-second worker-termination path or a controlled offline/network
trace. Source review confirmed that document buffers pass from FileReader to the
worker and its memory filesystem. Fetches download the runtime, assets and
public fixtures; no request contains file or finding data.
