# Aggregate check results for CI

Use `check --summary-only` when a CI job needs a verdict and counts but should
keep file names, document excerpts and individual findings out of its report.
From a checkout, try the included sample with the local checker:

```sh
python -m ooxml_integrity check corpus/base.docx --no-config --summary-only
```

```json
{"by_code": {}, "by_severity": {"error": 0, "info": 0, "warn": 0}, "fail_on": "error", "file_count": 1, "status": "pass"}
```

For a comparison, include `--against` as usual. This example reports the
orphaned comment in the edited document and exits with code `1`.

```sh
python -m ooxml_integrity check runs/t4_fast_table/agreement.docx \
  --against corpus/base.docx --no-config --summary-only
```

The checker writes one JSON object to stdout for a completed check. Preserve
the command's exit code when collecting the report.

| Field | Meaning |
| --- | --- |
| `status` | `pass` (exit `0`) or `fail` (exit `1`) at the active threshold |
| `fail_on` | Effective threshold after config and command-line overrides |
| `file_count` | Number of distinct input paths in the results, including unreadable inputs. The comparison source does not add to the count. |
| `by_severity` | Total visible findings at each of `error`, `warn` and `info`, including those below the threshold |
| `by_code` | Counts for observed [rule codes](rules.md). Unregistered codes count under `other`. |

Counts reflect [policy](configuration.md) and any severity overrides. Findings
set aside by ignores, a baseline, matched expectations or `--introduced`
are excluded. A missing required expectation still counts as `EXP001`. A
passing status only describes the configured checks. It gives no assurance
about unexamined content.

Use `--summary-only` separately from `--json`, `--json-out`, `--sarif`,
`--write-baseline`, `--show-suppressed`, `--quiet`, `--coverage` and
`--coverage-details`. Combining them is a usage error (exit `2`) and produces
no report.

**Limit access to CI logs.** Collect stdout separately. Error diagnostics on
stderr and shell command traces can contain paths or arguments. Counts and
codes can still reveal document characteristics. Review them before sharing.
Keep detailed reports and private documents in a restricted environment.
