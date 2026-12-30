"""
Fidelity check against the source document.

The inspector answers "is this file self-consistent?". That is not enough: a
document stripped of every style, footnote and revision is perfectly
self-consistent. A second question is needed - "what was lost relative to the
original?".
"""
from __future__ import annotations

import collections
import functools
import itertools
import posixpath
import re
from collections.abc import Container, Iterator
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Any, NamedTuple
from urllib.parse import unquote, urlsplit

from lxml import etree

from . import comment_anchors, list_items, list_markers, revision_borders
from .assignment import Assignment
from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageSource,
    package_names,
    read_package,
)
from .finding import ERROR, INFO, WARN, Finding, Severity
from .comments import (
    check_comment_root,
    check_endnote_root,
    check_footnote_root,
    check_main_document_root,
    comment_part,
    comment_tree,
    endnote_part,
    endnote_part_tree,
    footnote_part,
    footnote_part_tree,
    main_document,
    main_part,
    numbering_part,
    relationships_part,
    styles_part,
)
from .package import LoadedPackage
from .revision_text import (
    MAX_SCAN_WORK, RevisionText, TextComparison, assess as assess_revision_text,
    inventory as revision_inventory,
)
from .replacements import Replacement, assess as assess_replacements, replacements as replacement_inventory
from .paragraphs import ParagraphText, assess as assess_paragraphs, paragraph_views
from .revision_growth import (
    GrowthComparison, PendingInsertions, inventory as pending_inventory,
    assess as assess_insertion_growth,
)
from .references import References, assess as assess_references
from .runtext import TAGS as _TEXT_TAGS, is_character, shown
from .xmlutil import alternative_branch, fromstring as parse_xml, split_fallback

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

#: (tag, human label, severity when some are lost)
#:
#: The severity rule: losing something that makes content or an audit trail
#: INVISIBLE is an error, because nothing downstream will report it. Losing
#: something that only changes how the document looks is a warning. Losing all
#: of any construct is always an error.
TRACKED: tuple[tuple[str, str, Severity], ...] = (
    ("commentReference", "comment anchors", ERROR),
    ("footnoteReference", "footnote references", ERROR),
    ("endnoteReference", "endnote references", ERROR),
    ("ins", "tracked insertions", ERROR),
    ("del", "tracked deletions", ERROR),
    # One range for each move, however many w:moveFrom hold its text.
    ("moveFromRangeStart", "tracked moves", ERROR),
    ("sdt", "content controls", ERROR),
    ("drawing", "images and charts", ERROR),
    ("tbl", "tables", ERROR),
    ("hyperlink", "hyperlinks", WARN),
    ("pStyle", "paragraph style references", WARN),
    ("rStyle", "character style references", WARN),
    ("numPr", "numbered list items", WARN),
    ("tblHeader", "table header rows", WARN),
    ("sectPr", "section breaks", WARN),
)


def _fallback_warning(finding: Finding) -> Finding:
    # Give a backup loss its own location so accepting it in a baseline
    # cannot hide a subsequent loss in the primary representation.
    location = finding.where or finding.part
    where = (location + "/" if location else "") + "mc:AlternateContent/fallback"
    return replace(finding, severity=WARN, message=f"Fallback copy: {finding.message}",
                   where=where, extra={**finding.extra, "branch": "fallback"})


def _include_fallback(result: TextComparison | NoteRevisionComparison,
                      backup: TextComparison | NoteRevisionComparison) -> None:
    result.findings.extend(_fallback_warning(f) for f in backup.findings)
    result.source_count += backup.source_count
    result.compared += backup.compared
    result.skipped.extend(f"fallback: {reason}" for reason in backup.skipped)


_RevisionTextViews = tuple[RevisionText, RevisionText]


def revision_text_views(primary, fallback) -> _RevisionTextViews:
    return revision_inventory(primary), revision_inventory(fallback)


def assess_revision_text_views(source: _RevisionTextViews, edited: _RevisionTextViews, *,
                               part: str = "word/document.xml", scan_limit: int = MAX_SCAN_WORK
                               ) -> TextComparison:
    primary = assess_revision_text(source[0], edited[0], part=part, scan_limit=scan_limit)
    backup = assess_revision_text(source[1], edited[1], part=part, scan_limit=scan_limit - primary.scan_work)
    _include_fallback(primary, backup)
    primary.scan_work += backup.scan_work
    return primary


def _count(root, tag: str) -> int:
    """How many of a tracked construct a story holds.

    A tracked change of section properties (``w:sectPrChange``) keeps the
    former properties in a ``w:sectPr`` of its own. That one is a record, not
    a section break, and accepting the change removes it.
    """
    nodes = root.iter(W + tag)
    if tag == "sectPr":
        return sum(node.getparent() is None
                   or node.getparent().tag != W + "sectPrChange" for node in nodes)
    return sum(1 for _ in nodes)

#: below this fraction of the source's text length, report FID003
TEXT_LOSS_THRESHOLD = 0.95

#: Parts whose bodies are compared by content rather than by count, and the
#: element that holds one item.
#:
#: Counting is not enough, and this is the hole that counting leaves: remove
#: one comment and add another, and every count matches. The document is then
#: perfectly self-consistent - nothing is orphaned, because both the anchor and
#: the comments.xml entry went together - so the inspector is silent too, and
#: the tool reports a clean file while the reviewer's note is gone. That is the
#: exact defect this project exists to catch, missed by its own fidelity check
#: until someone pointed at the arithmetic.
#:
#: Matching is on the item's normalised body text, not its id. Ids are a
#: producer's private business and get renumbered legitimately; the reviewer's
#: sentence is the thing that either survived or did not.
BODY_PARTS: tuple[tuple[str, str, str, str], ...] = (
    ("word/comments.xml", "comment", "FID004", "comment"),
    ("word/footnotes.xml", "footnote", "FID005", "footnote"),
    ("word/endnotes.xml", "endnote", "FID006", "endnote"),
)

#: Footnote and endnote parts always carry these two housekeeping items, which
#: hold no author's words and are not interesting to compare.
_BOILERPLATE = {"separator", "continuationSeparator", "continuationNotice"}

_STORY_REFERENCES = {
    W + "headerReference": "header",
    W + "footerReference": "footer",
}
_STORY_VARIANTS = {"default", "first", "even"}
_ASCII_LOWER = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz",
)

_REVISION_TAGS = {W + "ins", W + "del"}
#: Revisions that change text; rPrChange and pPrChange change only formatting.
_TEXT_REVISIONS = (W + "ins", W + "del", W + "moveFrom", W + "moveTo")
_INSERTED = {W + "ins", W + "moveTo"}
_DATE_UTC = "{http://schemas.microsoft.com/office/word/2023/wordml/word16du}dateUtc"
#: Revision kinds FID012 reports when an edit adds them, with their labels.
_ADDED_REVISIONS = (("ins", "insertion"), ("del", "deletion"),
                    ("moveFrom", "move-from"), ("moveTo", "move-to"))
#: FID012 lists stories in this order: body, headers, footers, notes.
_STORY_ORDER = ("document", "header", "footer", "footnotes", "endnotes")
_REVISION_ATTRIBUTES = {W + "id", W + "author", W + "date", _DATE_UTC}


def _run_properties(node):
    """Expanded XML names avoid prefix differences; only b/i booleans fold."""
    if node.tag == W + "rPrChange":
        raise ValueError("revision of run properties")
    attrs = dict(node.attrib)
    if node.tag in (W + "b", W + "i"):
        value = attrs.get(W + "val", "1")
        if value in ("1", "true", "on"):
            attrs[W + "val"] = "1"
        elif value in ("0", "false", "off"):
            attrs[W + "val"] = "0"
    return (node.tag, tuple(sorted(attrs.items())), node.text or "",
            tuple(_run_properties(child) for child in node))


def _revision_text_signature(document, tag: str):
    """A conservative witness for plain inline revision coalescence.

    Only paragraphs made of direct text runs and nonempty ins/del wrappers
    qualify. Their complete ordered text, revision kind/author/effective date,
    direct run properties and paragraph ordinal must agree. IDs and wrapper/run
    fragmentation may differ. Unsupported content returns None, retaining the
    existing count warning; this is not general revision identity matching.
    """
    revisions = list(document.iter(W + tag))
    if not revisions:
        return ()
    if any(node.getparent() is None or node.getparent().tag != W + "p"
           for node in revisions):
        return None
    paragraphs = {node.getparent() for node in revisions}
    result = []
    try:
        for ordinal, paragraph in enumerate(document.iter(W + "p")):
            if paragraph not in paragraphs:
                continue
            tokens: list[Any] = []

            def text_run(run, context):
                if run.tag != W + "r":
                    raise ValueError("non-run revision content")
                properties = run.find(W + "rPr")
                props = _run_properties(properties) if properties is not None else ()
                expected = W + ("delText" if context[0] == W + "del" else "t")
                texts = []
                for child in run:
                    if child is properties:
                        continue
                    if child.tag != expected or len(child):
                        raise ValueError("non-text run content")
                    if set(child.attrib) - {"{http://www.w3.org/XML/1998/namespace}space"}:
                        raise ValueError("unknown text attributes")
                    texts.append(child.text or "")
                text = "".join(texts)
                if not text:
                    raise ValueError("empty run")
                identity = (context, props)
                if tokens and tokens[-1][0] == identity:
                    tokens[-1][1].append(text)
                else:
                    tokens.append((identity, [text]))

            for child in paragraph:
                if child.tag == W + "pPr":
                    continue
                if child.tag == W + "r":
                    text_run(child, (None, None, None))
                elif child.tag in _REVISION_TAGS:
                    if (not len(child) or not child.get(W + "author")
                            or child.get(W + "id") is None
                            or set(child.attrib) - _REVISION_ATTRIBUTES):
                        raise ValueError("unsupported revision metadata/content")
                    context = (child.tag, child.get(W + "author"),
                               child.get(_DATE_UTC, child.get(W + "date")))
                    for run in child:
                        text_run(run, context)
                else:
                    raise ValueError("non-text paragraph content")
            result.append((ordinal, tuple((key, "".join(chunks)) for key, chunks in tokens)))
    except ValueError:
        return None
    return tuple(result)


def _norm(text: str) -> str:
    """Whitespace-insensitive body text: a reflowed comment is not a lost one."""
    return re.sub(r"\s+", " ", text or "").strip()


def _inserted(node) -> bool:
    return any(ancestor.tag in _INSERTED for ancestor in node.iterancestors())


def _text_of(node, *, original: bool) -> str | None:
    """What one element adds to a story, comment or note in a view.

    Elements read as `runtext` reads them for every text rule. The current
    view reads ``w:t`` and the characters (a tab, a break, a hyphen, a symbol)
    outside deletions; the original view, every revision rejected, reads
    ``w:t``, ``w:delText`` and the characters outside insertions and moves.
    """
    text = shown(node)
    if text is None:
        return None
    if original:
        return None if _inserted(node) else text
    if node.tag == W + "delText":
        return None
    if is_character(node) and any(a.tag == W + "del" for a in node.iterancestors()):
        return None
    return text


def _joined(root, read) -> str:
    """Normalised text of a story, comment or note: what `read` gives for each
    element, in document order, a paragraph boundary read as a space.

    The rules that compare these texts compare words, not paragraphs, so
    where one paragraph ends and the next begins is whitespace, like a tab or
    a break. Joined without it, a comment of two paragraphs "First." and
    "Second." read "First.Second.", and an edit that reflowed them into one,
    "First. Second.", lost a comment no word of which changed. Two paragraphs
    "A" and "B" read "A B", as "A" and "B" separated by a space do, not "AB":
    which paragraph a word stands in is FID014's to report. A paragraph in a
    text box is a paragraph of its own: its text is read once, where it
    stands, apart from the text around the box.
    """
    out: list[str] = []
    owner = None
    for node in root.iter(*_TEXT_TAGS):
        text = read(node)
        if text is None:
            continue
        paragraph = next(node.iterancestors(W + "p"), None)
        if paragraph is not owner:
            out.append("\n")
            owner = paragraph
        out.append(text)
    return _norm("".join(out))


def _story_text(root, *, original: bool = False) -> str:
    """Normalised text of a story: a header, a footer, a comment or a note.

    `original` rejects every revision: inserted and moved-to text is left
    out and deleted text is kept.
    """
    return _joined(root, functools.partial(_text_of, original=original))


def _has_text_revisions(item) -> bool:
    return next(item.iter(*_TEXT_REVISIONS), None) is not None


class _Record(tuple):
    """The characters of an item, each with the revisions holding it.

    Equal when the characters and revisions are, however they are divided into
    elements. `chains` tells where another w:ins or w:del begins: (position,
    a number for each element of the state there).
    """
    chains: tuple[tuple[int, tuple[int, ...]], ...] = ()


def _record(item) -> _Record | None:
    """Every character of an item, deleted or not, with the text revisions
    holding it as (tag, author, date, UTC date), outermost first; each paragraph ends
    with a mark carrying its own mark revisions. None without text revisions.

    Unlike the texts (`_joined`), the record keeps every character and where
    each paragraph ends: it witnesses that every change an edit made is
    tracked, and joining two paragraphs untracked is such a change. It is
    also used to check pending revision history when the visible text is unchanged.
    """
    if not _has_text_revisions(item):
        return None
    wrappers = set(_TEXT_REVISIONS)
    out: list[Any] = []
    numbers: dict[Any, int] = {}
    chains: list[tuple[int, tuple[int, ...]]] = []

    def begin(elements: list) -> tuple:
        chain = tuple(numbers.setdefault(e, len(numbers)) for e in elements)
        if not chains or chains[-1][1] != chain:
            chains.append((len(out), chain))
        return tuple((e.tag, e.get(W + "author"), e.get(W + "date"), e.get(_DATE_UTC)) for e in elements)

    owner = None
    # Detached AlternateContent backups can start with runs, with no
    # paragraph ancestor. Visit each character once even in nested text boxes.
    for event, node in etree.iterwalk(item, events=("start", "end")):
        if event == "start" and node.tag in _TEXT_TAGS:
            text = shown(node)
            if not text:
                continue
            paragraph = next(node.iterancestors(W + "p"), None)
            if paragraph is not owner and out and out[-1][0] != _MARK:
                # A text box begins. Its words are not part of the word before it.
                begin([])
                out.append((_BOX, ()))
            owner = paragraph
            state = begin([a for a in reversed(list(node.iterancestors())) if a.tag in wrappers])
            out.extend((char, state) for char in text)
        elif event == "end" and node.tag == W + "p":
            mark = node.find(W + "pPr/" + W + "rPr")
            state = begin([] if mark is None else [e for e in mark if e.tag in wrappers])
            out.append((_MARK, state))
    record = _Record(out)
    record.chains = tuple(chains)
    return record


def _rejecting_new(record: tuple, known: frozenset[tuple]) -> Iterator[tuple]:
    """A record with the revisions not in `known` rejected: their insertions
    dropped and their deletion wrappers removed."""
    for char, state in record:
        if known.issuperset(state):
            yield char, state
        elif not any(w[0] in _INSERTED for w in state if w not in known):
            yield char, tuple(w for w in state if w in known)


#: One comment, note or story: (current text, text with every revision
#: rejected, character record if it has text revisions of its own, else None).
_Text = tuple[Any, Any, Any]


def _text_fact(root) -> _Text:
    return _story_text(root), _story_text(root, original=True), _record(root)


def _bodies(parts: dict[str, bytes], part: str, tag: str, *,
            fallback: list[_Text] | None = None,
            root: Any = None,
            ) -> tuple[list[_Text], dict[str, str]]:
    """Normalised texts of every item in `part`, one entry per item.

    A list rather than a set, so losing one of two identically worded
    comments is still a loss. An item is kept when either text is nonempty:
    a note whose whole text is now a tracked deletion still accounts for its
    source.
    """
    if root is None:
        blob = parts.get(part)
        if blob is None:
            return [], {}
        root = parse_xml(blob)
    out: list[_Text] = []
    authors: dict[str, str] = {}
    for item in root.iter(W + tag):
        if item.get(W + "type") in _BOILERPLATE:
            continue
        if alternative_branch(item):
            if fallback is not None:
                fallback.append(_text_fact(item))
            continue
        primary_item, backup = split_fallback(item)
        if fallback is not None and backup is not None:
            fallback.append(_text_fact(backup))
        body, original, record = _text_fact(primary_item)
        if body or original:
            out.append((body, original, record))
        if body:
            authors.setdefault(body, item.get(W + "author") or "")
    return out, authors


#: A CJK character is a word of its own: those scripts write no spaces.
_CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
_WORDS = re.compile(rf"[{_CJK}]|[^\W{_CJK}]+")
#: Lost items times unclaimed edited items to compare before giving up. Past
#: it the notes were rewritten wholesale, and every one stays a loss.
_MAX_REWORDED_PAIRS = 10_000
#: Edited items that all of them together may match, equal ones counted each.
_MAX_REWORDED_CANDIDATES = 1_000_000
#: Characters of revised items to read for those comparisons, likewise.
_MAX_REWORDED_CHARACTERS = 10_000_000
#: Characters of both items in all comparisons together. A long item can be compared with
#: many others.
_MAX_COMPARED_CHARACTERS = 20_000_000
#: Characters of a pending revision times those that replaced it to compare.
_MAX_COMMON_WORK = 10_000_000_000
_HIDDEN = {W + "del", W + "moveFrom"}
#: Stand in a record for the end of a paragraph, which is no line break, and
#: between the text around a text box and the text in it. Both are whitespace.
_MARK, _BOX = "\u2029", "\x0b"


@dataclass(frozen=True)
class _Wording:
    """What a reader sees of an item, and what its pending revisions hold."""
    #: words in the text with the pending revisions accepted
    words: collections.Counter
    #: (character or paragraph mark, the revisions covering it), in order
    pending: tuple[tuple[str, frozenset[tuple]], ...] = ()
    #: positions in `pending` that text outside every revision comes before
    breaks: frozenset[int] = frozenset()
    #: positions in `pending` where another w:ins or w:del begins
    joints: frozenset[int] = frozenset()
    #: every character with the revisions covering it, whitespace included
    text: tuple[tuple[str, frozenset[tuple]], ...] = ()

    @functools.cached_property
    def borders(self) -> revision_borders.Text:
        """The same characters with the whitespace apart, to compare what it separates."""
        return revision_borders.read(self.text, mark=_MARK, accepting=_accepting)


def _accepting(wrappers: frozenset[tuple]) -> bool:
    """Whether a character is left once the revisions covering it are accepted."""
    return not any(w[0] in _HIDDEN for w in wrappers)


def _rejecting(wrappers: frozenset[tuple]) -> bool:
    return not any(w[0] in _INSERTED for w in wrappers)


def _wording(item: _Text, known: frozenset[tuple] | None = None) -> _Wording:
    """Read an item with the revisions in `known` pending and any other rejected.

    `known` holds the source item's revisions, so the edit's own tracked
    changes neither add to an edited item nor take anything from it.
    """
    current, _, record = item
    if record is None:
        text = current if isinstance(current, str) else current[-1]
        return _Wording(collections.Counter(_WORDS.findall(text)))
    visible: list[str] = []
    pending: list[tuple[str, frozenset[tuple]]] = []
    pieces: list[tuple[str, frozenset[tuple]]] = []
    breaks: set[int] = set()
    joints: set[int] = set()
    chains = dict(record.chains)
    chain: tuple[int, ...] = ()
    last: list[int] = []
    #: revisions of a character -> those in `known`, None when it goes with the others
    read: dict[tuple, frozenset[tuple] | None] = {}
    for position, (char, state) in enumerate(record):
        chain = chains.get(position, chain)
        if state not in read:
            own = frozenset(state)
            read[state] = own if known is None else own & known if _rejecting(own - known) else None
        wrappers = read[state]
        if wrappers is None:
            continue
        piece = (char, wrappers)
        pieces.append(piece)
        # A paragraph mark separates words whatever happens to it.
        if char == _MARK or not wrappers or _accepting(wrappers):
            visible.append(char)
        if not wrappers:
            breaks.add(len(pending))
            continue
        if char.isspace() and char != _MARK:
            continue
        elements = [number for number, w in zip(chain, state) if w in wrappers]
        if elements != last:
            joints.add(len(pending))
            last = elements
        pending.append(piece)
    ends = {0, len(pending)}
    return _Wording(collections.Counter(_WORDS.findall("".join(visible))), tuple(pending),
                    frozenset(breaks - ends), frozenset(joints - ends), tuple(pieces))


def _moved_between(before: _Wording, after: _Wording) -> bool:
    """Whether characters went from one revision to the next of the same reviewer.

    Both sides hold the same characters under the same revisions. Text beside
    a revision may come and go, so a border can appear inside one (text was put
    there) or disappear between two (the text between them went). When both
    happen with no common border in between, "12" and "3" became "1" and "23".
    """
    old, new = before.breaks | before.joints, after.breaks | after.joints
    common = (old & new) | {
        n for n in range(1, len(before.pending)) if before.pending[n][1] != before.pending[n - 1][1]}
    appeared, gone = after.breaks - old, before.breaks - new
    seen: set[str] = set()
    for position in sorted(appeared | gone | common):
        if position in common:
            seen.clear()
        else:
            seen.add("appeared" if position in appeared else "gone")
            if len(seen) == 2:
                return True
    return False


def _reworded(before: _Wording, after: _Wording) -> Fraction | None:
    """How much of its visible text a rewording has in common, or None for a loss.

    A rewording keeps at least half of the source's visible words, and every
    pending revision with the characters it covers, in order. Splitting a
    revision into runs, or adding or removing text beside it, changes neither.
    Text that only had words taken out is a loss, not a rewording.
    """
    kept = sum((before.words & after.words).values())
    total, now = sum(before.words.values()), sum(after.words.values())
    if not kept or kept * 2 < total or (kept < total and kept == now):
        return None
    if before.pending != after.pending or _moved_between(before, after) or revision_borders.changed(
            before.borders, after.borders, mark=_MARK, accepting=_accepting, rejecting=_rejecting):
        return None
    return Fraction(2 * kept, total + now)


def _reworded_pairs(source: list[_Text], edited: list[_Text]) -> dict[int, dict[int, Fraction]]:
    """Which edited items reword which source items, and how alike they are.

    Equal items are compared once, and equal source items share one answer. Past
    any of the limits there is none, and every lost item stays a loss.
    """
    kinds: list[dict[Any, list[int]]] = [{}, {}]
    for found, items in zip(kinds, (source, edited)):
        for n, item in enumerate(items):
            record = item[2]
            found.setdefault((item[0], item[1], record, record.chains if record is not None else None), []).append(n)
    if len(kinds[0]) * len(kinds[1]) > _MAX_REWORDED_PAIRS:
        return {}
    texts = [members[0] for members in kinds[1].values()]
    plain = {j: _wording(edited[j]) for j in texts if edited[j][2] is None}
    revised = {j: frozenset(w for _, state in edited[j][2] for w in state)
               for j in texts if edited[j][2] is not None}
    equal = {members[0]: members for members in kinds[1].values()}
    read: dict[frozenset[tuple], dict[int, _Wording]] = {}
    characters = compared = found_pairs = 0
    out: dict[int, dict[int, Fraction]] = {}
    for members in kinds[0].values():
        item = source[members[0]]
        before = _wording(item)
        known = frozenset(w for _, state in item[2] or () for w in state)
        if known not in read:
            # An item without one of the source's revisions has lost it.
            wanted = [j for j, contexts in revised.items() if known <= contexts]
            characters += sum(len(edited[j][2]) for j in wanted)
            if characters > _MAX_REWORDED_CHARACTERS:
                return {}
            read[known] = {j: _wording(edited[j], known) for j in wanted}
        after = {**({} if known else plain), **read[known]}
        compared += sum(len(before.text) + len(wording.text) for wording in after.values())
        if compared > _MAX_COMPARED_CHARACTERS:
            return {}
        shares = {j: share for j, wording in after.items()
                  if (share := _reworded(before, wording)) is not None}
        found_pairs += sum(len(equal[j]) for j in shares)
        if found_pairs > _MAX_REWORDED_CANDIDATES:
            return {}
        alike = {twin: share for j, share in shares.items() for twin in equal[j]}
        if alike:
            out.update(dict.fromkeys(members, alike))
    return out


def _by_content(items: list[_Text]) -> list[int]:
    """The items' positions in an order that depends on nothing but their content."""
    order = sorted(range(len(items)), key=lambda n: items[n][:2])
    out: list[int] = []
    for _, group in itertools.groupby(order, key=lambda n: items[n][:2]):
        equal = list(group)
        if len(equal) > 1 and any(items[n][2] is not None for n in equal):
            equal.sort(key=lambda n: (repr(items[n][2]), getattr(items[n][2], "chains", ())))
        out.extend(equal)
    return out


def _unmatched(source: list[_Text], edited: list[_Text], *,
               review_losses: list[_ReviewLoss] | None = None,
               reworded: collections.Counter | None = None,
               not_new: Container = ()) -> collections.Counter:
    """Current texts of source items that no edited item accounts for.

    An item is kept when an edited item has the same current text. A source
    item with no text revisions of its own is also kept by an edited item
    whose text, with every revision rejected, is the source text: each change
    to it is tracked, and rejecting them restores it. A source item with
    pending revisions is kept by an edited item whose character record, with
    every revision the source item did not have rejected, is the source
    record: each pending revision keeps its text, author and date, and every
    change is a new tracked revision. Each edited item accounts for at most
    one source item. As many as possible are kept and then, among such
    assignments, as many as possible reworded (see `assignment`). The items are
    numbered by content, so their order in the part decides nothing. FID018
    separately checks the revision record of unique current-text matches.

    `reworded`, when given, receives how many of the returned items still stand
    in the edited file with their text changed (see `_reworded`). An edited
    item whose current text is in `not_new` is no rewording of another one.
    """
    source = [source[n] for n in _by_content(source)]
    edited = [edited[n] for n in _by_content(edited)]
    source_keys, edited_keys = _kept_keys(source, edited)
    assignment = Assignment(source_keys, edited_keys)
    lost = collections.Counter(item[0] for i, item in enumerate(source) if i not in assignment.edited_of)
    if reworded is not None and lost:
        def compare_texts(left, right):
            right = [j for j in right if edited[j][0] not in not_new]
            found = _reworded_pairs([source[i] for i in left], [edited[j] for j in right])
            # Equal source items share one answer, however many there are.
            answers = {id(alike): alike for alike in found.values()}
            shared = {key: {right[b]: share for b, share in alike.items()} for key, alike in answers.items()}
            return {left[a]: shared[id(alike)] for a, alike in found.items()}

        assignment.reword(compare_texts)
        lost = collections.Counter(item[0] for i, item in enumerate(source) if i not in assignment.edited_of)
        reworded.update(source[i][0] for i in assignment.reworded)
    if review_losses is not None:
        before, after = (collections.Counter(item[0] for item in items) for items in (source, edited))
        tracked = {key for keys in edited_keys for key in keys[1:]}
        for i, j in sorted(assignment.edited_of.items()):
            current, _, record = source[i]
            now = edited[j][2]
            if (record is None or current != edited[j][0] or before[current] != 1
                    or after[current] != 1 or record == now):
                continue
            # A tracked edit may preserve this record in another item while
            # a different item takes on its old text. Identity is ambiguous then.
            if not tracked.isdisjoint(source_keys[i][1:]):
                continue
            review_losses.extend(_altered_revisions(current, record, now))
    return lost


def _kept_keys(source: list[_Text], edited: list[_Text]) -> tuple[list[tuple], list[tuple]]:
    """What makes a source and an edited item a kept pair: a key both have.

    The first key is the current text. The others stand for a tracked edit: the
    text with every revision rejected for a source item without revisions, and
    the record with every other revision rejected for one that has some.
    """
    plain = {item[0] for item in source if item[2] is None}
    records: dict[frozenset[tuple], dict[tuple, int]] = {}
    source_keys: list[tuple] = []
    for current, _, record in source:
        if record is None:
            source_keys.append((("current", current), ("original", current)))
        else:
            known = frozenset(w for _, state in record for w in state)
            numbers = records.setdefault(known, {})
            number = numbers.setdefault(tuple(record), len(numbers))
            source_keys.append((("current", current), ("record", known, number)))
    edited_keys: list[tuple] = []
    for current, original, record in edited:
        keys: list[tuple] = [("current", current)]
        if original in plain:
            keys.append(("original", original))
        if record is not None and records:
            contexts = {w for _, state in record for w in state}
            for known, numbers in records.items():
                # An item without one of the source's revisions has lost it.
                if not known <= contexts:
                    continue
                if len(numbers) == 1:  # stop at the first difference
                    (wanted, number), = numbers.items()
                    end = object()
                    if not all(a == b for a, b in itertools.zip_longest(
                            wanted, _rejecting_new(record, known), fillvalue=end)):
                        continue
                else:
                    number = numbers.get(tuple(_rejecting_new(record, known)), -1)
                if number >= 0:
                    keys.append(("record", known, number))
        edited_keys.append(tuple(keys))
    return source_keys, edited_keys


#: A pending revision as FID018 names it: kind, author, effective date.
_Context = tuple[str, str, str]


def _contexts(state: tuple) -> frozenset[_Context]:
    return frozenset((tag[len(W):], author or "", utc or date or "") for tag, author, date, utc in state)


class _Held(NamedTuple):
    """One non-space character of a pending revision, and where it stands."""
    char: str
    #: visible non-space characters before it, and before and after the group of
    #: neighbouring revisions it is in: a deletion may stand on either side of
    #: an insertion it touches
    place: int
    first: int
    last: int
    #: whether whitespace outside every insertion separates it from the one before
    spaced: bool

    def at(self, other: _Held) -> bool:
        return self.first <= other.place <= self.last or other.first <= self.place <= other.last


def _held(record: tuple | None) -> dict[_Context, list[_Held]]:
    """The non-space characters per revision kind, author and effective date, in order.

    Splitting a run, coalescing wrappers, reflowing or renumbering does not
    change them. A revision that holds only spaces has none. Paragraph marks
    alone do not identify a review.
    """
    out: dict[_Context, list[_Held]] = {}
    group: list[tuple[list[_Held], int]] = []
    visible = first = space = 0  # `space`: whitespace seen so far
    spaces: dict[_Context, int] = {}

    def close() -> None:
        for held, n in group:
            held[n] = held[n]._replace(first=first, last=visible)
        group.clear()

    inside = False  # a group of neighbouring revisions
    for char, state in record or ():
        if not state:
            close()
        elif not inside:
            first = visible
        inside = bool(state)
        if char.isspace():
            space += not any(w[0] in _INSERTED for w in state)
            if char != _MARK:
                for context in _contexts(state):
                    out.setdefault(context, [])
            continue
        hidden = any(w[0] in _HIDDEN for w in state)
        for context in sorted(_contexts(state)):
            held = out.setdefault(context, [])
            held.append(_Held(char, visible, visible, visible, spaces.get(context, space) != space))
            spaces[context] = space
            if hidden:
                group.append((held, len(held) - 1))
        if not hidden:
            visible += 1
    close()
    return out


def _is_part(short: list[_Held], long: list[_Held]) -> bool:
    """Whether every character of `short` is in `long`, in order and in its place."""
    rest = iter(long)
    return all(any(other.char == held.char and other.at(held) for other in rest) for held in short)


def _common_length(a: str, b: str) -> int | None:
    """Characters `a` and `b` share in order (their longest common subsequence).

    One bit per character of `a`, all advanced at once (Hyyrö 2004). None when
    even that would take too long.
    """
    if len(a) * len(b) > _MAX_COMMON_WORK:
        return None
    where: dict[str, int] = {}
    for n, char in enumerate(a):
        where[char] = where.get(char, 0) | 1 << n
    full = row = (1 << len(a)) - 1
    for char in b:
        match = row & where.get(char, 0)
        row = (row + match | row - match) & full
    return len(a) - bin(row).count("1")


class _Rejected(NamedTuple):
    """One non-space character of a text once every revision is rejected."""
    char: str
    #: the deletions that hold it
    contexts: frozenset[_Context]
    #: whether whitespace comes before it
    spaced: bool
    #: whether nothing left out stood between it and the one before
    next_to: bool
    #: deleted characters between it and the last one that is not deleted
    offset: int
    #: which character it is: its number in the visible text, or in its deletions
    identity: tuple[frozenset[_Context], int]
    #: what insertions, and deletions of nothing but spaces, hold between it and
    #: the one before, with each run of whitespace read as one space
    between: dict[_Context, list[str]]
    #: characters of the visible text before it
    place: int


def _rejected(record: tuple, only: frozenset[_Context] | None = None) -> list[_Rejected]:
    """The text once every revision is rejected, without deletions outside `only`."""
    out: list[_Rejected] = []
    spaced, next_to, offset = False, True, 0
    numbers: dict[frozenset[_Context], int] = {}
    between: dict[_Context, list[str]] = {}
    for char, state in record:
        contexts = _contexts(state)
        inserted, space = not _rejecting(state), char.isspace()
        if (inserted or space) and char != _MARK:
            for context in contexts:
                held = between.setdefault(context, [])
                if not (space and held and held[-1] == " "):
                    held.append(" " if space else char)
        # A character of the visible text has the same number in both files.
        holders = frozenset() if _accepting(state) else contexts
        number = numbers.get(holders, 0)
        if not space:
            numbers[holders] = number + 1
        if inserted:
            continue
        if only is not None and contexts:
            contexts &= only
            next_to &= bool(contexts)
        if space:
            spaced = True
        elif contexts or not state:
            out.append(_Rejected(char, contexts, spaced and bool(out), next_to, offset, (holders, number), between,
                                 numbers.get(frozenset(), 0) - (not holders)))
            spaced, next_to, offset, between = False, True, offset + 1 if contexts else 0, {}
    return out


def _rearranged(record: tuple, now: tuple, same: frozenset[_Context]) -> tuple[set[_Context], set[_Context]]:
    """Revisions that hold what they held, in another order or with other spaces around them.

    `same` are the revisions that kept their characters and places. Two
    deletions in one place can still have changed their order. And rejecting
    all revisions must leave the same spaces: "old" and a deleted " fee" become
    "oldfee" without its space, and "now" and "here" become "nowhere" when the
    insertion between them takes the space before it.
    """
    before, after = _rejected(record, same), _rejected(now, same)
    order: set[_Context] = set()
    spaces: set[_Context] = set()
    for old, new in zip(*([entry for entry in side if entry.contexts] for side in (before, after))):
        # Of two equal characters nobody can tell which one is whose.
        if old.char != new.char:
            order |= old.contexts | new.contexts
    if order:
        return order, spaces
    alike = [entry.char for entry in before] == [entry.char for entry in after]
    # When a revision outside `same` left other text, only what stands between
    # the same two characters can be compared.
    pairs = {(first.identity, second.identity): second for first, second in zip(after, after[1:])}
    for n, (first, old) in enumerate(zip(before, before[1:]), 1):
        new = after[n] if alike else pairs.get((first.identity, old.identity))
        if new is None or old.spaced == new.spaced or not (old.next_to and new.next_to):
            continue
        blamed = {c for c, held in old.between.items() if held != new.between.get(c)} | old.contexts | first.contexts
        spaces |= blamed or old.between.keys()
    return order, spaces & same


def _altered_revisions(current: Any, record: tuple, now: tuple | None) -> list[_ReviewLoss]:
    """The pending revisions of an item whose visible text stayed the same that did not.

    Characters added to a revision are not a loss. The rest is one of three:
    it is gone, it is shorter, or it holds something else.
    """
    now = now or ()
    held, after = _held(record), _held(now)
    states: dict[_Context, str] = {}
    for context, characters in held.items():
        rest = after.get(context, [])
        if not _is_part(characters, rest):
            states[context] = ("altered" if not _is_part(rest, characters)
                               else "shortened" if rest else "gone")
        elif len(rest) == len(characters) and any(
                n and a.at(characters[n - 1]) and a.spaced != b.spaced
                for n, (a, b) in enumerate(zip(characters, rest))):
            states[context] = "altered"
    same = frozenset(c for c, characters in held.items()
                     if c not in states and len(after.get(c, [])) == len(characters))
    order, spaces = _rearranged(record, now, same)
    states.update(dict.fromkeys(order | spaces, "altered"))
    if not states:
        return []
    full = _norm("".join(char for char, _ in record))
    rejected = _rejected(now)
    out = []
    for context, characters in held.items():
        state = states.get(context)
        if state is None:
            continue
        rest = after.get(context, [])
        kept = (_common_length(*("".join(h.char for h in side) for side in (characters, rest)))
                if state == "altered" else len(rest))
        # What is left now, where, and the spaces a reviewer gets back around it,
        # or in its place when it is an insertion.
        left = [[h.char, h.place, h.spaced] for h in rest]
        around: list[Any] = [
            [entry.offset, entry.spaced, rejected[n + 1].spaced if n + 1 < len(rejected) else False]
            for n, entry in enumerate(rejected) if context in entry.contexts]
        # Characters tell in `left` where they stand. A space without any beside it
        # does not, so its place is named here.
        around += [entry.spaced if entry.between[context] != [" "] or context in entry.contexts | rejected[n - 1].contexts
                   else [entry.place, entry.offset, entry.spaced]
                   for n, entry in enumerate(rejected) if n and context in entry.between]
        text = "".join(entry.char for entry in _rejected(now, same)) if context in order else ""
        out.append(_ReviewLoss(current, full, *context, state, kept, len(characters), (left, around, text)))
    return out


@dataclass(frozen=True)
class _ReviewLoss:
    current: Any  # Normalized text, or (kind, variant, text) for headers and footers.
    with_deletions: str
    tag: str
    author: str
    date: str
    state: str  # gone, shortened or altered
    kept: int | None  # original characters left in order, None if too many to compare
    before: int
    now: tuple[list, list, str]  # what it holds now, how that stands in the text, and the order

    def finding(self, body: str, part: str, story: str) -> Finding:
        detail: dict[str, Any] = {
            "story": story, "body": body, "tag": self.tag, "author": self.author, "date": self.date,
            "lost": None if self.kept is None else self.before - self.kept, "in_source": self.before}
        label = dict(_ADDED_REVISIONS)[self.tag]
        who = f" by {self.author!r}" if self.author else ""
        when = f" dated {self.date!r}" if self.date else ""
        if self.state != "altered":
            what = f"now covers {self.kept} of {self.before} original non-space characters"
        else:
            what = "no longer holds its original text" + (
                "" if self.kept is None else
                ": its characters moved, or the spaces between them changed" if self.kept == self.before else
                f": {self.kept} of {self.before} original non-space characters are left in order")
        # What is left is part of the identity: accepting one change of a revision
        # accepts neither another one nor its loss. A revision that is gone has
        # nothing left, and keeps the key 0.15.0 wrote.
        item = detail if self.state == "gone" else {**detail, "now": self.now}
        return Finding(
            "FID018", ERROR,
            f"{story}: the current text {body[:80]!r} is unchanged, but the pending "
            f"{label}{who}{when} {what}",
            where=story, part=part, extra={**detail, "revision": self.state, "item": item},
        )


@dataclass
class _NoteRevisionView:
    notes: collections.Counter = field(default_factory=collections.Counter)
    revised: collections.Counter = field(default_factory=collections.Counter)
    empty_records: int = 0
    locations: dict[str, str] = field(default_factory=dict)

    def read(self, part: str, note) -> None:
        kinds = {node.tag[len(W):] for node in note.iter(*_REVISION_TAGS)}
        body = _joined(note, shown)
        if not body:
            self.empty_records += len(kinds)
            return
        self.notes[(part, body)] += 1
        for tag in sorted(kinds):
            self.revised[(part, body, tag)] += 1


@dataclass
class NoteRevisions(_NoteRevisionView):
    fallback: _NoteRevisionView = field(default_factory=_NoteRevisionView)


def note_parts_for_comparison(parts: dict[str, bytes], document, *,
                              names: set[str] | None, main: str) -> tuple[str | None, str | None]:
    """Resolve both note parts and require a relationship for each referenced kind."""
    footnotes = footnote_part(parts, names=names, main=main)
    endnotes = endnote_part(parts, names=names, main=main)
    for kind, part in (("footnote", footnotes), ("endnote", endnotes)):
        if (part is None and document is not None
                and next(document.iter(W + kind + "Reference"), None) is not None):
            raise ValueError(f"document has {kind} references but no {kind}s relationship")
    return footnotes, endnotes


def note_revision_inventory(
    parts: dict[str, bytes],
    *,
    trees: dict[str, Any] | None = None,
    footnotes: str | None = "word/footnotes.xml",
    endnotes: str | None = "word/endnotes.xml",
) -> NoteRevisions:
    """Note/kind presence grouped by text, never by note or revision IDs.

    Include deleted words in the key so unwrapping a deletion can be compared
    with the same words in ordinary runs. This is not rendered text or identity.
    Each representation contributes at most once per note and revision kind,
    regardless of fragment count.
    """
    result = NoteRevisions()
    for key, actual, kind in (
        ("word/footnotes.xml", footnotes, "footnote"),
        ("word/endnotes.xml", endnotes, "endnote"),
    ):
        if actual is None or actual not in parts:
            continue
        result.locations[key] = actual
        result.fallback.locations[key] = actual
        root = trees.get(actual) if trees is not None else None
        if root is None:
            root = parse_xml(parts[actual])
        if root.tag != W + kind + 's':
            raise ValueError(f'{actual} has unexpected note-part root {root.tag!r}')
        for note in root.findall(W + kind):
            if note.get(W + 'type') in _BOILERPLATE:
                continue
            primary_note, backup = split_fallback(note)
            result.read(key, primary_note)
            if backup is not None:
                result.fallback.read(key, backup)
    return result


@dataclass
class NoteRevisionComparison:
    findings: list[Finding]
    source_count: int
    compared: int
    skipped: list[str]


def assess_note_revisions(source: NoteRevisions, edited: NoteRevisions) -> NoteRevisionComparison:
    result = _assess_note_view(source, edited)
    _include_fallback(result, _assess_note_view(source.fallback, edited.fallback))
    return result


def _assess_note_view(source: _NoteRevisionView, edited: _NoteRevisionView) -> NoteRevisionComparison:
    """Detect missing ins/del presence only in equally populated text groups.

    A surviving same-kind revision can mask partial removal within a note, and
    identical note text can mask reassignment across notes. Coalescence inside
    a note preserves presence and therefore cannot alone trigger this rule.
    """
    result = NoteRevisionComparison([], sum(source.revised.values()) + source.empty_records, 0, [])
    if source.empty_records:
        result.skipped.append(f'{source.empty_records} source note/kind record(s) have empty text')
    unmatched: collections.Counter = collections.Counter()
    for (part, body, tag), count in source.revised.items():
        location = source.locations.get(part, part)
        if source.notes[(part, body)] != edited.notes[(part, body)]:
            unmatched[location] += count
            continue
        result.compared += count
        lost = count - edited.revised[(part, body, tag)]
        if lost <= 0:
            continue
        label = 'insertion' if tag == 'ins' else 'deletion'
        snippet = body if len(body) <= 80 else body[:77] + '...'
        result.findings.append(Finding(
            'FID010', ERROR,
            f'tracked {label} presence lost in {lost} of {count} source note(s) '
            f'with matching normalized text and note multiplicity: {snippet!r}',
            part=location, extra={'tag':tag, 'body':body, 'lost':lost, 'in_source':count},
        ))
    result.skipped.extend(f'{part}: {count} source note/kind record(s) have changed '
                          'text or note multiplicity' for part, count in unmatched.items())
    return result


@dataclass
class _StoryView:
    #: (kind, variant, text) keys, one entry per effective section slot
    texts: list[_Text]
    constructs: collections.Counter
    parts: dict[tuple[str, str, str], str]


@dataclass
class _StoryFacts:
    primary: _StoryView
    fallback: _StoryView
    #: "kind/variant" -> revision contexts of the parts in those slots
    revisions: dict[str, collections.Counter]
    #: "kind/variant" -> adjacent tracked replacements in those parts
    replacements: dict[str, list[Replacement]]
    #: "kind/variant" -> paragraph texts of those parts, in reading order
    paragraphs: dict[str, list[ParagraphText]]


def _relationship_part(target: str, base: str, names: set[str],
                       names_by_equivalent: dict[str, str]) -> str:
    """Resolve a document relationship target to an existing package part."""
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not parsed.path:
        raise ValueError(f"invalid header/footer relationship target: {target!r}")
    if parsed.path.startswith("/"):
        resolved = parsed.path.lstrip("/")
    else:
        resolved = posixpath.join(base, parsed.path)
    resolved = posixpath.normpath(resolved).lstrip("/")
    if resolved in ("", ".", "..") or resolved.startswith("../"):
        raise ValueError(f"unsafe header/footer relationship target: {target!r}")
    decoded = unquote(resolved, errors="strict")
    for candidate in (resolved, decoded):
        if candidate in names:
            return candidate
    for candidate in (resolved, decoded):
        equivalent = names_by_equivalent.get(candidate.translate(_ASCII_LOWER))
        if equivalent is not None:
            return equivalent
    raise ValueError(f"header/footer relationship target is missing: {target!r}")


def _effective_story_references(
        parts: dict[str, bytes], document, *, main: str,
        names: set[str] | None = None,
        ) -> list[tuple[str, str, str]]:
    """Return effective (kind, variant, part) once for every section slot.

    An omitted reference inherits the corresponding first/even/default story
    from the preceding section. Counting effective slots rather than unique
    parts makes a shared part and several identical split parts equivalent.
    """
    sections = [
        section for section in document.iter(W + "sectPr")
        if not any(
            ancestor.tag == W + "sectPrChange"
            for ancestor in section.iterancestors()
        )
    ]
    direct = [
        child for section in sections for child in section
        if child.tag in _STORY_REFERENCES
    ]
    if not direct:
        return []

    rel_blob = parts.get(relationships_part(main))
    if rel_blob is None:
        raise ValueError(
            "document has header/footer references but no document relationships"
        )
    rel_root = parse_xml(rel_blob)
    relationships = {
        rel.get("Id"): rel
        for rel in rel_root.iter(REL + "Relationship")
    }
    names = names if names is not None else set(parts)
    names_by_equivalent = {
        name.translate(_ASCII_LOWER): name for name in names
    }
    current: dict[tuple[str, str], str] = {}
    effective: list[tuple[str, str, str]] = []
    for section in sections:
        for ref in section:
            kind = _STORY_REFERENCES.get(ref.tag)
            if kind is None:
                continue
            variant = ref.get(W + "type") or "default"
            if variant not in _STORY_VARIANTS:
                raise ValueError(
                    f"unsupported {kind} reference type: {variant!r}"
                )
            rid = ref.get(R + "id")
            if not rid:
                raise ValueError(f"{variant} {kind} reference has no r:id")
            rel = relationships.get(rid)
            if rel is None:
                raise ValueError(
                    f"{variant} {kind} reference {rid!r} has no relationship"
                )
            rel_type = rel.get("Type") or ""
            if not rel_type.endswith("/" + kind):
                raise ValueError(
                    f"{variant} {kind} reference {rid!r} resolves as {rel_type!r}"
                )
            if (rel.get("TargetMode") or "").lower() == "external":
                raise ValueError(
                    f"{variant} {kind} reference {rid!r} is external"
                )
            target = rel.get("Target") or ""
            current[(kind, variant)] = _relationship_part(
                target, posixpath.dirname(main), names, names_by_equivalent,
            )
        effective.extend(
            (kind, variant, part)
            for (kind, variant), part in sorted(current.items())
        )
    return effective


def _revision_contexts(root) -> collections.Counter:
    """(kind, author, effective date) -> number of revision elements."""
    out: collections.Counter = collections.Counter()
    for tag, _ in _ADDED_REVISIONS:
        for node in root.iter(W + tag):
            out[(tag, node.get(W + "author") or "",
                 node.get(_DATE_UTC, node.get(W + "date")) or "")] += 1
    return out


def _story_facts(parts: dict[str, bytes], document, *,
                 references: list[tuple[str, str, str]],
                 pkg: LoadedPackage | None = None,
                 ) -> _StoryFacts:
    primary = _StoryView([], collections.Counter(), {})
    fallback = _StoryView([], collections.Counter(), {})
    trees: dict[str, tuple[Any, list[tuple[_StoryView, Any, _Text]]]] = {}
    revisions: dict[str, collections.Counter] = {}
    replacements: dict[str, list[Replacement]] = {}
    paragraphs: dict[str, list[list[ParagraphText]]] = {}
    views: dict[str, list[ParagraphText]] = {}
    counted: set[tuple[str, str]] = set()
    for kind, variant, part in references:
        if part not in trees:
            if pkg is not None and part in pkg.trees:
                raw_root = pkg.trees[part]
                if raw_root.tag != W + ("hdr" if kind == "header" else "ftr"):
                    raise ValueError(
                        f"{part} is related as a {kind} but has root {raw_root.tag!r}"
                    )
                root, backup = pkg.split_tree(part)
            else:
                raw_root = parse_xml(parts[part])
                if raw_root.tag != W + ("hdr" if kind == "header" else "ftr"):
                    raise ValueError(
                        f"{part} is related as a {kind} but has root {raw_root.tag!r}"
                    )
                root, backup = split_fallback(raw_root)
            representations = [(primary, root, _text_fact(root))]
            if backup is not None:
                representations.append((fallback, backup, _text_fact(backup)))
            trees[part] = root, representations
        root, representations = trees[part]
        for view, tree, (body, original, record) in representations:
            if view is primary or body or original:
                identity = (kind, variant, body)
                view.texts.append((identity, (kind, variant, original), record))
                view.parts.setdefault(identity, part)
            for tag, _, _ in TRACKED:
                view.constructs[(kind, variant, tag)] += _count(tree, tag)
        story = f"{kind}/{variant}"
        if (story, part) not in counted:  # one part can fill several sections' slots
            counted.add((story, part))
            revisions.setdefault(story, collections.Counter()).update(_revision_contexts(root))
            replacements.setdefault(story, []).extend(replacement_inventory(root))
        # Each distinct text a slot shows, once, in the order a reader meets
        # it: a part shared by two sections, two parts with the same text and
        # one more section showing it all read the same.
        if part not in views:
            views[part] = paragraph_views(root)
        shown = paragraphs.setdefault(story, [])
        if not _shown_already(shown, views[part]):
            shown.append(views[part])
    flat = {story: [p for slot in slots for p in slot] for story, slots in paragraphs.items()}
    return _StoryFacts(primary, fallback, revisions, replacements, flat)


def _shown_already(shown: list[list[ParagraphText]], slot: list[ParagraphText]) -> bool:
    return any(slot == earlier for earlier in shown)


def story_reference_count(parts: dict[str, bytes], *,
                          pkg: LoadedPackage | None = None) -> int:
    """Number of effective first/even/default header/footer section slots."""
    if pkg is not None:
        main = pkg.main
        if main in pkg.xml_errors:
            parse_xml(parts[main])
        raw = pkg.trees.get(main)
        if raw is None:
            document = main_document(parts, main)
            document, _ = split_fallback(document)
        else:
            check_main_document_root(raw, main)
            document, _ = pkg.split_tree(main)
        return len(_effective_story_references(
            parts, document, main=main, names=set(pkg.names),
        ))
    main = main_part(parts)
    document, _ = split_fallback(main_document(parts, main))
    return len(_effective_story_references(parts, document, main=main))


@dataclass
class _BodyCounts:
    counts: dict[str, int]
    text_length: int
    deleted_length: int
    revision_text: dict[str, tuple | None]


def _body_counts(root) -> _BodyCounts:
    if root is None:
        return _BodyCounts({}, 0, 0, {})
    counts = {tag: _count(root, tag) for tag, _, _ in TRACKED}
    # FID003 measures characters in w:t and w:delText; tabs, breaks and
    # symbols belong to the paragraph comparison. A tracked move holds its
    # text twice. It counts once, in w:moveTo, where it stands now; the copy
    # in w:moveFrom, which some tools write as deleted text, is not text kept.
    left_behind = {t for moved in root.iter(W + "moveFrom") for t in moved.iter(W + "t", W + "delText")}
    text, deleted = (sum(len(t.text or "") for t in root.iter(W + tag) if t not in left_behind)
                     for tag in ("t", "delText"))
    signatures = {tag: _revision_text_signature(root, tag) for tag in ("ins", "del")}
    return _BodyCounts(counts, text, deleted, signatures)


@dataclass
class _Snapshot:
    primary: _BodyCounts
    fallback: _BodyCounts
    bodies: dict[str, list[_Text]]
    fallback_bodies: dict[str, list[_Text]]
    authors: dict[tuple[str, str], str]
    stories: _StoryFacts
    body_locations: dict[str, str]
    inline_revision_text: _RevisionTextViews
    pending_insertions: PendingInsertions
    note_revisions: NoteRevisions
    main: str
    #: story -> revision contexts: "document", "header/default", "footnotes", ...
    revisions: dict[str, collections.Counter]
    #: story -> adjacent tracked replacements, keyed like `revisions`
    replacements: dict[str, list[Replacement]]
    #: story -> paragraph texts in reading order, keyed like `revisions`
    paragraphs: dict[str, list[ParagraphText]]
    #: bookmarks, fields and internal links of every story
    references: References
    markers: list_markers.ListMarkers
    anchors: comment_anchors.Inventory


def _snapshot(path: PackageSource | LoadedPackage, limits: ArchiveLimits, *,
              list_items: bool = False) -> _Snapshot:
    """Read one bounded package, retain only the fidelity facts, then release it.

    `list_items`: the source has list items to look for, see `list_markers.read`."""
    pkg: LoadedPackage | None = None
    comments_root = None
    if isinstance(path, LoadedPackage):
        # LoadedPackage.open() already streams-verifies binary media without
        # retaining its bytes in memory, so reusing it here keeps large media
        # out of fidelity memory while avoiding redundant ZIP reads.
        pkg = LoadedPackage.open(path, limits=limits)
        parts = pkg.parts
        names = set(pkg.names)
        main = pkg.main
        if main not in names:
            raise ValueError(f"main document part {main} is missing")
        if main in pkg.xml_errors:
            parse_xml(parts[main])
        raw_doc = pkg.trees.get(main)
        if raw_doc is None:
            raw_doc = main_document(parts, main)
            doc, fallback = split_fallback(raw_doc)
        else:
            check_main_document_root(raw_doc, main)
            doc_opt, fallback = pkg.split_tree(main)
            if doc_opt is None:
                doc, fallback = split_fallback(main_document(parts, main))
            else:
                doc = doc_opt
    else:
        # The main part and header/footer part names are relationship targets and
        # cannot be known before the relationship parts are parsed. Inspect
        # metadata first, then read only the main, note-body, relationship and
        # referenced story parts. Large media inside an otherwise valid package
        # never needs to enter fidelity memory.
        names = set(package_names(path, limits))
        parts = read_package(path, limits, members={"_rels/.rels"})
        main = main_part(parts, names=names)
        if main not in names:
            raise ValueError(f"main document part {main} is missing")
        wanted = {main, relationships_part(main)}
        parts.update(read_package(path, limits, members=wanted))
        raw_doc = main_document(parts, main)
        doc, fallback = split_fallback(raw_doc)
    comments = comment_part(parts, names=names, main=main)
    if comments is None and next(doc.iter(W + "commentReference"), None) is not None:
        raise ValueError("document has comment references but no comments relationship")
    footnotes, endnotes = note_parts_for_comparison(parts, doc, names=names, main=main)
    story_references = _effective_story_references(parts, doc, main=main, names=names)
    if not isinstance(path, LoadedPackage):
        story_parts = {part for _, _, part in story_references}
        story_parts.update(part for part in (comments, footnotes, endnotes) if part is not None)
        for find in (numbering_part, styles_part):
            try:
                listed = find(parts, names=names, main=main)
            except (ValueError, etree.XMLSyntaxError):
                continue  # list_markers.read() says what is broken
            if listed is not None:
                story_parts.add(listed)
        if story_parts:
            parts.update(read_package(path, limits, members=story_parts))
    if comments is not None:
        if pkg is not None and comments in pkg.trees:
            check_comment_root(pkg.trees[comments], comments)
            comments_root, _ = pkg.split_tree(comments)
        else:
            comments_root = comment_tree(parts, comments)
    for note, check_root, read_root in (
        (footnotes, check_footnote_root, footnote_part_tree),
        (endnotes, check_endnote_root, endnote_part_tree),
    ):
        if note is None:
            continue
        if pkg is not None and note in pkg.trees:
            check_root(pkg.trees[note], note)
        else:
            read_root(parts, note)

    cached_trees = pkg.trees if pkg is not None else None
    bodies: dict[str, list[_Text]] = {}
    fallback_bodies: dict[str, list[_Text]] = {}
    authors: dict[tuple[str, str], str] = {}
    locations: dict[str, str] = {}
    resolved_body_parts = {"comment": comments, "footnote": footnotes, "endnote": endnotes}
    for part, tag, _, _ in BODY_PARTS:
        fallback_bodies[part] = []
        actual = resolved_body_parts[tag]
        cached = (
            pkg.trees.get(actual)
            if pkg is not None and actual is not None and actual not in pkg.xml_errors
            else None
        )
        body_counts, body_authors = (
            _bodies(parts, actual, tag, fallback=fallback_bodies[part], root=cached)
            if actual is not None else ([], {})
        )
        bodies[part] = body_counts
        if actual is not None:
            locations[part] = actual
        authors.update(
            ((part, body), author) for body, author in body_authors.items()
        )
    stories = _story_facts(parts, doc, references=story_references, pkg=pkg)
    revisions = {"document": _revision_contexts(doc), **stories.revisions}
    replacements = {"document": replacement_inventory(doc), **stories.replacements}
    paragraphs = {"document": paragraph_views(doc), **stories.paragraphs}
    references = References()
    references.read("document", doc)
    # What Word shows of each part, once however many slots show it. Lists are
    # read with every branch of mc:AlternateContent: Word may skip the first.
    shown_in: dict[str, list[Any]] = {main: [raw_doc]}
    # Once per slot, as the constructs of headers and footers are counted: two
    # sections showing one footer part and two showing two identical parts
    # hold the same fields.
    for kind, variant, part in story_references:
        story_tree = (
            pkg.trees[part]
            if pkg is not None and part in pkg.trees
            else parse_xml(parts[part])
        )
        references.read(f"{kind}/{variant}", story_tree)
        shown_in[part] = [story_tree]
    for note_part, story in ((footnotes, "footnotes"), (endnotes, "endnotes")):
        if note_part is not None and note_part in parts:
            if pkg is not None and note_part in pkg.trees:
                raw_notes = pkg.trees[note_part]
                notes, _ = pkg.split_tree(note_part)
            else:
                raw_notes = parse_xml(parts[note_part])
                notes, _ = split_fallback(raw_notes)
            revisions[story] = _revision_contexts(notes)
            replacements[story] = replacement_inventory(notes)
            paragraphs[story] = paragraph_views(notes)
            references.read(story, notes)
            shown_in[note_part] = list(list_markers.noted(raw_doc, raw_notes, story[:-1]))
    markers = list_markers.read(parts, cached_trees, names=names, main=main,
                                stories=itertools.chain.from_iterable(shown_in.values()),
                                # Without mc:AlternateContent both read the same paragraphs.
                                texts=[p.current for p in paragraphs["document"]] if fallback is None else None,
                                items=list_items)
    return _Snapshot(
        _body_counts(doc), _body_counts(fallback), bodies, fallback_bodies, authors,
        stories,
        locations,
        revision_text_views(doc, fallback),
        pending_inventory(doc),
        note_revision_inventory(parts, trees=cached_trees, footnotes=footnotes, endnotes=endnotes),
        main,
        revisions,
        replacements,
        paragraphs,
        references,
        markers,
        comment_anchors.inventory(doc, comments_root, paragraphs["document"]),
    )


def _revision_additions(source: _Snapshot, edited: _Snapshot) -> list[Finding]:
    """FID012: tracked changes the edit added, per story, kind and author.

    A revision is new when its story had no revision of the same kind, author
    and effective date in the source, so splitting or joining an existing
    revision is not an addition. An edit stamped with an existing revision's
    author and date cannot be told apart; FID011 covers the insertion case.
    """
    labels = dict(_ADDED_REVISIONS)
    out = []
    for story in sorted(edited.revisions, key=lambda s: (_STORY_ORDER.index(s.split("/")[0]), s)):
        known = source.revisions.get(story, collections.Counter())
        added: collections.Counter = collections.Counter()
        for (tag, author, date), n in edited.revisions[story].items():
            if (tag, author, date) not in known:
                added[(tag, author)] += n
        for (tag, author), n in sorted(added.items(), key=lambda x: (
                [t for t, _ in _ADDED_REVISIONS].index(x[0][0]), x[0][1])):
            who = f"by {author}" if author else "with no author"
            out.append(Finding(
                "FID012", INFO,
                f"{story}: {n} new tracked {labels[tag]}{'' if n == 1 else 's'} {who}",
                where=story,
                extra={"story": story, "tag": tag, "author": author, "count": n},
            ))
    return out


def _wide_replacements(source: _Snapshot, edited: _Snapshot) -> list[Finding]:
    """FID013: tracked replacements the edit added that re-insert unchanged words."""
    out = []
    for story in sorted(edited.replacements, key=lambda s: (_STORY_ORDER.index(s.split("/")[0]), s)):
        known = source.revisions.get(story, collections.Counter())
        out.extend(assess_replacements(story, edited.replacements[story], known))
    return out


def _paragraph_changes(source: _Snapshot, edited: _Snapshot, *, volume_loss: bool) -> list[Finding]:
    """FID014: paragraphs whose text differs, per story, in reading order.

    A paragraph gone from the main text is a WARN, unless FID003 already
    reports that much text is gone. Headers and notes have rules of their own.
    """
    out = []
    stories = set(source.paragraphs) | set(edited.paragraphs)
    for story in sorted(stories, key=lambda s: (_STORY_ORDER.index(s.split("/")[0]), s)):
        out.extend(assess_paragraphs(story, source.paragraphs.get(story, []),
                                     edited.paragraphs.get(story, []),
                                     losses=story == "document", volume_loss=volume_loss))
    return out


def _story_losses(source: _StoryView, edited: _StoryView) -> list[Finding]:
    out: list[Finding] = []
    # A revision record contains characters and their revisions. Only a story
    # of the same kind and variant can witness that those characters survived.
    unmatched: collections.Counter = collections.Counter()
    reworded: collections.Counter = collections.Counter()
    review_losses: list[_ReviewLoss] = []
    for slot in sorted({identity[:2] for identity, _, _ in source.texts}):
        shown = [s for s in source.texts if s[0][:2] == slot]
        # A header the source already shows in another section is no rewording
        # of this one: it stands in the place of the header that is lost.
        unmatched.update(_unmatched(shown, [e for e in edited.texts if e[0][:2] == slot],
                                    review_losses=review_losses, reworded=reworded,
                                    not_new={s[0] for s in shown}))
    in_source = collections.Counter(
        identity for identity, _, _ in source.texts)
    for (kind, variant, body), n in in_source.items():
        lost = unmatched[(kind, variant, body)]
        if lost <= 0:
            continue
        occurrences = (
            "" if lost == 1 and n == 1 else f" ({lost} of {n} occurrences)"
        )
        if body:
            snippet = body if len(body) <= 80 else body[:77] + "..."
            content = f' Its normalised text was: "{snippet}"'
        else:
            content = (
                " It was an explicitly referenced empty story; preserving it "
                "matters because it can suppress an inherited story."
            )
        changed = reworded[(kind, variant, body)] == lost
        out.append(Finding(
            "FID007", WARN if changed else ERROR,
            f"the text of a source {variant} {kind} story was changed without "
            f"tracking{occurrences}.{content}" if changed else
            f"a source {variant} {kind} story is missing from the edited file or "
            f"lost text or a pending revision{occurrences}.{content}",
            where=f"{kind}/{variant}",
            part=source.parts[(kind, variant, body)],
            extra={
                "story_kind": kind,
                "variant": variant,
                "body": body,
                "change": "changed" if changed else "missing",
                "lost": lost,
                "in_source": n,
            },
        ))

    labels = {tag: (label, severity) for tag, label, severity in TRACKED}
    for (kind, variant, tag), before in source.constructs.items():
        if not before:
            continue
        after = edited.constructs.get((kind, variant, tag), 0)
        if after >= before:
            continue
        label, severity = labels[tag]
        lost = before - after
        out.append(Finding(
            "FID008", ERROR if after == 0 else severity,
            f"{variant} {kind} {label}: {before} -> {after} "
            f'({"all lost" if after == 0 else f"{lost} lost"})',
            where=f"{kind}/{variant}",
            extra={
                "story_kind": kind,
                "variant": variant,
                "tag": tag,
                "before": before,
                "after": after,
            },
        ))
    for loss in review_losses:
        kind, variant, body = loss.current
        key = kind, variant, loss.tag
        # FID008 reports that a revision is gone, but not what another one holds now.
        if body and (loss.state == "altered" or source.constructs[key] <= edited.constructs[key]):
            out.append(loss.finding(body, source.parts[loss.current], f"{kind}/{variant}"))
    return out


def _construct_changes(source: _BodyCounts, edited: _BodyCounts) -> list[Finding]:
    out: list[Finding] = []
    for tag, label, sev in TRACKED:
        a, b = source.counts.get(tag, 0), edited.counts.get(tag, 0)
        if b < a:
            # Word can join adjacent deletion/insertion wrappers on a save.
            # Suppress the count-only loss only with a positive content witness;
            # two unsupported (None) signatures must never count as equal.
            witness = source.revision_text.get(tag)
            if witness is not None and witness == edited.revision_text.get(tag):
                continue
            lost = a - b
            out.append(Finding(
                "FID001",
                ERROR if b == 0 else sev,
                f"{label}: {a} -> {b} "
                f'({"all lost" if b == 0 else f"{lost} lost"})',
                extra={"tag": tag, "before": a, "after": b},
            ))
        elif b > a:
            # A higher count is not itself a defect: the agent may legitimately
            # have added an item, or wrapped its edit in w:ins. Neither this
            # count nor revision-ID uniqueness establishes editing correctness.
            out.append(Finding(
                "FID002", INFO,
                f"{label}: {a} -> {b} - added during editing "
                "(count increase alone does not establish a defect)",
                extra={"tag": tag, "before": a, "after": b},
            ))
    return out


class _RevisionCounts(NamedTuple):
    source_count: int
    compared: int
    skipped: tuple[str, ...]

    @classmethod
    def from_result(cls, result: TextComparison | GrowthComparison | NoteRevisionComparison
                    ) -> _RevisionCounts:
        return cls(result.source_count, result.compared, tuple(result.skipped))


class _RevisionCoverage(NamedTuple):
    """Only the totals and reasons survive the comparison, never the snapshots."""
    text: _RevisionCounts
    growth: _RevisionCounts
    notes: _RevisionCounts


def compare(source: PackageSource | LoadedPackage,
            edited: PackageSource | LoadedPackage, *,
            limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS) -> list[Finding]:
    """What did `edited` lose relative to `source`?

    Package reads are bounded by `limits`. Raises package/XML exceptions;
    callers that may be handed invalid input should use the CLI, which converts
    a failed requested comparison into an error-level `FID000` finding. When
    only the list markers cannot be read, the result has that finding, with
    `extra["surface"]`, beside those of the rest of the comparison.
    """
    return _compare(source, edited, limits)[0]


def _compare(source: PackageSource | LoadedPackage, edited: PackageSource | LoadedPackage,
             limits: ArchiveLimits) -> tuple[list[Finding], _RevisionCoverage]:
    source_snapshot = _snapshot(source, limits)
    edited_snapshot = _snapshot(edited, limits, list_items=source_snapshot.markers.by_style)
    out = _construct_changes(source_snapshot.primary, edited_snapshot.primary)
    out.extend(_fallback_warning(f)
               for f in _construct_changes(source_snapshot.fallback, edited_snapshot.fallback)
               if f.code == "FID001")
    out.extend(_revision_additions(source_snapshot, edited_snapshot))
    out.extend(_wide_replacements(source_snapshot, edited_snapshot))
    volume = _text_loss(source_snapshot.primary, edited_snapshot.primary)
    out.extend(_paragraph_changes(source_snapshot, edited_snapshot, volume_loss=bool(volume)))
    out.extend(comment_anchors.assess(source_snapshot.anchors, edited_snapshot.anchors,
                                     edited_snapshot.main))

    notes = assess_note_revisions(
        source_snapshot.note_revisions, edited_snapshot.note_revisions,
    )
    # Do not duplicate an existing FID010 on the same note group and kind.
    note_losses = {(f.part, f.extra["body"], f.extra["tag"], f.extra.get("branch") == "fallback")
                   for f in notes.findings}
    for part, tag, code, label in BODY_PARTS:
        # A source item whose current text is empty has nothing to lose here.
        src_bodies = [item for item in source_snapshot.bodies[part] if item[0]]
        changed_records: list[_ReviewLoss] = []
        # A comment is someone else's words: rewording one is always a loss.
        reworded: collections.Counter | None = (
            None if tag == "comment" else collections.Counter())
        unmatched = _unmatched(src_bodies, edited_snapshot.bodies[part],
                               review_losses=changed_records, reworded=reworded)
        location = source_snapshot.body_locations.get(part, part)
        in_source = collections.Counter(body for body, _, _ in src_bodies)
        for body, n in in_source.items():
            lost = unmatched[body]
            if lost <= 0:
                continue
            who = source_snapshot.authors.get((part, body), "")
            snippet = body if len(body) <= 60 else body[:57] + "..."
            times = "" if lost == 1 and n == 1 else f" ({lost} of {n})"
            extra = {"body": body, "author": who, "lost": lost, "in_source": n}
            if reworded is not None:
                changed = reworded[body] == lost
                extra["change"] = "changed" if changed else "missing"
                if changed:
                    out.append(Finding(
                        code, WARN,
                        f"the text of a {label} was changed without tracking{times}. "
                        f'Its text in the source was: "{snippet}"',
                        part=source_snapshot.body_locations.get(part, part), extra=extra,
                    ))
                    continue
                # The note can still stand there and have lost one space of
                # a pending revision, so say no more than FID007 does.
                out.append(Finding(
                    code, ERROR,
                    f"a source {label} is missing from the edited file or lost text or a "
                    f'pending revision{times}. Its text in the source was: "{snippet}"',
                    part=source_snapshot.body_locations.get(part, part), extra=extra,
                ))
                continue
            out.append(Finding(
                code, ERROR,
                f"a {label} present in the source is gone from the edited "
                f"file{times} - its text is not there under any id, so nothing "
                f"downstream will report it"
                + (f". {label.capitalize()} by {who}: " if who
                   else f". {label.capitalize()}: ")
                + f'"{snippet}"',
                part=source_snapshot.body_locations.get(part, part), extra=extra,
            ))

        source_fallback = [item for item in source_snapshot.fallback_bodies[part] if item[0]]
        fallback_counts = collections.Counter(body for body, _, _ in source_fallback)
        changed_backups: list[_ReviewLoss] = []
        reworded_backups: collections.Counter | None = (
            None if tag == "comment" else collections.Counter())
        missing = _unmatched(source_fallback, edited_snapshot.fallback_bodies[part],
                             review_losses=changed_backups, reworded=reworded_backups)
        for fallback, changes in ((False, changed_records), (True, changed_backups)):
            for loss in changes:
                if loss.state != "altered" and (location, loss.with_deletions, loss.tag, fallback) in note_losses:
                    continue
                finding = loss.finding(loss.current, location, tag + "s")
                out.append(_fallback_warning(finding) if fallback else finding)
        for body, lost in missing.items():
            extra = {"body": body, "lost": lost, "in_source": fallback_counts[body]}
            what = "is missing or changed in the edited file"
            if reworded_backups is not None:
                changed = reworded_backups[body] == lost
                extra["change"] = "changed" if changed else "missing"
                what = ("was changed without tracking" if changed else
                        "is missing from the edited file or lost text or a pending revision")
            out.append(_fallback_warning(Finding(
                code, WARN, f"text of a source {label} {what}",
                part=source_snapshot.body_locations.get(part, part), extra=extra,
            )))

    out.extend(_story_losses(source_snapshot.stories.primary, edited_snapshot.stories.primary))
    out.extend(_fallback_warning(f) for f in
               _story_losses(source_snapshot.stories.fallback, edited_snapshot.stories.fallback))
    out.extend(assess_references(
        source_snapshot.references, edited_snapshot.references,
    ))
    out.extend(list_markers.assess(source_snapshot.markers, edited_snapshot.markers))
    out.extend(list_items.assess(source_snapshot.markers, edited_snapshot.markers))
    text = assess_revision_text_views(
        source_snapshot.inline_revision_text, edited_snapshot.inline_revision_text,
        part=source_snapshot.main,
    )
    out.extend(text.findings)
    # A narrow growth witness, not proof of which editor performed the change.
    growth = assess_insertion_growth(
        source_snapshot.pending_insertions,
        edited_snapshot.pending_insertions,
        part=source_snapshot.main,
    )
    out.extend(growth.findings)
    out.extend(notes.findings)

    out.extend(volume)
    out.extend(_fallback_warning(f)
               for f in _text_loss(source_snapshot.fallback, edited_snapshot.fallback))
    return out, _RevisionCoverage(
        _RevisionCounts.from_result(text),
        _RevisionCounts.from_result(growth),
        _RevisionCounts.from_result(notes),
    )


def _text_loss(source: _BodyCounts, edited: _BodyCounts) -> list[Finding]:
    ta, tb = source.text_length, edited.text_length
    # Text an edit moved into new tracked deletions is still in the document,
    # so a tracked replacement that shortens the text is not a loss. Only the
    # growth counts: deletions already pending in the source cannot hide an
    # untracked loss, and resolving them adds nothing to the edited side.
    kept = max(0, edited.deleted_length - source.deleted_length)
    if ta and tb + kept < ta * TEXT_LOSS_THRESHOLD:
        note = (f", after counting {kept} characters kept as new tracked deletions"
                if kept else "")
        return [Finding(
            "FID003", ERROR,
            f"text volume fell from {ta} to {tb} characters "
            f"({round(100 * (1 - (tb + kept) / ta))}% of content lost{note})",
            extra={"before": ta, "after": tb,
                   **({"tracked_deleted": kept} if kept else {})},
        )]
    return []
