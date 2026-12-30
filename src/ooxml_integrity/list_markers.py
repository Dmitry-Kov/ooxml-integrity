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
counts is what the reader saw: each paragraph of the edited file is found again in
the source (see `paragraph_matching`), and the marker it had there decides.
Producers renumber lists, so which list is which follows from its items as well.
Only when no paragraph of a level was there before does its definition decide.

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
import re
from collections.abc import Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Optional

from lxml import etree

from .comments import numbering_part, styles_part
from .finding import ERROR, Finding
from .paragraph_matching import Paragraph, certain, match
from .paragraphs import paragraph_text
from .review_ids import decimal_id
from .xmlutil import fromstring as parse_xml, word_children, word_find, word_reads

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PARAGRAPH_ID = "{http://schemas.microsoft.com/office/word/2010/wordml}paraId"
DOCUMENT = W + "document"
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
    #: w14:paraId
    id: str = ""
    #: the paragraph style through which it is in a list, "" for another style;
    #: None when it names the list itself or has none
    style: str | None = None
    #: its list is not defined, or a tracked change took it out of one
    excused: bool = False

    @property
    def marked(self) -> bool:
        return self.level is not None and self.level.marker != ""


@dataclass
class ListMarkers:
    part: str = ""
    #: marker text -> levels of the numbering part that define it
    defined: collections.Counter = field(default_factory=collections.Counter)
    #: marker text -> paragraphs that show it
    shown: collections.Counter = field(default_factory=collections.Counter)
    #: story -> its paragraphs: all when a marker here spells out a reference, the
    #: main text also when a style puts paragraphs in a list, here or in the source
    paragraphs: dict[str, list[_Shown]] = field(default_factory=dict)
    #: (list id, level) -> marker text, only when a marker here spells out a reference
    levels: dict[tuple[str | None, str | None], str] = field(default_factory=dict)
    #: why the markers could not be read; check() reports the broken part
    problem: str = ""

    @property
    def by_style(self) -> bool:
        """Whether a paragraph of the main text shows a marker its style gives it."""
        return any(p.style is not None and p.marked for p in self.paragraphs.get(DOCUMENT, ()))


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
        self._table_styles: dict[etree._Element, str | None] = {}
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

        lists: dict[str | None, _List] = {}
        for num in _children(numbering, "num"):
            target, number = _number(_value(num, "abstractNumId")), _number(num.get(W + "numId"))
            if target not in abstracts:
                # The last definition of a list counts, also when it leads nowhere.
                lists.pop(number, None)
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
            lists[number] = found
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
        # Without tblPr, finding the default would scan every row for every cell.
        if table not in self._table_styles:
            self._table_styles[table] = _value(table, "tblPr", "tblStyle") or self.default_table
        style = name = self._table_styles[table]
        if style not in self._table_uses:
            use, seen = _Use(), set()
            while name in self.styles and name not in seen:
                seen.add(name)
                use = use.over(_use(_find(self.styles[name], "pPr")))
                name = _value(self.styles[name], "basedOn")
            self._table_uses[style] = use
        return self._table_uses[style]

    def style_of(self, properties) -> str | None:
        """The paragraph style Word uses, by the w:pPr of a paragraph."""
        style = _value(properties, "pStyle")
        return style if style in self.styles else self.default

    def shown(self, paragraph, former=None) -> tuple[_Level | None, tuple[str | None, str | None]]:
        """The level a paragraph uses, and its list id and level number.

        `former` is the w:pPr it had before a tracked change."""
        properties = _find(paragraph, "pPr") if former is None else former
        use = _use(properties).over(self._style_use(self.style_of(properties)))
        if use.number is None:
            use = use.over(self._table_use(paragraph))
        found = self.lists.get(use.number)
        place = use.number, use.level or "0"
        return None if found is None else found.levels.get(place[1]), place

    def marker(self, paragraph) -> str | None:
        level, _ = self.shown(paragraph)
        return None if level is None else level.marker

    def by_style(self, paragraph, number: str | None) -> str | None:
        """The style through which a paragraph is in list `number`, see `_Shown.style`."""
        properties = _find(paragraph, "pPr")
        if number in (None, "0") or _use(properties).number is not None:
            return None
        style = self.style_of(properties)
        return (style or "") if self._style_use(style).number is not None else ""

    def excused(self, paragraph, place: tuple[str | None, str | None]) -> bool:
        """Whether another rule or a reviewer sees that a paragraph shows no marker."""
        if place[0] not in (None, "0") and place[0] not in self.lists:
            return True
        former = _find(paragraph, "pPr", "pPrChange", "pPr")
        level = None if former is None else self.shown(paragraph, former)[0]
        return level is not None and level.marker != ""


def lists_by_style(document, numbering, styles) -> collections.Counter[tuple[str, str | None]]:
    """(paragraph style, list id) -> paragraphs with text that are in the list only
    through the style. The list need not be defined."""
    out: collections.Counter[tuple[str, str | None]] = collections.Counter()
    if styles is None or next(styles.iter(W + "numPr"), None) is None:
        return out
    reader = _Numbering(etree.Element(W + "numbering") if numbering is None else numbering, styles)
    for paragraph in document.iter(W + "p"):
        if word_reads(paragraph) and any((t.text or "").strip() for t in paragraph.iter(W + "t")):
            number = reader.shown(paragraph)[1][0]
            style = reader.by_style(paragraph, number)
            if style is not None:
                out[style, number] += 1
    return out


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
         names: set[str], main: str, stories: Iterable[Any] = (),
         texts: Sequence[str] | None = None, items: bool = False) -> ListMarkers:
    """The markers a document defines, and those the paragraphs of `stories` show.

    `stories` are elements of the parts as stored, with every branch of
    mc:AlternateContent. Those with one tag, such as all footnotes, are one
    story when the paragraphs of two files are compared.

    `texts` are those of all paragraphs of the main text, when they are known.
    `items` asks for its paragraphs even if no style puts one in a list: the file
    this one is compared with has such paragraphs.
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
    # Few documents have such a marker. Only they need every story paragraph by
    # paragraph; the main text is read so for FID020.
    spelled_out = any(decoded(marker) != marker for marker in out.defined)
    by_style = styles is not None and next(styles.iter(W + "numPr"), None) is not None
    for element in stories:
        # Reading a text takes longer than finding its list, so that comes later.
        main_text: list[tuple[Any, _Shown]] | None = [] if element.tag == DOCUMENT and not spelled_out else None
        for paragraph in element.iter(W + "p"):
            if not word_reads(paragraph):
                continue
            level, place = numbering.shown(paragraph)
            if level is not None and level.marker:
                out.shown[level.marker] += 1
            if spelled_out or main_text is not None and (by_style or items):
                item = _Shown("", level, place, (paragraph.get(PARAGRAPH_ID) or "").upper(),
                              numbering.by_style(paragraph, place[0]) if by_style else None,
                              numbering.excused(paragraph, place))
                if main_text is not None:
                    main_text.append((paragraph, item))
                else:
                    out.paragraphs.setdefault(element.tag, []).append(
                        item._replace(text=paragraph_text(paragraph, "current", _skipped)))
        if main_text and (items or any(item.style is not None and item.marked for _, item in main_text)):
            known = texts if texts is not None and len(texts) == len(main_text) else [
                paragraph_text(paragraph, "current", _skipped) for paragraph, _ in main_text]
            out.paragraphs[element.tag] = [item._replace(text=text) for (_, item), text in zip(main_text, known)]
    if spelled_out:
        out.levels = {(number, index): level.marker for number, found in numbering.lists.items()
                      for index, level in found.levels.items()}
    return out


def _skipped(node) -> bool:
    return not word_reads(node)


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
    # Its styles say which paragraphs were items of a list.
    if source.problem and source.defined:
        return f"source {source.problem}"
    return ""


@dataclass
class _Evidence:
    """What the source showed where the edited file shows a spelled-out marker."""
    paragraphs: int = 0
    #: [the character, the text already] for paragraphs that were there before, and
    #: for others that only stand in the same place
    known: list[int] = field(default_factory=lambda: [0, 0])
    by_place: list[int] = field(default_factory=lambda: [0, 0])
    places: set[tuple[str | None, str | None]] = field(default_factory=set)


#: A list id or a level, as the document numbers it.
_Id = Optional[str]


def _explained(old: Mapping[_Id, Any], new: Mapping[_Id, Any], went: collections.Counter[tuple[_Id, _Id]],
               by_markers: bool = True) -> dict[_Id, _Id]:
    """Which of the new lists, or levels of a list, each old one is.

    Producers number them again, and an item can move to another one. `old` and `new`
    map an id to its markers, `went` counts the items that surely are the same by
    their old and new id. Of three explanations the one is taken that leaves the
    fewest items moved, definitions changed and ids gone: every id is kept, or stands
    where most of its items are, or where its markers are.
    """
    def explanation(claims: Iterable[tuple[_Id, _Id]]) -> dict[_Id, _Id]:
        found: dict[_Id, _Id] = {}
        taken = set()
        for before, now in claims:
            if before not in found and now not in taken:
                found[before] = now
                taken.add(now)
        for number in old:
            if number in new and number not in found and number not in taken:
                found[number] = number
                taken.add(number)
        # One is gone and one is new: it has another id.
        gone, came = [n for n in old if n not in found], [n for n in new if n not in taken]
        if len(gone) == len(came) == 1:
            found[gone[0]] = came[0]
        return found

    def cost(found: dict[_Id, _Id]) -> int:
        return sum(count for (before, now), count in went.items() if found.get(before) != now) + sum(
            old[before] != new[now] for before, now in found.items()) + len(old) - len(found)

    def alike(pair: tuple[_Id, _Id]) -> bool:
        return old[pair[0]] == new[pair[1]]

    by_items = sorted(went, key=lambda pair: (-went[pair], pair[0] != pair[1], not alike(pair), str(pair)))
    explanations = [explanation(()), explanation(by_items)]
    if by_markers:
        twins: dict[Any, list[_Id]] = {}
        for number, markers in new.items():
            twins.setdefault(markers, []).append(number)
        explanations.append(explanation([
            *filter(alike, by_items), *((n, n) for n in old if n in new and alike((n, n))),
            *((n, twins[markers][0]) for n, markers in old.items() if len(twins.get(markers, ())) == 1)]))
    return min(explanations, key=cost)


class _Lists:
    """Which list and level of the source an item of the edited file has now."""

    def __init__(self, source: ListMarkers, edited: ListMarkers,
                 pairs: Iterable[tuple[_Shown, _Shown]]) -> None:
        old, new = self._by_list(source), self._by_list(edited)
        went: dict[tuple[_Id, _Id], collections.Counter[tuple[_Id, _Id]]] = {}
        for before, now in pairs:
            if before.place[1] in old.get(before.place[0], ()) and now.place[1] in new.get(now.place[0], ()):
                went.setdefault((before.place[0], now.place[0]), collections.Counter())[before.place[1], now.place[1]] += 1
        lists = _explained({number: tuple(sorted(levels.items(), key=str)) for number, levels in old.items()},
                           {number: tuple(sorted(levels.items(), key=str)) for number, levels in new.items()},
                           collections.Counter({pair: sum(levels.values()) for pair, levels in went.items()}))
        #: (list id, level) of the edited file -> of the source
        self._before: dict[tuple[_Id, _Id], tuple[_Id, _Id]] = {}
        for number, other in lists.items():
            levels = went.get((number, other), collections.Counter())
            # An item tells more than the markers do: they may have traded places.
            found = _explained(old[number], new[other], levels, by_markers=not levels)
            self._before.update({(other, after): (number, level) for level, after in found.items()})
        self._now = {before: now for now, before in self._before.items()}
        #: edited ids of lists that keep an item, or their id and markers
        self.sure = {other for number, other in lists.items() if (number, other) in went or (
            number == other and old[number] == new[other])}

    @staticmethod
    def _by_list(side: ListMarkers) -> dict[_Id, dict[_Id, str]]:
        found: dict[_Id, dict[_Id, str]] = {}
        for (number, level), marker in side.levels.items():
            found.setdefault(number, {})[level] = marker
        return found

    def key(self, item: _Shown, edited: bool) -> Hashable:
        """The list and level of an item, the same for the same one in both files."""
        if item.level is None:
            return None
        if item.place in (self._before if edited else self._now):
            return "list", item.place if edited else self._now[item.place]
        return "new" if edited else "gone", item.place

    def moved(self, before: _Shown, now: _Shown) -> bool:
        """Whether an item surely came from another list or level."""
        return now.place[0] in self.sure and self.key(before, False) != self.key(now, True)

    def before(self, place: tuple[_Id, _Id]) -> set[tuple[_Id, _Id]]:
        """Where a level of the edited file can have been defined in the source."""
        found = {self._before[place]} if place in self._before else set()
        # Without an item nothing but its markers says that it has another id.
        return found if place[0] in self.sure else {*found, place}


def _turned(source: ListMarkers, edited: ListMarkers) -> collections.Counter:
    """Spelled-out markers -> the paragraphs of the edited file that show one in
    place of its character, when the source defines the spelled-out text too."""
    out: collections.Counter = collections.Counter()
    doubtful = {marker for marker in edited.shown
                if decoded(marker) != marker and marker in source.defined and decoded(marker) in source.defined}
    if not doubtful:
        return out
    stories = [(source.paragraphs.get(story, []), items) for story, items in edited.paragraphs.items()]
    lines = [tuple([Paragraph(p.text, p.id, p.level is not None) for p in side] for side in story) for story in stories]
    sure = [certain(*story) for story in lines]

    def lists_by(paired: Iterable[dict[int, int]]) -> _Lists:
        return _Lists(source, edited, [(old[m], new[n]) for (old, new), pairs in zip(stories, paired)
                                       for n, m in pairs.items()])

    lists = lists_by(sure)
    matched = [match(old_lines, new_lines, pairs, [lists.key(p, False) for p in old], [lists.key(p, True) for p in new])
               for (old, new), (old_lines, new_lines), pairs in zip(stories, lines, sure)]
    lists = lists_by(known for known, _ in matched)  # there are more witnesses now
    ids_used = any(old[m].id == new[n].id != "" for (old, new), pairs in zip(stories, sure) for n, m in pairs.items())
    found: dict[_Level, _Evidence] = {}
    for (old, new), (known, by_place) in zip(stories, matched):
        for n, now in enumerate(new):
            level = now.level
            if level is None or level.marker not in doubtful:
                continue
            evidence = found.setdefault(level, _Evidence())
            evidence.paragraphs += 1
            evidence.places.add(now.place)
            at = known.get(n, by_place.get(n))
            before = None if at is None else old[at].level
            if at is None or before is None or before.marker not in (decoded(level.marker), level.marker):
                continue
            already = before.marker == level.marker
            # That an item read so does not tell that this list always did when it
            # came from another list, or when their ids name two paragraphs that
            # happen to have one text.
            others = lists.moved(old[at], now) or ids_used and "" != old[at].id != now.id != ""
            row = evidence.known if n in known and not (already and others) else evidence.by_place
            row[already] += 1
    escaped: collections.Counter = collections.Counter()  # levels, by marker
    unknown = []
    for level, evidence in found.items():
        character = decoded(level.marker)
        earlier = {source.levels.get(before) for place in evidence.places
                   if place[0] in lists.sure for before in lists.before(place)}
        if earlier == {character} or earlier == {level.marker}:
            # The list is known, and its definition tells.
            turned, stayed = evidence.known[0], int(earlier == {level.marker})
        else:
            # A paragraph that was there before says more than one in the same place.
            turned, stayed = evidence.known if any(evidence.known) else evidence.by_place
            if not turned and not evidence.known[1] and character in {
                    source.levels.get(before) for place in evidence.places for before in lists.before(place)}:
                stayed = 0
        if turned or earlier == {character}:
            # Beside items that always read so, only those that did not are damaged.
            out[level.marker] += turned if stayed else evidence.paragraphs
            escaped[level.marker] += not stayed
        elif not stayed:
            unknown.append((level.marker, evidence))
    # No earlier paragraph used these levels. Ask how they were defined: by the
    # list and level, unless the lists got new ids and nothing tells which.
    # Otherwise one more level than those found above reads so, and one less has
    # the character.
    for marker, evidence in unknown:
        character = decoded(marker)
        earlier = {source.levels.get(before) for place in evidence.places
                   for before in lists.before(place)} & {character, marker}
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
