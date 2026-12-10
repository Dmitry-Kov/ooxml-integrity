"""Build and score labelled note-reference pairs, or survey preserved DOCX tool outputs."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import subprocess
import sys
import tarfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

from lxml import etree

import ooxml_integrity
from ooxml_integrity.archive import read_package
from ooxml_integrity.xmlutil import fromstring

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research import build_docx_evidence as beta  # noqa: E402
from research import docx_benchmark as b  # noqa: E402
from research import revision_evidence as rev  # noqa: E402

EVIDENCE = ROOT / "evidence/docx-note-references"
MANIFEST = EVIDENCE / "manifest.json"
BASE = ROOT / "evidence/review-history-benchmark/sources/review-a.docx"
KINDS = ("footnote", "endnote")
W = rev.W
MAIN = "word/document.xml"
RELS = "word/_rels/document.xml.rels"
TYPES = "[Content_Types].xml"
REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
REF_IDS = {"padded-id-control": "+01", "missing-id": None,
           "non-decimal-id": "x", "nbsp-id": "\u00a01"}


def _labels(kind):
    """Declare the actionable multiset from the source XML and the documented rules."""
    prefix, body = ("FTN", "FID005") if kind == "footnote" else ("END", "FID006")
    dangling, orphan, invalid = (prefix + suffix for suffix in ("001", "002", "003"))
    # Each entry denotes one occurrence. Only the partial loss of rStyle is a warning.
    ref_lost = (("FID001", "error"), ("FID001", "warn"))
    lost_run = ("The only reference of this kind is gone (FID001 error). Its run also carried "
                "one of the five main-document character style references (FID001 warn).")
    invalid_id = ((dangling, "error"), (orphan, "error"))
    invalid_id_reason = (f"The reference has no matching decimal ID ({dangling}), leaving "
                         f"ordinary definition 1 unreferenced ({orphan}). The reference "
                         "element and the note body both remain.")
    unresolved = ((invalid, "error"), ("FID000", "error"))
    unresolved_reason = (f"The related {kind} part cannot be resolved as required ({invalid}). "
                         "Source comparison cannot read the requested note story (FID000).")
    return {
        "control": ("Byte-identical copy of the source.", (),
                    "The sole reference reaches definition 1 and the source bytes are unchanged."),
        "renamed-part-control": (f"Move the part to notes/{kind}-annotations.xml and update its "
                                 "relationship target and content type override.", (),
                                 "The internal relationship resolves to the same note XML under its "
                                 "new name. Reference, definition and body are preserved."),
        "padded-id-control": ("Set the reference ID to +01.", (),
                              "Decimal +01 denotes definition 1. The reference count and note text are preserved."),
        "lost-reference": ("Remove the reference run.", ((orphan, "error"),) + ref_lost,
                           f"Ordinary definition 1 remains without its reference ({orphan}). " + lost_run),
        "lost-definition": ("Remove ordinary definition 1.", ((dangling, "error"), (body, "error")),
                            f"The reference has no definition ({dangling}). The sole nonempty "
                            f"source {kind} body has disappeared ({body})."),
        "duplicate-unreferenced": ("Remove the reference run and copy ordinary definition 1.",
                                   ((orphan, "error"), (orphan, "error")) + ref_lost,
                                   f"Each of the two ordinary definitions with ID 1 lacks a "
                                   f"reference ({orphan} twice). The source body is retained. " + lost_run),
        "missing-id": ("Remove w:id from the reference.", invalid_id, invalid_id_reason),
        "non-decimal-id": ('Set the reference ID to "x".', invalid_id, invalid_id_reason),
        "nbsp-id": ("Prefix the reference ID 1 with U+00A0.", invalid_id,
                    "U+00A0 is outside the XML decimal whitespace set. " + invalid_id_reason),
        "relationship-duplicate": ("Add a second relationship of the same type with a fresh Id, "
                                   "a copied target and its own content type override.", unresolved,
                                   "Two distinct internal targets are declared. " + unresolved_reason),
        "relationship-external": ('Set TargetMode="External" on the note relationship.', unresolved,
                                  "A note relationship requires an internal target. " + unresolved_reason),
        "relationship-missing-target": ("Retarget the internal relationship to an absent part.",
                                        unresolved + (("REL002", "error"),),
                                        "The declared internal target is absent (REL002). " + unresolved_reason),
        "wrong-root": ("Replace the note part root tag with the other note kind's root.", unresolved,
                       "The target exists and its root has the wrong name. " + unresolved_reason),
        "relationship-removed": ("Remove the relationship, keeping the XML part and the reference.",
                                 ((dangling, "error"), ("FID000", "error")),
                                 f"The reference has no linked definition ({dangling}). Its presence "
                                 "without any relationship of the required type prevents comparison (FID000)."),
    }


def _check_source(parts):
    document = fromstring(parts[MAIN])
    if len(list(document.iter(W + "rStyle"))) != 5:
        raise ValueError("The labels require five character style references in the source main document")
    for kind in KINDS:
        ref, = document.iter(W + kind + "Reference")
        run = ref.getparent()
        style = run.find(f"{W}rPr/{W}rStyle")
        if (ref.get(W + "id") != "1" or run.tag != W + "r" or len(run) != 2
                or style is None or style.get(W + "val") != kind.capitalize() + "Reference"):
            raise ValueError(f"Source {kind} reference run changed")
        root = fromstring(parts[f"word/{kind}s.xml"])
        ordinary, = [n for n in root.findall(W + kind) if n.get(W + "type") in (None, "normal")]
        if (root.tag != W + kind + "s" or ordinary.get(W + "id") != "1"
                or not "".join(ordinary.itertext()).strip()):
            raise ValueError(f"Source {kind} definition changed")


def _change_relationship(parts, kind, mutation):
    part = f"word/{kind}s.xml"
    rels = fromstring(parts[RELS])
    rel, = [r for r in rels.findall(REL + "Relationship") if r.get("Type") == REL_TYPE + kind + "s"]
    if rel.get("Target") != kind + "s.xml" or rel.get("TargetMode", "Internal") != "Internal":
        raise ValueError(f"Unexpected source {kind} relationship")
    if mutation in ("renamed-part-control", "relationship-duplicate"):
        types = fromstring(parts[TYPES])
        override, = [o for o in types.findall(CT + "Override") if o.get("PartName") == "/" + part]
        if mutation == "renamed-part-control":
            new_part = f"notes/{kind}-annotations.xml"
            parts[new_part] = parts.pop(part)
        else:
            new_part = f"notes/{kind}-copy.xml"
            parts[new_part] = parts[part]
            rel = deepcopy(rel)
            new_id = "rIdNoteCopy"
            if any(r.get("Id") == new_id for r in rels):
                raise ValueError(f"Source already uses relationship Id {new_id}")
            rel.set("Id", new_id)
            rels.append(rel)
            override = deepcopy(override)
            types.append(override)
        rel.set("Target", "../" + new_part)
        override.set("PartName", "/" + new_part)
        parts[TYPES] = rev.xml(types)
    elif mutation == "relationship-external":
        rel.set("TargetMode", "External")
    elif mutation == "relationship-missing-target":
        rel.set("Target", f"../notes/missing-{kind}.xml")
    elif mutation == "relationship-removed":
        rels.remove(rel)
    else:
        raise ValueError(f"Unknown relationship mutation {mutation}")
    parts[RELS] = rev.xml(rels)


def _mutated(source, kind, mutation):
    parts = dict(source)
    if mutation.startswith("relationship-") or mutation == "renamed-part-control":
        _change_relationship(parts, kind, mutation)
        return parts
    if mutation in REF_IDS or mutation in ("lost-reference", "duplicate-unreferenced"):
        document = fromstring(parts[MAIN])
        ref, = document.iter(W + kind + "Reference")
        if mutation not in REF_IDS:
            run = ref.getparent()
            run.getparent().remove(run)
        elif mutation == "missing-id":
            del ref.attrib[W + "id"]
        else:
            ref.set(W + "id", REF_IDS[mutation])
        parts[MAIN] = rev.xml(document)
    if mutation in ("lost-definition", "duplicate-unreferenced", "wrong-root"):
        name = f"word/{kind}s.xml"
        root = fromstring(parts[name])
        note, = root.findall(f"{W}{kind}[@{W}id='1']")
        if mutation == "lost-definition":
            root.remove(note)
        elif mutation == "duplicate-unreferenced":
            root.append(deepcopy(note))
        else:
            root.tag = W + ("endnotes" if kind == "footnote" else "footnotes")
        parts[name] = rev.xml(root)
    return parts


def build(directory: Path = EVIDENCE) -> dict:
    """Write the source and outputs to a new location and return their manifest."""
    if any((directory / name).exists() for name in ("sources", "outputs", "manifest.json")):
        raise FileExistsError(f"Refusing to overwrite an existing note-reference dataset in {directory}")
    parts = read_package(BASE)
    _check_source(parts)
    (directory / "sources").mkdir(parents=True)
    (directory / "outputs").mkdir()
    source = directory / "sources" / BASE.name
    source.write_bytes(BASE.read_bytes())
    pairs = []
    for kind in KINDS:
        for mutation, (description, occurrences, rationale) in _labels(kind).items():
            pair_id = f"{kind}-{mutation}"
            output = directory / "outputs" / f"{pair_id}.docx"
            if mutation == "control":
                output.write_bytes(source.read_bytes())
            else:
                rev.write(_mutated(parts, kind, mutation), output)
            pairs.append({
                "id": pair_id, "source": source.stem, "kind": kind, "mutation": description,
                "output_path": f"outputs/{output.name}", "output_sha256": b.digest(output),
                "expected_findings": [
                    {"code": code, "severity": severity, "count": occurrences.count((code, severity))}
                    for code, severity in sorted(set(occurrences))
                ],
                "label_rationale": rationale,
            })
    return {
        "schema_version": 1,
        "construction": {"base": BASE.relative_to(ROOT).as_posix(), "base_sha256": b.digest(BASE),
                         "script": "research/note_reference_evidence.py"},
        "scoring": "Exact actionable (rule, severity, count) multiset of check() on the output "
                   "plus compare() against its source, recording a failed comparison as FID000.",
        "sources": [{"id": source.stem, "path": f"sources/{source.name}", "sha256": b.digest(source)}],
        "pairs": pairs,
    }


def checker_metadata(checker_ref=None):
    """Identify the imported code, including when a tagged source tree is on PYTHONPATH."""
    imported = Path(ooxml_integrity.__file__).resolve().parent
    hashes = {p.relative_to(imported).as_posix(): b.digest(p)
              for p in sorted(imported.rglob("*.py"))}
    result = {
        "checker_version": ooxml_integrity.__version__,
        "checker_source_sha256": b.tree_hash(imported),
        "checker_files_sha256": hashes,
        "python": platform.python_version(), "platform": platform.platform(),
        "lxml": list(etree.LXML_VERSION), "script_sha256": b.digest(__file__),
    }
    if checker_ref:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--verify", f"{checker_ref}^{{commit}}"], cwd=ROOT, text=True,
        ).strip()
        archive = subprocess.check_output(
            ["git", "archive", "--format=tar", f"{commit}:src/ooxml_integrity"], cwd=ROOT,
        )
        with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
            tagged = {m.name: hashlib.sha256(tree.extractfile(m).read()).hexdigest()
                      for m in tree.getmembers() if m.isfile() and m.name.endswith(".py")}
        if hashes != tagged:
            raise ValueError(f"Imported checker at {imported} differs from {checker_ref}")
        result.update(checker_ref=checker_ref, checker_commit=commit)
    return result


def evaluate(manifest_path=MANIFEST, *, checker_ref=None):
    """Score each output against its declared actionable multiset."""
    metadata = checker_metadata(checker_ref)
    manifest = json.loads(manifest_path.read_bytes())
    directory = manifest_path.parent
    if b.digest(BASE) != manifest["construction"]["base_sha256"]:
        raise ValueError(f"Original source drift: {BASE}")
    sources = {}
    for source in manifest["sources"]:
        path = directory / source["path"]
        if b.digest(path) != source["sha256"]:
            raise ValueError(f"Source drift: {path}")
        sources[source["id"]] = path

    totals = {"pairs": len(manifest["pairs"]), "tp": 0, "fp": 0, "fn": 0, "label_mismatches": 0}
    by_rule = {}
    cases = []
    for pair in manifest["pairs"]:
        path = directory / pair["output_path"]
        if b.digest(path) != pair["output_sha256"]:
            raise ValueError(f"Output drift: {path}")
        expected = beta._expected_counter(pair)
        findings = beta._actual_findings(sources[pair["source"]], path)
        actual = Counter((f.code, f.severity.value) for f in findings)
        for metric, counts in (("tp", expected & actual), ("fp", actual - expected),
                               ("fn", expected - actual)):
            totals[metric] += sum(counts.values())
            for (code, _severity), count in counts.items():
                rule = by_rule.setdefault(code, {"tp": 0, "fp": 0, "fn": 0})
                rule[metric] += count
        totals["label_mismatches"] += actual != expected
        cases.append({
            "id": pair["id"], "expected": pair["expected_findings"],
            "actual": [f.as_dict() for f in findings], "matches_label": actual == expected,
        })
    return {
        **metadata, "scope": "Synthetic footnote and endnote reference pairs",
        "manifest_sha256": b.digest(manifest_path), "totals": totals,
        "by_rule": by_rule, "cases": cases,
    }


# Ordinary definition and reference IDs verified directly in the captured XML.
# Each run of the setter produced the same three structural defects.
_CAPTURE_ORPHANS = {
    f"evidence/review-history-benchmark/captures/python-docx-setter-{run}/{task}.docx":
        (orphan_id, refs, definitions)
    for run in (1, 2)
    for task, orphan_id, refs, definitions in (
        ("K1-S1-plain", "1", ["2"], ["1", "2"]),
        ("K3-S1-plain", "2", ["1"], ["1", "2"]),
        ("K3-S2-plain", "1", [], ["1"]),
    )
}


def _capture_review(path, finding, parts, main, ref_ids):
    """Recheck the package evidence for each finding from the two setter runs."""
    if path not in _CAPTURE_ORPHANS or finding.code != "FTN002":
        raise ValueError(f"{path}: {finding.message} requires a new manual review")
    orphan_id, expected_refs, expected_defs = _CAPTURE_ORPHANS[path]
    rels = fromstring(parts[RELS])
    rel = [r for r in rels if r.get("Type") == REL_TYPE + "footnotes"]
    part = "word/footnotes.xml"
    root = fromstring(parts[part])
    definitions = [n.get(W + "id") for n in root.findall(W + "footnote")
                   if n.get(W + "type") in (None, "normal")]
    if not (main == "word/document.xml" and len(rel) == 1 and rel[0].get("Target") == "footnotes.xml"
            and rel[0].get("TargetMode", "Internal") == "Internal" and root.tag == W + "footnotes"
            and ref_ids == expected_refs and definitions == expected_defs
            and finding.part == part and f"id={orphan_id}" in finding.message.split()):
        raise ValueError(f"{path}: finding or XML differs from the reviewed evidence")
    return {
        "classification": "true_positive",
        "reason": (f"The linked footnotes part contains ordinary definition {orphan_id}. "
                   + (f"The only main-document footnote reference has ID {ref_ids[0]}."
                      if ref_ids else "The main document has no footnote reference.")),
        "xml_evidence": {"main_part": main, "relationship_id": rel[0].get("Id"), "target": part,
                         "ordinary_definition_ids": definitions, "primary_reference_ids": ref_ids},
    }


def capture_survey():
    """Inventory the preserved tool outputs by path and check each for note findings."""
    from ooxml_integrity.comments import main_part
    from ooxml_integrity.xmlutil import alternative_branch

    codes = {f"{prefix}00{n}": 0 for prefix in ("FTN", "END") for n in (1, 2, 3)}
    collections_scanned = []
    totals = Counter()
    findings = []
    for cohort in ("review-history-benchmark", "review-history-recheck"):
        folder = ROOT / "evidence" / cohort / "captures"
        inventory = hashlib.sha256()
        counts = dict(files=0, with_footnote_references=0, with_endnote_references=0, with_both=0,
                      footnote_references=0, endnote_references=0, findings=0)
        paths = sorted(folder.rglob("*.docx"), key=lambda p: p.relative_to(ROOT).as_posix())
        if not paths:
            raise ValueError(f"No capture DOCX files in {folder}")
        for path in paths:
            relative = path.relative_to(ROOT).as_posix()
            digest = b.digest(path)
            inventory.update(f"{relative}\t{digest}\n".encode("utf-8"))
            parts = read_package(path)
            main = main_part(parts)
            document = fromstring(parts[main])
            reference_ids = {
                kind: [r.get(W + "id") for r in document.iter(W + kind + "Reference")
                       if not alternative_branch(r)]
                for kind in KINDS
            }
            counts["files"] += 1
            counts["with_both"] += int(all(reference_ids.values()))
            for kind, ids in reference_ids.items():
                counts[f"with_{kind}_references"] += bool(ids)
                counts[f"{kind}_references"] += len(ids)
            for finding in ooxml_integrity.check(path):
                if finding.code in codes:
                    review = _capture_review(relative, finding, parts, main, reference_ids["footnote"])
                    findings.append({"file": relative, "sha256": digest, **finding.as_dict(), **review})
                    counts["findings"] += 1
                    codes[finding.code] += 1
        collections_scanned.append({"directory": folder.relative_to(ROOT).as_posix(),
                                    **counts, "inventory_sha256": inventory.hexdigest()})
        totals.update(counts)
    return {
        "scope": "All preserved DOCX outputs in the two capture trees, one observation per path.",
        "method": ("Count primary main-document reference elements, including the first branch of "
                   "AlternateContent. Run check() on every output and retain FTN001–003 and END001–003. "
                   "Review each retained finding against its package XML."),
        "inventory_hash_method": "SHA-256 of sorted repository-relative paths, each followed by a tab, its file SHA-256 and LF in UTF-8.",
        "collections": collections_scanned,
        "totals": dict(totals),
        "by_code": codes,
        "findings": findings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="create a fresh labelled corpus")
    builder.add_argument("--directory", type=Path, default=EVIDENCE)
    evaluator = commands.add_parser("evaluate", help="score the imported checker against the labels")
    evaluator.add_argument("--manifest", type=Path, default=MANIFEST)
    captures = commands.add_parser("captures", help="inspect stored tool outputs without modifying them")
    for command in (evaluator, captures):
        command.add_argument("--output", type=Path, help="save a new receipt (refuses overwrite)")
        command.add_argument("--checker-ref", help="verify the imported checker against this git revision")
    args = parser.parse_args(argv)
    if args.command == "build":
        path = args.directory / "manifest.json"
        if path.exists():
            parser.error(f"{path} exists; use an empty directory to rebuild")
        manifest = build(args.directory)
        b.save_json(path, manifest)
        print(f"wrote {len(manifest['pairs'])} labelled pairs to {args.directory}")
        return 0
    if args.output and args.output.exists():
        parser.error(f"{args.output} already exists")
    if args.command == "evaluate":
        result = evaluate(args.manifest, checker_ref=args.checker_ref)
        print(json.dumps(result["totals"], sort_keys=True))
        status = int(result["totals"]["label_mismatches"] != 0)
    else:
        result = {**checker_metadata(args.checker_ref), **capture_survey()}
        status = 0
    if args.output:
        b.save_json(args.output, result)
    elif args.command == "captures":
        print(json.dumps(result, indent=2, sort_keys=True))
    return status


if __name__ == "__main__":
    sys.exit(main())
