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
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from fractions import Fraction
from typing import Any
from urllib.parse import unquote, urlsplit

from lxml import etree

from . import comment_anchors, list_markers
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
    PendingInsertions, inventory as pending_inventory, assess as assess_insertion_growth,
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


def _record(item) -> tuple | None:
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
    # Detached AlternateContent backups can start with runs, with no
    # paragraph ancestor. Visit each character once even in nested text boxes.
    for event, node in etree.iterwalk(item, events=("start", "end")):
        if event == "start" and node.tag in _TEXT_TAGS:
            text = shown(node)
            if not text:
                continue
            state = tuple((a.tag, a.get(W + "author"), a.get(W + "date"), a.get(_DATE_UTC))
                          for a in reversed(list(node.iterancestors())) if a.tag in wrappers)
            out.extend((char, state) for char in text)
        elif event == "end" and node.tag == W + "p":
            mark = node.find(W + "pPr/" + W + "rPr")
            out.append(("\n", () if mark is None else tuple(
                (e.tag, e.get(W + "author"), e.get(W + "date"), e.get(_DATE_UTC))
                for e in mark if e.tag in wrappers)))
    return tuple(out)


def _without_new_revisions(record: tuple, known: set) -> tuple:
    """A record with the revisions not in `known` rejected: their insertions
    dropped and their deletion wrappers removed."""
    out = []
    for char, state in record:
        new = [w for w in state if w not in known]
        if any(w[0] in _INSERTED for w in new):
            continue
        out.append((char, tuple(w for w in state if w in known)))
    return tuple(out)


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
#: Characters of revised items to read for those comparisons, likewise.
_MAX_REWORDED_CHARACTERS = 10_000_000
_HIDDEN = {W + "del", W + "moveFrom"}


@dataclass(frozen=True)
class _Wording:
    """What a reader sees of an item, and what its pending revisions hold."""
    #: words in the text with the pending revisions accepted
    words: collections.Counter
    #: (character, the revisions covering it), in order. A run of whitespace
    #: is one space, as in every text rule, but a missing one is a change.
    pending: tuple[tuple[str, frozenset[tuple]], ...] = ()
    #: positions in `pending` that text outside every revision comes before
    breaks: frozenset[int] = frozenset()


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
    breaks: set[int] = set()
    for char, state in record:
        wrappers = frozenset(state)
        if known is not None:
            if any(w[0] in _INSERTED for w in wrappers - known):
                continue
            wrappers &= known
        hidden = any(w[0] in _HIDDEN for w in wrappers)
        # A paragraph mark separates words whatever happens to it.
        if not hidden or char == "\n":
            visible.append(char)
        if not wrappers:
            breaks.add(len(pending))
            continue
        unit = (" " if char.isspace() else char, wrappers)
        if unit[0] != " " or not pending or pending[-1] != unit or len(pending) in breaks:
            pending.append(unit)
    return _Wording(collections.Counter(_WORDS.findall("".join(visible))), tuple(pending),
                    frozenset(breaks - {0, len(pending)}))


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
    if before.pending != after.pending:
        return None
    # Both gaining and losing a break moves text from one revision to another.
    if not (before.breaks <= after.breaks or after.breaks <= before.breaks):
        return None
    return Fraction(2 * kept, total + now)


def _count_reworded(source: list[_Text], edited: list[_Text]) -> collections.Counter:
    """Current texts of lost source items that an unclaimed edited item rewords.

    Each edited item accounts for at most one source item. As many source
    items as possible are accounted for. When not all can be, those that kept
    most of their text come first, then by their text, so the order of the
    items in the part never decides which one is reported as lost.
    """
    out: collections.Counter = collections.Counter()
    if len(source) * len(edited) > _MAX_REWORDED_PAIRS:
        return out
    plain = {j: _wording(item) for j, item in enumerate(edited) if item[2] is None}
    revised = {j: frozenset(w for _, state in item[2] for w in state)
               for j, item in enumerate(edited) if item[2] is not None}
    read: dict[frozenset[tuple], dict[int, _Wording]] = {}
    characters = 0
    candidates: dict[int, dict[int, Fraction]] = {}
    for i, item in enumerate(source):
        before = _wording(item)
        known = frozenset(w for _, state in item[2] or () for w in state)
        if known not in read:
            # An item without one of the source's revisions has lost it.
            wanted = [j for j, contexts in revised.items() if known <= contexts]
            characters += sum(len(edited[j][2]) for j in wanted)
            if characters > _MAX_REWORDED_CHARACTERS:
                return collections.Counter()
            read[known] = {j: _wording(edited[j], known) for j in wanted}
        after = {**({} if known else plain), **read[known]}
        found = {j: share for j, wording in after.items()
                 if (share := _reworded(before, wording)) is not None}
        if found:
            candidates[i] = found

    owner: dict[int, int] = {}  # edited index -> source index

    def assign(start: int) -> bool:
        # An augmenting path keeps every source item matched so far, so the
        # result depends on the order of the calls, not on the path taken.
        queue, previous = collections.deque([start]), {start: (start, -1)}
        while queue:
            i = queue.popleft()
            for j in candidates[i]:
                holder = owner.get(j)
                if holder is None:
                    while j >= 0:
                        owner[j] = i
                        i, j = previous[i]
                    return True
                if holder not in previous:
                    previous[holder] = (i, j)
                    queue.append(holder)
        return False

    for i in sorted(candidates, key=lambda i: (-max(candidates[i].values()), source[i][0],
                                               repr(source[i][2]))):
        if assign(i):
            out[source[i][0]] += 1
    return out


def _unmatched(source: list[_Text], edited: list[_Text], *,
               review_losses: list[_ReviewLoss] | None = None,
               reworded: collections.Counter | None = None) -> collections.Counter:
    """Current texts of source items that no edited item accounts for.

    An item is kept when an edited item has the same current text. A source
    item with no text revisions of its own is also kept by an edited item
    whose text, with every revision rejected, is the source text: each change
    to it is tracked, and rejecting them restores it. A source item with
    pending revisions is kept by an edited item whose character record, with
    every revision the source item did not have rejected, is the source
    record: each pending revision keeps its text, author and date, and every
    change is a new tracked revision. Each edited item accounts for at most
    one source item. FID018 separately checks the revision record of unique
    current-text matches, after all reassignments.

    `reworded`, when given, receives how many of the returned items still stand
    in the edited file with their text changed (see `_reworded`).
    """
    by_current: dict = collections.defaultdict(list)
    by_original: dict = collections.defaultdict(list)
    revised = []
    for index, (current, original, record) in enumerate(edited):
        by_current[current].append(index)
        by_original[original].append(index)
        if record is not None:
            revised.append(index)

    owner: dict[int, int] = {}  # edited index -> source index

    def tracked_matches(i: int, *, free_only: bool = False) -> Iterator[int]:
        current, _, record = source[i]
        known = {w for _, state in record for w in state} if record is not None else set()
        candidates = by_original.get(current, ()) if record is None else revised
        for j in candidates:
            if free_only and j in owner:
                continue
            other = edited[j][2]
            if record is None or (other is not None and _without_new_revisions(other, known) == record):
                yield j

    # Current-text assignments come first: with the same rejected text, then by
    # content, so the order in the part never decides which items stay free.
    unassigned = []
    for i, (current, original, _) in enumerate(source):
        same = next((j for j in by_current.get(current, ())
                     if j not in owner and edited[j][1] == original), None)
        if same is None:
            unassigned.append(i)
        else:
            owner[same] = i
    pending = []
    for i in unassigned:
        available = [j for j in by_current.get(source[i][0], ()) if j not in owner]
        if available:
            owner[min(available, key=lambda j: (edited[j][1], repr(edited[j][2])))] = i
        else:
            pending.append(i)

    remaining = []
    for i in pending:
        match = next(tracked_matches(i, free_only=True), None)
        if match is None:
            remaining.append(i)
        else:
            owner[match] = i

    exhausted: set[int] = set()

    def reassign(start: int) -> bool:
        # Follow occupied matches until we find a free edited item. Only then
        # move the assignments back along that path, keeping every earlier match.
        queue = collections.deque([start])
        previous: dict[int, tuple[int, int]] = {}
        while queue:
            src = queue.popleft()
            candidates = itertools.chain(by_current.get(source[src][0], ()), tracked_matches(src))
            for dst in candidates:
                holder = owner.get(dst)
                if holder is None:
                    owner[dst] = src
                    while src != start:
                        src, dst = previous[src]
                        owner[dst] = src
                    return True
                if holder not in previous and holder not in exhausted:
                    previous[holder] = (src, dst)
                    queue.append(holder)
        # No free edited item is reachable from any of these owners. A later
        # successful path cannot go through them either.
        exhausted.update(previous)
        return False

    lost: collections.Counter = collections.Counter()
    lost_items = []
    for i in remaining:
        if len(owner) == len(edited) or not reassign(i):
            lost[source[i][0]] += 1
            lost_items.append(source[i])
    if reworded is not None and lost_items:
        reworded.update(_count_reworded(
            lost_items, [item for j, item in enumerate(edited) if j not in owner]))
    if review_losses is not None:
        occurrences = collections.Counter(current for current, _, _ in source)
        edited_contexts: set | None = None
        for j, i in owner.items():
            current, _, record = source[i]
            other, _, after = edited[j]
            if (record is None or current != other or occurrences[current] != 1
                    or len(by_current[current]) != 1 or record == after):
                continue
            # A tracked edit may preserve this record in another item while
            # a different item takes on its old text. Identity is ambiguous then.
            before, now = _pending_text(record), _pending_text(after)
            missing = {context: gone for context, text in before.items()
                       if (gone := _lost_characters(text, now.get(context, "")))}
            if not missing:
                continue
            if edited_contexts is None:
                # If a whole review pass was re-attributed, do not scan every
                # revised item for every author/date absent from the output.
                edited_contexts = {c for idx in revised for c in _pending_text(edited[idx][2])}
            if edited_contexts.issuperset(missing) and next(tracked_matches(i), None) is not None:
                continue
            full = _norm("".join(char for char, _ in record))
            for context, count in missing.items():
                tag, author, date = context
                review_losses.append(_ReviewLoss(current, full, tag, author, date,
                                                 count, len(before[context])))
    return lost


def _pending_text(record: tuple | None) -> dict[tuple[str, str, str], str]:
    """The non-space characters per revision kind, author and effective date, in order.

    Splitting a run, coalescing wrappers, reflowing or renumbering does not
    change them. Paragraph marks alone do not identify a review.
    """
    out: dict[tuple[str, str, str], list[str]] = {}
    for char, state in record or ():
        if not char.isspace():
            for tag, author, date, utc in state:
                out.setdefault((tag[len(W):], author or "", utc or date or ""), []).append(char)
    return {context: "".join(characters) for context, characters in out.items()}


def _lost_characters(before: str, after: str) -> int:
    """How many characters of a pending revision are no longer there.

    Characters added to it are not a loss here. Among as many or more, the
    ones between the common start and end were replaced.
    """
    if len(after) < len(before):
        return len(before) - len(after)
    rest = iter(after)
    if all(char in rest for char in before):
        return 0
    start = len(posixpath.commonprefix((before, after)))
    end = len(posixpath.commonprefix((before[start:][::-1], after[start:][::-1])))
    return len(before) - start - end


@dataclass(frozen=True)
class _ReviewLoss:
    current: Any  # Normalized text, or (kind, variant, text) for headers and footers.
    with_deletions: str
    tag: str
    author: str
    date: str
    lost: int
    before: int

    def finding(self, body: str, part: str, story: str) -> Finding:
        detail = {"story": story, "body": body, "tag": self.tag,
                  "author": self.author, "date": self.date,
                  "lost": self.lost, "in_source": self.before}
        label = dict(_ADDED_REVISIONS)[self.tag]
        who = f" by {self.author!r}" if self.author else ""
        when = f" dated {self.date!r}" if self.date else ""
        return Finding(
            "FID018", ERROR,
            f"{story}: the current text {body[:80]!r} is unchanged, but the pending "
            f"{label}{who}{when} now covers {self.before - self.lost} of "
            f"{self.before} original non-space characters",
            where=story, part=part, extra={**detail, "item": detail},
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
    # symbols belong to the paragraph comparison.
    text = sum(len(t.text or "") for t in root.iter(W + "t"))
    deleted = sum(len(t.text or "") for t in root.iter(W + "delText"))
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
    anchors: dict[comment_anchors.Comment, comment_anchors.Anchor]


def _snapshot(path: PackageSource | LoadedPackage, limits: ArchiveLimits) -> _Snapshot:
    """Read one bounded package, retain only the fidelity facts, then release it."""
    pkg: LoadedPackage | None = None
    comments_root = None
    if isinstance(path, LoadedPackage):
        # LoadedPackage.open() already streams-verifies binary media without
        # retaining its bytes in memory, so reusing it here keeps large media
        # out of fidelity memory while avoiding redundant ZIP reads.
        pkg = path
        parts = pkg.parts
        names = set(pkg.names)
        main = pkg.main
        if main not in names:
            raise ValueError(f"main document part {main} is missing")
        if main in pkg.xml_errors:
            parse_xml(parts[main])
        raw_doc = pkg.trees.get(main)
        if raw_doc is None:
            doc, fallback = split_fallback(main_document(parts, main))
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
        doc, fallback = split_fallback(main_document(parts, main))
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
    shown_in: dict[str, Any] = {main: doc}  # each part once, however many slots show it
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
        shown_in.setdefault(part, story_tree)
    for note_part, story in ((footnotes, "footnotes"), (endnotes, "endnotes")):
        if note_part is not None and note_part in parts:
            if pkg is not None and note_part in pkg.trees:
                notes, _ = pkg.split_tree(note_part)
            else:
                notes, _ = split_fallback(parse_xml(parts[note_part]))
            revisions[story] = _revision_contexts(notes)
            replacements[story] = replacement_inventory(notes)
            paragraphs[story] = paragraph_views(notes)
            references.read(story, notes)
            shown_in[note_part] = notes
    markers = list_markers.read(parts, cached_trees, names=names, main=main,
                                stories=shown_in.values())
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


def _paragraph_changes(source: _Snapshot, edited: _Snapshot) -> list[Finding]:
    """FID014: paragraphs whose text differs, per story, in reading order."""
    out = []
    stories = set(source.paragraphs) | set(edited.paragraphs)
    for story in sorted(stories, key=lambda s: (_STORY_ORDER.index(s.split("/")[0]), s)):
        out.extend(assess_paragraphs(story, source.paragraphs.get(story, []),
                                     edited.paragraphs.get(story, [])))
    return out


def _story_losses(source: _StoryView, edited: _StoryView) -> list[Finding]:
    out: list[Finding] = []
    # A revision record contains characters and their revisions. Only a story
    # of the same kind and variant can witness that those characters survived.
    unmatched: collections.Counter = collections.Counter()
    reworded: collections.Counter = collections.Counter()
    review_losses: list[_ReviewLoss] = []
    for slot in sorted({identity[:2] for identity, _, _ in source.texts}):
        unmatched.update(_unmatched([s for s in source.texts if s[0][:2] == slot],
                                    [e for e in edited.texts if e[0][:2] == slot],
                                    review_losses=review_losses, reworded=reworded))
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
        if body and source.constructs[key] <= edited.constructs[key]:  # else FID008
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


def compare(source: PackageSource | LoadedPackage,
            edited: PackageSource | LoadedPackage, *,
            limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS) -> list[Finding]:
    """What did `edited` lose relative to `source`?

    Package reads are bounded by `limits`. Raises package/XML exceptions;
    callers that may be handed invalid input should use the CLI, which converts
    a failed requested comparison into an error-level `FID000` finding.
    """
    source_snapshot = _snapshot(source, limits)
    edited_snapshot = _snapshot(edited, limits)
    out = _construct_changes(source_snapshot.primary, edited_snapshot.primary)
    out.extend(_fallback_warning(f)
               for f in _construct_changes(source_snapshot.fallback, edited_snapshot.fallback)
               if f.code == "FID001")
    out.extend(_revision_additions(source_snapshot, edited_snapshot))
    out.extend(_wide_replacements(source_snapshot, edited_snapshot))
    out.extend(_paragraph_changes(source_snapshot, edited_snapshot))
    out.extend(comment_anchors.assess(source_snapshot.anchors, edited_snapshot.anchors,
                                     edited_snapshot.main))

    note_findings = assess_note_revisions(
        source_snapshot.note_revisions, edited_snapshot.note_revisions,
    ).findings
    # Do not duplicate an existing FID010 on the same note group and kind.
    note_losses = {(f.part, f.extra["body"], f.extra["tag"], f.extra.get("branch") == "fallback")
                   for f in note_findings}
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
                if (location, loss.with_deletions, loss.tag, fallback) in note_losses:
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
    out.extend(assess_revision_text_views(
        source_snapshot.inline_revision_text, edited_snapshot.inline_revision_text,
        part=source_snapshot.main,
    ).findings)
    # A narrow growth witness, not proof of which editor performed the change.
    out.extend(assess_insertion_growth(
        source_snapshot.pending_insertions,
        edited_snapshot.pending_insertions,
        part=source_snapshot.main,
    ).findings)
    out.extend(note_findings)

    out.extend(_text_loss(source_snapshot.primary, edited_snapshot.primary))
    out.extend(_fallback_warning(f)
               for f in _text_loss(source_snapshot.fallback, edited_snapshot.fallback))
    return out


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
