"""Preserved review comments that exchanged (FID017) or moved off (FID021) their selections."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import re
from typing import NamedTuple

from lxml import etree

from .comments import W
from .finding import ERROR, Finding
from .paragraphs import SHOWN, ParagraphText, paragraph_text
from .review_ids import decimal_id
from .revision_text import MAX_SCAN_WORK
from .runtext import shown
from .xmlutil import split_fallback


class Comment(NamedTuple):
    text: str
    author: str


@dataclass(frozen=True)
class Anchor:
    paragraph: str
    selected: str
    number: int = field(compare=False)  # Inserting an earlier paragraph only shifts the location.


@dataclass
class Inventory:
    anchors: dict[Comment, Anchor] = field(default_factory=dict)
    # Unique plain text -> paragraph ID, or "" if absent. The destination
    # can be a paragraph that carried no comment in the source.
    plain: dict[str, str] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    ids: Counter[str] = field(default_factory=Counter)


_PARA_ID = "{http://schemas.microsoft.com/office/word/2010/wordml}paraId"
_NUMBERING = re.compile(r"\d+(?:[^\W\d_]\b)?|\b(?:[IVXLCDMivxlcdm]+|[^\W\d_])\b")
_MARKERS = tuple(W + name for name in ("commentRangeStart", "commentRangeEnd", "commentReference"))
_COMPLEX = {W + tag for tag in ("ins", "del", "moveFrom", "moveTo", "delText",
                                "fldSimple", "fldChar", "instrText", "delInstrText",
                                "drawing", "pict", "object", "txbxContent", "altChunk")}


def _id(node) -> str | None:
    return decimal_id(node.get(W + "id"))


def _comments(root) -> dict[str, Comment]:
    """Count every direct definition, including unanchored copies of a body."""
    primary, _ = split_fallback(root)
    definitions = primary.findall(W + "comment")
    ids = Counter(_id(node) for node in definitions)
    candidates = {}
    texts: Counter[str] = Counter()
    for node in definitions:
        paragraphs = (paragraph_text(p, "current") for p in node.iter(W + "p"))
        body = " ".join(filter(None, paragraphs))
        texts[body] += 1
        cid = _id(node)
        if cid is not None and ids[cid] == 1 and body and next(node.iter(*_COMPLEX), None) is None:
            candidates[cid] = Comment(body, node.get(W + "author", ""))
    return {cid: comment for cid, comment in candidates.items() if texts[comment.text] == 1}


def _complex_paragraphs(doc) -> set[etree._Element]:
    """Exclude both paragraphs containing a complex run and ones inside a complex wrapper."""
    blocked: set[etree._Element] = set()
    walk = etree.iterwalk(doc, events=("start",), tag=tuple(_COMPLEX))
    for _, node in walk:
        blocked.update(node.iterancestors(W + "p"))
        blocked.update(node.iter(W + "p"))
        walk.skip_subtree()  # Nested wrappers would revisit all the same paragraphs.
    return blocked


def inventory(doc, comments, paragraphs: list[ParagraphText]) -> Inventory:
    """Both ends and the reference must belong to a single, unique plain paragraph."""
    result = Inventory()
    notes = _comments(comments) if comments is not None else {}
    if not notes:
        return result
    # A second start/end/reference elsewhere makes even a well-formed local triple ambiguous.
    markers: Counter[str] = Counter()
    marked: set[etree._Element] = set()
    for node in doc.iter(*_MARKERS):
        cid = _id(node)
        if cid is not None and cid in notes:
            markers[cid] += 1
            if node.tag == _MARKERS[0]:
                marked.update(node.iterancestors(W + "p"))
    if not marked:
        return result
    result.order = [p.current for p in paragraphs]
    copies = Counter(result.order)
    blocked = _complex_paragraphs(doc)
    for number, (p, text) in enumerate(zip(doc.iter(W + "p"), result.order), 1):
        pid = (p.get(_PARA_ID) or "").upper()
        if pid:
            result.ids[pid] += 1
        if not text or copies[text] != 1 or p in blocked:
            continue
        result.plain[text] = pid
        if p not in marked:
            continue
        pieces = []
        offsets: dict[str, list[tuple[str, int]]] = defaultdict(list)
        length = 0
        for node in p.iter():
            if node.tag in _MARKERS:
                cid = _id(node)
                if cid is not None and cid in notes and markers[cid] == 3:
                    offsets[cid].append((node.tag, length))
            else:
                piece = shown(node)
                if piece:
                    pieces.append(piece)
                    length += len(piece)
        # Searching one long paragraph for many overlapping ranges must stay bounded.
        if length * len(offsets) > MAX_SCAN_WORK:
            continue
        raw = "".join(pieces)
        for cid, positions in offsets.items():
            if tuple(tag for tag, _ in positions) != _MARKERS:
                continue
            selected = " ".join(raw[positions[0][1]:positions[1][1]].split())
            if selected and text.find(selected) == text.rfind(selected) != -1:
                result.anchors[notes[cid]] = Anchor(text, selected, number)
    return result


def _unique(anchors: dict[Comment, Anchor]) -> dict[Comment, Anchor]:
    """Only a reciprocal swap needs a single comment at each end."""
    counts = Counter(anchors.values())
    return {comment: anchor for comment, anchor in anchors.items() if counts[anchor] == 1}


def _swaps(source: dict[Comment, Anchor], edited: dict[Comment, Anchor],
           part: str) -> tuple[list[Finding], set[Comment]]:
    at_source = {anchor: comment for comment, anchor in source.items()}
    out = []
    paired: set[Comment] = set()
    for comment in sorted(source.keys() & edited.keys()):
        before, after = source[comment], edited[comment]
        partner = at_source.get(after)
        if partner is None or partner <= comment or edited.get(partner) != before:
            continue
        paired.update((comment, partner))
        moves = []
        descriptions = []
        for note in (comment, partner):
            old, new = source[note], edited[note]
            moves.append({"comment": note.text, "author": note.author,
                          "before": old.selected, "after": new.selected,
                          "paragraph_sha256": hashlib.sha256(old.paragraph.encode()).hexdigest()})
            descriptions.append(f"{note.text[:SHOWN]!r} moved from {old.selected[:SHOWN]!r} "
                                f"(source paragraph {old.number}) to {new.selected[:SHOWN]!r} "
                                f"(edited paragraph {new.number})")
        out.append(Finding("FID017", ERROR, "Two comments exchanged their anchors. "
                           + ". ".join(descriptions), where="document", part=part,
                           extra={"story": "document", "moves": moves}))
    return out, paired


def _label(text: str) -> str:
    """Group possible labels, including 2a, Article II and Section Two."""
    label = _NUMBERING.sub("#", text)
    prefix, _, suffix = label.partition(" ")
    if prefix.isalpha() and suffix.isalpha():
        # A spelled-out ordinal can be in any language. Keep the common
        # prefix of short captions without guessing the ordinal's value.
        return prefix + " #"
    return label


def _changed_labels(left: list[str], right: list[str]) -> set[str] | None:
    """Which series might have been renumbered? None means positions are uncertain."""
    if left == right:
        return set()
    if len(left) == len(right):
        # Rewording elsewhere can leave the marked passages intact. If a
        # text shifted, even a heading at its old index can belong to a new
        # section. A matching paragraph number alone cannot settle this.
        removed, added = set(), set()
        for old, new in zip(left, right):
            if old != new:
                removed.add(old)
                added.add(new)
        if removed & added:
            return None
        return {_label(text) for text in removed | added}

    # Permit insertions or removals when the shorter version survives in
    # order. Adding "Article 4" can mean the old articles were renumbered.
    if len(left) > len(right):
        left, right = right, left
    i = 0
    labels = set()
    for text in right:
        if i < len(left) and text == left[i]:
            i += 1
        else:
            labels.add(_label(text))
    return labels if i == len(left) else None


def _preserved(before: Anchor, after: Anchor, source: Inventory, edited: Inventory,
               changed_labels: set[str] | None) -> bool:
    confirmed = True
    for text in (before.paragraph, after.paragraph):
        old, new = source.plain.get(text), edited.plain.get(text)
        if old is None or new is None:
            return False
        if old != new and (old in edited.ids or new in source.ids):
            return False  # A paragraph ID points at different text in the other file.
        if not (old == new and source.ids[old] == edited.ids[old] == 1
                and old != "00000000" and re.fullmatch("[0-9A-F]{8}", old)):
            confirmed = False
    if confirmed:
        return True
    if changed_labels is None:
        return False
    if not changed_labels or before.paragraph == after.paragraph:
        return True
    label = _label(before.paragraph)
    if label != _label(after.paragraph):
        return True
    if label in changed_labels:
        return False
    # If the text below both headings changed, entire sections may have
    # traded places and been rewritten. The one-based heading number
    # indexes the following paragraph in the zero-based list.
    return not (len(source.order) == len(edited.order)
                and all(i < len(source.order) and source.order[i] != edited.order[i]
                        for i in (before.number, after.number)))


def _disjoint(old: Anchor, new: Anchor) -> bool:
    if old.paragraph != new.paragraph:
        return True
    # Each selection occurs exactly once. A range growing, shrinking or
    # sliding over some of its original text is not proof of a move.
    a, b = old.paragraph.index(old.selected), new.paragraph.index(new.selected)
    return a + len(old.selected) <= b or b + len(new.selected) <= a


def assess(source: Inventory, edited: Inventory, part: str) -> list[Finding]:
    out, paired = _swaps(_unique(source.anchors), _unique(edited.anchors), part)
    common = (source.anchors.keys() & edited.anchors.keys()) - paired
    changed = sorted(c for c in common if source.anchors[c] != edited.anchors[c])
    if not changed:
        return out
    changed_labels = _changed_labels(source.order, edited.order)
    for comment in changed:
        old, new = source.anchors[comment], edited.anchors[comment]
        if not _disjoint(old, new) or not _preserved(old, new, source, edited, changed_labels):
            continue
        # Locations help a reader find the passages. Only their content and
        # the review note identify this particular move in a baseline.
        item = {"story": "document", "comment": comment.text, "author": comment.author,
                "before": old.selected, "after": new.selected,
                "before_paragraph_sha256": hashlib.sha256(old.paragraph.encode()).hexdigest(),
                "after_paragraph_sha256": hashlib.sha256(new.paragraph.encode()).hexdigest()}
        out.append(Finding(
            "FID021", ERROR,
            f"Comment {comment.text[:SHOWN]!r} moved from {old.selected[:SHOWN]!r} "
            f"(source paragraph {old.number}) to {new.selected[:SHOWN]!r} "
            f"(edited paragraph {new.number}). Both passages are still present.",
            where="document", part=part,
            extra={**item, "before_paragraph": old.number, "after_paragraph": new.number,
                   "item": item},
        ))
    return out
