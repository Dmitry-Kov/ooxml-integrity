"""Run one pinned Redlines API or Docxodus CLI in a new directory."""

from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys
import warnings
from zipfile import ZIP_DEFLATED, ZipFile

from ooxml_integrity.archive import read_package

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
INPUTS = ROOT / "examples/docx-redlines-320/inputs"
SOURCES = ROOT / "evidence/review-history-benchmark/sources"
CONTRACTS = {
    "base": ROOT / "corpus/base.docx",
    "word": SOURCES / "word-review.docx",
    "clean": SOURCES / "review-base.docx",
}
DOCUMENT = "word/document.xml"
EDITOR = "Benchmark Editor"
TERM = ("Effective Date", "Commencement Date")
PRESERVE = {"preserve_input_revisions": True}


def replace(source, dest, old, new, part=DOCUMENT, occurrences=1):
    parts = read_package(source)
    if parts[part].count(old.encode()) != occurrences:
        raise ValueError(f"Unexpected match count for {old!r} in {part}")
    parts[part] = parts[part].replace(old.encode(), new.encode(), 1)
    with ZipFile(dest, "w", ZIP_DEFLATED) as package:
        for name, data in parts.items():
            package.writestr(name, data)
    return dest


def resave(source, dest, edit):
    from docx import Document

    document = Document(source)
    if edit:
        old, new = edit
        (run,) = [r for p in document.paragraphs for r in p.runs if old in r.text]
        run.text = run.text.replace(old, new)
    document.save(dest)
    archived = INPUTS / dest.name
    if archived.exists() and read_package(archived) != read_package(dest):
        raise ValueError(f"python-docx did not reproduce {dest.name}")
    return dest


def cases(directory, legacy):
    """Keep the stock call separate from an explicit preservation request."""
    for name, left in CONTRACTS.items():
        for action, edit in (("same", None), ("resave", None), ("body", TERM)):
            key = f"{name}-{action}"
            right = directory / (key + ".docx")
            if action == "same":
                right.write_bytes(left.read_bytes())
            else:
                resave(left, right, edit)
            yield key + "-default", left, right, {}
            if not legacy:
                yield key, left, right, PRESERVE
        if not legacy and name != "clean":
            key = name + "-direct"
            yield key, left, replace(left, directory / (key + ".docx"), *TERM), PRESERVE
    if legacy:
        return

    word = CONTRACTS["word"]
    local = resave(
        word, directory / "word-local.docx", ("Fees are payable", "Fees become payable")
    )
    yield "word-local", word, local, PRESERVE
    yield "word-local-default", word, local, {}
    yield (
        "word-detect",
        word,
        INPUTS / "word-body.docx",
        dict(PRESERVE, detect_moves=True),
    )
    yield (
        "base-no-format",
        CONTRACTS["base"],
        INPUTS / "base-body.docx",
        dict(PRESERVE, detect_format_changes=False),
    )
    for name, replacement in {
        "heading": ("3. Reporting", "3. Reporting!"),
        "preceding": ("Maintain professional", "Maintain valid professional"),
        "move-target": (
            "information security policy.",
            "data retention policy.",
            DOCUMENT,
            2,
        ),
        "header": ("Draft ", "Revision ", "word/header1.xml"),
        "endnote": ("public register", "official register", "word/endnotes.xml"),
        "footnote": (
            "Business days exclude",
            "Working days exclude",
            "word/footnotes.xml",
        ),
        "footer": ("Confidential", "Private", "word/footer1.xml"),
        "author": (
            'w:id="10" w:author="Reviewer A"',
            'w:id="10" w:author="Reviewer C"',
        ),
        "renumber": (
            'w:id="10" w:author="Reviewer A"',
            'w:id="999" w:author="Reviewer A"',
        ),
        "deleted-text": (">thirty</w:delText>", ">seven</w:delText>"),
        "added-space": (
            "<w:t>forty-five</w:t>",
            '<w:t xml:space="preserve">forty-five </w:t>',
        ),
    }.items():
        right = replace(word, directory / (name + ".docx"), *replacement)
        yield name, word, right, PRESERVE

    for kind in ("ins", "del"):
        for a in ("lf", "compact"):
            left = INPUTS / f"{kind}-{a}.docx"
            for b in ("lf", "compact"):
                right = INPUTS / f"{kind}-{b}.docx"
                key = f"{kind}-{a}-{b}"
                copy = directory / (key + ".docx")
                copy.write_bytes(right.read_bytes())
                yield key, left, copy, PRESERVE
                edited = replace(right, directory / (key + "-edit.docx"), *TERM)
                yield key + "-edit", left, edited, PRESERVE
    for source, case in (
        ("move", "move-edit"),
        ("move-spacer", "move-spacer-edit"),
        ("pay", "pay-comment"),
    ):
        yield case, INPUTS / (source + ".docx"), INPUTS / (case + ".docx"), PRESERVE


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(out, cli):
    out = out.resolve()
    out.mkdir()
    directory = out / "inputs"
    directory.mkdir()
    engines = json.loads((HERE / "engines.json").read_text(encoding="utf-8"))
    legacy = False
    if cli:
        cli = cli.resolve()
        checksum = digest(cli)
        matches = [
            key for key, files in engines.items() if files.get("cli") == checksum
        ]
        if len(matches) != 1:
            raise ValueError("Expected a pinned Docxodus macOS arm64 executable")
        name = matches[0]
    else:
        from python_redlines import DocxodusEngine

        release = version("python-redlines")
        if release != version("python-redlines-docxodus"):
            raise ValueError("Use matching API and engine distributions")
        name = "api-" + release
        legacy = release in ("3.0.0", "3.1.1")
        engine = DocxodusEngine(target_path=str(out / "engine"))
        binary = Path(engine.extracted_binaries_path)
        for entry, wanted in engines[name].items():
            if digest(binary if entry == "host" else binary.parent / entry) != wanted:
                raise ValueError(f"Unexpected engine file for {name} / {entry}")
    record = {
        "engine": name,
        "python": sys.version.split()[0],
        "packages": {p: version(p) for p in ("lxml", "python-docx", "ooxml-integrity")},
        "cases": {},
    }
    if legacy:
        try:
            engine.run_redline(
                EDITOR, CONTRACTS["base"], INPUTS / "base-body.docx", **PRESERVE
            )
        except ValueError as exc:
            if not str(exc).startswith(
                "Unknown comparison setting(s): preserve_input_revisions"
            ):
                raise
            record["keyword"] = str(exc)
        else:
            raise ValueError("Unexpected keyword support")
    for key, left, right, flags in cases(directory, legacy):
        target = out / (key + ".docx")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            if cli:
                cmd = [
                    cli,
                    left,
                    right,
                    target,
                    f"--author={EDITOR}",
                    "--date-time=2026-12-12T19:00:00Z",
                ]
                for flag, enabled in flags.items():
                    cmd.append(("--" if enabled else "--no-") + flag.replace("_", "-"))
                err = subprocess.run(
                    cmd, capture_output=True, text=True, check=True, timeout=60
                ).stderr
            else:
                data, _, err = engine.run_redline(EDITOR, left, right, **flags)
                target.write_bytes(data)
        record["cases"][key] = {
            "flags": flags,
            "warnings": [[w.category.__name__, str(w.message)] for w in caught],
            "stderr": (err or "")
            .replace(str(left), "original")
            .replace(str(right), "modified")
            .strip(),
        }
    (out / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(name, len(record["cases"]), "outputs in", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New output directory")
    parser.add_argument(
        "--cli", type=Path, help="Pinned standalone executable instead of the API"
    )
    options = parser.parse_args()
    run(options.out, options.cli)
