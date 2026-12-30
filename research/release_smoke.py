"""Exercise the installed distribution, not an editable checkout.

Run with a fresh wheel/sdist installation's Python from this source checkout:
    python research/release_smoke.py --version 0.17.0
These CLI checks run without Office, network access or font files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from importlib import metadata
from importlib.util import find_spec
from pathlib import Path
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    import ooxml_integrity

    root = Path(__file__).resolve().parents[1]
    installed = Path(ooxml_integrity.__file__).resolve()
    assert not installed.is_relative_to(root / "src"), "must test an installed distribution"
    assert ooxml_integrity.__version__ == metadata.version("ooxml-integrity") == args.version

    def source_hashes(directory):
        return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in directory.rglob("*.py")}

    assert source_hashes(installed.parent) == source_hashes(root / "src/ooxml_integrity"), (
        "installed Python sources differ from this release checkout"
    )
    # Type checkers read the package's annotations only with the PEP 561 marker.
    assert (installed.parent / "py.typed").is_file(), "py.typed is not installed"
    source = root / "corpus/base.docx"
    edited = root / "runs/t4_fast_fee/agreement.docx"

    def cli(*values, code=0):
        result = subprocess.run([sys.executable, "-m", "ooxml_integrity", *map(str, values)],
                                capture_output=True, text=True, cwd=root)
        assert result.returncode == code, (values, result.returncode, result.stdout, result.stderr)
        return result

    assert args.version in cli("--version").stdout
    console = Path(sysconfig.get_path("scripts")) / ("ooxml-integrity.exe" if os.name == "nt" else "ooxml-integrity")
    result = subprocess.run([str(console), "--version"], capture_output=True, text=True)
    assert result.returncode == 0 and args.version in result.stdout
    cli("check", source, "--no-config", "--fail-on", "info")
    cli("check", source, "--no-config", "--fail-on", "not-a-severity", code=2)
    report = json.loads(cli("check", edited, "--against", source, "--no-config",
                            "--json", "--coverage", code=1).stdout)
    assert report["version"] == args.version
    assert {"CMT005", "FID001"} <= {f["code"] for f in report["files"][0]["findings"]}
    assert report["files"][0]["coverage"]["schema_version"] == 1

    # Previously missed seeded defects must also fail from the built package.
    # Read static fixtures only: research imports can add checkout/src to sys.path.
    revisions = root / "evidence/docx-revisions"
    for output, original, rule, coverage_id in (
        ("replace-unrelated-insertion", "basic", "FID009", "docx.fidelity.revision-text"),
        ("unwrap-note-insertion", "notes", "FID010", "docx.fidelity.note-revisions"),
    ):
        result = json.loads(cli("check", revisions / f"outputs/{output}.docx", "--against",
                                revisions / f"sources/{original}.docx", "--no-config",
                                "--json", "--coverage", code=1).stdout)["files"][0]
        assert rule in {f["code"] for f in result["findings"]}
        coverage = {item["id"]: item for item in result["coverage"]["items"]}
        assert coverage[coverage_id]["status"] == "checked"
        assert coverage[coverage_id]["count"] > 0

    with tempfile.TemporaryDirectory(prefix="ooxml-release-") as folder:
        work = Path(folder)
        # Synthetic public inputs: exercise the 0.4.3 correction in the actual
        # installation, including a third occurrence that must remain an error.
        for kind, text_tag in (("ins", "t"), ("del", "delText")):
            attrs = 'w:id="9" w:author="Reviewer" w:date="2026-09-20T12:00:00Z"'
            content = (f'<w:{kind} {attrs}><w:r><w:{text_tag}>Tracked paragraph.'
                       f'</w:{text_tag}></w:r></w:{kind}>')
            paragraph = (f'<w:p><w:pPr><w:rPr><w:{kind} {attrs}/></w:rPr></w:pPr>'
                         f'{content}</w:p>')
            for duplicate in (False, True):
                sample = work / f"paragraph-{kind}-{duplicate}.docx"
                with ZipFile(sample, "w") as z:
                    z.writestr("[Content_Types].xml", '''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
                      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
                      <Default Extension="xml" ContentType="application/xml"/>
                      <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
                    </Types>''')
                    z.writestr("_rels/.rels", '''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
                    </Relationships>''')
                    extra = f"<w:p>{content}</w:p>" if duplicate else ""
                    z.writestr("word/document.xml",
                               '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                               f'<w:body>{paragraph}{extra}</w:body></w:document>')
                found = json.loads(cli("check", sample, "--no-config", "--json",
                                       code=int(duplicate)).stdout)["files"][0]["findings"]
                assert [f["code"] for f in found] == (["REV001"] if duplicate else [])

        # 0.4.4 corrections, on variants of the reference document.
        with ZipFile(source) as z:
            base = {name: z.read(name) for name in z.namelist()}

        def variant(name, parts):
            path = work / name
            with ZipFile(path, "w") as z:
                for part, data in parts.items():
                    z.writestr(part, data)
            return path

        def found(path, code=0):
            report = json.loads(cli("check", path, "--no-config", "--json", code=code).stdout)
            return [(f["code"], f["severity"]) for f in report["files"][0]["findings"]]

        # The main part is the officeDocument target, whatever its name.
        moved = dict(base)
        moved["word/document22.xml"] = moved.pop("word/document.xml")
        moved["word/_rels/document22.xml.rels"] = moved.pop("word/_rels/document.xml.rels")
        for part, old in (("_rels/.rels", b"word/document.xml"),
                          ("[Content_Types].xml", b"/word/document.xml")):
            assert moved[part].count(old) == 1
            moved[part] = moved[part].replace(old, old.replace(b"document", b"document22"))
        assert found(variant("moved.docx", moved)) == []
        # Since 0.16.0 "02" is list 2, also when its target stands in mc:AlternateContent.
        target = b'<w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>'
        assert base["word/numbering.xml"].count(target) == 1
        for number, codes in ((b"1", []), (b"99", ["NUM003", "NUM003"])):
            link = b'<w:abstractNumId w:val="' + number + b'"/>'
            second = (b'<w:num w:numId="02"><mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/'
                      b'markup-compatibility/2006" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
                      b'<mc:Choice Requires="w14">' + link + b"</mc:Choice><mc:Fallback>" + link
                      + b"</mc:Fallback></mc:AlternateContent></w:num>")
            aliased = variant("aliased-list.docx", {**base, "word/numbering.xml": base["word/numbering.xml"].replace(
                target, target + second)})
            assert [code for code, _ in found(aliased, code=int(bool(codes)))] == codes
        # A malformed part that nothing relates is a warning.
        assert found(variant("dump.docx", {**base, "word/dump.xml": b"not XML"})) == [
            ("XML001", "warn")]
        # Strict Open XML is reported as not checked.
        strict = {}
        for part, data in base.items():
            if part.endswith((".xml", ".rels")):
                data = data.replace(b"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                                    b"http://purl.oclc.org/ooxml/wordprocessingml/main")
                data = data.replace(b"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
                                    b"http://purl.oclc.org/ooxml/officeDocument/relationships")
            strict[part] = data
        assert found(variant("strict.docx", strict), code=1) == [("PKG009", "error")]
        # A comment anchored only in a header is not orphaned; losing that anchor is.
        stories = root / "evidence/docx-comment-stories"
        assert found(stories / "sources/header-anchor.docx") == []
        assert found(stories / "outputs/header-anchor-lost-anchor.docx", code=1) == [
            ("CMT005", "error")]

        # 0.4.5 corrections. An undefined w:next is INFO; an undefined w:basedOn stays WARN.
        clause = b'<w:name w:val="Clause Body"/><w:basedOn w:val="Normal"/>'
        assert base["word/styles.xml"].count(clause) == 1
        for element, severity in ((b'<w:next w:val="NoSuchStyle"/>', "info"),
                                  (b'<w:basedOn w:val="NoSuchStyle"/>', "warn")):
            styled = clause.replace(b'<w:basedOn w:val="Normal"/>', element)
            styles = base["word/styles.xml"].replace(clause, styled)
            assert found(variant(f"style-{severity}.docx", {**base, "word/styles.xml": styles})) == [
                ("STY002", severity)]
        # A part nested past the parser's depth limit says so instead of "not well-formed".
        deep = b"<a>" * 300 + b"</a>" * 300
        report = json.loads(cli("check", variant("deep.docx", {**base, "word/deep.xml": deep}),
                                "--no-config", "--json").stdout)
        [finding] = report["files"][0]["findings"]
        assert finding["code"] == "XML001" and "safe parser's limit" in finding["message"]
        # Text kept as a new tracked deletion is not a text-volume loss; untracked loss is.
        def minimal(name, body):
            return variant(name, {
                "[Content_Types].xml": '''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
                  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
                  <Default Extension="xml" ContentType="application/xml"/>
                  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
                </Types>''',
                "_rels/.rels": '''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
                  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
                </Relationships>''',
                "word/document.xml": (
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    f"<w:body><w:p>{body}</w:p></w:body></w:document>").encode(),
            })
        rev = 'w:author="Editor" w:date="2026-09-27T00:00:00Z"'
        short = minimal("short.docx", '<w:r><w:t xml:space="preserve">This is an initial document.</w:t></w:r>')
        tracked = minimal("tracked.docx", (
            '<w:r><w:t xml:space="preserve">This is an </w:t></w:r>'
            f'<w:del w:id="1" {rev}><w:r><w:delText>initial document</w:delText></w:r></w:del>'
            f'<w:ins w:id="2" {rev}><w:r><w:t>final contract</w:t></w:r></w:ins>'
            '<w:r><w:t>.</w:t></w:r>'))
        untracked = minimal("untracked.docx", '<w:r><w:t xml:space="preserve">This is an final contract.</w:t></w:r>')

        def compared(edited_path, code=0):
            report = json.loads(cli("check", edited_path, "--against", short, "--no-config",
                                    "--json", code=code).stdout)
            return [(f["code"], f["message"]) for f in report["files"][0]["findings"]]

        assert compared(short) == []
        # The first insertion and deletion each increase a construct count
        # from zero. Both are also reported by author, with one changed paragraph.
        changed = ("FID014", "document: paragraph 1 changed: "
                   "'This is an initial document.' -> 'This is an final contract.'")
        tracked_report = json.loads(cli("check", tracked, "--against", short, "--no-config",
                                        "--json").stdout)["files"][0]["findings"]
        assert [(f["code"], f["message"]) for f in tracked_report if f["code"] == "FID014"] == [changed]
        assert [f["extra"] for f in tracked_report if f["code"] == "FID002"] == [
            {"tag": "ins", "before": 0, "after": 1},
            {"tag": "del", "before": 0, "after": 1},
        ]
        summary = json.loads(cli("check", tracked, "--against", short, "--no-config",
                                 "--summary-only").stdout)
        assert summary == {
            "status": "pass", "file_count": 1, "fail_on": "error",
            "by_code": {"FID002": 2, "FID012": 2, "FID014": 1},
            "by_severity": {"error": 0, "warn": 0, "info": 5},
        }
        assert compared(untracked, code=1) == [
            changed,
            ("FID003", "text volume fell from 28 to 26 characters (7% of content lost)")]

        # 0.4.6: a tracked edit to note or header text is not a loss; untracked is.
        s2 = root / "evidence/review-history-benchmark/sources"
        report = json.loads(cli("check", s2 / "word-review.docx", "--against",
                                s2 / "review-base.docx", "--no-config", "--json").stdout)
        assert {f["code"] for f in report["files"][0]["findings"]} == {"FID002", "FID012", "FID014"}
        header_run = b"<w:r><w:t>Reference Agreement - Draft 7</w:t></w:r>"
        assert base["word/header1.xml"].count(header_run) == 1
        for name, run, code, expected in (
            ("header-tracked.docx",
             b'<w:r><w:t xml:space="preserve">Reference Agreement - Draft </w:t></w:r>'
             + f'<w:del w:id="901" {rev}><w:r><w:delText>7</w:delText></w:r></w:del>'
               f'<w:ins w:id="902" {rev}><w:r><w:t>8</w:t></w:r></w:ins>'.encode(), 0,
             [("FID012", "info", "header/default: 1 new tracked insertion by Editor"),
              ("FID012", "info", "header/default: 1 new tracked deletion by Editor")]),
            # Since 0.16.0 a rewording warns; losing the text is still an error.
            ("header-untracked.docx", b"<w:r><w:t>Reference Agreement - Draft 8</w:t></w:r>",
             0, [("FID007", "warn", None)]),
            ("header-emptied.docx", b"<w:r><w:t></w:t></w:r>",
             1, [("FID007", "error", None)]),
        ):
            header = base["word/header1.xml"].replace(header_run, run)
            path = variant(name, {**base, "word/header1.xml": header})
            report = json.loads(cli("check", path, "--against", source, "--no-config",
                                    "--json", code=code).stdout)
            assert [(f["code"], f["severity"], f["message"] if f["code"] == "FID012" else None)
                    for f in report["files"][0]["findings"] if f["code"] != "FID014"] == expected

        # Since 0.16.0 accepting other text in a pending deletion does not accept its loss.
        note_run = b" Measured across the reference corpus, Q2 2026."
        assert base["word/footnotes.xml"].count(note_run) == 1

        def deletion(name, text):
            deleted = (b'</w:t></w:r><w:del w:id="904" w:author="Amy" w:date="2026-10-01T13:00:00Z"><w:r><w:delText>'
                       + text + b"</w:delText></w:r></w:del><w:r><w:t>") if text else b""
            return variant(name, {**base, "word/footnotes.xml": base["word/footnotes.xml"].replace(
                note_run, note_run + deleted)})

        original, accepted = deletion("deletion.docx", b"1234"), work / "deletion-baseline.json"
        edited_note = deletion("deletion-edited.docx", b"9235")
        gate = ("check", edited_note, "--against", original, "--no-config", "--json")
        report = json.loads(cli(*gate, code=1).stdout)["files"][0]
        assert [(f["extra"]["revision"], f["extra"]["lost"]) for f in report["findings"]
                if f["code"] == "FID018"] == [("altered", 2)]
        cli(*gate, "--write-baseline", accepted)
        cli(*gate, "--baseline", accepted)
        deletion("deletion-edited.docx", b"")
        report = json.loads(cli(*gate, "--baseline", accepted, code=1).stdout)["files"][0]
        assert "FID018" in {f["code"] for f in report["findings"]}

        # 0.4.7: a tracked header edit next to a pending revision is not a loss.
        bench = root / "evidence/review-history-benchmark"
        report = json.loads(cli("check", bench / "captures/reference-1/K7h-S2-tracked.docx",
                                "--against", s2 / "word-review.docx", "--no-config",
                                "--json").stdout)
        assert "FID007" not in {f["code"] for f in report["files"][0]["findings"]}
        # 0.4.7 TXT002: a list label holding an escaped reference warns.
        assert base["word/numbering.xml"].count(b'w:val="&#8226;"') == 1
        escaped = base["word/numbering.xml"].replace(b'w:val="&#8226;"', b'w:val="&amp;#8226;"')
        assert found(variant("escaped-bullet.docx", {**base, "word/numbering.xml": escaped})) == [
            ("TXT002", "warn")]
        # Since 0.16.0 the source shows that the edit escaped it.
        report = json.loads(cli("check", variant("escaped-bullet.docx", {
            **base, "word/numbering.xml": escaped}), "--against", source, "--no-config",
            "--json", code=1).stdout)
        assert [(f["code"], f["severity"]) for f in report["files"][0]["findings"]] == [
            ("TXT002", "warn"), ("FID019", "error")]
        # A source nobody can read is no clean comparison, and "02" is list 2.
        for introduced in ((), ("--introduced",)):
            report = json.loads(cli("check", source, "--against", variant("broken-numbering.docx", {
                **base, "word/numbering.xml": b"<w:numbering"}), "--no-config", "--json", *introduced,
                code=1).stdout)
            assert [(f["code"], f["extra"]) for f in report["files"][0]["findings"]] == [
                ("FID000", {"surface": "docx.fidelity.list-markers"})]
        assert base["word/document.xml"].count(b'<w:numId w:val="2"/>') == 2
        padded = base["word/document.xml"].replace(b'<w:numId w:val="2"/>', b'<w:numId w:val="02"/>')
        report = json.loads(cli("check", variant("padded-escaped.docx", {
            **base, "word/document.xml": padded, "word/numbering.xml": escaped}), "--against", source,
            "--no-config", "--json", code=1).stdout)
        assert "FID019" in {f["code"] for f in report["files"][0]["findings"]}
        # The source defines both texts. What its items showed decides.
        level = (b'<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="%s"/></w:lvl>'
                 b'</w:abstractNum>\n<w:num w:numId="1">')
        end = level.partition(b"</w:lvl>")[2]
        assert escaped.count(end) == 1
        shown, unused = (variant(name, {**base, "word/numbering.xml": numbering.replace(end, level % text)})
                         for name, numbering, text in (
                             ("escaped-shown.docx", escaped, b"&#8226;"),
                             ("escaped-unused.docx", base["word/numbering.xml"], b"&amp;#8226;")))
        for before, after, codes in ((unused, shown, ["FID019"]), (shown, unused, []), (shown, shown, [])):
            report = json.loads(cli("check", after, "--against", before, "--no-config", "--json",
                                    code=len(codes)).stdout)
            assert [f["code"] for f in report["files"][0]["findings"] if f["code"] != "TXT002"] == codes
        # 0.4.7 FID011: words added inside another author's pending insertion warn.
        pending = b"<w:t>The Supplier shall maintain professional indemnity insurance.</w:t>"
        assert base["word/document.xml"].count(pending) == 1
        grown = base["word/document.xml"].replace(
            pending, b"<w:t>The Supplier shall maintain professional indemnity insurance and cyber cover.</w:t>")
        report = json.loads(cli("check", variant("grown-insertion.docx",
                                                 {**base, "word/document.xml": grown}),
                                "--against", source, "--no-config", "--json", "--coverage",
                                code=1).stdout)["files"][0]
        assert [(f["code"], f["severity"]) for f in report["findings"]
                if f["code"] != "FID014"] == [("FID009", "error"), ("FID011", "warn")]
        coverage = {item["id"]: item for item in report["coverage"]["items"]}
        assert coverage["docx.fidelity.insertion-attribution"]["status"] == "checked"
        # 0.4.7 INT001: a check that raises is an error that names the check.
        from ooxml_integrity.inspector import Inspector, check as inspect

        def check_styles(self):
            raise RuntimeError("synthetic")
        saved = Inspector.CHECKS
        Inspector.CHECKS = tuple(check_styles if c.__name__ == "check_styles" else c
                                 for c in saved)
        try:
            crashed = [f for f in inspect(source) if f.code == "INT001"]
        finally:
            Inspector.CHECKS = saved
        assert len(crashed) == 1 and crashed[0].severity.value == "error"
        assert crashed[0].extra["check"] == "check_styles"

        # 0.4.8: a requested accept/reject passes only when declared; a wrong
        # declaration fails with EXP001.
        resolved = bench / "captures/reference-1/K6-S2-resolve.docx"
        review = s2 / "word-review.docx"
        ins, dele = "FID001:tag=ins,before=2,after=1", "FID001:tag=del,before=2,after=1"
        cli("check", resolved, "--against", review, "--no-config", code=1)
        report = json.loads(cli("check", resolved, "--against", review, "--no-config", "--json",
                                "--expect", ins, "--expect", dele).stdout)["files"][0]
        assert len(report["expected"]) == 2 and not [
            f for f in report["findings"] if f["severity"] == "error"]
        report = json.loads(cli("check", resolved, "--against", review, "--no-config", "--json",
                                "--expect", "FID001:tag=ins,before=2,after=0", "--expect", dele,
                                code=1).stdout)["files"][0]
        assert "EXP001" in {f["code"] for f in report["findings"]}
        declared = work / "expect.toml"
        declared.write_text('[[expect]]\ncode = "FID001"\nreason = "accepted on purpose"\n'
                            'match = { tag = "ins", before = 2, after = 1 }\n'
                            '[[expect]]\ncode = "FID001"\nreason = "rejected on purpose"\n'
                            'match = { tag = "del", before = 2, after = 1 }\n', encoding="utf-8")
        cli("check", resolved, "--against", review, "--config", declared)
        from ooxml_integrity import Expectation, compare as fidelity, expect
        kept, matched = expect(fidelity(review, resolved),
                               [Expectation.parse(ins), Expectation.parse(dele)])
        assert len(matched) == 2 and not [f for f in kept if f.severity.value == "error"]

        # 0.4.9: FID012 says where a tracked edit landed; expecting it in the
        # header fails an edit made in the body with EXP001.
        header_tracked = work / "header-tracked.docx"
        in_header = "FID012:story=header/default,author=Editor"
        cli("check", header_tracked, "--against", source, "--no-config", "--expect", in_header)
        body_tracked = minimal("body-tracked.docx",
                               f'<w:ins w:id="903" {rev}><w:r><w:t>added</w:t></w:r></w:ins>')
        report = json.loads(cli("check", body_tracked, "--against", short, "--no-config", "--json",
                                "--expect", in_header, code=1).stdout)["files"][0]
        assert "EXP001" in {f["code"] for f in report["findings"]}
        assert any(f["code"] == "FID012" and f["extra"]["story"] == "document"
                   for f in report["findings"])
        # 0.5.0: anonymize writes copies of a pair whose findings come back and
        # which hold none of its text; it keeps existing copies and refuses a deck.
        shared = work / "shared"
        anonymized = json.loads(cli("anonymize", source, edited, "-o", shared, "--json").stdout)
        assert anonymized["findings"]["reproduced"] and anonymized["leaks"] == []
        assert anonymized["outputs"] == ["source.docx", "edited.docx"]
        copy = json.loads(cli("check", shared / "edited.docx", "--against", shared / "source.docx",
                              "--no-config", "--json", code=1).stdout)["files"][0]
        assert {"CMT005", "FID001"} <= {f["code"] for f in copy["findings"]}
        with ZipFile(shared / "edited.docx") as package:
            text = package.read("word/document.xml").decode("utf-8")
            people = package.read("word/comments.xml").decode("utf-8")
        assert "Supplier" not in text and "Services" not in text and "Reviewer" not in people
        cli("anonymize", source, edited, "-o", shared, code=2)
        cli("anonymize", root / "corpus/deck.pptx", "-o", work / "deck", code=2)

        # 0.5.1: FID013 reports a tracked replacement that deletes and inserts
        # again more unchanged words than it changes; a replaced phrase is not.
        sentence = "This is an initial document for the review."
        wide_source = minimal("wide-source.docx", f"<w:r><w:t>{sentence}</w:t></w:r>")
        wide = minimal("wide.docx", (
            f'<w:del w:id="904" {rev}><w:r><w:delText>{sentence}</w:delText></w:r></w:del>'
            f'<w:ins w:id="905" {rev}><w:r><w:t>{sentence.replace("initial", "final")}</w:t></w:r></w:ins>'))
        report = json.loads(cli("check", wide, "--against", wide_source, "--no-config",
                                "--json").stdout)["files"][0]
        widened = [f for f in report["findings"] if f["code"] == "FID013"]
        assert len(widened) == 1 and widened[0]["severity"] == "warn", widened
        assert (widened[0]["extra"]["unchanged_words"], widened[0]["extra"]["changed_words"]) == (7, 1)
        phrase = json.loads(cli("check", tracked, "--against", short, "--no-config",
                                "--json").stdout)["files"][0]
        assert "FID013" not in {f["code"] for f in phrase["findings"]}

        # 0.5.2: anonymize replaces a firm's own schema: its namespace, its
        # element names and the binding path into them, consistently.
        firm = "http://schemas.acme-bank.example/contracts"
        main = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
        template_parts = {
            "[Content_Types].xml": (
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{main}"/></Types>'),
            "_rels/.rels": (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'),
            "word/document.xml": (
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:sdt><w:sdtPr>'
                f'<w:dataBinding w:prefixMappings="xmlns:ns0=\'{firm}\'" w:xpath="/ns0:Contract[1]/ns0:AcmeClient[1]" w:storeItemID="{{1}}"/>'
                '</w:sdtPr><w:sdtContent><w:p><w:r><w:t>John Smith</w:t></w:r></w:p></w:sdtContent></w:sdt></w:body></w:document>'),
            "customXml/item1.xml": f'<Contract xmlns="{firm}"><AcmeClient>John Smith</AcmeClient></Contract>',
            "customXml/itemProps1.xml": (
                '<ds:datastoreItem ds:itemID="{1}" xmlns:ds="http://schemas.openxmlformats.org/'
                'officeDocument/2006/customXml"/>'),
            "customXml/_rels/item1.xml.rels": (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/customXmlProps" Target="itemProps1.xml"/></Relationships>'),
        }
        template = variant("bank.docx", template_parts)
        shared_firm = work / "shared-firm"
        report = json.loads(cli("anonymize", template, "-o", shared_firm, "--json").stdout)
        assert report["findings"]["reproduced"] and report["leaks"] == []
        with ZipFile(shared_firm / "document.docx") as package:
            data = b"".join(package.read(n) for n in package.namelist())
            item = package.read("customXml/item1.xml").decode("utf-8")
            document = package.read("word/document.xml").decode("utf-8")
        assert b"acme" not in data and b"Contract" not in data and b"John" not in data
        namespace = item.split('xmlns="', 1)[1].split('"', 1)[0]
        outer, inner = item.split("<", 2)[1].split(" ")[0], item.split("<", 3)[2].split(">")[0]
        assert f"xmlns:ns0='{namespace}'" in document
        assert f'w:xpath="/ns0:{outer}[1]/ns0:{inner}[1]"' in document

        # 0.6.0+: the installed `ooxml-integrity mcp` serves check, compare,
        # fix and doctor over stdio. A compare call returns the CLI's own
        # report for the same pair, doctor matches `doctor --json`, and a URL
        # is refused without being fetched.
        def rpc(rid, method, params):
            return json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        session = "\n".join([
            rpc(0, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "release-smoke", "version": args.version}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            rpc(1, "tools/list", {}),
            rpc(2, "tools/call", {"name": "compare",
                                  "arguments": {"source": str(source), "edited": str(edited)}}),
            rpc(3, "tools/call", {"name": "check",
                                  "arguments": {"path": "https://example.com/contract.docx"}}),
            rpc(4, "tools/call", {"name": "doctor", "arguments": {}}),
            rpc(5, "tools/call", {
                "name": "fix",
                "arguments": {
                    "path": str(root / "evidence/review-history-benchmark/captures/codex-2/K5-S1-comment.docx"),
                    "output": str(work / "mcp-fixed.docx"),
                },
            }),
        ]) + "\n"
        served = subprocess.run([str(console), "mcp", "--no-config"], input=session,
                                capture_output=True, text=True, cwd=root, timeout=300)
        assert served.returncode == 0, served.stderr
        replies = {r["id"]: r for r in map(json.loads, served.stdout.splitlines())}
        assert replies[0]["result"]["serverInfo"]["version"] == args.version
        assert {t["name"] for t in replies[1]["result"]["tools"]} == {
            "check", "compare", "fix", "doctor"
        }
        expected = json.loads(cli("check", edited, "--against", source, "--no-config",
                                  "--json", "--coverage", code=1).stdout)
        compared = replies[2]["result"]
        assert compared["isError"] is False
        assert compared["structuredContent"]["report"] == expected
        assert compared["structuredContent"]["exit_code"] == 1
        refused = replies[3]["result"]
        assert refused["isError"] is True and "URL" in refused["content"][0]["text"], refused
        mcp_doc = replies[4]["result"]
        assert mcp_doc["isError"] is False
        assert mcp_doc["structuredContent"]["exit_code"] == 0
        assert mcp_doc["structuredContent"]["report"]["version"] == args.version
        mcp_fix = replies[5]["result"]
        assert mcp_fix["isError"] is False
        assert mcp_fix["structuredContent"]["exit_code"] == 0
        cli("check", work / "mcp-fixed.docx", "--no-config", "--fail-on", "info")

        # 0.7.0: PKG010 reports the content type Word refuses on a Codex
        # output, and fix writes a re-checked copy with it and the unanchored
        # reply repaired, on which the checker finds nothing.
        codex = root / "evidence/review-history-benchmark/captures/codex-2/K5-S1-comment.docx"
        before = json.loads(cli("check", codex, "--no-config", "--json", code=1).stdout)
        assert {"PKG010", "CMT005"} <= {f["code"] for f in before["files"][0]["findings"]}
        repaired = work / "codex-repaired.docx"
        result = json.loads(cli("fix", codex, "-o", repaired, "--json").stdout)
        assert result["status"] == "repaired" and result["verification"]["passed"], result
        assert {r["repair"] for r in result["repaired"]} == {"content-type", "anchor-replies"}
        cli("check", repaired, "--no-config", "--fail-on", "info")

        # 0.8.1, from an external review of 0.8.0. anonymize refuses an output
        # that is its input and leaves the input as it was.
        alias = work / "alias"
        alias.mkdir()
        shared_input = alias / "document.docx"
        shutil.copyfile(source, shared_input)
        kept = shared_input.read_bytes()
        cli("anonymize", shared_input, "-o", alias, "--force", code=2)
        assert shared_input.read_bytes() == kept
        # A value in a firm's namespace on a Word element is replaced.
        firm_value = base["word/document.xml"].replace(b"<w:body>", (
            b'<w:body><w:p xmlns:acme="https://acme.example/contracts" acme:client="Zorblatt">'
            b"<w:r><w:t>Zorblatt</w:t></w:r></w:p>"), 1)
        attributed = variant("firm-value.docx", {**base, "word/document.xml": firm_value})
        cli("anonymize", attributed, "-o", work / "shared-value")
        with ZipFile(work / "shared-value" / "document.docx") as package:
            assert all(b"Zorblatt" not in package.read(n) for n in package.namelist())
        # fix refuses a content type its part's root element contradicts.
        rels = base["word/_rels/document.xml.rels"]
        wrong = variant("wrong-relation.docx", {**base, "word/_rels/document.xml.rels":
                                                rels.replace(b"relationships/styles", b"relationships/settings")})
        cli("fix", wrong, "-o", work / "wrong-fixed.docx", code=1)
        assert not (work / "wrong-fixed.docx").exists()
        # FID014 reads a non-breaking hyphen as a hyphen.
        hyphenated = minimal("hyphenated.docx",
                             "<w:r><w:t>non</w:t><w:noBreakHyphen/><w:t>compete obligation</w:t></w:r>")
        joined = minimal("joined.docx", "<w:r><w:t>noncompete obligation</w:t></w:r>")
        changes = json.loads(cli("check", joined, "--against", hyphenated, "--no-config",
                                 "--json").stdout)["files"][0]["findings"]
        assert [(f["code"], f["extra"]["before"], f["extra"]["after"]) for f in changes
                if f["code"] == "FID014"] == [
            ("FID014", "non-compete obligation", "noncompete obligation")]
        # `**` spans whole segments; every other segment matches one.
        from ooxml_integrity.policy import _match
        assert not _match("out/a/accepted/nested/file.docx", "out/**/accepted/*.docx")
        assert _match("out/a/b/accepted/file.docx", "out/**/accepted/*.docx")

        # 0.8.2. anonymize replaces a firm's element name in custom XML markup.
        marked = base["word/document.xml"].replace(b"<w:body>", (
            b'<w:body><w:p><w:customXml w:uri="https://acme.example/contracts" '
            b'w:element="ZorblattClient"><w:r><w:t>Zorblatt</w:t></w:r></w:customXml></w:p>'), 1)
        cli("anonymize", variant("custom-markup.docx", {**base, "word/document.xml": marked}),
            "-o", work / "shared-markup")
        with ZipFile(work / "shared-markup" / "document.docx") as package:
            assert all(b"Zorblatt" not in package.read(n) for n in package.namelist())
        # A hyperlink address on a VML shape in a part that is not well-formed
        # is replaced as in a well-formed one.
        broken = base["word/document.xml"].replace(b"<w:body>", (
            b'<w:body><w:p><w:r><w:t>Zorblatt</w:t></w:r><w:r><w:pict '
            b'xmlns:v="urn:schemas-microsoft-com:vml"><v:shape id="s1" '
            b'href="https://zorblatt.example/client-file"/></w:pict></w:r></w:p><w:p>'), 1)
        cli("anonymize", variant("broken-link.docx", {**base, "word/document.xml": broken}),
            "-o", work / "shared-broken")
        with ZipFile(work / "shared-broken" / "document.docx") as package:
            assert b"zorblatt" not in package.read("word/document.xml").lower()
        # A comment's paragraphs reflowed into one, no word changed, is not a
        # lost comment.
        comments = base["word/comments.xml"]
        sentence = b"Confirm this figure against the source table before circulation."
        assert comments.count(sentence) == 1
        two = variant("two-paragraphs.docx", {**base, "word/comments.xml": comments.replace(
            sentence, b"Confirm this figure.</w:t></w:r></w:p><w:p><w:r><w:t>Check the table.")})
        one = variant("one-paragraph.docx", {**base, "word/comments.xml": comments.replace(
            sentence, b"Confirm this figure. Check the table.")})
        reflowed = json.loads(cli("check", one, "--against", two, "--no-config",
                                  "--json").stdout)["files"][0]["findings"]
        assert "FID004" not in {f["code"] for f in reflowed}

        # 0.8.3. A content type or relationship Id declared twice: Word refuses
        # the package even when the second declaration repeats the first.
        types = base["[Content_Types].xml"]
        comments_type = (b'<Override PartName="/word/comments.xml" ContentType="application/'
                         b'vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>')
        assert types.count(comments_type) == 1
        twice = variant("override-twice.docx", {
            **base, "[Content_Types].xml": types.replace(comments_type, comments_type * 2)})
        assert ("PKG011", "error") in found(twice, code=1)
        rels = base["word/_rels/document.xml.rels"]
        styles_rel = (b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                      b'officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        assert rels.count(styles_rel) == 1
        taken = variant("id-twice.docx", {
            **base, "word/_rels/document.xml.rels": rels.replace(styles_rel, styles_rel * 2)})
        assert ("REL004", "error") in found(taken, code=1)
        # A config that is not TOML is a usage error, not a traceback that
        # exits 1 as if the document had findings.
        bad_config = work / "bad.toml"
        bad_config.write_text("fail-on = [\n", encoding="utf-8")
        refused = cli("check", source, "--config", bad_config, code=2)
        assert "is not valid TOML" in refused.stderr and "Traceback" not in refused.stderr
        # An empty paragraph is as tall as its mark, and blank rows below
        # top-anchored text draw nothing. Fixed widths: no font is needed.
        from ooxml_integrity import pptx_layout
        from ooxml_integrity.fonts import EMU_PER_POINT, Metrics, ResolvedFace
        fixed = Metrics(ResolvedFace("Test", Path("unused.ttf"), "Test", "exact"),
                        1000, 800, 200, 0, {cp: 100 for cp in range(32, 127)}, 100, {})
        measure, pptx_layout._metrics_for = pptx_layout._metrics_for, lambda run: fixed
        try:
            def box(*paragraphs, anchor="t"):
                return pptx_layout.layout_shape(pptx_layout.Shape(
                    "box", 1, 0, 0, round(500 * EMU_PER_POINT), round(500 * EMU_PER_POINT),
                    paragraphs=list(paragraphs), insets=(0, 0, 0, 0), anchor=anchor)).text_height_pt

            def line(text):
                return pptx_layout.Paragraph([pptx_layout.Run(text, 18, "Test", False, False)])

            empty = pptx_layout.Paragraph([], end_size_pt=36)
            assert abs(box(line("Abc"), empty, line("Xyz")) - (21.6 + 43.2 + 21.6)) < 1e-6
            assert abs(box(line("Abc"), empty) - 21.6) < 1e-6
            assert abs(box(line("Abc"), empty, anchor="b") - (21.6 + 43.2)) < 1e-6
        finally:
            pptx_layout._metrics_for = measure

        # 0.8.4. An Override whose name escapes an unreserved character, which
        # Word refuses even for a part the package lacks, is PKG012.
        escaped = types.replace(comments_type, comments_type + (
            b'<Override PartName="/word/%6Eothere.xml" ContentType="application/xml"/>'))
        assert ("PKG012", "error") in found(variant("escaped-name.docx", {
            **base, "[Content_Types].xml": escaped}), code=1)
        # Without an xml Default, an Override in capitals still covers its part.
        xml_default = b'<Default Extension="xml" ContentType="application/xml"/>'
        assert types.count(xml_default) == 1
        capitals = types.replace(xml_default, b"").replace(
            comments_type, comments_type.replace(b"/word/comments.xml", b"/WORD/COMMENTS.XML"))
        assert "PKG005" not in {code for code, _ in found(variant("capitals.docx", {
            **base, "[Content_Types].xml": capitals}))}
        # A box no taller than its insets has no room for a line of text, and
        # text in a font without metrics is PPT000, not a silent pass.
        from ooxml_integrity import pptx_checks
        available = pptx_checks.measurement_available
        pptx_layout._metrics_for = lambda run: None if run.font == "Missing" else fixed
        pptx_checks.measurement_available = lambda: (True, "fixed widths")
        try:
            def overflow(height, *runs):
                shape = pptx_layout.Shape(
                    "box", 1, 0, 0, round(500 * EMU_PER_POINT), round(height * EMU_PER_POINT),
                    paragraphs=[pptx_layout.Paragraph(
                        [pptx_layout.Run(t, 18, f, False, False) for t, f in runs])])
                return {(f.code, f.severity.value) for f in pptx_checks.check_text_overflow(
                    pptx_layout.Deck(Path("t.pptx"), 9144000, 6858000, [shape], {}))}

            assert overflow(4, ("Label", "Test")) == {("PPT001", "error")}
            assert ("PPT000", "error") in overflow(200, ("Fits ", "Test"), ("left out", "Missing"))
        finally:
            pptx_layout._metrics_for = measure
            pptx_checks.measurement_available = available

        # 0.9.0. The package rules run on a deck as on a document: a Default
        # written twice is PKG011, and a missing thumbnail, which PowerPoint
        # opens the deck without, a REL002 WARN. Word's own rules do not run.
        from ooxml_integrity import check_pptx
        with ZipFile(root / "corpus/deck.pptx") as z:
            deck = {name: z.read(name) for name in z.namelist()}

        def package(path):
            return {(f.code, f.severity.value) for f in check_pptx(path)
                    if f.code.startswith(("PKG", "REL", "XML"))}

        assert package(root / "corpus/deck.pptx") == set()
        deck_types = deck["[Content_Types].xml"]
        assert deck_types.count(xml_default) == 1
        assert package(variant("default-twice.pptx", {
            **deck, "[Content_Types].xml": deck_types.replace(xml_default, xml_default * 2)})) == {
            ("PKG011", "error")}
        del deck["docProps/thumbnail.jpeg"]
        assert package(variant("no-thumbnail.pptx", deck)) == {("REL002", "warn")}
        # A namespace name that is not a URI, as SharePoint writes, is not a
        # syntax error.
        sharepoint = (b'<p:properties xmlns:p="http://schemas.microsoft.com/office/2006/'
                      b'metadata/properties" xmlns:ns3="$ListId:Shared Documents;"/>')
        assert found(variant("sharepoint.docx", {**base, "customXml/item9.xml": sharepoint})) == []

        # 0.10.0. A comment marked twice in a story is CMT007: the end and the
        # reference of comment 2 written again, as the closed python-docx PR
        # #1605 wrote them. Every start still has an end and a reference.
        marks = b'<w:commentRangeEnd w:id="2"/>\n<w:r><w:commentReference w:id="2"/></w:r>\n'
        body = base["word/document.xml"]
        assert body.count(marks) == 1
        repeated = variant("comment-twice.docx", {
            **base, "word/document.xml": body.replace(marks, marks * 2)})
        assert found(repeated, code=1) == [("CMT007", "error")]

        # --introduced fails only on what the edit added. A copy of a source
        # that already has the repeat passes, with the finding set aside and
        # the reason given; without the flag the same pair fails.
        because = "already in the source (--introduced)"

        def added(edited_path, source_path, code=0):
            report = json.loads(cli("check", edited_path, "--against", source_path, "--no-config",
                                    "--introduced", "--json", "--coverage", code=code).stdout)
            assert report["introduced"] is True
            [result] = report["files"]
            return (report, [f["code"] for f in result["findings"]],
                    [(f["code"], f["suppressed_because"]) for f in result["suppressed"]])

        plain = json.loads(cli("check", repeated, "--against", repeated, "--no-config",
                               "--json", code=1).stdout)
        assert "introduced" not in plain and plain["files"][0]["suppressed"] == []
        inherited_report, kept, aside = added(repeated, repeated)
        assert kept == [] and aside == [("CMT007", because)]
        # A repeat the edit made is reported, and so is a second one beside
        # the source's: comment 1 marked twice as well.
        _, kept, aside = added(repeated, source, code=1)
        assert "CMT007" in kept and aside == []
        other_marks = b'<w:commentRangeEnd w:id="1"/>\n<w:r><w:commentReference w:id="1"/></w:r>'
        assert body.count(other_marks) == 1
        both = variant("comments-twice.docx", {**base, "word/document.xml": body.replace(
            marks, marks * 2).replace(other_marks, other_marks * 2)})
        _, kept, aside = added(both, repeated, code=1)
        # FID002 INFO counts the added anchor; fidelity findings are never set aside.
        assert sorted(kept) == ["CMT007", "FID002"] and aside == [("CMT007", because)]
        # Lost content is never set aside, and the flag needs a source.
        _, kept, aside = added(edited, source, code=1)
        assert {"CMT005", "FID001"} <= set(kept) and aside == []
        usage = cli("check", repeated, "--no-config", "--introduced", code=2)
        assert "--against" in usage.stderr
        # The same from Python and from the MCP compare tool.
        from ooxml_integrity import ArchiveLimits, LoadedPackage, check, check_many, compare, introduced
        new, inherited = introduced(check(repeated) + compare(repeated, repeated), repeated)
        assert new == [] and [(f.code, why) for f, why in inherited] == [("CMT007", because)]

        # 0.17.0 keeps both results when a good in-memory input follows a bad one.
        loaded = LoadedPackage.open(source.read_bytes())
        batch = check_many([repeated.read_bytes(), loaded])
        assert list(batch) == ["<bytes> #1", "<bytes> #2"]
        assert [f.code for f in batch["<bytes> #1"]] == ["CMT007"]
        assert not batch["<bytes> #2"]
        limit = ArchiveLimits(max_archive_bytes=source.stat().st_size - 1)
        assert [f.code for f in check(loaded, limits=limit)] == ["PKG007"]

        session = "\n".join([
            rpc(0, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "release-smoke", "version": args.version}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            rpc(1, "tools/call", {"name": "compare", "arguments": {
                "source": str(repeated), "edited": str(repeated), "introduced": True}}),
        ]) + "\n"
        served = subprocess.run([str(console), "mcp", "--no-config"], input=session,
                                capture_output=True, text=True, cwd=root, timeout=300)
        assert served.returncode == 0, served.stderr
        reply = json.loads(served.stdout.splitlines()[1])["result"]
        assert reply["isError"] is False and reply["structuredContent"]["exit_code"] == 0
        assert reply["structuredContent"]["report"] == inherited_report

        # FID015 and FID016. "See clause 4.2" is a REF field pointing at a
        # bookmark. An edit that drops the bookmark leaves a field Word prints
        # an error for; one that writes the field as text leaves a number
        # that no longer updates. The text reads the same in all three.
        clause = ('<w:bookmarkStart w:id="7" w:name="Clause42"/><w:r><w:t xml:space="preserve">'
                  'Payment terms. </w:t></w:r><w:bookmarkEnd w:id="7"/>'
                  '<w:r><w:t xml:space="preserve">See clause </w:t></w:r>')
        unmarked = clause.replace('<w:bookmarkStart w:id="7" w:name="Clause42"/>', "").replace(
            '<w:bookmarkEnd w:id="7"/>', "")
        field = '<w:fldSimple w:instr=" REF Clause42 \\h "><w:r><w:t>4.2</w:t></w:r></w:fldSimple>'
        referring = minimal("reference.docx", clause + field)

        def lost(edited_path, *options, code=0):
            report = json.loads(cli("check", edited_path, "--against", referring, "--no-config",
                                    "--json", *options, code=code).stdout)
            return [(f["code"], f["severity"]) for f in report["files"][0]["findings"]]

        assert lost(referring) == []
        no_bookmark = minimal("no-bookmark.docx", unmarked + field)
        assert lost(no_bookmark, code=1) == [("FID015", "error")]
        flattened = minimal("flattened.docx", clause + "<w:r><w:t>4.2</w:t></w:r>")
        assert lost(flattened, code=1) == [("FID016", "error")]
        # --introduced does not set them aside; an expectation declares a
        # removal the edit was asked to make.
        assert lost(flattened, "--introduced", code=1) == [("FID016", "error")]
        assert lost(flattened, "--expect", "FID016:story=document,kind=REF") == []

        # 0.11.0. Word writes a text box twice in mc:AlternateContent, and the
        # first branch is what it shows. Comment 2's paragraph is boxed, with
        # its reference in one copy or both.
        box_ns = ('xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
                  'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
                  'xmlns:v="urn:schemas-microsoft-com:vml"')
        text = body.decode("utf-8")
        start = text.index('<w:commentRangeStart w:id="2"/>')
        head, tail = text.rindex("<w:p>", 0, start), text.index("</w:p>", start) + len("</w:p>")
        paragraph = text[head:tail]
        unreferenced = paragraph.replace('<w:r><w:commentReference w:id="2"/></w:r>', "")
        assert unreferenced != paragraph

        def boxed(name, choice, fallback):
            box = (f'<w:p><w:r><mc:AlternateContent {box_ns}><mc:Choice Requires="wps"><wps:txbx>'
                   f'<w:txbxContent>{choice}</w:txbxContent></wps:txbx></mc:Choice><mc:Fallback>'
                   '<w:pict><v:shape><v:textbox><w:txbxContent>'
                   f'{fallback}</w:txbxContent></v:textbox></v:shape></w:pict></mc:Fallback>'
                   '</mc:AlternateContent></w:r></w:p>')
            return variant(name, {**base, "word/document.xml":
                                  (text[:head] + box + text[tail:]).encode("utf-8")})

        def against(edited_path, source_path, code=0):
            report = json.loads(cli("check", edited_path, "--against", source_path, "--no-config",
                                    "--json", code=code).stdout)
            return sorted((f["code"], f["severity"]) for f in report["files"][0]["findings"])

        both_copies = boxed("box-both.docx", paragraph, paragraph)
        assert found(both_copies) == []
        # The reference only in the fallback: Word cannot anchor the comment.
        fallback_ref = boxed("box-fallback-ref.docx", unreferenced, paragraph)
        assert sorted(found(fallback_ref, code=1)) == [("CMT003", "error"), ("CMT005", "error")]
        # Moving the only reference into the fallback loses the anchor Word shows.
        choice_ref = boxed("box-choice-ref.docx", paragraph, unreferenced)
        assert ("FID001", "error") in against(fallback_ref, choice_ref, code=1)
        # Dropping only the fallback copy warns and passes the default gate.
        dropped = boxed("box-dropped.docx", paragraph, "<w:p/>")
        lost_backup = against(dropped, both_copies)
        assert lost_backup and {severity for _, severity in lost_backup} == {"warn"}

        # An ordinary footnote numbered 0 that lost its reference is FTN002;
        # separators are known by w:type. Note 1 and the continuation
        # separator swap ids.
        notes = (base["word/footnotes.xml"]
                 .replace(b'<w:footnote w:id="1">', b'<w:footnote w:id="0">')
                 .replace(b'<w:footnote w:type="continuationSeparator" w:id="0">',
                          b'<w:footnote w:type="continuationSeparator" w:id="1">'))
        settings = base["word/settings.xml"].replace(b'<w:footnote w:id="0"/>',
                                                     b'<w:footnote w:id="1"/>')
        note_ref = b'<w:footnoteReference w:id="1"/>'
        assert body.count(note_ref) == 1 and notes != base["word/footnotes.xml"]
        renumbered = {**base, "word/footnotes.xml": notes, "word/settings.xml": settings}
        note_zero = variant("note-zero.docx", {**renumbered, "word/document.xml": body.replace(
            note_ref, b'<w:footnoteReference w:id="0"/>')})
        assert found(note_zero) == []
        note_zero_lost = variant("note-zero-lost.docx", {
            **renumbered, "word/document.xml": body.replace(note_ref, b"")})
        assert found(note_zero_lost, code=1) == [("FTN002", "error")]

        # A report never replaces a file the run reads, an Office file outside
        # the run, or a file with another hard link.
        accepted = work / "accepted.json"
        cli("check", source, "--no-config", "--write-baseline", accepted)
        accepted_bytes = accepted.read_bytes()
        cli("check", source, "--no-config", "--baseline", accepted, "--sarif", accepted, code=2)
        assert accepted.read_bytes() == accepted_bytes
        bystander = work / "bystander.docx"
        shutil.copyfile(source, bystander)
        cli("check", source, "--no-config", "--sarif", bystander, code=2)
        alias = work / "alias.sarif"
        try:
            os.link(bystander, alias)
        except OSError:
            alias = None
        if alias is not None:
            cli("check", source, "--no-config", "--sarif", alias, code=2)
        assert bystander.read_bytes() == source.read_bytes()

        # A comparison that cannot run cannot be baselined: FID000 for a deck.
        deck = root / "corpus/deck.pptx"
        deck_baseline = work / "deck-baseline.json"
        written = cli("check", deck, "--against", deck, "--no-config",
                      "--write-baseline", deck_baseline)
        assert "FID000" in written.stderr
        unbaselined = json.loads(cli("check", deck, "--against", deck, "--no-config", "--baseline",
                                     deck_baseline, "--json", code=1).stdout)
        # A base install also lacks the optional text measurement dependency.
        # Both incomplete operations must stay active after applying a baseline.
        expected_codes = ["FID000"]
        if find_spec("fontTools") is None:
            assert "PPT000" in written.stderr
            expected_codes.append("PPT000")
        assert sorted(f["code"] for f in unbaselined["files"][0]["findings"]) == expected_codes

        # 0.12.0. fonttools is in the [pptx] extra: a plain installation does
        # not require it, and without it a deck's text cannot be measured.
        requirements = metadata.requires("ooxml-integrity") or []
        assert not [r for r in requirements if r.startswith("fonttools") and "extra" not in r]
        assert [r for r in requirements if r.startswith("fonttools") and "'pptx'" in r.replace('"', "'")]
        doctor = json.loads(cli("doctor", "--json").stdout)
        metrics = next(c for c in doctor["capabilities"] if c["id"] == "pptx.font-metrics")
        if find_spec("fontTools") is None:
            assert doctor["status"] == "ready" and metrics["status"] == "optional-missing"
            unmeasured = json.loads(cli("check", root / "corpus/deck.pptx", "--no-config",
                                        "--json", code=1).stdout)
            assert "PPT000" in {f["code"] for f in unmeasured["files"][0]["findings"]}
        else:
            assert metrics["status"] != "optional-missing"

        # verify(): one document, one pass, from a path or from bytes.
        from ooxml_integrity import VERIFICATION_REPORT_SCHEMA, verify
        verified = verify(edited, against=source)
        assert verified.exit_code == 1
        as_dict = verified.to_dict()
        assert as_dict["schema"] == VERIFICATION_REPORT_SCHEMA == "ooxml-integrity.verification-report.v1"
        assert as_dict["schema_version"] == 1
        envelope = verified.to_cli_report()
        assert envelope["version"] == args.version
        from_path = {f["code"] for f in envelope["files"][0]["findings"]}
        assert {"CMT005", "FID001"} <= from_path
        in_memory = verify(edited.read_bytes(), against=source.read_bytes())
        assert {f["code"] for f in in_memory.to_cli_report()["files"][0]["findings"]} == from_path
        assert verify(source).exit_code == 0

        # --json-out writes the JSON report and leaves the human report on stdout.
        json_out = work / "out.json"
        human = cli("check", edited, "--against", source, "--no-config", "--json-out", json_out, code=1)
        assert "CMT005" in human.stdout and not human.stdout.lstrip().startswith("{")
        assert {"CMT005", "FID001"} <= {
            f["code"] for f in json.loads(json_out.read_text(encoding="utf-8"))["files"][0]["findings"]}
        # Two reports never share a file, and a destination spelled as a
        # directory is refused before anything is written.
        shared = work / "shared.json"
        refused = cli("check", source, "--no-config", "--sarif", shared, "--json-out", shared, code=2)
        assert "--sarif" in refused.stderr and "--json-out" in refused.stderr and not shared.exists()
        kept = work / "kept.json"
        kept.write_bytes(b"OLD report")
        for option in ("--sarif", "--json-out"):
            for ending in ("/", "/."):
                refused = cli("check", source, "--no-config", option, str(kept) + ending, code=2)
                assert refused.stderr.startswith(f"ooxml-integrity: {option}: ")
                assert kept.read_bytes() == b"OLD report"

        baseline = work / "baseline.json"
        cli("check", edited, "--against", source, "--no-config", "--write-baseline", baseline)
        data = json.loads(baseline.read_text())
        assert data["version"] == 4 and data["findings"]
        cli("check", edited, "--against", source, "--no-config", "--baseline", baseline)
        for version in (1, 2, 3):
            legacy = work / f"v{version}.json"
            legacy.write_text(json.dumps({"version": version, "findings": {}}), encoding="utf-8")
            rejection = cli("check", edited, "--against", source, "--no-config", "--baseline", legacy, code=2)
            assert f"version {version}" in rejection.stderr and "--write-baseline" in rejection.stderr
        other = work / "another.docx"
        shutil.copyfile(edited, other)
        cli("check", other, "--against", source, "--no-config", "--baseline", baseline, code=1)
        sarif = work / "report.sarif"
        cli("check", edited, "--against", source, "--no-config", "--sarif", sarif, code=1)
        data = json.loads(sarif.read_text())
        assert data["version"] == "2.1.0"
        assert data["runs"][0]["tool"]["driver"]["version"] == args.version
        assert {"CMT005", "FID001"} <= {r["ruleId"] for r in data["runs"][0]["results"]}
        for rule_desc in data["runs"][0]["tool"]["driver"]["rules"]:
            assert rule_desc["shortDescription"]["text"]
            assert rule_desc["helpUri"].endswith("/docs/rules.md")
            assert rule_desc["defaultConfiguration"]["level"] in {"error", "warning", "note"}

        # 0.13.0: FID017 on swapped comment selections, FTN003 on an ambiguous
        # footnotes relationship (kept under --introduced), SpreadsheetML
        # diagnostic and .xlsx report-overwrite refusal.
        swap_src = variant("swap-src.docx", {
            **base,
            "word/document.xml": (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b"<w:body>"
                b'<w:p><w:commentRangeStart w:id="1"/><w:r><w:t>Alpha clause</w:t></w:r>'
                b'<w:commentRangeEnd w:id="1"/><w:r><w:commentReference w:id="1"/></w:r></w:p>'
                b'<w:p><w:commentRangeStart w:id="2"/><w:r><w:t>Beta clause</w:t></w:r>'
                b'<w:commentRangeEnd w:id="2"/><w:r><w:commentReference w:id="2"/></w:r></w:p>'
                b"</w:body></w:document>"
            ),
            "word/comments.xml": (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b'<w:comment w:id="1" w:author="A"><w:p><w:r><w:t>Check alpha.</w:t></w:r></w:p></w:comment>'
                b'<w:comment w:id="2" w:author="B"><w:p><w:r><w:t>Check beta.</w:t></w:r></w:p></w:comment>'
                b"</w:comments>"
            ),
        })
        swap_dst = variant("swap-dst.docx", {
            **base,
            "word/document.xml": (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b"<w:body>"
                b'<w:p><w:commentRangeStart w:id="2"/><w:r><w:t>Alpha clause</w:t></w:r>'
                b'<w:commentRangeEnd w:id="2"/><w:r><w:commentReference w:id="2"/></w:r></w:p>'
                b'<w:p><w:commentRangeStart w:id="1"/><w:r><w:t>Beta clause</w:t></w:r>'
                b'<w:commentRangeEnd w:id="1"/><w:r><w:commentReference w:id="1"/></w:r></w:p>'
                b"</w:body></w:document>"
            ),
            "word/comments.xml": (
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                b'<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                b'<w:comment w:id="1" w:author="A"><w:p><w:r><w:t>Check alpha.</w:t></w:r></w:p></w:comment>'
                b'<w:comment w:id="2" w:author="B"><w:p><w:r><w:t>Check beta.</w:t></w:r></w:p></w:comment>'
                b"</w:comments>"
            ),
        })
        swapped = json.loads(cli("check", swap_dst, "--against", swap_src, "--no-config",
                                 "--json", code=1).stdout)["files"][0]["findings"]
        assert "FID017" in {f["code"] for f in swapped}

        fn_rel = (b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/'
                  b'officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/></Relationships>')
        ambig_fn = variant("ambig-fn.docx", {
            **base,
            "word/_rels/document.xml.rels": base["word/_rels/document.xml.rels"].replace(
                b"</Relationships>", fn_rel
            ),
        })
        assert ("FTN003", "error") in found(ambig_fn, code=1)
        intro_fn = json.loads(cli("check", ambig_fn, "--against", ambig_fn, "--introduced",
                                  "--no-config", "--json", code=1).stdout)["files"][0]["findings"]
        assert "FTN003" in {f["code"] for f in intro_fn}

        xlsx = work / "sheet.xlsx"
        with ZipFile(xlsx, "w") as zf:
            zf.writestr("[Content_Types].xml",
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                        '</Types>')
            zf.writestr("_rels/.rels",
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                        '</Relationships>')
            zf.writestr("xl/workbook.xml",
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets/></workbook>')
        xlsx_bytes = xlsx.read_bytes()
        xlsx_report = json.loads(cli("check", xlsx, "--no-config", "--json", code=1).stdout)
        assert any(f["code"] == "PKG006" and "SpreadsheetML" in f["message"]
                   for f in xlsx_report["files"][0]["findings"])
        cli("check", source, "--no-config", "--sarif", xlsx, code=2)
        assert xlsx.read_bytes() == xlsx_bytes

        # Exercise installed TOML parsing and policy, including the new archive key.
        config = work / "policy.toml"
        config.write_text('[severity]\nCMT005 = "off"\nFID001 = "off"\n', encoding="utf-8")
        configured = json.loads(cli("check", edited, "--against", source,
                                    "--config", config, "--json").stdout)
        assert not {"CMT005", "FID001"} & {f["code"] for f in configured["files"][0]["findings"]}
        # An explicit CLI threshold still overrides project configuration.
        config.write_text('fail-on = "info"\n[severity]\nCMT005 = "off"\nFID001 = "off"\n',
                          encoding="utf-8")
        cli("check", edited, "--against", source, "--config", config, code=1)
        cli("check", edited, "--against", source, "--config", config, "--fail-on", "error")
        config.write_text('[archive]\nmax-directory-bytes = 1\n', encoding="utf-8")
        limited = json.loads(cli("check", source, "--config", config, "--json", code=1).stdout)
        assert [f["code"] for f in limited["files"][0]["findings"]] == ["PKG007"]
        doc_cfg = json.loads(cli("doctor", "--config", config, "--json").stdout)
        limits_cap = next(c for c in doc_cfg["capabilities"] if c["id"] == "archive.resource-limits")
        assert "1 central directory bytes" in limits_cap["detail"]
        config.write_text('unknown-option = true\n', encoding="utf-8")
        cli("check", source, "--config", config, code=2)

        # 0.13.1 controls: related footnotes in compare(), canonical decimal footnote IDs,
        # MCP fix destructiveHint + doctor archive limits, and SARIF rule default levels.
        renamed_fn_rels = base["word/_rels/document.xml.rels"].replace(
            b'Target="footnotes.xml"', b'Target="annotations.xml"'
        )
        renamed_fn_types = base["[Content_Types].xml"].replace(
            b'PartName="/word/footnotes.xml"', b'PartName="/word/annotations.xml"'
        )
        renamed_base = {k: v for k, v in base.items() if k != "word/footnotes.xml"}
        renamed_base["word/_rels/document.xml.rels"] = renamed_fn_rels
        renamed_base["[Content_Types].xml"] = renamed_fn_types
        renamed_base["word/annotations.xml"] = base["word/footnotes.xml"]
        rn_src = variant("rn-src.docx", renamed_base)
        rn_keep = variant("rn-keep.docx", renamed_base)
        cli("check", rn_keep, "--against", rn_src, "--no-config")
        wiped_xml = base["word/footnotes.xml"].replace(
            b"Measured across the reference corpus, Q2 2026.", b""
        )
        assert wiped_xml != base["word/footnotes.xml"]
        rn_wiped = variant("rn-wiped.docx", {**renamed_base, "word/annotations.xml": wiped_xml})
        rn_lost = json.loads(cli("check", rn_wiped, "--against", rn_src, "--no-config",
                                 "--json", code=1).stdout)["files"][0]["findings"]
        assert any(f["code"] == "FID005" and f["part"] == "word/annotations.xml" for f in rn_lost)

        padded_fn = variant("padded-fn.docx", {
            **base,
            "word/footnotes.xml": base["word/footnotes.xml"].replace(
                b'<w:footnote w:id="1">', b'<w:footnote w:id="01">'
            ),
        })
        assert found(padded_fn) == []

        from ooxml_integrity.mcp_server import TOOLS, Server
        from ooxml_integrity.sarif import RULE_METADATA
        fix_tool = next(t for t in TOOLS if t["name"] == "fix")
        assert fix_tool["annotations"]["destructiveHint"] is True
        cfg_archive = work / "archive-doctor.toml"
        cfg_archive.write_text("[archive]\nmax-entries = 321\n", encoding="utf-8")
        mcp_doc = Server(config=str(cfg_archive)).run_doctor()["report"]
        assert any(c["id"] == "archive.resource-limits" and "321 entries;" in c["detail"]
                   for c in mcp_doc["capabilities"])
        assert RULE_METADATA["CMT001"][0].value == "error"
        assert RULE_METADATA["CMT002"][0].value == "error"
        assert RULE_METADATA["PPT004"][0].value == "warn"
        assert RULE_METADATA["PPT007"][0].value == "info"

        # Exercise the labelled note fixtures through the installed CLI.
        note_outputs = root / "evidence/docx-note-references/outputs"
        endnote_control = note_outputs / "endnote-control.docx"
        assert against(note_outputs / "endnote-renamed-part-control.docx", endnote_control) == []
        assert found(note_outputs / "endnote-lost-definition.docx", code=1) == [("END001", "error")]
        assert found(note_outputs / "endnote-relationship-duplicate.docx", code=1) == [("END003", "error")]
        assert against(note_outputs / "endnote-relationship-removed.docx", endnote_control, code=1) == [
            ("END001", "error"), ("FID000", "error")]
        for kind, ref, orphan in (("footnote", "FTN001", "FTN002"), ("endnote", "END001", "END002")):
            assert found(note_outputs / f"{kind}-padded-id-control.docx") == []
            assert sorted(found(note_outputs / f"{kind}-nbsp-id.docx", code=1)) == [
                (ref, "error"), (orphan, "error")]
            assert found(note_outputs / f"{kind}-duplicate-unreferenced.docx", code=1) == [
                (orphan, "error"), (orphan, "error")]

        # The same non-decimal ID on both sides cannot make the note reachable.
        invalid_pair = variant("invalid-note-id.docx", {
            **base,
            "word/document.xml": body.replace(note_ref, b'<w:footnoteReference w:id="x"/>'),
            "word/footnotes.xml": base["word/footnotes.xml"].replace(
                b'<w:footnote w:id="1">', b'<w:footnote w:id="x">'),
        })
        invalid = json.loads(cli("check", invalid_pair, "--no-config", "--json", code=1).stdout)
        assert sorted((f["code"], f["severity"], f["message"]) for f in invalid["files"][0]["findings"]) == [
            ("FTN001", "error", "footnote reference has non-decimal w:id (value='x')"),
            ("FTN002", "error", "footnote definition has non-decimal w:id (value='x')"),
        ]

        # Same path, part and code. Restore the reference to note 1 and remove
        # the one to note 2. A baseline accepting note 1 must expose note 2.
        def drop_reference(note_id):
            reference = f'<w:footnoteReference w:id="{note_id}"/>'.encode()
            assert body.count(reference) == 1
            return variant("note-item.docx", {**base, "word/document.xml": body.replace(reference, b"")})

        note_doc = drop_reference(1)
        note_baseline = work / "note-baseline.json"
        cli("check", note_doc, "--no-config", "--write-baseline", note_baseline)
        note_args = ("check", note_doc, "--no-config", "--json", "--baseline", note_baseline)
        control = json.loads(cli(*note_args).stdout)["files"][0]
        assert control["findings"] == []
        hidden, = control["suppressed"]
        assert (hidden["code"], hidden["suppressed_because"]) == ("FTN002", "in baseline")
        assert "id=1" in hidden["message"].split()
        drop_reference(2)
        changed = json.loads(cli(*note_args, code=1).stdout)["files"][0]
        assert changed["suppressed"] == []
        fresh, = changed["findings"]
        assert (fresh["code"], fresh["severity"], fresh["part"]) == ("FTN002", "error", hidden["part"])
        assert "id=2" in fresh["message"].split()

        def assert_macro_refusal(report):
            assert [(f["code"], f["severity"]) for f in report["findings"]] == [("PKG006", "error")]
            statuses = {item["id"]: item["status"] for item in report["coverage"]["items"]}
            assert statuses.pop("package.read") == "checked"
            assert statuses.pop("pptx.package-integrity") == "checked"
            assert {"pptx.slide-order", "pptx.off-slide-geometry", "pptx.text-overflow"} <= statuses.keys()
            assert set(statuses.values()) == {"unsupported"}, statuses

        # A macro extension refuses even an ordinary presentation with known geometry findings.
        macro_path = work / "deck.pptm"
        shutil.copyfile(deck, macro_path)
        refused = json.loads(cli("check", macro_path, "--no-config", "--json", "--coverage",
                                 code=1).stdout)["files"][0]
        assert_macro_refusal(refused)

        # Change only the main part's content type. Neither the bytes nor the .pptx suffix
        # supply a macro extension, so refusal here depends on the declaration.
        with ZipFile(deck) as z:
            macro_parts = {name: z.read(name) for name in z.namelist()}
        types = macro_parts["[Content_Types].xml"]
        ordinary_type = b"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
        macro_type = b"application/vnd.ms-powerpoint.presentation.macroEnabled.main+xml"
        assert types.count(ordinary_type) == 1
        macro_parts["[Content_Types].xml"] = types.replace(ordinary_type, macro_type)
        macro_pptx = variant("macro-content.pptx", macro_parts)
        byte_report = verify(macro_pptx.read_bytes())
        assert byte_report.exit_code == 1
        assert_macro_refusal(byte_report.to_dict())
        assert found(macro_pptx, code=1) == [("PKG006", "error")]

        compared = json.loads(cli("check", macro_pptx, "--against", deck, "--no-config",
                                  "--json", code=1).stdout)["files"][0]["findings"]
        assert sorted((f["code"], f["severity"]) for f in compared) == [
            ("FID000", "error"), ("PKG006", "error")]
        # The ordinary .pptx comparison refusal also emits FID000, but says layout ran.
        comparison_reason = next(f["message"] for f in compared if f["code"] == "FID000")
        assert "macro-enabled PowerPoint" in comparison_reason, comparison_reason

        # Check both suffix-only copies and fixtures with the template or slide-show main type.
        deck_kinds = root / "evidence/pptx-deck-kinds/outputs"
        deck_paths = [deck]
        for suffix in (".potx", ".ppsx"):
            copy_path = work / ("copy" + suffix)
            shutil.copyfile(deck, copy_path)
            deck_paths.extend((copy_path, deck_kinds / ("deck" + suffix)))
        controls = json.loads(cli("check", *deck_paths,
                                  "--no-config", "--fail-on", "warn", "--json", code=1).stdout)
        assert [file["path"] for file in controls["files"]] == [str(path) for path in deck_paths]
        presentation, *variants = [file["findings"] for file in controls["files"]]
        assert {"PPT004", "PPT006"} <= {f["code"] for f in presentation}
        assert all(findings == presentation for findings in variants)

        # 0.14.2. A comment beside the custom XML root has no location in the
        # serialized copy. Refusal must leave no output or original node text.
        outside = variant("outside-root.docx", {
            **template_parts,
            "word/document.xml": template_parts["word/document.xml"].replace(
                "/ns0:Contract[1]/ns0:AcmeClient[1]", "/comment()"),
            "customXml/item1.xml": "<!--PrivateMarker-->" + template_parts["customXml/item1.xml"],
        })
        destination = work / "outside-root"
        refusal = cli("anonymize", outside, "-o", destination, "--json", code=2)
        assert "outside the store root" in refusal.stderr
        assert "PrivateMarker" not in refusal.stdout + refusal.stderr
        assert not destination.exists() or not any(destination.iterdir())

        # One malformed ID is an error even without a collision.
        insertion = f'<w:ins w:id="+01" {rev}><w:r><w:t>Edit</w:t></w:r></w:ins>'
        assert found(minimal("decimal-id.docx", insertion)) == []
        invalid_id = minimal("bad-id.docx", insertion.replace("+01", "bad"))
        assert found(invalid_id, code=1) == [("REV004", "error")]

        # A typo in the ignore scope must never become a global exception.
        ignore = '[[ignore]]\ncode = "CMT005"\nreason = "old files only"\n'
        config.write_text(ignore + 'paths = ["archive/**"]\n', encoding="utf-8")
        refused = cli("check", edited, "--config", config, code=2)
        assert "ignore[0]" in refused.stderr and "paths" in refused.stderr
        config.write_text(ignore + 'path = "archive/**"\n', encoding="utf-8")
        scoped = json.loads(cli("check", edited, "--config", config, "--json", code=1).stdout)
        assert [f["code"] for f in scoped["files"][0]["findings"]] == ["CMT005"]
    print(f"Installed {args.version}: source-byte parity, REV001 mark/content and third-occurrence controls, "
          "renamed main part, unreferenced malformed part, Strict and comment-story controls, "
          "STY002 next/basedOn, XML001 depth limit, FID003 tracked-deletion controls, "
          "FID006/FID007 tracked note and header edits, "
          "0.4.7 FID007 next to a pending revision, TXT002, FID011 and INT001, "
          "0.4.8 expectations from the CLI, config and API with EXP001, "
          "0.4.9 FID012 tracked additions per story and its expectation, "
          "0.5.0 anonymize of a pair with its findings reproduced, "
          "0.5.1 FID013 on a sentence replaced to change one word, not on a phrase, "
          "0.5.2 anonymize of a firm's schema with its binding kept, "
          "0.6.0 mcp over stdio: compare equal to the CLI report, a URL refused, "
          "0.7.0 PKG010 on a Codex output and fix repairing it to a clean copy, "
          "0.8.0 FID014 for the paragraph a tracked and an untracked edit change, "
          "0.8.1 anonymize refusing its own input and replacing a firm's attribute value, "
          "fix refusing a part whose root contradicts its relationship, FID014 reading "
          "a non-breaking hyphen, segment-wise ** globs, "
          "0.8.2 anonymize replacing a custom XML element name and a VML link in a "
          "part that is not well-formed, a reflowed comment not lost, "
          "0.8.3 PKG011 and REL004 on a repeated Override and relationship Id, a "
          "config that is not TOML exiting 2, empty .pptx lines as tall as their marks, "
          "0.8.4 PKG012 on an escaped Override name, an Override in capitals covering "
          "its part, a box with no room and text without metrics reported, "
          "0.9.0 PKG011 and a REL002 WARN on a deck, a SharePoint namespace name read, "
          "0.10.0 CMT007 on a comment marked twice, --introduced setting aside what the "
          "source already had from the CLI, Python and mcp but not a new repeat or lost "
          "content, FID015 on a lost bookmark a field points at, FID016 on a field "
          "written as text and its expectation, "
          "0.12.0 fonttools only in the [pptx] extra with Doctor ready without it, "
          "verify() from a path and from bytes with its schema, --json-out beside the human report, "
          "two reports refused one file and a destination spelled as a directory refused, "
          "0.11.0 CMT003/CMT005 on a text box whose reference is only in its fallback, "
          "FID001 ERROR for a reference moved into the fallback and only warnings for a "
          "dropped fallback, FTN002 on an ordinary footnote 0, reports refused over the "
          "baseline, an unrelated .docx and a hard link, FID000 not baselined, "
          "FID009/FID010 and their coverage, "
          "both entry points, clean/findings/usage exits, JSON, coverage, "
          "END001-END003 and FID000 for a missing endnotes relationship, invalid note IDs and "
          "duplicate orphan definitions, first additions, summary-only, baseline v4, v1 through v3 rejection, "
          "new-file regression, SARIF, config and archive policy, 0.14.1 PKG006 on a .pptm path "
          "and macro content in bytes and .pptx paths, unsupported layout, FID000 on macro "
          "comparison, matching .pptx, .potx and .ppsx findings, 0.14.2 anonymize refusing "
          "bindings outside the store root without disclosing node text, REV004 on an "
          "invalid revision ID, rejection of misspelled ignore scopes, "
          "0.17.0 repeated batch labels and limits on reused packages passed")


if __name__ == "__main__":
    main()
