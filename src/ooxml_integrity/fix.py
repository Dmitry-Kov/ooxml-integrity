"""Repair what is uniquely repairable in a .docx, and prove it.

`fix(IN, OUT)` writes a repaired copy. It has exactly three repairs:

    anchor-replies      CMT005 on a reply whose parent comment is anchored:
                        write the reply's range markers at the parent's range,
                        in the order Word writes a thread.
    renumber-revisions  For REV001 in the main part, keep the first use of
                        the revision id and give each later use a fresh id
                        above every w:id in the package.
    content-type        PKG010 on a part declared by an Override, whose root
                        element is the relationship type's: give that Override
                        the content type the relationship type names.

None restores or invents content: a top-level comment whose anchor is gone,
a lost style or a lost revision has no unique repair, and the agreed position
is that fix does not guess. Each repair runs only when its precondition holds
and otherwise refuses with the reason. Every finding not repaired is listed
with why.

A changed part is edited in place: only the bytes of the repair change, so
the XML declaration, attribute order, entity spellings and whitespace stay as
they were. The edited part is parsed again and must equal the intended tree.
Every other ZIP member is copied as stored (`repack`). The copy is written to
a temporary file, checked again (`check`, `compare` with the input and, when
given, with the source, and each anchored reply's range against its
parent's), and only then put at OUT, which it replaces only with --force.

See docs/fix.md.
"""
from __future__ import annotations

import collections
import copy
import hashlib
import os
import posixpath
import re
import shutil
import tempfile
import xml.parsers.expat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from lxml import etree

from . import __version__
from .archive import DEFAULT_ARCHIVE_LIMITS, ArchiveLimits, PackageIssue, read_package
from .comments import (
    _existing, _relationships, _resolve, comment_part, comment_tree,
    office_documents, relationships_part, story_parts, styles_part,
)
from .content_types import CT, ROOTS, declared_types, media_type, part_key
from .content_types import related as related_content_types
from .fidelity import TRACKED, _story_text, compare
from .finding import INFO, Finding
from .inspector import _paragraph_revision_pair, check
from .review_ids import decimal_id
from .repack import RepackError, differences, read_entries, repack
from .xmlutil import ALTERNATE_CONTENT, fromstring as parse_xml

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
W15_NS = "http://schemas.microsoft.com/office/word/2012/wordml"
W15 = "{%s}" % W15_NS
COMMENTS_EXTENDED = "http://schemas.microsoft.com/office/2011/relationships/commentsExtended"

ANCHOR_REPLIES = "anchor-replies"
RENUMBER_REVISIONS = "renumber-revisions"
CONTENT_TYPE = "content-type"
#: The finding each repair answers.
REPAIRS = {ANCHOR_REPLIES: "CMT005", RENUMBER_REVISIONS: "REV001",
           CONTENT_TYPE: "PKG010"}
CONTENT_TYPES = "[Content_Types].xml"

EXIT_REPAIRED, EXIT_NOTHING, EXIT_REFUSED, EXIT_UNVERIFIED = 0, 1, 2, 3

#: Findings that mean the package cannot be rewritten safely: it is missing,
#: unreadable, over a budget, Strict, malformed, or a check did not complete.
_BLOCKING = {
    "PKG000": "the file was not found",
    "PKG001": "the ZIP archive is corrupt",
    "PKG002": "the file is not a readable ZIP package",
    "PKG003": "[Content_Types].xml is missing",
    "PKG006": "the main document part is missing or is not WordprocessingML",
    "PKG007": "the package exceeds an archive budget",
    "PKG008": "the package has an unsafe or duplicate part name",
    "PKG009": "the package is Strict Open XML, which the repairs do not model",
    "XML001": "a part is not well-formed XML",
    "INT001": "a check did not complete, so the re-check could not prove the copy",
}

_REVISIONS = tuple(W + t for t in ("ins", "del", "moveFrom", "moveTo"))
_MARKERS = ("commentRangeStart", "commentRangeEnd", "commentReference")


class FixUsageError(ValueError):
    """The arguments cannot be acted on; nothing was read or written."""


class _Refused(Exception):
    """A precondition does not hold; the reason is reported, nothing changes."""


class _Unproved(Exception):
    """An edit did not produce the intended part; nothing is written."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _key(f: Finding) -> tuple:
    """A finding's identity for before/after: XPaths move when markers are added."""
    return (f.code, f.severity.value, f.message, f.part)


def _quote(value: str) -> str:
    return '"' + (value.replace("&", "&amp;").replace("<", "&lt;")
                  .replace('"', "&quot;")) + '"'


def _tag_end(data: bytes, start: int) -> int:
    """Index just past the '>' of the tag that starts at `start`."""
    quote = 0
    for i in range(start + 1, len(data)):
        c = data[i]
        if quote:
            if c == quote:
                quote = 0
        elif c in (0x22, 0x27):
            quote = c
        elif c == 0x3E:
            return i + 1
    raise _Unproved("a tag is not closed")


_ATTRIBUTE = re.compile(rb"""\s([^\s=/>]+)\s*=\s*("[^"]*"|'[^']*')""")


def _same(a, b) -> bool:
    """Same element tree: names, attributes, text and tails, in order.

    Namespace declarations and prefixes are spelling, not content.
    """
    if (a.tag != b.tag or (a.text or "") != (b.text or "")
            or (a.tail or "") != (b.tail or "") or dict(a.attrib) != dict(b.attrib)
            or len(a) != len(b)):
        return False
    return all(_same(x, y) for x, y in zip(a, b))


class _Part:
    """One XML part: its bytes, a tree edited as the model, and byte edits.

    Every edit is applied twice: to the tree, which states what the repair
    means, and to the bytes, at the offsets the element has in the input.
    `result()` parses the edited bytes and returns them only if they equal the
    tree.
    """

    def __init__(self, name: str, data: bytes):
        self.name, self.data = name, data
        self.tree = parse_xml(data)
        self._spans: Optional[dict] = None
        self._after: dict = {}
        self._elements: list = []
        self._at: dict = {}       # inserted element -> offset it was inserted at
        self._line: dict = {}     # inserted element -> input line it follows
        self._edits: list[tuple[int, int, int, bytes]] = []

    @property
    def changed(self) -> bool:
        return bool(self._edits)

    def locate(self) -> None:
        """Byte spans of every element, before the tree is first changed."""
        if self._spans is not None:
            return
        info = self.tree.getroottree().docinfo
        encoding = (info.encoding or "UTF-8").upper()
        if encoding not in ("UTF-8", "UTF8") or self.data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            raise _Refused(f"{self.name} is encoded as {encoding}; fix edits only "
                           "UTF-8 parts")
        self._elements = list(self.tree.iter(etree.Element))
        parser = xml.parsers.expat.ParserCreate()
        parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
        starts: list[int] = []
        names: list[str] = []
        ends: list[int] = []
        stack: list[int] = []

        def start(name, _attrs):
            stack.append(len(starts))
            starts.append(parser.CurrentByteIndex)
            names.append(name)
            ends.append(-1)

        def end(_name):
            ends[stack.pop()] = parser.CurrentByteIndex

        parser.StartElementHandler = start
        parser.EndElementHandler = end
        try:
            parser.Parse(self.data, True)
        except xml.parsers.expat.ExpatError as e:
            raise _Refused(f"{self.name} could not be located byte for byte: {e}") from e
        if len(starts) != len(self._elements):
            raise _Refused(f"{self.name}: the two parsers disagree on its elements")
        spans, closing = {}, {}
        for el, s, name, stop in zip(self._elements, starts, names, ends):
            qname = (f"{el.prefix}:" if el.prefix else "") + etree.QName(el).localname
            if name != qname:
                raise _Refused(f"{self.name}: the two parsers disagree on its elements")
            head = _tag_end(self.data, s)
            empty = self.data[head - 2] == 0x2F
            spans[el] = (s, head, head if empty else _tag_end(self.data, stop))
            if not empty:
                closing[el] = stop
        # Where an element's tail text ends: lxml's addnext() puts a new
        # sibling there, so the bytes must too.
        after = {}
        for el in self._elements:
            nxt, parent = el.getnext(), el.getparent()
            if nxt is not None and isinstance(nxt.tag, str):
                after[el] = spans[nxt][0]
            elif nxt is None and parent is not None:
                after[el] = closing[parent]
        self._spans, self._after = spans, after

    def span(self, el) -> tuple[int, int, int]:
        """(start, end of start tag, end) of an element of the input."""
        self.locate()
        return self._spans[el]  # type: ignore[index]  # locate() set it

    def raw(self, el) -> bytes:
        s, _, e = self.span(el)
        return self.data[s:e]

    def line(self, el) -> Optional[int]:
        return self._line.get(el, el.sourceline)

    def insert_after(self, anchor, elements: list, data: bytes) -> None:
        """Put `elements` after `anchor` and its tail text, as addnext() does."""
        self.locate()
        offset = self._at.get(anchor)
        if offset is None:
            offset = self._after.get(anchor)
            if offset is None:
                raise _Refused(f"{self.name}: a comment or processing instruction "
                               "follows the element the markers would follow")
        previous = anchor
        for el in elements:
            previous.addnext(el)
            self._at[el] = offset
            self._line[el] = self.line(anchor)
            previous = el
        self._edits.append((offset, offset, len(self._edits), data))

    def set_attribute(self, el, local: str, value: str,
                      namespace: Optional[str] = W_NS) -> tuple[str, str]:
        """Change an attribute of an input element; returns old and new text.

        The attribute is `local` in `namespace`, or unprefixed when
        `namespace` is None.
        """
        s, head, _ = self.span(el)
        hits = []
        for m in _ATTRIBUTE.finditer(self.data, s, head):
            prefix, _, name = m.group(1).decode("utf-8").rpartition(":")
            if name == local and (el.nsmap.get(prefix) == namespace if prefix
                                  else namespace is None):
                hits.append(m)
        if len(hits) != 1:
            label = f"w:{local}" if namespace == W_NS else local
            raise _Refused(f"{self.name}: the {label} attribute could not be located")
        m = hits[0]
        # Only the value between the quotes changes; the name, the spacing
        # around "=" and the quotes keep their bytes.
        start, end = m.start(2) + 1, m.end(2) - 1
        new_value = _quote(value)[1:-1].encode("utf-8")
        old = m.group(0).strip().decode("utf-8")
        new = (self.data[m.start(1):start] + new_value + self.data[end:m.end(2)])
        el.set(f"{{{namespace}}}{local}" if namespace else local, value)
        self._edits.append((start, end, len(self._edits), new_value))
        return old, new.decode("utf-8")

    def result(self) -> bytes:
        out, position = [], 0
        for start, end, _, data in sorted(self._edits):
            if start < position:
                raise _Unproved(f"{self.name}: two edits overlap")
            out += [self.data[position:start], data]
            position = end
        out.append(self.data[position:])
        edited = b"".join(out)
        try:
            again = parse_xml(edited)
        except (ValueError, etree.XMLSyntaxError) as e:
            raise _Unproved(f"{self.name}: the edited part does not parse: {e}") from e
        if not _same(again, self.tree):
            raise _Unproved(f"{self.name}: the edited part does not parse to the "
                            "intended tree")
        return edited


@dataclass
class Change:
    """One element a repair added or changed in one part."""

    part: str
    element: str
    where: str
    line: Optional[int]
    old: Optional[str]
    new: str
    #: the element in the edited tree, until its XPath is known
    node: Any = field(default=None, repr=False, compare=False)

    def as_dict(self) -> dict[str, Any]:
        return {"part": self.part, "element": self.element, "where": self.where,
                "line": self.line, "old": self.old, "new": self.new}


@dataclass
class Repaired:
    repair: str
    finding: Finding
    detail: str
    changes: list[Change] = field(default_factory=list)
    #: anchor-replies: (story, reply id, parent id); the re-check requires the
    #: reply's range in the copy to cover what its parent's covers
    same_range: Optional[tuple[str, str, str]] = field(default=None, repr=False,
                                                       compare=False)

    def as_dict(self) -> dict[str, Any]:
        return {"repair": self.repair, "finding": self.finding.as_dict(),
                "detail": self.detail,
                "changes": [c.as_dict() for c in self.changes]}


@dataclass
class NotRepaired:
    finding: Finding
    reason: str
    repair: Optional[str] = None
    #: "check" for check(IN), "against" for compare(SOURCE, IN)
    origin: str = "check"

    def as_dict(self) -> dict[str, Any]:
        d = {**self.finding.as_dict(), "origin": self.origin, "reason": self.reason}
        if self.repair:
            d["repair"] = self.repair
        return d


@dataclass
class Verification:
    passed: bool
    failures: list[str]
    check_removed: list[Finding]
    check_added: list[Finding]
    compare: list[Finding]
    against_added: Optional[list[Finding]]
    changed_parts: list[str]
    copied_parts: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failures": self.failures,
            "check": {"removed": [f.as_dict() for f in self.check_removed],
                      "added": [f.as_dict() for f in self.check_added]},
            "compare_input_output": [f.as_dict() for f in self.compare],
            "against_added": (None if self.against_added is None
                              else [f.as_dict() for f in self.against_added]),
            "zip": {"changed": self.changed_parts, "copied": self.copied_parts},
        }


@dataclass
class FixReport:
    """What fix did to one file, and why. `status` decides the exit code:

    repaired             OUT written; every repair re-checked          0
    nothing-to-repair    no CMT005/REV001/PKG010, or every one refused 1
    input-refused        a package fix does not rewrite                2
    verification-failed  a repair could not be proved; nothing written 3
    """

    status: str
    reason: str
    input: Path
    input_sha256: Optional[str]
    output: Path
    output_sha256: Optional[str] = None
    against: Optional[Path] = None
    against_sha256: Optional[str] = None
    repaired: list[Repaired] = field(default_factory=list)
    not_repaired: list[NotRepaired] = field(default_factory=list)
    verification: Optional[Verification] = None

    @property
    def exit_code(self) -> int:
        return {"repaired": EXIT_REPAIRED, "nothing-to-repair": EXIT_NOTHING,
                "input-refused": EXIT_REFUSED,
                "verification-failed": EXIT_UNVERIFIED}[self.status]

    def as_dict(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "status": self.status,
            "reason": self.reason,
            "input": {"path": str(self.input), "sha256": self.input_sha256},
            "output": ({"path": str(self.output), "sha256": self.output_sha256}
                       if self.output_sha256 else None),
            "against": ({"path": str(self.against), "sha256": self.against_sha256}
                        if self.against is not None else None),
            "repaired": [r.as_dict() for r in self.repaired],
            "not_repaired": [n.as_dict() for n in self.not_repaired],
            "verification": self.verification.as_dict() if self.verification else None,
        }

    def render(self) -> str:
        lines = []
        if self.status == "repaired":
            lines.append(f"{self.input} -> {self.output}: {len(self.repaired)} "
                         f"finding(s) repaired, re-checked")
        else:
            lines.append(f"{self.input}: {self.status}, nothing written - {self.reason}")
        for r in self.repaired:
            lines.append(f"  {r.repair}  {r.finding.code}  {r.finding.message}")
            lines.append(f"    {r.detail}")
            for c in r.changes:
                lines.append(f"    {c.part}  {c.where}")
                lines.append(f"      {c.old or '(absent)'} -> {c.new}")
        if self.not_repaired:
            lines.append("not repaired:")
            for n in self.not_repaired:
                origin = "" if n.origin == "check" else " (against the source)"
                lines.append(f"  [{n.finding.severity.value.upper():5}] "
                             f"{n.finding.code}  {n.finding.message}{origin}")
                lines.append(f"          why: {n.reason}")
        v = self.verification
        if v is not None:
            if v.passed:
                gone = ", ".join(sorted({f.code for f in v.check_removed}))
                extra = "; ".join(f"{f.code} {f.severity.value.upper()} {f.message}"
                                  for f in v.compare) or "nothing"
                lines.append(f"verified: {len(v.check_removed)} finding(s) gone ({gone}), "
                             f"none added; compare(input, output): {extra}; "
                             f"{', '.join(v.changed_parts)} edited, "
                             f"{v.copied_parts} other ZIP member(s) copied as stored")
                if v.against_added is not None:
                    lines.append("verified against the source: nothing new beyond "
                                 "the declared count increases")
            else:
                lines.append("verification FAILED:")
                lines += [f"  {x}" for x in v.failures]
        lines.append(f"input  sha256 {self.input_sha256}")
        if self.output_sha256:
            lines.append(f"output sha256 {self.output_sha256}")
        return "\n".join(lines)


def _reason(f: Finding) -> str:
    if f.code.startswith("FID"):
        return ("a difference from the source; fix never restores lost content "
                "or changes what an edit did")
    if f.severity == INFO:
        return "reported for information, not a defect"
    return {
        "STY001": ("no unique repair: removing the style reference and defining "
                   "the style are both choices"),
        "TXT001": ('no unique repair: adding xml:space="preserve" changes the '
                   "text LibreOffice displays"),
        "TXT003": "the intended spacing when rejecting the change is unknown",
        "REV005": "the intended boundaries of the move are unknown",
        "REV006": "the intended source and destination of the move are unknown",
        "REV007": "the intended range for the moved content is unknown",
        "CMT001": "no unique repair: where the range ended is not in the file",
        "CMT002": "no unique repair: where the range started is not in the file",
    }.get(f.code, f"fix has no repair for {f.code}; it repairs only CMT005 on "
                  "replies (anchor-replies), REV001 (renumber-revisions) and "
                  "PKG010 on an Override (content-type)")


class _Package:
    """The input's parts, and the XML parts a repair edits."""

    def __init__(self, parts: dict[str, bytes], methods: dict[str, int]):
        self.parts = parts
        #: each ZIP member's compression method
        self.methods = methods
        found = office_documents(parts)
        self.main = found[0]
        self.stories = story_parts(parts, self.main)
        self._edited: dict[str, _Part] = {}

    def part(self, name: str) -> _Part:
        if name not in self._edited:
            self._edited[name] = _Part(name, self.parts[name])
        return self._edited[name]

    def related(self, rel_type: str) -> list[Optional[str]]:
        """Existing internal targets of the main part's relationships of a type."""
        out = []
        for rel in _relationships(self.parts, relationships_part(self.main)):
            if rel.get("Type") != rel_type or rel.get("TargetMode", "Internal") != "Internal":
                continue
            resolved = _resolve(rel.get("Target") or "", posixpath.dirname(self.main))
            out.append(_existing((resolved,), set(self.parts)) if resolved else None)
        return out

    def edited(self) -> dict[str, bytes]:
        return {n: p.result() for n, p in self._edited.items() if p.changed}


def _snippet(text: str, n: int = 60) -> str:
    return text if len(text) <= n else text[:n - 3] + "..."


def _qname(el) -> str:
    return (f"{el.prefix}:" if el.prefix else "") + etree.QName(el).localname


def _path(el) -> str:
    if el.prefix is not None:
        return el.getroottree().getpath(el)
    # lxml writes a default-namespace step as "*"; name it, as for w: steps.
    steps = []
    while el is not None:
        parent = el.getparent()
        same = [] if parent is None else [s for s in parent if s.tag == el.tag]
        name = etree.QName(el).localname
        steps.append(f"{name}[{same.index(el) + 1}]" if len(same) > 1 else name)
        el = parent
    return "/" + "/".join(reversed(steps))


# ----------------------------------------------------------------- anchor-replies
def _w_prefix(el) -> str:
    if el.prefix and el.nsmap.get(el.prefix) == W_NS:
        return el.prefix
    for prefix, uri in sorted(el.nsmap.items(), key=lambda x: x[0] or ""):
        if prefix and uri == W_NS:
            return prefix
    raise _Refused("no namespace prefix is bound to WordprocessingML where the "
                   "markers would go")


#: What a reply's range may cross after its parent's range end without covering
#: more than the parent: range and proofing markup, the comment marks, the runs
#: that hold them, and the runs' formatting.
_NO_CONTENT = {W + t for t in (
    "commentRangeStart", "commentRangeEnd", "commentReference", "bookmarkStart",
    "bookmarkEnd", "proofErr", "permStart", "permEnd", "lastRenderedPageBreak",
    "r", "rPr")}


def _beyond(nodes: list, position: dict, end, run) -> Optional[Any]:
    """The first content after a range's `end` and up to the end of `run`;
    `nodes` is the part in document order, `position` each node's index."""
    last = run
    for last in run.iter():
        pass
    for el in nodes[position[end] + 1:position[last] + 1]:
        if (isinstance(el.tag, str) and el.tag not in _NO_CONTENT
                and not any(a.tag == W + "rPr" for a in el.iterancestors())):
            return el
    return None


def _anchor_replies(pkg: _Package, targets: list[tuple[str, Finding]]
                    ) -> tuple[list[Repaired], dict[int, str], collections.Counter]:
    """Returns the repairs, the refusals by target index, and how many of each
    construct compare() counts were added to the main part."""
    refused: dict[int, str] = {}
    added: collections.Counter = collections.Counter()
    try:
        cpart = comment_part(pkg.parts, main=pkg.main)
        ctree = comment_tree(pkg.parts, cpart) if cpart else None
    except (ValueError, etree.XMLSyntaxError) as e:
        return [], {i: f"the comments part could not be resolved: {e}"
                    for i in range(len(targets))}, added
    if ctree is None:
        return [], {i: "the main document relates no comments part"
                    for i in range(len(targets))}, added
    try:
        style_part = styles_part(pkg.parts, names=set(pkg.parts), main=pkg.main)
        styles = parse_xml(pkg.parts[style_part]) if style_part is not None else None
        if styles is not None and styles.tag != W + "styles":
            styles = None
    except (ValueError, etree.XMLSyntaxError):
        styles = None
    defined = ({s.get(W + "styleId") for s in styles.iter(W + "style")}
               if styles is not None else set())

    comments: dict[str, Any] = {}
    defined_twice: set[str] = set()
    by_para: dict[str, list[str | None]] = collections.defaultdict(list)
    for c in ctree.findall(W + "comment"):
        cid = decimal_id(c.get(W + "id"))
        paras = list(c.iter(W + "p"))
        para = (paras[-1].get(W14 + "paraId") or "").upper() if paras else ""
        if para:
            by_para[para].append(cid)
        if cid is None:
            continue
        if cid in comments:
            defined_twice.add(cid)
        comments.setdefault(cid, (c, para))

    xparts = pkg.related(COMMENTS_EXTENDED)
    links: dict[str, list[str]] = collections.defaultdict(list)
    xroot = None
    xname = None
    if len(xparts) == 1 and xparts[0] is not None:
        xname = xparts[0]
        xroot = parse_xml(pkg.parts[xname])
        for ex in xroot.iter(W15 + "commentEx"):
            para = (ex.get(W15 + "paraId") or "").upper()
            links[para].append((ex.get(W15 + "paraIdParent") or "").upper())

    # Markers per comment id across stories, from the trees the repair edits.
    markers: dict[Optional[str], list[tuple[str, str, Any]]] = collections.defaultdict(list)
    boxed: set[str] = set()
    for story in pkg.stories:
        tree = pkg.part(story).tree
        for kind in _MARKERS:
            for el in tree.iter(W + kind):
                cid = decimal_id(el.get(W + "id"))
                markers[cid].append((story, kind, el))
                if cid is not None and next(el.iterancestors(ALTERNATE_CONTENT), None) is not None:
                    boxed.add(cid)

    def parent_of(cid: str) -> Optional[str]:
        """The parent comment's id, or None for a top-level comment."""
        para = comments[cid][1]
        if not para:
            raise _Refused(f"comment {cid} is not a reply: its last paragraph has "
                           "no w14:paraId, so nothing links it to a parent; a "
                           "top-level comment's anchor position is lost and fix "
                           "does not guess it")
        if len(by_para[para]) > 1:
            raise _Refused(f"comment {cid}: paraId {para} is used by several comments")
        if xroot is None:
            reason = ("the package has no commentsExtended part" if not xparts else
                      "the commentsExtended relationship is missing its part or "
                      "is not unique")
            raise _Refused(f"comment {cid} is not a reply: {reason}, so nothing "
                           "links it to a parent; a top-level comment's anchor "
                           "position is lost and fix does not guess it")
        found = links.get(para, [])
        if len(found) > 1:
            raise _Refused(f"comment {cid}: commentsExtended describes paraId "
                           f"{para} more than once")
        if not found or not found[0]:
            return None
        parents = by_para.get(found[0], [])
        if len(parents) != 1:
            raise _Refused(f"comment {cid}: its parent paraId {found[0]} names "
                           f"{len(parents)} comments, not one")
        parent = parents[0]
        if parent is None:
            raise _Refused(f"comment {cid}: its parent has no valid decimal w:id")
        if parent in defined_twice:
            raise _Refused(f"comment {cid}: its parent id {parent} is defined more than once")
        return parent

    # If another member's id is ambiguous, even the last marker in a thread
    # cannot be selected reliably. Include every definition, not just the
    # first one recorded in comments.
    ambiguous_threads = {
        parent_para for para, ids in by_para.items()
        if any(i is None or i in defined_twice for i in ids)
        for parent_para in links.get(para, []) if parent_para
    }

    # An existing sibling's range also determines where a new reply would go.
    boxed_threads = boxed.copy()
    for cid in boxed.intersection(comments):
        parent = _safe_parent(parent_of, cid)
        if parent is not None:
            boxed_threads.add(parent)

    def anchored(cid: str) -> Optional[tuple[str, dict]]:
        """(story, {kind: element}) when anchored once in one story."""
        found = markers.get(cid, [])
        kinds = collections.Counter(kind for _, kind, _ in found)
        stories = {story for story, _, _ in found}
        if len(stories) != 1 or any(kinds[k] != 1 for k in _MARKERS) or len(found) != 3:
            return None
        return stories.pop(), {kind: el for _, kind, el in found}

    nonstandard = (xroot is not None and xroot.tag != W15 + "commentsEx")
    order = list(comments)
    repaired: list[Repaired] = []
    for index, (cid, finding) in sorted(
            enumerate(targets), key=lambda x: order.index(x[1][0])
            if x[1][0] in comments else len(order)):
        try:
            if cid not in comments:
                raise _Refused(f"comment {cid} is not in the comments part")
            if cid in defined_twice:
                raise _Refused(f"comment id {cid} is defined more than once")
            if cid in boxed_threads or _safe_parent(parent_of, cid) in boxed_threads:
                raise _Refused(f"the thread of reply {cid} has markers in mc:AlternateContent. "
                               "The text box is stored in two copies and fix does not edit both copies.")
            if markers.get(cid):
                raise _Refused(f"comment {cid} has range markers but no reference; "
                               "where its reference belongs is not in the file")
            parent = parent_of(cid)
            if parent is None:
                raise _Refused(f"comment {cid} is not a reply: commentsExtended gives "
                               "it no parent; a top-level comment's anchor position "
                               "is lost and fix does not guess it")
            if comments[parent][1] in ambiguous_threads:
                raise _Refused(f"comment {cid}: a reply in the same thread has an invalid "
                               "or multiply defined id")
            try:
                grandparent = parent_of(parent)
            except _Refused as e:
                raise _Refused(f"comment {cid} replies to comment {parent}, whose own "
                               f"thread link is unclear: {e}") from e
            if grandparent is not None:
                raise _Refused(f"comment {cid} replies to comment {parent}, which is "
                               "itself a reply; its range is not unique")
            home = anchored(parent)
            if home is None:
                raise _Refused(f"comment {cid} replies to comment {parent}, which is "
                               "not anchored once with a start, an end and a "
                               "reference in one story; the thread's range is lost")
            story, own = home
            thread = [parent] + [
                other for other in order
                if other not in (parent, cid) and markers.get(other)
                and _safe_parent(parent_of, other) == parent]
            members = []
            for member in thread:
                where = anchored(member)
                if where is None or where[0] != story:
                    raise _Refused(f"comment {cid}: reply {member} in the same thread "
                                   "is not anchored like its parent")
                members.append(where[1])
            part = pkg.part(story)
            tree = part.tree
            nodes = list(tree.iter())
            position = {el: n for n, el in enumerate(nodes)}
            starts = [m["commentRangeStart"] for m in members]
            first = min(starts, key=position.get)  # type: ignore[arg-type]
            block, nxt = [first], first.getnext()
            while nxt is not None and nxt.tag == W + "commentRangeStart":
                block.append(nxt)
                nxt = nxt.getnext()
            if not set(starts) <= set(block):
                raise _Refused(f"comment {cid}: the thread of comment {parent} does "
                               "not share one range start")
            last_start = max(starts, key=position.get)  # type: ignore[arg-type]
            last_ref = max((m["commentReference"] for m in members),
                           key=position.get)  # type: ignore[arg-type]
            ref_run = last_ref.getparent()
            if (ref_run is None or ref_run.tag != W + "r" or ref_run.getparent() is None
                    or ref_run.getparent().tag != W + "p"):
                raise _Refused(f"comment {cid}: the thread's last reference is not in "
                               "a run directly inside a paragraph; where Word puts "
                               "a reply there is not established")
            if position[last_ref] < position[own["commentRangeEnd"]]:
                raise _Refused(f"comment {cid}: the thread's reference precedes "
                               f"the end of comment {parent}'s range")
            # The reply's range ends after the thread's last reference run, so
            # it covers the parent's text only if nothing else lies before it.
            extra = _beyond(nodes, position, own["commentRangeEnd"], ref_run)
            if extra is not None:
                shown = _qname(extra) + (f' "{_snippet(extra.text)}"'
                                         if (extra.text or "").strip() else "")
                raise _Refused(f"comment {cid}: {shown} lies between the end of "
                               f"comment {parent}'s range and the end of the "
                               "thread's last reference run; the reply's range "
                               "would cover it, more than its parent's")
            parent_run = own["commentReference"].getparent()
            rpr = parent_run.find(W + "rPr") if parent_run.tag == W + "r" else None
            if rpr is not None and any(
                    isinstance(e.tag, str) and (e.tag in _REVISIONS
                                                or e.tag.endswith("Change"))
                    for e in rpr.iter()):
                raise _Refused(f"comment {cid}: the parent's reference run has "
                               "tracked formatting; copying it would add a revision")
            undefined = sorted({e.get(W + "val") for e in (rpr.iter(W + "rStyle")
                                if rpr is not None else ())} - defined)
            if undefined:
                raise _Refused(f"comment {cid}: the parent's reference run uses the "
                               f"undefined style {undefined[0]}; copying it would add "
                               "an STY001 finding")

            prefix = _w_prefix(last_start)
            q = _quote(cid)
            new_start = etree.Element(W + "commentRangeStart", nsmap={prefix: W_NS})
            new_start.set(W + "id", cid)
            start_xml = f"<{prefix}:commentRangeStart {prefix}:id={q}/>"
            run_prefix = _w_prefix(ref_run)
            new_end = etree.Element(W + "commentRangeEnd", nsmap={run_prefix: W_NS})
            new_end.set(W + "id", cid)
            new_run = etree.Element(W + "r", nsmap={run_prefix: W_NS})
            rpr_xml = b""
            if rpr is not None:
                copied = copy.deepcopy(rpr)
                copied.tail = None
                new_run.append(copied)
                rpr_xml = part.raw(rpr)
            ref = etree.SubElement(new_run, W + "commentReference")
            ref.set(W + "id", cid)
            p = run_prefix
            end_xml = (f"<{p}:commentRangeEnd {p}:id={q}/><{p}:r>".encode("utf-8")
                       + rpr_xml
                       + f"<{p}:commentReference {p}:id={q}/></{p}:r>".encode("utf-8"))
            part.insert_after(last_start, [new_start], start_xml.encode("utf-8"))
            part.insert_after(ref_run, [new_end, new_run], end_xml)
        except _Refused as e:
            refused[index] = str(e)
            continue
        markers[cid] = [(story, "commentRangeStart", new_start),
                        (story, "commentRangeEnd", new_end),
                        (story, "commentReference", ref)]
        if story == pkg.main:
            for tag, _, _ in TRACKED:
                added[tag] += sum(1 for el in (new_start, new_end, new_run)
                                  for _ in el.iter(W + tag))
        reply, pc = comments[cid][0], comments[parent][0]
        others = [m for m in thread if m != parent]
        # Quoted as FID004 reads a comment: a reply of two paragraphs is
        # "First. Second.", not "First.Second.".
        detail = (f"reply {cid} by {reply.get(W + 'author') or 'no author'} "
                  f'("{_snippet(_story_text(reply))}") anchored at the range of comment '
                  f"{parent} by {pc.get(W + 'author') or 'no author'}"
                  + (f", after reply {', '.join(others)}" if others else "")
                  + f", in {story}, in the order Word writes a thread; Word does "
                  "not show a reply without an anchor, so the reply becomes visible")
        if nonstandard:
            detail += (f". The thread link comes from {xname}, whose root is "
                       f"{etree.QName(xroot).localname}, not w15:commentsEx: Word "
                       "16.113.4 threads the reply, LibreOffice shows it as a "
                       "separate comment on the same range")
        changes = [
            Change(story, _qname(el), "", part.line(el), None, xml_text, el)
            for el, xml_text in (
                (new_start, start_xml),
                (new_end, f"<{p}:commentRangeEnd {p}:id={q}/>"),
                (new_run, (f"<{p}:r>".encode("utf-8") + rpr_xml
                           + f"<{p}:commentReference {p}:id={q}/></{p}:r>"
                           .encode("utf-8")).decode("utf-8")),
            )]
        repaired.append(Repaired(ANCHOR_REPLIES, finding, detail, changes,
                                 same_range=(story, cid, parent)))
    return repaired, refused, +added


def _safe_parent(parent_of, cid: str) -> Optional[str]:
    try:
        return parent_of(cid)
    except _Refused:
        return None


# ------------------------------------------------------------- renumber-revisions
def _next_id(value: str) -> str:
    """Increment a canonical nonnegative decimal without a whole-number conversion."""
    prefix = value.rstrip("9")
    if not prefix:
        return "1" + "0" * len(value)
    return prefix[:-1] + str(int(prefix[-1]) + 1) + "0" * (len(value) - len(prefix))


def _renumber_revisions(pkg: _Package, targets: list[tuple[str, Finding]]
                        ) -> tuple[list[Repaired], dict[int, str]]:
    part = pkg.part(pkg.main)
    tree = part.tree
    highest = "0"
    declared = declared_types(parse_xml(pkg.parts[CONTENT_TYPES]))
    for name, data in pkg.parts.items():
        # The comments part, for example, can have a nonstandard extension.
        if not (name.lower().endswith(".xml") or name in pkg.stories or
                any(media_type(t).endswith(("+xml", "/xml")) for t in declared(name))):
            continue
        try:
            root = tree if name == pkg.main else parse_xml(data)
        except (ValueError, etree.XMLSyntaxError) as e:
            return [], {i: f"cannot identify the ids in {name}: {e}" for i in range(len(targets))}
        for el in root.iter(etree.Element):
            value = decimal_id(el.get(W + "id"))
            if (value is not None and not value.startswith("-")
                    and (len(value), value) > (len(highest), highest)):
                highest = value
    fresh = _next_id(highest)
    groups: dict[str, list] = {}
    for el in tree.iter(*_REVISIONS):
        ident = decimal_id(el.get(W + "id"))
        if ident is not None:
            groups.setdefault(ident, []).append(el)

    repaired: list[Repaired] = []
    refused: dict[int, str] = {}
    for index, (rid, finding) in enumerate(targets):
        elements = groups.get(rid, [])
        if len(elements) < 2 or _paragraph_revision_pair(elements):
            refused[index] = f"revision id {rid}: no repeated use found to renumber"
            continue
        if any(next(el.iterancestors(ALTERNATE_CONTENT), None) is not None for el in elements):
            refused[index] = (f"revision id {rid}: a use is inside mc:AlternateContent, "
                              "so which copies represent the same revision is not unique")
            continue
        if len(elements) > 2 and any(
                _paragraph_revision_pair([a, b])
                for n, a in enumerate(elements) for b in elements[n + 1:]):
            refused[index] = (f"revision id {rid}: two of its {len(elements)} uses "
                              "are a paragraph-mark/content pair that Word writes "
                              "with one id, so which use collides is not unique")
            continue
        changes = []
        try:
            for el in elements[1:]:
                old, new = part.set_attribute(el, "id", fresh)
                changes.append(Change(pkg.main, _qname(el), "", el.sourceline, old, new, el))
                fresh = _next_id(fresh)
        except _Refused as e:
            refused[index] = str(e)
            continue
        first = elements[0]
        detail = (f"revision id {rid} was used by {len(elements)} elements; the "
                  f"first, {_qname(first)} by {first.get(W + 'author') or 'no author'} "
                  f"at line {first.sourceline}, keeps it and "
                  + ", ".join(f"{_qname(e)} by {e.get(W + 'author') or 'no author'} "
                              f"at line {e.sourceline} gets {e.get(W + 'id')}"
                              for e in elements[1:])
                  + "; nothing in the package refers to a revision by its id")
        repaired.append(Repaired(RENUMBER_REVISIONS, finding, detail, changes))
    return repaired, refused


# ------------------------------------------------------------------- content-type
#: (relationship type, declared type) that Word for Mac 16.113.4 refused and
#: opened once only the content type was corrected
#: (evidence/review-history-benchmark/word-check-content-type).
_WORD_OBSERVED = {(COMMENTS_EXTENDED, "application/vnd.ms-word.commentsextended+xml")}


def _content_type(pkg: _Package, targets: list[tuple[str, Finding]]
                  ) -> tuple[list[Repaired], dict[int, str]]:
    """Give a related part's Override the content type its relationship requires.

    The relationship type names the content type (content_types.RELATED), so
    the value is unique, provided the part's root element is the one that
    type's parts have (content_types.ROOTS). An Override declares it for one
    part only; a Default declares it for every part with that extension, so it
    is not changed.
    """
    method = pkg.methods.get(CONTENT_TYPES)
    if method not in (0, 8):
        return [], {i: f"{CONTENT_TYPES} uses compression method {method}, which "
                       "fix does not write" for i in range(len(targets))}
    part = pkg.part(CONTENT_TYPES)
    rels = relationships_part(pkg.main)
    trees = {CONTENT_TYPES: part.tree, pkg.main: parse_xml(pkg.parts[pkg.main])}
    if rels in pkg.parts:
        trees[rels] = parse_xml(pkg.parts[rels])
    found = related_content_types(pkg.parts, trees, pkg.main)
    overrides = part.tree.findall(CT + "Override")

    repaired: list[Repaired] = []
    refused: dict[int, str] = {}
    for index, (name, finding) in enumerate(targets):
        try:
            pairs = [p for p in found.pairs if p.part == name]
            if not any(p.mismatch for p in pairs):
                raise _Refused(f"no relationship from {pkg.main} requires another "
                               f"content type for {name}")
            kinds = sorted({p.relationship_type.rsplit("/", 1)[-1] for p in pairs})
            if len({media_type(p.expected) for p in pairs}) > 1:
                raise _Refused(f"{name} is the target of {' and '.join(kinds)} "
                               "relationships, which require different content "
                               "types; which one applies is not unique")
            # The relationship decides the value only if the part is of its kind.
            # When the root says another kind, the relationship type may be the
            # wrong one, and which side to change is not unique.
            expected_root = ROOTS[pairs[0].relationship_type]
            try:
                root = parse_xml(pkg.parts[name])
            except (ValueError, etree.XMLSyntaxError) as e:
                raise _Refused(f"{name} could not be parsed, so whether it is a "
                               f"{kinds[0]} part is not known: {e}") from e
            if root.tag != expected_root:
                held = next((k.rsplit("/", 1)[-1] for k, r in ROOTS.items()
                             if r == root.tag), None)
                raise _Refused(
                    f"{name} has the root element {_qname(root)}"
                    + (f", a {held} part's" if held else "")
                    + f", not the {etree.QName(expected_root).localname} root its "
                    f"{kinds[0]} relationship requires; whether the relationship "
                    "type or the part is wrong is not unique")
            mine = [o for o in overrides if part_key(o.get("PartName")) == part_key(name)]
            if not mine:
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                raise _Refused(f"{name} has no Override in {CONTENT_TYPES}: the "
                               f'Default for the extension "{ext}" declares it, '
                               f"and changing that Default would retype every "
                               f"other part with that extension")
            if len(mine) > 1:
                raise _Refused(f"{len(mine)} Overrides in {CONTENT_TYPES} name "
                               f"{name}; which one applies is not unique")
            override = mine[0]
            declared = override.get("ContentType") or ""
            expected = pairs[0].expected
            old, new = part.set_attribute(override, "ContentType", expected,
                                          namespace=None)
        except _Refused as e:
            refused[index] = str(e)
            continue
        ids = ", ".join(sorted({p.relationship for p in pairs}))
        detail = (f"{name} is the target of the {' and '.join(kinds)} relationship "
                  f"{ids} in {rels}, whose type requires {expected}; its Override "
                  f"declared {declared}, and only that value changes")
        if (pairs[0].relationship_type, media_type(declared)) in _WORD_OBSERVED:
            detail += ("; Word for Mac 16.113.4 refused files with this declaration "
                       "as unreadable and opened them with only this value corrected")
        else:
            detail += "; Word was not observed with this declaration"
        change = Change(CONTENT_TYPES, _qname(override), "", part.line(override),
                        old, new, override)
        repaired.append(Repaired(CONTENT_TYPE, finding, detail, [change]))
    return repaired, refused


# -------------------------------------------------------------------- the command
def _target(repair: str, f: Finding) -> Optional[str]:
    """What a finding names for its repair: a comment id, a revision id or a part."""
    if repair == CONTENT_TYPE:
        return f.part
    return decimal_id(f.extra.get("item", {}).get("id"))


_LABELS = {tag: label for tag, label, _ in TRACKED}


def _counts(findings: list[Finding], added: collections.Counter) -> list[Finding]:
    """The count findings of compare() for constructs a repair added."""
    return [f for f in findings if f.code in ("FID001", "FID002")
            and f.extra.get("tag") in added and f.extra.get("branch") != "fallback"]


#: Elements that cover nothing themselves when a comment range is read: range,
#: proofing and permission markup, the comment marks, and containers whose
#: content is what they hold. Formatting (any *Pr element) is skipped whole.
_MARKUP = {W + t for t in (
    "commentRangeStart", "commentRangeEnd", "commentReference", "bookmarkStart",
    "bookmarkEnd", "proofErr", "permStart", "permEnd", "lastRenderedPageBreak",
    "r", "hyperlink", "ins", "del", "moveFrom", "moveTo", "smartTag", "customXml",
    "sdt", "sdtContent", "fldSimple", "dir", "bdo")}


def _range_content(root, ids: set) -> dict[str, Optional[list]]:
    """What each comment range in `ids` covers, read from a part on its own:
    every other element inside it, in document order, with its text and
    attributes. None for a range that is not one start before one end."""
    covered: dict[str, list] = {i: [] for i in ids}
    state = dict.fromkeys(ids, "unseen")
    skip = None
    for event, el in etree.iterwalk(root, events=("start", "end")):
        if skip is not None:
            if event == "end" and el is skip:
                skip = None
            continue
        if event == "end":
            continue
        cid = decimal_id(el.get(W + "id"))
        if el.tag == W + "commentRangeStart" and cid in state:
            state[cid] = "open" if state[cid] == "unseen" else "invalid"
        elif el.tag == W + "commentRangeEnd" and cid in state:
            state[cid] = "closed" if state[cid] == "open" else "invalid"
        elif etree.QName(el).localname.endswith("Pr"):
            skip = el
        elif el.tag not in _MARKUP:
            token = (el.tag, el.text or "", tuple(sorted(el.attrib.items())))
            for i in ids:
                if state[i] == "open":
                    covered[i].append(token)
    return {i: covered[i] if state[i] == "closed" else None for i in ids}


def _shown(content: list) -> str:
    return '"' + _snippet("".join(
        text or f"[{etree.QName(tag).localname}]" for tag, text, _ in content)) + '"'


def _same_ranges(output: Path, repaired: list[Repaired], limits: ArchiveLimits
                 ) -> list[str]:
    """Each anchored reply's range in the written copy covers its parent's."""
    wanted = [r.same_range for r in repaired if r.same_range is not None]
    if not wanted:
        return []
    failures = []
    parts = read_package(output, limits)
    trees: dict[str, Any] = {}
    for story, reply, parent in wanted:
        if story not in trees:
            trees[story] = parse_xml(parts[story])
        content = _range_content(trees[story], {reply, parent})
        for cid in (reply, parent):
            if content[cid] is None:
                failures.append(f"comment {cid}'s range in {story} is not one start "
                                "before one end")
        mine, theirs = content[reply], content[parent]
        if mine is not None and theirs is not None and mine != theirs:
            failures.append(f"comment {reply}'s range covers {_shown(mine)}, "
                            f"its parent comment {parent}'s covers "
                            f"{_shown(theirs)}")
    return failures


def _verify(source: Path, output: Path, *, repaired: list[Repaired],
            before: list[Finding], against: Optional[Path],
            before_against: Optional[list[Finding]], added: collections.Counter,
            changed: list[str], limits: ArchiveLimits) -> Verification:
    """Prove the copy: the targets are gone, nothing is new, compare()
    reports only what the repairs declared they add, and each anchored reply's
    range covers what its parent's covers.

    `added` counts the constructs compare() tracks that the repairs inserted
    in the main part: a comment reference per anchored reply, and the
    character style its copied run properties name, if any.
    """
    failures: list[str] = []
    after = check(output, limits=limits)
    b = collections.Counter(map(_key, before))
    a = collections.Counter(map(_key, after))
    gone, new = b - a, a - b
    wanted = collections.Counter(_key(r.finding) for r in repaired)
    for k in (wanted - gone).elements():
        failures.append(f"still reported after the repair: {k[0]} {k[2]}")
    for k in (gone - wanted).elements():
        failures.append(f"a finding no repair targeted disappeared: {k[0]} {k[2]}")
    for k in new.elements():
        failures.append(f"new in the output: {k[0]} {k[1].upper()} {k[2]}")
    by_key = {_key(f): f for f in before + after}

    try:
        delta = compare(source, output, limits=limits)
    except Exception as e:  # a comparison that cannot run proves nothing
        delta = []
        failures.append(f"compare(input, output) did not run: {e}")
    unexpected = list(delta)
    for tag, n in sorted(added.items()):
        declared = next((
            f for f in unexpected if f.code == "FID002" and f.severity == INFO
            and f.extra.get("tag") == tag
            and f.extra.get("after", 0) - f.extra.get("before", 0) == n), None)
        if declared is None:
            failures.append(f"compare(input, output) does not report the {n} "
                            f"added {_LABELS[tag]}")
        else:
            unexpected.remove(declared)
    failures += [f"compare(input, output) reports {f.code} "
                 f"{f.severity.value.upper()} {f.message}" for f in unexpected]

    against_added = None
    if against is not None:
        if before_against is None:
            raise ValueError("before_against is required with against")
        try:
            after_against = compare(against, output, limits=limits)
        except Exception as e:
            after_against = []
            failures.append(f"compare(source, output) did not run: {e}")
        counted_in = _counts(before_against, added)
        rest_in = collections.Counter(
            _key(f) for f in before_against if f not in counted_in)
        news = [f for f in after_against if f not in _counts(after_against, added)
                and not _take(rest_in, _key(f))]
        old: dict[tuple[Any, Any], Any] = {
            (f.extra.get("tag"), f.extra.get("before")): f.extra.get("after")
            for f in counted_in}
        for f in _counts(after_against, added):
            tag = f.extra.get("tag")
            if f in counted_in or (f.code == "FID002" and f.severity == INFO):
                continue  # unchanged, or the declared INFO
            if old.get((tag, f.extra.get("before")), -1) + added[tag] == f.extra.get("after"):
                continue  # the same loss, smaller by what the repair added
            news.append(f)
        against_added = news
        failures += [f"compare(source, output) gains {f.code} "
                     f"{f.severity.value.upper()} {f.message}" for f in news]

    try:
        failures += _same_ranges(output, repaired, limits)
    except Exception as e:  # ranges that cannot be read prove nothing
        failures.append(f"the output's comment ranges could not be read: {e}")

    try:
        failures += differences(source, output, set(changed))
    except RepackError as e:
        failures.append(f"the output's ZIP layout could not be read: {e}")
    copied = len(read_entries(source)) - len(changed)
    return Verification(
        not failures, failures,
        [by_key[k] for k in gone.elements()], [by_key[k] for k in new.elements()],
        delta, against_added, changed, copied)


def _take(counter: collections.Counter, key) -> bool:
    if counter[key] > 0:
        counter[key] -= 1
        return True
    return False


def _check_paths(path: Path, output: Path, against: Optional[Path], force: bool) -> None:
    if path.suffix.lower() != ".docx":
        raise FixUsageError(f"fix repairs .docx files only, not {path.name}")
    if not path.is_file():
        raise FixUsageError(f"file not found: {path}")
    if against is not None and not against.is_file():
        raise FixUsageError(f"--against file not found: {against}")
    if output.exists() or output.is_symlink():
        if output.is_dir():
            raise FixUsageError(f"{output} is a directory; -o names the output file")
        if output.exists() and os.path.samefile(path, output):
            raise FixUsageError("the output must be a new file, not the input: fix "
                                "never repairs in place")
        if output.exists() and against is not None and os.path.samefile(against, output):
            raise FixUsageError("the output must not be the --against source")
        if not force:
            raise FixUsageError(f"{output} already exists; use --force to replace it")
    if output.resolve() == path.resolve():
        raise FixUsageError("the output must be a new file, not the input")
    if not output.resolve().parent.is_dir():
        raise FixUsageError(f"the output's directory does not exist: {output.parent}")


def fix(path: str | Path, output: str | Path, *, against: str | Path | None = None,
        force: bool = False, limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS
        ) -> FixReport:
    """Write a repaired, re-checked copy of `path` to `output`.

    Raises FixUsageError for arguments that cannot be acted on; every other
    outcome, including a refusal, is a FixReport.
    """
    path, output = Path(path), Path(output)
    against = Path(against) if against is not None else None
    _check_paths(path, output, against, force)
    report = FixReport("nothing-to-repair", "", path, _sha256(path), output,
                       against=against,
                       against_sha256=_sha256(against) if against else None)

    findings = check(path, limits=limits)
    blocking = [f for f in findings if f.code in _BLOCKING]
    if blocking:
        report.status = "input-refused"
        report.reason = (f"{_BLOCKING[blocking[0].code]} ({blocking[0].code}); "
                         "fix rewrites only packages it can read whole")
        report.not_repaired = [NotRepaired(f, "the package was not repaired")
                               for f in findings]
        return report
    try:
        parts = read_package(path, limits)
    except (PackageIssue, OSError) as e:
        report.status, report.reason = "input-refused", f"the package could not be read: {e}"
        return report
    refusal = None
    if len(office_documents(parts)) != 1:
        refusal = "the package has no single officeDocument entry point"
    else:
        try:
            entries = read_entries(path)
            stories = set(story_parts(parts, office_documents(parts)[0]))
            for entry in entries:
                if entry.name in stories and entry.method not in (0, 8):
                    raise RepackError(f"{entry.name} uses compression method "
                                      f"{entry.method}")
        except RepackError as e:
            refusal = f"the ZIP layout cannot be copied exactly: {e}"
    if refusal:
        report.status, report.reason = "input-refused", refusal
        report.not_repaired = [NotRepaired(f, "the package was not repaired")
                               for f in findings]
        return report

    before_against = None
    if against is not None:
        try:
            before_against = compare(against, path, limits=limits)
        except Exception as e:
            report.status = "input-refused"
            report.reason = f"the source could not be compared with the input: {e}"
            return report

    targeted = any(f.code in REPAIRS.values() for f in findings)
    reasons: dict[int, tuple[str, str]] = {}
    repaired: list[Repaired] = []
    added: collections.Counter = collections.Counter()
    try:
        pkg = _Package(parts, {e.name: e.method for e in entries})
        for repair, code in REPAIRS.items():
            targets, kept = [], []
            for i, f in enumerate(findings):
                if f.code != code:
                    continue
                if repair == RENUMBER_REVISIONS and f.part != pkg.main:
                    # The same number can also be in a repairable main-text group.
                    reasons[i] = (repair, f"{f.part} is outside the main document. "
                                  "Only main-document revision IDs can be renumbered.")
                    continue
                target = _target(repair, f)
                if target is None:
                    reasons[i] = (repair, "the finding does not name its target")
                else:
                    targets.append((target, f))
                    kept.append(i)
            if not targets:
                continue
            if repair == ANCHOR_REPLIES:
                done, refused, added = _anchor_replies(pkg, targets)
            elif repair == RENUMBER_REVISIONS:
                done, refused = _renumber_revisions(pkg, targets)
            else:
                done, refused = _content_type(pkg, targets)
            repaired += done
            for n, why in refused.items():
                reasons[kept[n]] = (repair, why)
        repaired_ids = {id(r.finding) for r in repaired}
        report.not_repaired = [
            NotRepaired(f, reasons[i][1], reasons[i][0]) if i in reasons
            else NotRepaired(f, _reason(f))
            for i, f in enumerate(findings) if id(f) not in repaired_ids]
        report.not_repaired += [NotRepaired(f, _reason(f), origin="against")
                                for f in before_against or []]
        report.repaired = repaired
        if not repaired:
            report.reason = ("every CMT005/REV001/PKG010 finding was refused"
                             if targeted else
                             "no CMT005, REV001 or PKG010 finding; fix has nothing "
                             "it can repair")
            return report
        edited = pkg.edited()
        for r in repaired:
            for c in r.changes:
                c.where = _path(c.node)
    except _Unproved as e:
        report.status, report.reason = "verification-failed", str(e)
        return report
    except Exception as e:  # a bug must not pass for a repair or a refusal
        report.status = "verification-failed"
        report.reason = f"internal error: {type(e).__name__}: {e}"
        return report

    directory = output.resolve().parent
    fd, temp = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".partial",
                                dir=directory)
    try:
        return _write(report, path, output, temp, fd, edited, repaired=repaired,
                      findings=findings, against=against,
                      before_against=before_against, added=added, force=force,
                      limits=limits)
    except FixUsageError:
        raise
    except Exception as e:  # a bug must not leave a file or pass for a repair
        report.status = "verification-failed"
        report.reason = f"internal error: {type(e).__name__}: {e}"
        return report
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _write(report: FixReport, path: Path, output: Path, temp: str, fd: int,
           edited: dict[str, bytes], *, repaired: list[Repaired],
           findings: list[Finding], against: Optional[Path],
           before_against: Optional[list[Finding]], added: collections.Counter,
           force: bool, limits: ArchiveLimits) -> FixReport:
    """Write the copy to `temp`, re-check it, then publish it at `output`."""
    with os.fdopen(fd, "wb") as fh:
        repack(path, fh, edited)
        fh.flush()
        os.fsync(fh.fileno())
    verification = _verify(
        path, Path(temp), repaired=repaired, before=findings, against=against,
        before_against=before_against, added=added,
        changed=sorted(edited), limits=limits)
    if _sha256(path) != report.input_sha256:
        verification.failures.append("the input changed while it was repaired")
        verification.passed = False
    report.verification = verification
    if not verification.passed:
        report.status = "verification-failed"
        report.reason = "the re-check did not prove the repaired copy"
        return report
    mask = os.umask(0)
    os.umask(mask)
    os.chmod(temp, 0o666 & ~mask)
    digest = _sha256(Path(temp))
    _publish(temp, output, force)
    report.status = "repaired"
    report.reason = f"{len(repaired)} finding(s) repaired and re-checked"
    report.output_sha256 = digest
    return report


def _publish(temp: str, output: Path, force: bool) -> None:
    """Put the verified copy at `output`, replacing a file there only with --force.

    Without --force, a hard link or an exclusive create puts it there: both
    fail if anything exists at `output`, so a file that appeared since the
    paths were checked is never replaced.
    """
    if force:
        os.replace(temp, output)
        return
    appeared = f"{output} appeared while fixing; nothing written"
    try:
        os.link(temp, output)
        return
    except FileExistsError:
        raise FixUsageError(appeared) from None
    except OSError:
        pass  # no hard links on this filesystem: copy into a new file instead
    try:
        target = open(output, "xb")  # O_CREAT | O_EXCL
    except FileExistsError:
        raise FixUsageError(appeared) from None
    created = None
    try:
        with target:
            created = os.fstat(target.fileno())
            with open(temp, "rb") as copy:
                shutil.copyfileobj(copy, target)
            target.flush()
            os.fsync(target.fileno())
    except BaseException:
        try:  # remove the incomplete copy, if it is still the file created here
            if created is None or os.path.samestat(created, os.stat(output)):
                os.unlink(output)
        except OSError:
            pass
        raise
