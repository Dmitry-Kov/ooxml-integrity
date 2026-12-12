"""Replay CI exit codes on the original review-history captures. Print JSON only."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from ooxml_integrity import verify  # noqa: E402
from research import review_history_expectations as plans  # noqa: E402


WORD = ROOT / "evidence/fix-repairs/word-check/observations.json"


def word_outcome(pair, sha256):
    original, fixed = pair["orig"], pair["fixed"]
    if original["sha256"] != sha256 or not original["sha256_after_check_matches"]:
        raise ValueError(f"Word input mismatch for pair {pair['n']}")
    if not fixed["sha256_after_check_matches"]:
        raise ValueError(f"Word repair changed during check for pair {pair['n']}")
    if not original["opened"]:
        return "refused"
    if pair["repair"] == "anchor-replies" and fixed["opened"]:
        if original["shown"]["reply_shown"] is False and fixed["shown"]["reply_shown"] is True:
            return "reply_missing_until_anchored"
    if pair["repair"] == "renumber-revisions" and fixed["opened"]:
        if all(original[k] and original[k] == fixed[k] for k in ("revisions", "revision_tests")):
            return "same_revision_results_after_renumbering"
    raise ValueError(f"Unclassified observation for pair {pair['n']}")


def group(row):
    """Keep incomplete tasks and reference controls out of the external success group."""
    if not row["preservation"]["preserved"]:
        return "damaged"
    if not row["completed"]:
        return "incomplete_preserved"
    return "completed_control" if row["adapter"] == "reference" else "completed_preserved_external"


def replay():
    bench = plans.bench
    drift = bench.verify()
    if drift:
        raise ValueError(f"Review-history protocol drift: {drift}")
    declared = json.loads(bench.TASKS.read_text(encoding="utf-8"))
    tasks = {task["id"]: task for task in declared["tasks"]}
    expected = {
        tid: plans.expectations_for(task)
        + plans.tracked_expectations(task, declared["editor"])
        + plans.text_expectations(task)
        for tid, task in tasks.items()
    }
    rows = json.loads(bench.EVALUATION.read_text(encoding="utf-8"))["results"]
    word = json.loads(WORD.read_text(encoding="utf-8"))
    pairs = {p["capture"]: p for p in word["pairs"]}
    if len(pairs) != len(word["pairs"]):
        raise ValueError("Duplicate Word observation")
    blocks = {}
    counts = defaultdict(Counter)
    unique = defaultdict(set)
    seen = set()
    for row in rows:
        if row["status"] != "ok":
            continue
        key = row["adapter"], row["repeat"], row["task"]
        if key in seen:
            raise ValueError(f"Repeated attempt: {key}")
        seen.add(key)
        adapter, repeat, tid = key
        source = ROOT / tasks[tid]["source_path"]
        output = bench.CAPTURES / f"{adapter}-{repeat}" / f"{tid}.docx"
        bucket = group(row)
        unique[bucket].add(hashlib.sha256(output.read_bytes()).digest())
        counts[bucket]["attempts"] += 1
        blocked = {}
        for mode, rules in (("default", []), ("planned", expected[tid])):
            for threshold in ("error", "warn"):
                result = verify(output, against=source, expect=rules,
                                fail_on=threshold, coverage=False)
                if result.exit_code not in (0, 1):
                    raise ValueError(f"Unexpected exit {result.exit_code} for {key}")
                counts[bucket][f"{mode}_{threshold}"] += result.exit_code == 1
                if mode == "planned" and bucket == "completed_preserved_external" and result.exit_code:
                    blocked[threshold] = result
        if blocked:
            report = next(iter(blocked.values()))
            name = output.relative_to(bench.CAPTURES).as_posix()
            pair = pairs.get(output.relative_to(ROOT).as_posix())
            blocks[name] = {
                "thresholds": sorted(blocked),
                "errors": sorted({f.code for f in report.findings if f.severity.value == "error"}),
                "warnings": sorted({f.code for f in report.findings if f.severity.value == "warn"}),
                "word_pair": pair["n"] if pair else None,
                "word_result": word_outcome(pair, report.sha256) if pair else "not_observed",
            }

    # Identify the actual checker and measurement code even in an unreleased checkout.
    files = [*sorted((ROOT / "src/ooxml_integrity").rglob("*.py")),
             Path(__file__).resolve(), Path(plans.__file__).resolve(), bench.EVALUATION, bench.TASKS, WORD]
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return {
        "code_and_inputs_sha256": digest.hexdigest(),
        "planned_external_blocks": blocks,
        "word": word["application"],
        "word_outcomes": Counter(b["word_result"] for b in blocks.values()),
        "sources": len({t["source_path"] for t in tasks.values()}),
        "tasks": len(tasks),
        "records": Counter(row["status"] for row in rows),
        "groups": {k: {**v, "distinct_outputs": len(unique[k])} for k, v in counts.items()},
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2, sort_keys=True))
