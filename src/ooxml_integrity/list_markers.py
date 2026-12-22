"""FID019: list markers an edit turned into the text of a character reference.

A bullet is the character in ``w:lvlText/@w:val``. A tool that reads
``numbering.xml`` and escapes it again while writing turns ``&#8226;`` into
``&amp;#8226;``, and Word then prints the seven characters "&#8226;" in front of
every item of the list. TXT002 warns about such text in one file, where a
document that teaches XML looks the same. The source settles it: when the
marker reads "&#8226;" and the source defines the marker that text decodes to,
the edit escaped it.

Reported once per marker, and only when a paragraph of the edited file shows
it. Word stores nine levels for a list that uses one, and a level nothing uses
prints nothing. A paragraph names its list in ``w:numPr`` or through its style.
Ids are not compared: producers renumber lists. A marker the source already had
in this form, and one the source never had, are left to TXT002.
"""
from __future__ import annotations

import collections
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from lxml import etree

from .comments import numbering_part, styles_part
from .finding import ERROR, Finding
from .xmlutil import alternative_branch, fromstring as parse_xml

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_REFERENCE = re.compile(r"&(?:#([0-9]+)|#[xX]([0-9a-fA-F]+)|(amp|lt|gt|quot|apos));")
_NAMED = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}


def decoded(text: str) -> str:
    """`text` with each character reference it spells out replaced, once."""
    def character(match: re.Match) -> str:
        decimal, hexadecimal, name = match.groups()
        if name:
            return _NAMED[name]
        digits = (decimal or hexadecimal).lstrip("0")
        # Seven digits hold every code point; longer ones never reach int().
        if not digits or len(digits) > 7:
            return match.group()
        value = int(digits, 10 if decimal else 16)
        if value > 0x10FFFF or 0xD800 <= value <= 0xDFFF:
            return match.group()
        return chr(value)

    return _REFERENCE.sub(character, text)


@dataclass
class ListMarkers:
    part: str = ""
    #: the marker text of every level the numbering part defines
    defined: frozenset[str] = frozenset()
    #: marker text -> paragraphs that show it
    shown: collections.Counter = field(default_factory=collections.Counter)
    #: why the markers could not be read; check() reports the broken part
    problem: str = ""


def _value(node, *path: str) -> str | None:
    for tag in path:
        node = node.find(W + tag) if node is not None else None
    return None if node is None else node.get(W + "val")


@dataclass
class _List:
    levels: dict[str | None, str]
    #: paragraph style -> the level it stands for
    styles: dict[str | None, str | None]


def _levels(parent) -> _List:
    out = _List({}, {})
    for level in parent.findall(W + "lvl"):
        index = level.get(W + "ilvl")
        out.levels[index] = _value(level, "lvlText") or ""
        style = _value(level, "pStyle")
        if style:
            out.styles[style] = index
    return out


class _Inherited(NamedTuple):
    number: str | None = None
    level: str | None = None
    #: the style that names the list
    style: str | None = None


class _Numbering:
    def __init__(self, numbering, styles) -> None:
        self.styles = {} if styles is None else {
            s.get(W + "styleId"): s for s in styles.findall(W + "style")}
        self._known: dict[str | None, _Inherited] = {}
        self.default = next((name for name, s in self.styles.items()
                             if s.get(W + "type") == "paragraph"
                             and s.get(W + "default") in ("1", "true", "on")), None)
        abstracts = {a.get(W + "abstractNumId"): a for a in numbering.findall(W + "abstractNum")}
        self.lists: dict[str | None, _List] = {}
        targets = {n.get(W + "numId"): _value(n, "abstractNumId") for n in numbering.findall(W + "num")}
        # A list style keeps its levels in one abstractNum. The others that
        # use the style only name it.
        linked = {_value(a, "styleLink"): a for a in abstracts.values()
                  if _value(a, "styleLink")}
        for num in numbering.findall(W + "num"):
            number = num.get(W + "numId")
            abstract = abstracts.get(targets[number])
            if abstract is None:
                continue
            link = _value(abstract, "numStyleLink")
            if link:
                style = self.styles.get(link)
                through = _value(style, "pPr", "numPr", "numId") if style is not None else None
                abstract = linked.get(link, abstracts.get(targets.get(through), abstract))
            found = _levels(abstract)
            for override in num.findall(W + "lvlOverride"):
                own = _levels(override)
                found.levels.update(own.levels)
                found.styles.update(own.styles)
            self.lists[number] = found

    def _inherited(self, style: str | None) -> _Inherited:
        """What a paragraph style says about its list, nearest style first."""
        waiting: list[str] = []
        while style is not None and style in self.styles and style not in self._known:
            self._known[style] = _Inherited()  # a basedOn cycle ends here
            waiting.append(style)
            style = _value(self.styles[style], "basedOn")
        found = self._known.get(style, _Inherited())
        for name in reversed(waiting):
            properties = self.styles[name].find(W + "pPr/" + W + "numPr")
            if properties is not None:
                number, level = _value(properties, "numId"), _value(properties, "ilvl")
                found = _Inherited(found.number if number is None else number,
                                   found.level if level is None else level,
                                   found.style if number is None else name)
            self._known[name] = found
        return found

    def marker(self, paragraph) -> str | None:
        own = paragraph.find(W + "pPr/" + W + "numPr")
        number = _value(own, "numId") if own is not None else None
        level = _value(own, "ilvl") if own is not None else None
        style = _value(paragraph, "pPr", "pStyle") or self.default
        inherited = self._inherited(style)
        found = self.lists.get(inherited.number if number is None else number)
        if found is None:  # no list, or numId 0, which removes an inherited one
            return None
        if level is None:
            # A level can name the style it numbers. That wins over the
            # style's own w:ilvl (ISO/IEC 29500-1, 17.9.3).
            level = found.styles.get(style, found.styles.get(inherited.style, inherited.level))
        return found.levels.get(level or "0")


def read(parts: dict[str, bytes], trees: Mapping[str, Any] | None, *,
         names: set[str], main: str, stories: Iterable[Any] = ()) -> ListMarkers:
    """The markers a document defines, and those the paragraphs of `stories` show."""
    try:
        part = numbering_part(parts, names=names, main=main)
        if part is None:
            return ListMarkers()
        root = _root(parts, trees, part, "numbering")
    except (KeyError, ValueError, etree.XMLSyntaxError) as e:
        return ListMarkers(problem=f"numbering could not be read: {e}")
    try:
        style_part = styles_part(parts, names=names, main=main)
        styles = _root(parts, trees, style_part, "styles") if style_part is not None else None
    except (KeyError, ValueError, etree.XMLSyntaxError):
        # check() reports the styles part. Lists named by paragraphs still read.
        styles = None
    numbering = _Numbering(root, styles)
    shown: collections.Counter = collections.Counter()
    for story in stories:
        for paragraph in story.iter(W + "p"):
            if alternative_branch(paragraph):
                continue
            marker = numbering.marker(paragraph)
            if marker:
                shown[marker] += 1
    defined = frozenset(level.get(W + "val") or "" for level in root.iter(W + "lvlText"))
    return ListMarkers(part, defined - {""}, shown)


def _root(parts: dict[str, bytes], trees: Mapping[str, Any] | None, part: str, kind: str):
    root = trees.get(part) if trees is not None else None
    if root is None:
        root = parse_xml(parts[part])
    if root.tag != W + kind:
        raise ValueError(f"{part} is related as {kind} but has root {root.tag!r}")
    return root


def assess(source: ListMarkers, edited: ListMarkers) -> list[Finding]:
    out = []
    for marker, count in sorted(edited.shown.items()):
        before = decoded(marker)
        if before == marker or marker in source.defined or before not in source.defined:
            continue
        out.append(Finding(
            "FID019", ERROR,
            f"the list marker {before!r} now reads {marker!r}: its character reference was "
            f"escaped again, and Word prints that text in front of {count} "
            f"paragraph{'' if count == 1 else 's'}",
            part=edited.part,
            extra={"before": before, "after": marker, "paragraphs": count,
                   # One more item in the same list is the same finding.
                   "item": {"before": before, "after": marker}},
        ))
    return out
