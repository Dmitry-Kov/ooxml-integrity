"""Measure the severity of reworded and emptied headers, footers and notes.

    python evidence/docx-story-rewording/measure.py [--corpora DIR] > NEW_PATH.json

Prints JSON. Replays the review-history captures and the labelled corpus with
this checkout's checker, then, with --corpora, edits one word of a header,
footer or note in every public DOCX and, separately, removes all of its text.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from ooxml_integrity import __version__, compare, verify  # noqa: E402
from ooxml_integrity.archive import DEFAULT_ARCHIVE_LIMITS  # noqa: E402
from ooxml_integrity.fidelity import W, _effective_story_references, _snapshot  # noqa: E402
from ooxml_integrity.package import LoadedPackage  # noqa: E402
from ooxml_integrity.xmlutil import alternative_branch, fromstring  # noqa: E402
from research import build_docx_evidence as beta  # noqa: E402
from research import review_history_thresholds as thresholds  # noqa: E402

CODES = ("FID005", "FID006", "FID007")
REVISIONS = {W + tag for tag in ("ins", "del", "moveFrom", "moveTo")}


def benchmark():
    """Exit codes per group, and why the default gate stops completed edits."""
    replay = thresholds.replay()
    bench = thresholds.plans.bench
    tasks = {t["id"]: t for t in json.loads(bench.TASKS.read_text(encoding="utf-8"))["tasks"]}
    blocks, reworded = Counter(), defaultdict(Counter)
    for row in json.loads(bench.EVALUATION.read_text(encoding="utf-8"))["results"]:
        if row["status"] != "ok":
            continue
        output = bench.CAPTURES / f"{row['adapter']}-{row['repeat']}" / f"{row['task']}.docx"
        report = verify(output, against=ROOT / tasks[row["task"]]["source_path"],
                        fail_on="error", coverage=False)
        group = thresholds.group(row)
        errors = sorted({f.code for f in report.findings if f.severity.value == "error"})
        if report.exit_code and group == "completed_preserved_external":
            blocks["+".join(errors)] += 1
        for code, level in {(f.code, f.severity.value) for f in report.findings if f.code in CODES}:
            reworded[group][f"{code} {level}"] += 1
    return {"groups": replay["groups"], "sha256": replay["code_and_inputs_sha256"],
            "completed_external_blocked_by_default": dict(sorted(blocks.items())),
            "story_and_note_findings": {k: dict(sorted(v.items())) for k, v in sorted(reworded.items())}}


def labelled():
    metrics = beta.evaluate()
    return {k: metrics[k] for k in ("pairs", "error_level", "pair_failures", "severity_changes")}


def _texts(root):
    """Text elements outside revisions and fallback copies that hold a word."""
    return [t for t in root.iter(W + "t")
            if re.search(r"\w", t.text or "") and not alternative_branch(t)
            and not REVISIONS & {a.tag for a in t.iterancestors()}]


def _written(data: bytes, part: str, root) -> bytes:
    out = io.BytesIO()
    with ZipFile(io.BytesIO(data)) as source, ZipFile(out, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info.filename, etree.tostring(root) if info.filename == part
                            else source.read(info))
    return out.getvalue()


def _targets(data: bytes):
    """(kind, part, index of the edited item) for one story and one note of a document."""
    package = LoadedPackage.open(data)
    snapshot = _snapshot(package, DEFAULT_ARCHIVE_LIMITS)
    stories = _effective_story_references(package.parts, package.split_tree(package.main)[0],
                                          main=package.main, names=set(package.names))
    for kind, _, part in stories:
        if _texts(fromstring(package.parts[part])):
            yield "header or footer", part, None
            break
    for conventional, tag in (("word/footnotes.xml", "footnote"), ("word/endnotes.xml", "endnote")):
        part = snapshot.body_locations.get(conventional, conventional)
        if part not in package.parts:
            continue
        for index, note in enumerate(fromstring(package.parts[part]).iter(W + tag)):
            if note.get(W + "type") in (None, "normal") and _texts(note):
                yield "note", part, (tag, index)
                break


def public(root: Path):
    paths = sorted(p for p in root.rglob("*") if p.suffix.lower() == ".docx" and p.is_file())
    seen, counts, skipped = set(), defaultdict(Counter), Counter()
    for path in paths:
        data = path.read_bytes()
        digest = hashlib.sha256(data).digest()
        if digest in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(digest)
        try:
            unchanged = compare(data, data)
            targets = list(_targets(data))
        except Exception:
            skipped["not comparable"] += 1
            continue
        counts["unchanged file"]["files"] += 1
        counts["unchanged file"]["flagged"] += any(f.code in CODES for f in unchanged)
        for kind, part, item in targets:
            for edit in ("one word replaced", "all text removed"):
                tree = fromstring(LoadedPackage.open(data).parts[part])
                scope = tree if item is None else list(tree.iter(W + item[0]))[item[1]]
                if edit == "one word replaced":
                    node = _texts(scope)[-1]
                    *_, last = re.finditer(r"\w+", node.text)
                    node.text = node.text[:last.start()] + "REWORDED" + node.text[last.end():]
                else:
                    for node in scope.iter(W + "t"):
                        node.text = ""
                found = [f for f in compare(data, _written(data, part, tree))
                         if f.code in CODES and f.extra.get("branch") != "fallback"]
                levels = {f.severity.value for f in found}
                # The checker's reading of the text: a word split over several
                # runs is one word, and a fallback copy adds none.
                words = max((len(re.findall(r"\w+", f.extra["body"])) for f in found), default=0)
                size = "1 word" if words == 1 else "2 or more words"
                worst = next((s for s in ("error", "warn") if s in levels), "none")
                counts[f"{kind}, {size}: {edit}"][worst] += 1
    return {"docx_files": len(paths), "skipped": dict(skipped),
            "edits": {k: dict(sorted(v.items())) for k, v in sorted(counts.items())}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpora", type=Path,
                        help="checkout made by research/realworld_scan.py fetch")
    args = parser.parse_args()
    result = {"environment": {"checker": f"{__version__} development checkout",
                              "python": platform.python_version(), "lxml": etree.__version__},
              "review_history": benchmark(), "labelled_corpus": labelled()}
    if args.corpora:
        result["public_corpora"] = public(args.corpora)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
