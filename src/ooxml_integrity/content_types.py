"""The content type each relationship from the main document requires (PKG010),
and the root element of a part of that kind."""
from __future__ import annotations

import posixpath
from dataclasses import dataclass
from typing import Callable
from urllib.parse import unquote

from lxml import etree

from .comments import (
    ASCII_LOWER,
    DOCUMENT,
    STRICT,
    STRICT_DOCUMENT,
    _existing,
    _resolve,
    relationships_part,
)

CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_OR = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
_WP = "application/vnd.openxmlformats-officedocument.wordprocessingml."
WORD_MAIN = _WP + "document.main+xml"

#: Relationship type from the main document -> the content type Word writes
#: for its target. Word for Mac 16.113.4 refused Codex outputs whose
#: commentsExtended part was declared application/vnd.ms-word.commentsExtended+xml
#: and opened them with only that type corrected
#: (evidence/review-history-benchmark/word-check-content-type).
RELATED = {
    **{_OR + k: _WP + k + "+xml" for k in (
        "styles", "numbering", "settings", "webSettings", "fontTable",
        "footnotes", "endnotes", "header", "footer", "comments")},
    _OR + "theme": "application/vnd.openxmlformats-officedocument.theme+xml",
    "http://schemas.microsoft.com/office/2011/relationships/commentsExtended":
        _WP + "commentsExtended+xml",
    "http://schemas.microsoft.com/office/2016/09/relationships/commentsIds":
        _WP + "commentsIds+xml",
    "http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible":
        _WP + "commentsExtensible+xml",
    "http://schemas.microsoft.com/office/2011/relationships/people":
        _WP + "people+xml",
}

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_W15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"
_ROOT = {
    "styles": _W + "styles", "numbering": _W + "numbering",
    "settings": _W + "settings", "webSettings": _W + "webSettings",
    "fontTable": _W + "fonts", "footnotes": _W + "footnotes",
    "endnotes": _W + "endnotes", "header": _W + "hdr", "footer": _W + "ftr",
    "comments": _W + "comments",
    "theme": "{http://schemas.openxmlformats.org/drawingml/2006/main}theme",
    "commentsExtended": _W15 + "commentsEx",
    "commentsIds": "{http://schemas.microsoft.com/office/word/2016/wordml/cid}commentsIds",
    "commentsExtensible":
        "{http://schemas.microsoft.com/office/word/2018/wordml/cex}commentsExtensible",
    "people": _W15 + "people",
}
#: Relationship type in RELATED -> the root element of a part of that kind
#: (ECMA-376 Part 1, [MS-DOCX]).
ROOTS = {kind: _ROOT[kind.rsplit("/", 1)[-1]] for kind in RELATED}


def part_key(name: str | None) -> str:
    """A part name or Override PartName as compared: unescaped, without the
    leading slash, ASCII-case-insensitively."""
    return unquote((name or "").lstrip("/")).translate(ASCII_LOWER)


def covered(name: str | None) -> str:
    """A part name or Override PartName as Word matches one to the other for a
    content type: ASCII letters without regard to case, not unescaped. Word for
    Mac refuses a package whose Override escapes an unreserved character
    (evidence/docx-case-overrides), so an escaped name covers nothing."""
    return (name or "").translate(ASCII_LOWER)


def media_type(value: str | None) -> str:
    """A content type without parameters, compared ASCII-case-insensitively."""
    return (value or "").split(";", 1)[0].strip().translate(ASCII_LOWER)


@dataclass(frozen=True)
class Pair:
    """One relationship of a known type and what the package declares for its target."""

    relationship: str
    relationship_type: str
    part: str
    declared: tuple[str, ...]     # empty: no content type at all (PKG005)
    expected: str

    @property
    def mismatch(self) -> bool:
        return bool(self.declared) and media_type(self.expected) not in map(
            media_type, self.declared)


@dataclass(frozen=True)
class Related:
    """The pairs read, or why none could be: `skipped` or `unsupported`."""

    pairs: tuple[Pair, ...] = ()
    skipped: str = ""
    unsupported: str = ""


def declared_types(types: etree._Element) -> Callable[[str], tuple[str, ...]]:
    """Index the package's Override and Default declarations for part lookups."""
    defaults = {d.get("Extension", "").lower(): d.get("ContentType") or ""
                for d in types.findall(CT + "Default")}
    named = {covered(o.get("PartName")) for o in types.findall(CT + "Override")}
    overrides: dict[str, list[str]] = {}
    for o in types.findall(CT + "Override"):
        overrides.setdefault(part_key(o.get("PartName")), []).append(
            o.get("ContentType") or "")

    def declared(name: str) -> tuple[str, ...]:
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if covered("/" + name) not in named and ext not in defaults:
            return ()
        return tuple(overrides.get(part_key(name)) or [defaults[ext]])

    return declared


def related(parts: dict[str, bytes], trees: dict, main: str, *,
            names: set[str] | None = None) -> Related:
    """Relationships from the main document whose type has one content type.

    Only a plain document main part is read: a template or macro-enabled main
    part is `unsupported`, and Strict, a missing or unreadable main part, its
    relationship part or `[Content_Types].xml` is `skipped`. An override applies
    to its part name ASCII-case-insensitively, else the extension default; a
    part neither covers has no content type, as for PKG005 (see `covered`).
    """
    types = trees.get("[Content_Types].xml")
    if types is None:
        return Related(skipped="[Content_Types].xml was missing or could not be parsed")
    document = trees.get(main)
    if document is not None and document.tag == STRICT_DOCUMENT:
        return Related(skipped=f"{main}: {STRICT}")
    if document is None or document.tag != DOCUMENT:
        return Related(skipped=f"{main} was missing, unreadable or not a "
                               "WordprocessingML document")
    declared = declared_types(types)
    main_types = declared(main)
    if [media_type(t) for t in main_types] != [media_type(WORD_MAIN)]:
        return Related(unsupported=(
            f"{main} is declared as {', '.join(main_types) or 'nothing'}; only a "
            "document main part is read, not a template or macro-enabled one"))
    rels_name = relationships_part(main)
    if rels_name not in parts:
        return Related()
    rels = trees.get(rels_name)
    if rels is None:
        return Related(skipped=f"{rels_name} could not be parsed")
    all_names = set(parts) if names is None else names
    pairs = []
    for rel in rels.findall(REL + "Relationship"):
        kind = rel.get("Type") or ""
        if kind not in RELATED or rel.get("TargetMode") == "External":
            continue
        resolved = _resolve(rel.get("Target") or "", posixpath.dirname(main))
        part = (_existing((resolved, unquote(resolved)), all_names)
                if resolved is not None else None)
        if part is not None:                 # REL002 reports a missing target
            pairs.append(Pair(rel.get("Id") or "", kind, part, declared(part),
                              RELATED[kind]))
    return Related(tuple(pairs))
