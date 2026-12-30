"""SARIF 2.1.0 output, so findings land in a pull request instead of a log.

A CI job that fails with a message in its log makes someone open the log. A
SARIF report uploaded with `github/codeql-action/upload-sarif` puts the finding
on the changed line, in the review, where the person who caused it is already
looking. That is the whole reason this file exists; nothing here is clever.

Two decisions worth stating:

**Suppressed findings are still emitted, marked suppressed.** SARIF has a
`suppressions` field for exactly this. A report that silently omits what a
baseline or an ignore hid is a report you cannot audit, and the point of
requiring a reason for every ignore is lost if the reason never appears
anywhere.

**`level` follows the severity after policy, not before.** If a project lowered
a rule to a note, the review should show a note. The original severity is kept
in the result's properties so nothing is lost, and `tool.driver.rules` always
records each rule's canonical description, `helpUri` and default level rather
than latching whichever finding instance happened to appear first.
"""
from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from . import __version__
from .finding import ERROR, INFO, WARN, Finding, Severity

SARIF_VERSION = "2.1.0"
SCHEMA = ("https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/"
          "Schemata/sarif-schema-2.1.0.json")
INFO_URI = "https://github.com/Dmitry-Kov/ooxml-integrity"
RULES_HELP_URI = f"{INFO_URI}/blob/main/docs/rules.md"

#: SARIF has error / warning / note / none.
LEVELS = {Severity.ERROR: "error", Severity.WARN: "warning",
          Severity.INFO: "note"}

#: Canonical short description and default severity for every rule code.
#: Rules whose instances vary in severity (e.g. STY001 error for paragraph/table
#: styles vs warning for character styles) list their primary gate severity here
#: while each SARIF result carries its own instance `level`.
RULE_METADATA: dict[str, tuple[Severity, str]] = {
    "PKG000": (ERROR, "Input file not found or unreadable."),
    "PKG001": (ERROR, "Corrupt ZIP archive entry."),
    "PKG002": (ERROR, "Unreadable or unsupported ZIP archive structure."),
    "PKG003": (ERROR, "Missing [Content_Types].xml package manifest."),
    "PKG004": (ERROR, "[Content_Types].xml Override points to a missing part."),
    "PKG005": (ERROR, "Archive member has no declared content type in [Content_Types].xml."),
    "PKG006": (ERROR, "Main document part is missing, unparseable, or not WordprocessingML."),
    "PKG007": (ERROR, "Archive exceeds a configured resource or decompression budget."),
    "PKG008": (ERROR, "Unsafe, non-canonical, or duplicate archive part name."),
    "PKG009": (ERROR, "Strict Open XML namespace is unsupported; semantic checks did not run."),
    "PKG010": (ERROR, "Related part is declared with a content type incompatible with its relationship."),
    "PKG011": (ERROR, "Duplicate Default extension or Override part name in [Content_Types].xml."),
    "PKG012": (ERROR, "Invalid or unreserved percent-encoding in an Override PartName."),
    "XML001": (ERROR, "XML part is not well-formed or exceeded safe parser limits."),
    "REL001": (ERROR, "Missing, invalid, or ambiguous package officeDocument entry point."),
    "REL002": (ERROR, "Relationship reference cannot be resolved or points to a missing part."),
    "REL003": (INFO, "Internal relationship is declared but unreferenced in its source part."),
    "REL004": (ERROR, "Duplicate relationship Id within the same .rels part."),
    "STY001": (ERROR, "Document references an undefined paragraph, table, or character style."),
    "STY002": (WARN, "Style definition references an undefined basedOn, next, or linked style."),
    "STY003": (ERROR, "The styles relationship is malformed, ambiguous or external, or the related part is not a styles part."),
    "NUM001": (ERROR, "A paragraph or its style references numId when no numbering part is related."),
    "NUM002": (ERROR, "numId of a paragraph or its style has no matching w:num definition in the related numbering part."),
    "NUM003": (ERROR, "Numbering w:num references a missing w:abstractNum definition."),
    "NUM004": (WARN, "Paragraph numbering level ilvl is not defined on its abstractNum."),
    "NUM005": (ERROR, "The numbering relationship is malformed, ambiguous or external, or the related part is not a numbering part."),
    "FTN001": (ERROR, "Footnote reference has no matching definition in the related footnotes part."),
    "FTN002": (ERROR, "Ordinary footnote is defined in the related footnotes part but never referenced."),
    "FTN003": (ERROR, "Related footnotes part or relationship could not be resolved or parsed."),
    "END001": (ERROR, "Endnote reference has no matching definition in the related endnotes part."),
    "END002": (ERROR, "Ordinary endnote is defined in the related endnotes part but never referenced."),
    "END003": (ERROR, "Related endnotes part or relationship could not be resolved or parsed."),
    "CMT001": (ERROR, "commentRangeStart has no matching commentRangeEnd in the same story."),
    "CMT002": (ERROR, "commentRangeEnd has no matching commentRangeStart in the same story."),
    "CMT003": (ERROR, "Comment range has no matching commentReference in the same story."),
    "CMT004": (ERROR, "Comment marker in a story has no definition in the related comments part."),
    "CMT005": (ERROR, "Comment is defined in comments.xml but anchored nowhere in any story."),
    "CMT006": (ERROR, "Related comments part or relationship could not be resolved or parsed."),
    "CMT007": (ERROR, "Duplicate commentRangeStart, commentRangeEnd, or commentReference for one id in a story."),
    "CMT008": (ERROR, "A referenced comment id has multiple definitions in the related comments part."),
    "CMT009": (ERROR, "A comment definition or marker has a missing or non-decimal w:id."),
    "CMT010": (WARN, "The end of a comment range precedes its start in the same text flow."),
    "REV001": (ERROR, "Duplicate revision w:id outside the verified paragraph-mark/content pair."),
    "REV002": (ERROR, "The nearest insertion or deletion around w:t is a deletion."),
    "REV003": (ERROR, "The nearest insertion or deletion around w:delText is an insertion."),
    "REV004": (ERROR, "A revision has a missing or non-decimal w:id."),
    "REV005": (ERROR, "A move range lacks one ordered start and end with the same decimal w:id."),
    "REV006": (ERROR, "A tracked move lacks a unique source and destination linked by w:name."),
    "REV007": (ERROR, "An inline move falls outside its range or inside multiple ranges of its kind."),
    "REV008": (ERROR, "A header or footer could not be resolved for revision checks."),
    "TBL001": (ERROR, "Table is missing a required w:tblGrid column definition."),
    "TBL002": (WARN, "Table row effective cell span does not match w:tblGrid column count."),
    "SDT001": (ERROR, "Structured document tag (content control) has no w:sdtPr properties."),
    "SDT002": (ERROR, "Structured document tag (content control) has no w:sdtContent payload."),
    "TXT001": (WARN, "Text run has leading or trailing XML whitespace without xml:space=\"preserve\"."),
    "TXT002": (WARN, "Decoded text contains literal numeric character entity spellings (possible double escaping)."),
    "TXT003": (WARN, "Deleted text has unprotected XML edge whitespace that can be lost on rejection."),
    "FID000": (ERROR, "Requested --against source fidelity comparison could not be performed or completed."),
    "FID001": (ERROR, "Construct count decreased relative to the source document."),
    "FID002": (INFO, "Construct count increased relative to the source document."),
    "FID003": (ERROR, "Main-document visible and tracked-deleted text volume dropped below 95% of source."),
    "FID004": (ERROR, "Source comment body text is missing or altered untracked in the edited document."),
    "FID005": (ERROR, "Source footnote body text is missing or altered untracked in the edited document."),
    "FID006": (ERROR, "Source endnote body text is missing or altered untracked in the edited document."),
    "FID007": (ERROR, "Source header or footer story is missing or altered untracked in its section slot."),
    "FID008": (ERROR, "Tracked construct count decreased in an effective header or footer slot."),
    "FID009": (ERROR, "Literal pending insertion or deletion text was lost despite equal wrapper counts."),
    "FID010": (ERROR, "Fewer footnote or endnote bodies retain pending revision markup than in the source."),
    "FID011": (WARN, "New characters were added inside an existing author's pending insertion wrapper."),
    "FID012": (INFO, "New tracked revision contexts added by the edit, grouped by story, kind, and author."),
    "FID013": (WARN, "Tracked replacement deletes and re-inserts more unchanged words than changed words."),
    "FID014": (INFO, "Paragraph text changed relative to the source document."),
    "FID015": (ERROR, "Bookmark present in the source document was lost."),
    "FID016": (ERROR, "Fields present in the source document were lost."),
    "FID017": (ERROR, "Two review comments exchanged the passages they annotate."),
    "FID018": (ERROR, "A pending tracked edit disappeared or its review metadata changed."),
    "FID019": (ERROR, "A list marker became the literal text of a character reference."),
    "FID020": (WARN, "List items no longer show the number or bullet their paragraph style gave them."),
    "FID021": (ERROR, "A review comment moved between two preserved passages."),
    "PPT000": (ERROR, "Presentation text measurement could not run (missing fonttools or fonts)."),
    "PPT001": (ERROR, "Presentation text overflows the height of its shape beyond tolerance."),
    "PPT002": (WARN, "Presentation text borderline overflows its shape height (up to 5%)."),
    "PPT003": (ERROR, "Presentation line exceeds usable shape width without wrapping."),
    "PPT004": (WARN, "Presentation shape extends past or sits outside the slide canvas."),
    "PPT005": (WARN, "Presentation shape requests shrink-to-fit without a stored fontScale."),
    "PPT006": (WARN, "Two text-bearing presentation shapes overlap."),
    "PPT007": (INFO, "Presentation font is unavailable locally; text metrics use a substitute or fallback."),
    "INT001": (ERROR, "An internal check raised an unexpected exception and did not complete."),
    "EXP001": (ERROR, "A required declared expectation matched no finding."),
}


def _uri(path: str) -> str:
    p = str(path).replace(os.sep, "/")
    # A literal # or ? is part of the filename, never a fragment or query.
    return quote(p.removeprefix("./"), safe="/:", errors="surrogateescape")


def _rule_descriptor(f: Finding) -> dict[str, Any]:
    meta = RULE_METADATA.get(f.code)
    if meta is None:
        return {
            "id": f.code,
            "shortDescription": {"text": f.code},
            "defaultConfiguration": {"level": LEVELS[f.severity]},
        }
    default_severity, summary = meta
    return {
        "id": f.code,
        "shortDescription": {"text": summary},
        "helpUri": RULES_HELP_URI,
        "defaultConfiguration": {"level": LEVELS[default_severity]},
    }


def _result(file: str, f: Finding, suppressed_why: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {
        "ruleId": f.code,
        "level": LEVELS[f.severity],
        "message": {"text": f.message},
        "locations": [{
            "physicalLocation": {
                "artifactLocation": {"uri": _uri(file)},
                # No line numbers: the artifact is a zip of XML, and a line in
                # word/document.xml is not something a reviewer can act on.
                # The location within the package goes in the message and in
                # properties instead.
            }
        }],
        "properties": {"severity": f.severity.value},
    }
    if f.original_severity is not None and f.original_severity != f.severity:
        out["properties"]["originalSeverity"] = f.original_severity.value
    if f.where:
        out["properties"]["where"] = f.where
    if f.part:
        out["properties"]["part"] = f.part
    if suppressed_why:
        out["suppressions"] = [{
            "kind": "external",
            "justification": suppressed_why,
        }]
    return out


def build(results: dict[str, list[Finding]],
          suppressed: dict[str, list[tuple[Finding, str]]] | None = None,
          ) -> dict[str, Any]:
    """A SARIF log for one run over several files."""
    suppressed = suppressed or {}
    rules: dict[str, dict[str, Any]] = {}
    out_results: list[dict[str, Any]] = []

    def note_rule(f: Finding) -> None:
        if f.code not in rules:
            rules[f.code] = _rule_descriptor(f)

    for file, findings in results.items():
        for f in findings:
            note_rule(f)
            out_results.append(_result(file, f))
    for file, pairs in suppressed.items():
        for f, why in pairs:
            note_rule(f)
            out_results.append(_result(file, f, suppressed_why=why))

    return {
        "$schema": SCHEMA,
        "version": SARIF_VERSION,
        "runs": [{
            "tool": {"driver": {
                "name": "ooxml-integrity",
                "version": __version__,
                "informationUri": INFO_URI,
                "rules": [rules[k] for k in sorted(rules)],
            }},
            "results": out_results,
        }],
    }
