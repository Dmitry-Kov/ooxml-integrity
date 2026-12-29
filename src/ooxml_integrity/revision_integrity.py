"""Resolve Word stories and check deleted text and tracked move structure."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterator

from lxml import etree

from .comments import ASCII_LOWER, REL, W, internal_part_candidates, relationships_part
from .content_types import ROOTS
from .finding import ERROR, WARN, Finding
from .review_ids import decimal_id
from .xmlutil import alternative_branch, text_contexts

_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_BLANKS = " \t\r\n"
_FLOWS = (W + "txbxContent", W + "footnote", W + "endnote")
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_STORY_TYPES = {f"{_R}/{k}": k for k in ("header", "footer", "footnotes", "endnotes")}
REVISION_TAGS = tuple(W + name for name in ("ins", "del", "moveFrom", "moveTo"))
_SIDES = {
    W + side + suffix: side
    for side in ("moveFrom", "moveTo")
    for suffix in ("RangeStart", "RangeEnd", "")
}


@dataclass
class RevisionStories:
    """Readable parts, coverage gaps and failures without a package diagnostic."""

    parts: dict[str, str] = field(default_factory=dict)
    gaps: dict[str, str] = field(default_factory=dict)
    failures: list[Finding] = field(default_factory=list)

    def skip(self, kind: str, reason: str, *, report_at: str = "") -> None:
        self.gaps.setdefault(kind, reason)
        # FTN003 and END003 already cover every failure to resolve a note part.
        if report_at and kind in ("header", "footer"):
            self.failures.append(Finding(
                "REV008", ERROR, f"cannot check {kind} revisions: {reason}", part=report_at,
            ))


def revision_stories(main: str, trees: dict[str, etree._Element],
                     names: tuple[str, ...]) -> RevisionStories:
    """Use the same typed, deduplicated targets for inspection and coverage.

    Inspect every readable related story, including ones with no current
    section reference. A bad relationship must not hide a different part.
    """
    result = RevisionStories()
    relname = relationships_part(main)
    root = trees.get(relname)
    if relname in names and (root is None or root.tag != REL + "Relationships"):
        result.gaps = dict.fromkeys(_STORY_TYPES.values(), f"cannot read {relname}")
        return result
    rels = root.findall(REL + "Relationship") if root is not None else []
    by_name = {name.translate(ASCII_LOWER): name for name in names}
    ids = Counter(r.get("Id") for r in rels)
    kinds = {r.get("Id"): _STORY_TYPES.get(r.get("Type", "")) for r in rels
             if ids[r.get("Id")] == 1}
    totals = Counter(r.get("Type") for r in rels)
    seen: set[tuple[str, str]] = set()
    for rel in rels:
        rel_type = rel.get("Type", "")
        kind = _STORY_TYPES.get(rel_type)
        if kind is None:
            continue
        rid = rel.get("Id")
        if rid and ids[rid] != 1:
            result.skip(kind, f"duplicate relationship {rid} in {relname}")  # REL004
            continue
        if kind.endswith("notes") and totals[rel_type] > 1:
            result.skip(kind, f"multiple main-document {kind} relationships")
            continue
        try:
            if not rid:
                raise ValueError(f"{kind} relationship has no Id")
            candidates = internal_part_candidates(rel, main)
        except ValueError as exc:
            result.skip(kind, str(exc), report_at=relname)
            continue
        raw, decoded = candidates
        part = by_name.get(raw.translate(ASCII_LOWER)) or by_name.get(decoded.translate(ASCII_LOWER))
        if part is None:
            result.skip(kind, f"{kind} relationship {rid} has a missing target")  # REL002
            continue
        if (kind, part) in seen:
            continue
        seen.add((kind, part))
        if part not in trees:
            result.skip(kind, f"{part} could not be safely parsed")  # XML001
        elif trees[part].tag != ROOTS[rel_type]:
            result.skip(kind, f"{part} has the wrong root for {kind}", report_at=part)
        else:
            result.parts[part] = kind

    for kind in ("header", "footer"):
        for ref in trees[main].iter(W + kind + "Reference"):
            rid = ref.get(f"{{{_R}}}id")
            if not rid or kinds.get(rid) != kind:
                # A dangling or ambiguous r:id already has REL001 or REL004.
                result.skip(kind, f"unresolved {kind} reference in {main}",
                            report_at="" if rid and rid not in kinds else main)
                break
    return result


def _edges(node) -> str:
    # Comments and processing instructions can split one text value. Only
    # the outer edges of the character data matter, never the split itself.
    text = node.text or ""
    first, last = text[:1], text[-1:]
    for child in node:
        tail = child.tail
        if tail:
            first = first or tail[0]
            last = tail[-1]
    if not first:
        return ""
    if first in _BLANKS:
        return "leading and trailing" if last in _BLANKS else "leading"
    return "trailing" if last in _BLANKS else ""


def deleted_whitespace(root, part: str) -> Iterator[Finding]:
    """Preservation is inherited. Only XML whitespace at an edge is at risk."""
    tag = W + "delText"
    if not any(_edges(t) and t.get(_SPACE) != "preserve" for t in root.iter(tag)):
        return
    owners: dict[etree._Element, str | None] = {}
    for node, path, space in text_contexts(root, tag):
        edge = _edges(node)
        if not edge or space == "preserve" or alternative_branch(node):
            continue
        revision = next(node.iterancestors(W + "del", W + "moveFrom"), None)
        ident = None
        if revision is not None:
            # Do not amplify a huge ancestor ID across thousands of runs.
            if revision not in owners:
                number = decimal_id(revision.get(W + "id"))
                owners[revision] = number if number and len(number) <= 64 else None
            ident = owners[revision]
        owner = f" in revision {ident}" if ident is not None else ""
        yield Finding(
            "TXT003", WARN,
            f'w:delText{owner} has {edge} XML whitespace without effective '
            'xml:space="preserve" - rejecting the change may lose that whitespace',
            path, part, {"item": {"id": ident, "edge": edge}},
        )


def move_nodes(root) -> Iterator[etree._Element]:
    """Range boundaries and inline moves. A paragraph mark can precede its start."""
    for node in root.iter(*_SIDES):
        parent = node.getparent()
        if (node.tag == W + _SIDES[node.tag] and parent is not None
                and parent.tag == W + "rPr"):
            continue
        if not alternative_branch(node):
            yield node


def _label(node) -> str:
    ident = decimal_id(node.get(W + "id"))
    return "w:" + node.tag[len(W):] + (f" id {ident}" if ident is not None else "")


def _pairs(nodes: list[etree._Element]) -> Iterator[tuple[etree._Element, str, str]]:
    """Use every start. Two lost ends do not imply that either side is missing."""
    names: dict[str, list[etree._Element]] = defaultdict(list)
    for node in nodes:
        if node.tag.endswith("Start"):
            name = node.get(W + "name")
            if not name or not name.strip(_BLANKS):
                yield node, "REV006", "has no usable w:name to link the two sides of the move"
            else:
                names[name].append(node)
    for starts in names.values():
        sources = sum(n.tag == W + "moveFromRangeStart" for n in starts)
        targets = len(starts) - sources
        if len(starts) == 1:
            missing = "moveTo" if sources else "moveFrom"
            yield starts[0], "REV006", (
                f"has no matching w:{missing}RangeStart with the same w:name - "
                "rejecting the move may restore the wrong order"
            )
        elif sources != 1 or targets != 1:
            yield starts[0], "REV006", (
                f"has {sources} w:moveFromRangeStart and {targets} w:moveToRangeStart "
                "markers for its w:name, expected one of each"
            )


def _ranges(nodes: list[etree._Element], side: str) -> Iterator[tuple[etree._Element, str, str]]:
    """Pair boundaries by decimal ID within one direction. Run IDs are independent."""
    ranges: dict[str, list[etree._Element]] = defaultdict(list)
    valid: set[etree._Element] = set()
    split: set[etree._Element] = set()
    # Sweep uncertain intervals separately from known ranges. A missing
    # start extends to the beginning of this flow, a missing end to its end.
    uncertain = 0
    changes: Counter[etree._Element] = Counter()
    for node in nodes:
        if node.tag == W + side:
            continue
        ident = decimal_id(node.get(W + "id"))
        if ident is None:
            if node.tag.endswith("Start"):
                changes[node] = 1
            else:
                uncertain += 1
                changes[node] = -1
            yield node, "REV005", "has a missing or non-decimal w:id"
        else:
            ranges[ident].append(node)

    for markers in ranges.values():
        starts = sum(m.tag.endswith("Start") for m in markers)
        ends = len(markers) - starts
        if len(markers) == 1:
            missing = "End" if starts else "Start"
            reason = f"has no matching w:{side}Range{missing} - the move range is incomplete"
        elif starts != 1 or ends != 1:
            reason = (f"has {starts} w:{side}RangeStart and {ends} w:{side}RangeEnd "
                      "markers for this ID, expected one of each")
        elif markers[0].tag.endswith("End"):
            reason = f"precedes its w:{side}RangeStart"
        else:
            valid.update(markers)
            for marker in markers:
                for parent in marker.iterancestors(W + side, *_FLOWS):
                    if parent.tag in _FLOWS:
                        break
                    split.add(parent)
            continue
        if starts:
            changes[markers[0]] = 1
        else:
            uncertain += 1
        if ends:
            changes[markers[-1]] = -1
        yield markers[0], "REV005", reason

    # Avoid one secondary error per run under a missing end without
    # masking an independent orphan run elsewhere in the same flow.
    active = 0
    for node in nodes:
        if node in valid:
            active += 1 if node.tag.endswith("Start") else -1
        elif node.tag != W + side:
            uncertain += changes[node]
        elif node in split:
            yield node, "REV007", f"contains a w:{side} boundary inside the moved run"
        elif active > 1 or (not active and not uncertain):
            yield node, "REV007", f"is inside {active} w:{side} ranges, expected exactly one"


def move_findings(root, part: str) -> Iterator[Finding]:
    """Keep each note and text box separate, allowing ranges across paragraphs."""
    flows: dict[etree._Element | None, list[etree._Element]] = defaultdict(list)
    for node in move_nodes(root):
        flows[next(node.iterancestors(*_FLOWS), None)].append(node)

    problems: dict[etree._Element, list[tuple[str, str]]] = defaultdict(list)
    for nodes in flows.values():
        for node, code, reason in _pairs(nodes):
            problems[node].append((code, reason))
        for side in ("moveFrom", "moveTo"):
            group = [node for node in nodes if _SIDES[node.tag] == side]
            for node, code, reason in _ranges(group, side):
                problems[node].append((code, reason))
    if not problems:
        return
    # Build paths once in document order, even for many malformed siblings.
    for node, path, _ in text_contexts(root, *_SIDES):
        for code, reason in problems.get(node, ()):
            raw = node.get(W + "id")
            item = {"id": decimal_id(raw) or raw, "name": node.get(W + "name")}
            yield Finding(code, ERROR, f"{_label(node)} {reason}", path, part, {"item": item})
