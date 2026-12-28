"""Count FID014 warnings where nothing is lost and where a paragraph is gone.

    python evidence/docx-lost-paragraphs/measure.py [--real DIR] [--corpora DIR] > results.json

PROTOCOL.md says what each count may be. --real holds the files of
evidence/real-documents/sources.json, --corpora the public documents.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import importlib.util
import io
import json
import multiprocessing
from pathlib import Path
import platform
import sys
import time
import warnings
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from ooxml_integrity import __version__, compare, verify  # noqa: E402

spec = importlib.util.spec_from_file_location("real_documents", ROOT / "evidence/real-documents/measure.py")
assert spec and spec.loader
real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)
W = real.W


def outcome(findings) -> dict:
    """The lost paragraphs, and every other finding above INFO."""
    loud = [f for f in findings if f.severity.value != "info"]
    return {"lost": [f.extra["before"][:80] for f in loud if f.code == "FID014"],
            "other": sorted({f"{f.code} {f.severity.value}" for f in loud if f.code != "FID014"})}


# --- the agent's edits ---------------------------------------------------------------

def document(paragraphs: list[str]) -> bytes:
    doc = real.Doc((ROOT / "corpus/base.docx").read_bytes())
    section = doc.body.findall(W + "sectPr")[-1]
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{escape(p)}</w:t></w:r></w:p>' for p in paragraphs)
    new = real.etree.fromstring(f'<w:body xmlns:w="{real.NS}">{body}</w:body>')
    for old in list(doc.body):
        doc.body.remove(old)
    doc.body.extend([*new, section])
    return doc.save()


def examples() -> dict:
    items = json.loads((HERE / "edits.json").read_text(encoding="utf-8"))
    rows, kinds = [], defaultdict(Counter)
    for n, item in enumerate(items):
        before = [p for i in items[:n] for p in i["source"]]
        after = [p for i in items[n + 1:] for p in i["source"]]
        found = outcome(compare(document(before + item["source"] + after), document(before + item["edited"] + after)))
        alone = outcome(compare(document(item["source"]), document(item["edited"])))
        gone = [item["source"][i][:80] for i in item["lost"]]
        rows.append({"id": item["id"], "kind": item["kind"], "gone": gone, "warned": found["lost"],
                     "other": found["other"], "alone": alone})
        kinds[item["kind"]].update({"edits": 1, "with a warning": bool(found["lost"]),
                                    "names what is gone": bool(set(gone) & set(found["lost"])),
                                    "names something that is not gone": bool(set(found["lost"]) - set(gone)),
                                    "alone: FID014 warning": bool(alone["lost"]),
                                    "alone: FID003": any("FID003" in o for o in alone["other"])})
    return {"kinds": {k: dict(v) for k, v in kinds.items()}, "edits": rows}


# --- saved outputs of earlier records -----------------------------------------------

def saved() -> dict:
    from research import review_history_expectations as plans
    from research import review_history_thresholds as thresholds
    from research.anonymize_eval import pairs
    bench = plans.bench
    declared = json.loads(bench.TASKS.read_text(encoding="utf-8"))
    expected = {t["id"]: plans.expectations_for(t) + plans.tracked_expectations(t, declared["editor"])
                + plans.text_expectations(t) for t in declared["tasks"]}
    groups = {f"{r['adapter']}-{r['repeat']}/{r['task']}": thresholds.group(r)
              for r in json.loads(bench.EVALUATION.read_text(encoding="utf-8"))["results"] if r["status"] == "ok"}
    beta = json.loads((ROOT / "evidence/docx-beta/manifest.json").read_text(encoding="utf-8"))["pairs"]
    clean = {p["id"] for p in beta if p["class"] == "clean"}
    counts, named = defaultdict(Counter), []
    for group, ident, source, edited in pairs():
        if group == "review-history benchmark":
            group, runs = f"benchmark: {groups[ident]}", {"undeclared": [], "declared": expected[ident.split("/")[1]]}
        else:
            if group == "producer corpus":
                group += ": clean" if ident in clean else ": seeded defect"
            runs = {"undeclared": []}
        counts[group]["pairs"] += 1
        for mode, rules in runs.items():
            found = outcome(verify(edited, against=source, expect=rules, fail_on="warn", coverage=False).findings)
            counts[group][f"{mode}: with a warning"] += bool(found["lost"])
            newly = bool(found["lost"]) and not found["other"]
            counts[group][f"{mode}: newly stopped by --fail-on warn"] += newly
            if found["lost"]:
                named.append({"group": group, "id": ident, "mode": mode, "newly": newly, **found})
    return {"groups": {k: dict(v) for k, v in sorted(counts.items())}, "with a warning": named}


# --- documents that are not committed ------------------------------------------------

def real_documents(directory: Path) -> dict:
    out = {}
    for path in sorted(p for p in directory.iterdir() if p.suffix.lower() in (".docx", ".dotx")):
        data, row = path.read_bytes(), {}
        for group, cases in (("requested", real.REQUESTED), ("clause", {"dropped": real.clause_dropped})):
            for name, make in cases.items():
                try:
                    edited = make(real.Doc(data))
                except ValueError:  # python-docx refuses a template
                    continue
                if edited is not None:
                    started = time.process_time()
                    row[f"{group}: {name}"] = outcome(compare(data, edited))
                    row["seconds"] = round(max(row.get("seconds", 0), time.process_time() - started), 2)
        out[path.name] = row
    return out


def public(path: str) -> dict:
    warnings.simplefilter("ignore")
    from docx import Document
    try:
        data = Path(path).read_bytes()
        doc = real.Doc(data)
        compare(data, data)
    except Exception as e:
        return {"skipped": type(e).__name__}
    row: dict = {}
    try:
        out = io.BytesIO()
        Document(io.BytesIO(data)).save(out)
        row["saved"] = outcome(compare(data, out.getvalue()))
    except Exception as e:
        row["not saved"] = type(e).__name__
    texts = [" ".join(real.text(p).split()) for p in doc.root.iter(W + "p")]
    p = real.third([p for p in real.plain(doc, 40)
                    if sum(" ".join(real.text(p).split()) in t for t in texts) == 1])
    if p is not None:
        gone = " ".join(real.text(p).split())
        p.getparent().remove(p)
        found = outcome(compare(data, doc.save()))
        # A tab between runs reads as a space there and as nothing here.
        row["dropped"] = {**found, "right one": len(found["lost"]) == 1
                          and gone.replace(" ", "").startswith(found["lost"][0].replace(" ", "")[:60])}
    return row


def public_documents(directory: Path) -> dict:
    paths = sorted(str(p) for p in directory.rglob("*.docx"))
    with multiprocessing.Pool(3) as pool:
        rows = dict(zip(paths, pool.imap(public, paths, chunksize=8)))
    made = {p: r["dropped"] for p, r in rows.items() if "dropped" in r}

    def told(r):
        return bool(r["lost"]) or any("FID003" in o for o in r["other"])
    return {"documents": len(rows), "not compared": sum("skipped" in r for r in rows.values()),
            "saved by python-docx": sum("saved" in r for r in rows.values()),
            "saved by python-docx: FID014 warning": [Path(p).name for p, r in rows.items() if r.get("saved", {}).get("lost")],
            "paragraph dropped": len(made), "reported": sum(map(told, made.values())),
            "reported by FID014, the right one": sum(r["right one"] for r in made.values()),
            "reported by FID003": sum(any("FID003" in o for o in r["other"]) for r in made.values()),
            "not reported": [Path(p).name for p, r in made.items() if not told(r)]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--real", type=Path)
    parser.add_argument("--corpora", type=Path)
    args = parser.parse_args()
    warnings.simplefilter("ignore")
    out: dict = {"checker": __version__, "python": platform.python_version()}
    if (HERE / "edits.json").exists():
        out["examples"] = examples()
    out["saved outputs"] = saved()
    if args.real:
        out["real documents"] = real_documents(args.real)
    if args.corpora:
        out["public documents"] = public_documents(args.corpora.expanduser())
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
