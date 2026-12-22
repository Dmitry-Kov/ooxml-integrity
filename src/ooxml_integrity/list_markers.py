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
prints nothing. A marker the source never had is left to TXT002.

The source may define both the marker and its reference spelled out. Then what
counts is what the reader saw: the paragraphs at a level of the edited file are
found again in the source, by their text and then by their place, and the marker
they had there decides. Producers renumber lists, so ids are asked only when no
paragraph of the level was there before.

Which marker a paragraph shows follows Word for Mac 16.118, asked with synthetic
documents (evidence/docx-list-marker-resolution/word):

- Ids are numbers: "02" is 2. Of two definitions with one id the last counts.
  ``w:numId`` 0 is no list, even when a list 0 is defined.
- The list and the level come, each on its own, from the paragraph, its style and
  that style's parents, then the default style and ``w:docDefaults``; in a table
  also from the table style. Without a level it is 0.
- A level belongs to one paragraph style: the one its ``w:pStyle`` names if that
  style uses the level, else the first in ``styles.xml`` that names it. Another
  style that names it has no list at all.
- ``w:lvlOverride`` replaces a level. ``w:numStyleLink`` leads to the abstract
  list with that ``w:styleLink``.
- Of ``mc:AlternateContent`` Word reads the first ``mc:Choice`` whose namespaces
  it knows, else the ``mc:Fallback``.

A part that cannot be read makes the comparison incomplete, which is an error
(FID000), not a clean result.
"""
from __future__ import annotations

import collections
import difflib
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from lxml import etree

from .comments import numbering_part, styles_part
from .finding import ERROR, Finding
from .paragraphs import paragraph_text
from .review_ids import decimal_id
from .xmlutil import fromstring as parse_xml, word_children, word_find, word_reads

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
#: The coverage surface of this comparison, also named by its FID000.
SURFACE = "docx.fidelity.list-markers"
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


class _Level(NamedTuple):
    """A level as defined: one w:lvl, however many lists and paragraphs use it."""
    marker: str
    definition: int


class _Shown(NamedTuple):
    text: str
    level: _Level | None = None
    #: list id and level, as the document numbers them
    place: tuple[str | None, str | None] = (None, None)


@dataclass
class ListMarkers:
    part: str = ""
    #: marker text -> levels of the numbering part that define it
    defined: collections.Counter = field(default_factory=collections.Counter)
    #: marker text -> paragraphs that show it
    shown: collections.Counter = field(default_factory=collections.Counter)
    #: story -> its paragraphs, only when a marker here spells out a reference
    paragraphs: dict[str, list[_Shown]] = field(default_factory=dict)
    #: (list id, level) -> marker text, likewise
    levels: dict[tuple[str | None, str | None], str] = field(default_factory=dict)
    #: why the markers could not be read; check() reports the broken part
    problem: str = ""


def _children(node, tag: str) -> Iterator[Any]:
    return word_children(node, W + tag)


def _find(node, *path: str):
    return word_find(node, *(W + tag for tag in path))


def _value(node, *path: str) -> str | None:
    found = _find(node, *path)
    return None if found is None else found.get(W + "val")


def _number(value: str | None) -> str | None:
    """An id or level as a number; other text stays, and matches no definition."""
    return decimal_id(value) or value


# --- which level a paragraph uses ---------------------------------------------------

@dataclass
class _List:
    #: the w:abstractNum the list names, before any list style
    abstract: str | None
    levels: dict[str | None, _Level]
    #: level -> the paragraph style it names
    styles: dict[str | None, str | None]


class _Use(NamedTuple):
    """A list and a level, either of which may be left to a parent."""
    number: str | None = None
    level: str | None = None

    def over(self, parent: _Use) -> _Use:
        return _Use(parent.number if self.number is None else self.number,
                    parent.level if self.level is None else self.level)


_NO_LIST = _Use("0")


def _use(properties) -> _Use:
    """The w:numPr of a w:pPr."""
    return _Use(_number(_value(properties, "numPr", "numId")), _number(_value(properties, "numPr", "ilvl")))


class _Numbering:
    def __init__(self, numbering, styles) -> None:
        self.lists = self._read_lists(numbering)
        self.styles: dict[str | None, Any] = {}
        self.defaults = _Use()
        default: dict[str | None, str | None] = {}
        if styles is not None:
            self.defaults = _use(_find(styles, "docDefaults", "pPrDefault", "pPr"))
            for style in _children(styles, "style"):
                name, kind = style.get(W + "styleId"), style.get(W + "type")
                self.styles[name] = style
                if style.get(W + "default") in ("1", "true", "on"):
                    default[kind] = name
        self.default, self.default_table = default.get("paragraph"), default.get("table")
        paragraph_styles = [name for name, style in self.styles.items()
                            if style.get(W + "type") in ("paragraph", None)]
        # First without rivals, to see which styles really use the level that
        # names them. Those have it before any other style asks.
        self._owner: dict[tuple[str | None, str], str | None] | None = None
        self._uses: dict[str | None, _Use] = {}
        self._table_uses: dict[str | None, _Use] = {}
        reserved: dict[tuple[str | None, str], str | None] = {}
        for name in paragraph_styles:
            key = self._level_of(self._style_use(name))
            if key is not None and self.lists[self._uses[name].number].styles.get(key[1]) == name:
                reserved.setdefault(key, name)
        self._owner, self._uses = reserved, {}
        for name in paragraph_styles:
            self._style_use(name)

    @staticmethod
    def _read_lists(numbering) -> dict[str | None, _List]:
        abstracts = {_number(a.get(W + "abstractNumId")): a for a in _children(numbering, "abstractNum")}
        # A list style keeps its levels in one abstractNum. The others that
        # use the style only name it.
        linked = {_value(a, "styleLink"): a for a in abstracts.values() if _value(a, "styleLink")}
        definitions: dict[Any, int] = {}

        def read_level(level, marker: str | None) -> _Level:
            return _Level(marker or "", definitions.setdefault(level, len(definitions)))

        lists = {}
        for num in _children(numbering, "num"):
            target = _number(_value(num, "abstractNumId"))
            if target not in abstracts:
                continue
            abstract = abstracts[target]
            found = _List(target, {}, {})
            for level in _children(linked.get(_value(abstract, "numStyleLink"), abstract), "lvl"):
                index = _number(level.get(W + "ilvl"))
                found.levels[index] = read_level(level, _value(level, "lvlText"))
                found.styles[index] = _value(level, "pStyle")
            for override in _children(num, "lvlOverride"):
                index, level = _number(override.get(W + "ilvl")), _find(override, "lvl")
                if level is None:  # w:startOverride alone
                    continue
                # A level for another index leaves this one without a marker.
                own = _number(level.get(W + "ilvl")) in (None, index)
                found.levels[index] = read_level(level, _value(level, "lvlText") if own else "")
                found.styles[index] = _value(level, "pStyle") if own else None
            lists[_number(num.get(W + "numId"))] = found
        lists.pop("0", None)  # numId 0 removes a list; one with that id is never used
        return lists

    def _level_of(self, use: _Use) -> tuple[str | None, str] | None:
        """(abstract list, level): what only one paragraph style can have."""
        found = self.lists.get(use.number)
        return None if found is None else (found.abstract, use.level or "0")

    def _style_use(self, style: str | None) -> _Use:
        """The list a paragraph style gives its paragraphs."""
        chain: list[str | None] = []
        name = style
        while name in self.styles and name not in self._uses:
            self._uses[name] = _Use()  # a basedOn cycle ends here
            chain.append(name)
            name = _value(self.styles[name], "basedOn")
        for name in reversed(chain):
            parent = _value(self.styles[name], "basedOn")
            inherited = self._uses.get(parent, self.defaults)
            own = _use(_find(self.styles[name], "pPr"))
            use = own.over(inherited)
            asks = own != _Use() or (name == self.default and self.defaults != _Use())
            # The same list and level as the parent style is no second claim.
            if asks and not (parent in self._uses and use == inherited):
                key = self._level_of(use)
                if key is not None and self._owner is not None and self._owner.setdefault(key, name) != name:
                    use = _NO_LIST
            self._uses[name] = use
        return self._uses.get(style, self.defaults)

    def _table_use(self, paragraph) -> _Use:
        """The list the style of the table around a paragraph gives it."""
        table = next((a for a in paragraph.iterancestors(W + "tbl", W + "txbxContent")), None)
        if table is None or table.tag != W + "tbl":
            return _Use()
        style = name = _value(table, "tblPr", "tblStyle") or self.default_table
        if style not in self._table_uses:
            use, seen = _Use(), set()
            while name in self.styles and name not in seen:
                seen.add(name)
                use = use.over(_use(_find(self.styles[name], "pPr")))
                name = _value(self.styles[name], "basedOn")
            self._table_uses[style] = use
        return self._table_uses[style]

    def shown(self, paragraph) -> tuple[_Level | None, tuple[str | None, str | None]]:
        """The level a paragraph uses, and its list id and level number."""
        properties = _find(paragraph, "pPr")
        style = _value(properties, "pStyle")
        use = _use(properties).over(self._style_use(style if style in self.styles else self.default))
        if use.number is None:
            use = use.over(self._table_use(paragraph))
        found = self.lists.get(use.number)
        place = use.number, use.level or "0"
        return None if found is None else found.levels.get(place[1]), place

    def marker(self, paragraph) -> str | None:
        level, _ = self.shown(paragraph)
        return None if level is None else level.marker


def noted(document, notes, kind: str) -> Iterator[Any]:
    """The footnotes or endnotes of a notes part that the text refers to.

    Word shows no other note. `document` and `notes` are parts as stored.
    """
    used = dict.fromkeys(decimal_id(reference.get(W + "id")) for reference in document.iter(W + kind + "Reference")
                         if word_reads(reference))
    found: dict[str | None, list[Any]] = {}
    for note in notes.iter(W + kind):
        number = decimal_id(note.get(W + "id"))
        if number is not None and number in used and word_reads(note):
            found.setdefault(number, []).append(note)
    # In the order of the text: the order in the part is the producer's.
    for number in used:
        yield from found.get(number, ())


# --- comparison ---------------------------------------------------------------------

def read(parts: dict[str, bytes], trees: Mapping[str, Any] | None, *,
         names: set[str], main: str, stories: Iterable[Any] = ()) -> ListMarkers:
    """The markers a document defines, and those the paragraphs of `stories` show.

    `stories` are elements of the parts as stored, with every branch of
    mc:AlternateContent. Those with one tag, such as all footnotes, are one
    story when the paragraphs of two files are compared.
    """
    try:
        part = numbering_part(parts, names=names, main=main)
        if part is None:
            return ListMarkers()
        root = _root(parts, trees, part, "numbering")
    except (KeyError, ValueError, etree.XMLSyntaxError) as e:
        return ListMarkers(problem=f"numbering could not be read: {e}")
    styles, problem = None, ""
    try:
        style_part = styles_part(parts, names=names, main=main)
        if style_part is not None:
            styles = _root(parts, trees, style_part, "styles")
    except (KeyError, ValueError, etree.XMLSyntaxError) as e:
        # Lists that paragraphs name themselves are still read.
        problem = f"styles that can name a list could not be read: {e}"
    numbering = _Numbering(root, styles)
    out = ListMarkers(part, problem=problem)
    out.defined.update(text for level in root.iter(W + "lvlText")
                       if word_reads(level) and (text := level.get(W + "val")))
    # Few documents have such a marker. Only they need to be read paragraph by paragraph.
    spelled_out = any(decoded(marker) != marker for marker in out.defined)
    for element in stories:
        for paragraph in element.iter(W + "p"):
            if not word_reads(paragraph):
                continue
            level, place = numbering.shown(paragraph)
            if level is not None and level.marker:
                out.shown[level.marker] += 1
            if spelled_out:
                out.paragraphs.setdefault(element.tag, []).append(
                    _Shown(paragraph_text(paragraph, "current"), level, place))
    if spelled_out:
        out.levels = {(number, index): level.marker for number, found in numbering.lists.items()
                      for index, level in found.levels.items()}
    return out


def _root(parts: dict[str, bytes], trees: Mapping[str, Any] | None, part: str, kind: str):
    root = trees.get(part) if trees is not None else None
    if root is None:
        root = parse_xml(parts[part])
    if root.tag != W + kind:
        raise ValueError(f"{part} is related as {kind} but has root {root.tag!r}")
    return root


def incomplete(source: ListMarkers, edited: ListMarkers) -> str:
    """Why the markers of two documents were not all compared, or ""."""
    if source.problem and not source.part:
        return f"source {source.problem}"
    # Without a marker in the source, none can have been escaped.
    if edited.problem and source.defined:
        return f"edited {edited.problem}"
    # The source's styles matter only when it has to be asked what its paragraphs showed.
    if source.problem and any(decoded(m) != m and decoded(m) in source.defined and m in source.defined
                              for m in edited.shown):
        return f"source {source.problem}"
    return ""


#: Pairs of equal paragraphs to consider when a story is aligned. Past it the
#: paragraphs say nothing, and the definitions decide.
_MAX_EQUAL_PAIRS = 5_000_000


def _found_again(source: list[_Shown], edited: list[_Shown]) -> Iterator[tuple[_Shown, _Shown | None, bool]]:
    """Each paragraph of an edited story, the source's for it, and whether both read the same.

    Aligned as FID014 aligns paragraphs: equal ones in order, and a block of
    others that has the same length one for one. Empty ones have no text to
    find them by.
    """
    old, new = ([p for p in side if p.text] for side in (source, edited))
    yield from ((p, None, False) for p in edited if not p.text)
    start, end = 0, min(len(old), len(new))
    while start < end and old[start].text == new[start].text:
        yield new[start], old[start], True
        start += 1
    old, new = old[start:], new[start:]
    counts = collections.Counter(p.text for p in old)
    if sum(counts[p.text] for p in new) > _MAX_EQUAL_PAIRS:
        yield from ((p, None, False) for p in new)
        return
    matcher = difflib.SequenceMatcher(None, [p.text for p in old], [p.text for p in new], autojunk=False)
    for kind, i1, i2, j1, j2 in matcher.get_opcodes():
        paired = kind == "equal" or i2 - i1 == j2 - j1
        for n in range(j2 - j1):
            yield new[j1 + n], old[i1 + n] if paired else None, kind == "equal"


@dataclass
class _Evidence:
    """What the source showed where the edited file shows a spelled-out marker."""
    paragraphs: int = 0
    #: [the character, the text already] for paragraphs that read the same, and
    #: for others that stand in the same place
    by_text: list[int] = field(default_factory=lambda: [0, 0])
    by_place: list[int] = field(default_factory=lambda: [0, 0])
    places: set[tuple[str | None, str | None]] = field(default_factory=set)


def _turned(source: ListMarkers, edited: ListMarkers) -> collections.Counter:
    """Spelled-out markers -> the paragraphs of the edited file that show one in
    place of its character, when the source defines the spelled-out text too."""
    found: dict[_Level, _Evidence] = {}
    renumbered = False
    for story, paragraphs in edited.paragraphs.items():
        for now, before, same in _found_again(source.paragraphs.get(story, []), paragraphs):
            level = now.level
            if same and level is not None and before is not None and before.level is not None:
                renumbered |= before.place[0] != now.place[0]
            if level is None or level.marker not in source.defined or decoded(level.marker) == level.marker:
                continue
            evidence = found.setdefault(level, _Evidence())
            evidence.paragraphs += 1
            evidence.places.add(now.place)
            had = before.level.marker if before is not None and before.level is not None else None
            row = evidence.by_text if same else evidence.by_place
            if had == decoded(level.marker):
                row[0] += 1
            elif had == level.marker:
                row[1] += 1
    out: collections.Counter = collections.Counter()
    escaped: collections.Counter = collections.Counter()  # levels, by marker
    unknown = []
    for level, evidence in found.items():
        # The same words say more about a paragraph than the same place.
        turned, already = evidence.by_text if any(evidence.by_text) else evidence.by_place
        if turned:
            # Beside items that always read so, only those that did not are damaged.
            out[level.marker] += turned if already else evidence.paragraphs
            escaped[level.marker] += not already
        elif not already:
            unknown.append((level.marker, evidence))
    # No earlier paragraph used these levels. Ask how they were defined: by the
    # list id and level, unless other lists got new ids. Otherwise one more
    # level than those found above reads so, and one less has the character.
    for marker, evidence in unknown:
        character = decoded(marker)
        earlier = set() if renumbered else {source.levels.get(place) for place in evidence.places} & {character, marker}
        if character in earlier or not earlier and (
                edited.defined[marker] - source.defined[marker] > escaped[marker]
                and edited.defined[character] < source.defined[character]):
            out[marker] += evidence.paragraphs
    return out


def assess(source: ListMarkers, edited: ListMarkers) -> list[Finding]:
    out = []
    problem = incomplete(source, edited)
    if problem:
        out.append(Finding(
            "FID000", ERROR,
            f"comparison was NOT completed: list markers were not all compared, because the {problem}",
            extra={"surface": SURFACE},
        ))
    turned = _turned(source, edited)
    for marker, count in sorted(edited.shown.items()):
        before = decoded(marker)
        if before == marker or before not in source.defined:
            continue
        if marker in source.defined:
            count = turned[marker]
        if not count:
            continue
        out.append(Finding(
            "FID019", ERROR,
            f"the list marker {before!r} now reads {marker!r}, its character reference spelled "
            f"out, and Word prints that text in front of {count} "
            f"paragraph{'' if count == 1 else 's'}",
            part=edited.part,
            extra={"before": before, "after": marker, "paragraphs": count,
                   # One more item in the same list is the same finding.
                   "item": {"before": before, "after": marker}},
        ))
    return out
