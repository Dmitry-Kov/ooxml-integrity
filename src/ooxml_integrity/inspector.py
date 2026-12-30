"""
Deterministic structural-integrity inspector for .docx.

It does not answer "is this XML schema-valid". It answers "will this file
survive being opened in Word, and did it lose meaning on the way".

No model calls, no rendering, no network.
"""
from __future__ import annotations

import posixpath
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator
from urllib.parse import unquote, urlsplit

from lxml import etree

from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageIssue,
    PackageSource,
)
from .package import MACRO_DECK_REFUSAL, LoadedPackage, _default_label, check_route
from .finding import ERROR, INFO, WARN, Finding, check_failed
from .comments import (
    ASCII_LOWER,
    DOCUMENT,
    ENDNOTES_TYPE,
    FOOTNOTES_TYPE,
    MAIN_DOCUMENT,
    SPREADSHEET_DOCUMENTS,
    STRICT,
    STRICT_DOCUMENT,
    check_comment_root,
    comment_part,
    comment_tree,
    endnote_tree,
    footnote_tree,
    numbering_part,
    office_documents,
    related_part,
    relationships_part,
    story_parts,
    styles_part,
)
from .content_types import covered, media_type, part_key, related as related_content_types
from .xmlutil import (
    alternative_branch, text_contexts, word_children, word_find, word_reads,
)
from .review_ids import decimal_id
from .revision_integrity import REVISION_TAGS, deleted_whitespace, move_findings, revision_stories
from .list_markers import lists_by_style
from .literal_entities import surfaces as entity_surfaces, spellings as entity_spellings

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
}


def _invalid_id(raw: str | None) -> str:
    if raw is None:
        return "missing w:id (value=None)"
    return f"non-decimal w:id (value={raw!r})"


def _number(value: str | None) -> str | None:
    """A list id or level as a number: "02" is 2. Other text stays as written."""
    return decimal_id(value) or value


def _w(tag: str) -> str:
    return f"{{{NS['w']}}}{tag}"


def numbering_references(document) -> Iterator[tuple[Any, str | None]]:
    """The w:numPr that name a list where Word reads them, and the id as written.

    `docx.numbering` coverage counts these, so it says what NUM001-NUM004 looked at.
    ECMA-376 numId: 0 never points to a numbering instance; it removes numbering
    inherited from the style hierarchy.
    """
    for properties in document.iter(_w("numPr")):
        found = word_find(properties, _w("numId"))
        if found is not None and _number(found.get(_w("val"))) != "0" and word_reads(properties):
            yield properties, found.get(_w("val"))


def _r(tag: str) -> str:
    return f"{{{NS['r']}}}{tag}"


_COMMENT_MARKERS = {_w(k): k for k in ("commentRangeStart", "commentRangeEnd", "commentReference")}
_COMMENT_CONTAINERS = (_w("txbxContent"), _w("footnote"), _w("endnote"))


def _paragraph_revision_pair(elements: list[etree._Element]) -> bool:
    """Recognize a plain whole-paragraph mark/content pair at story level.

    A paragraph-mark ins/del and a content ins/del have distinct OOXML types
    (SDK Inserted/Deleted vs InsertedRun/DeletedRun). Sharing an ID between
    these types is not itself a collision. Keep all unverified shapes on the
    conservative path; this is neither schema nor revision-identity validation.
    """
    if len(elements) != 2 or elements[0].tag != elements[1].tag:
        return False
    ident = decimal_id(elements[0].get(_w("id")))
    if ident is None or ident.startswith("-") or decimal_id(elements[1].get(_w("id"))) != ident:
        return False
    kind = elements[0].tag
    if kind not in (_w("ins"), _w("del")):
        return False
    content = next((e for e in elements if (parent := e.getparent()) is not None
                    and parent.tag == _w("p")), None)
    if content is None:
        return False
    paragraph = content.getparent()
    if paragraph is None:
        return False
    owner = paragraph.getparent()
    if owner is None:
        return False
    if owner.tag != _w("body"):
        # Apply the same structural test to direct story paragraphs only.
        # A table, text box or another nested container is outside this case.
        root = paragraph.getroottree().getroot()
        if not ((owner is root and root.tag in (_w("hdr"), _w("ftr")))
                or (owner.getparent() is root and (root.tag, owner.tag) in (
                    (_w("footnotes"), _w("footnote")), (_w("endnotes"), _w("endnote"))))):
            return False
    mark = elements[1] if content is elements[0] else elements[0]
    props = paragraph.find(_w("pPr"))
    if (props is None or list(paragraph) != [props, content]
            or mark is not props.find(f"{_w('rPr')}/{kind}") or len(mark)):
        return False
    for attr in (_w("author"), _w("date")):
        if not mark.get(attr) or mark.get(attr) != content.get(attr):
            return False
    utc = "{http://schemas.microsoft.com/office/word/2023/wordml/word16du}dateUtc"
    if mark.get(utc) != content.get(utc):
        return False
    # No other revisions/property history, even with a different ID.
    revision_tags = {_w(t) for t in ("ins", "del", "moveFrom", "moveTo")}
    for e in paragraph.iter():
        if e.tag in revision_tags and e is not mark and e is not content:
            return False
        if isinstance(e.tag, str) and e.tag.startswith(f"{{{NS['w']}}}"):
            local = etree.QName(e).localname
            if local.endswith("Change") or local.startswith("move"):
                return False
    text_tag = _w("t" if kind == _w("ins") else "delText")
    has_text = False
    for run in content:
        if run.tag != _w("r"):
            return False
        for child in run:
            if child.tag == text_tag:
                if len(child):
                    return False
                has_text |= bool(child.text)
            elif child.tag != _w("rPr"):
                return False
    return has_text


# relationship types that are referenced from the package rather than from
# the body, so "declared but never used" is not meaningful for them
_IMPLICIT_RELS = (
    "styles", "numbering", "footnotes", "endnotes", "comments", "settings",
    "fontTable", "theme", "webSettings", "customXml", "people",
    "commentsExtended", "commentsIds", "glossaryDocument",
)


#: A % and what follows it: two hex digits, or whatever stands there instead.
_ESCAPE = re.compile(r"%(..?)?")
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _refused_escape(match: re.Match) -> str:
    """Why Word refuses this escape in an Override's name, or "" if it does not."""
    text = match.group(0)
    digits = match.group(1) or ""
    if len(digits) != 2 or any(c not in "0123456789abcdefABCDEF" for c in digits):
        return f"has {text!r}, which is not an escape"
    char = chr(int(digits, 16))
    if char in _UNRESERVED:
        return f"escapes {char!r} as {text}, an unreserved character a part name must not escape"
    if char in "/\\":
        return f"escapes {char!r} as {text}, which a part name must not escape"
    if ord(char) >= 0x80:
        return "escapes the bytes of a non-ASCII character"
    return ""


@dataclass(frozen=True)
class ReadFailure:
    """Keep the diagnostic and routing information without retaining the input."""

    finding: Finding
    label: str
    path: Path | None


def open_for_checks(
    source: PackageSource | LoadedPackage, limits: ArchiveLimits, *, label: str | None = None,
) -> LoadedPackage | ReadFailure:
    """Keep the first read failure so no check has to reopen a failed input."""
    try:
        return LoadedPackage.open(source, limits=limits, label=label)
    except FileNotFoundError:
        failure = Finding("PKG000", ERROR, f"file not found: {_default_label(source)}")
    except PackageIssue as e:
        failure = Finding(e.code, ERROR, str(e), part=e.part)
    except zipfile.BadZipFile as e:
        failure = Finding("PKG002", ERROR, f"not a valid OPC package: {e}")
    except OSError as e:
        failure = Finding("PKG002", ERROR, f"could not read OPC package: {e}")
    path = source.path if isinstance(source, LoadedPackage) else (
        Path(source) if isinstance(source, (str, Path)) else None
    )
    return ReadFailure(failure, label if label is not None else _default_label(source), path)


class Inspector:
    """Runs every check against one package. Reusable, but cheap to recreate."""

    #: What Word does with each package defect, as the evidence records it;
    #: `PresentationInspector` says what PowerPoint does.
    SAYS = {
        "unreached": "Word opens such a package without a prompt",
        "corrupt": "Word reports the package as corrupt",
        "recover": "Word asks to recover the document",
        "no entry": "Word cannot locate the document",
        "dangling": "Word will error or drop the object",
    }
    #: Run the rules that read the main part as WordprocessingML (PKG006,
    #: PKG009) and report relationships it never references (REL003).
    WORDPROCESSING = True
    #: Relationship types whose missing target the application does without,
    #: so REL002 is a WARN for them (`SAYS["optional"]`).
    OPTIONAL_TARGETS: tuple[str, ...] = ()

    def __init__(self, path: PackageSource | LoadedPackage,
                 limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS):
        self._source: PackageSource | LoadedPackage = path
        if isinstance(path, LoadedPackage):
            self.path = path.path if path.path is not None else Path(path.label)
        elif isinstance(path, (str, Path)):
            self.path = Path(path)
        else:
            name = getattr(path, "name", None)
            self.path = Path(name) if isinstance(name, (str, Path)) and str(name) else Path("<memory>")
        self.limits = limits
        self.findings: list[Finding] = []
        self.names: tuple[str, ...] = ()
        self.parts: dict[str, bytes] = {}
        self.trees: dict[str, etree._Element] = {}
        self.main = MAIN_DOCUMENT
        self.stories: tuple[str, ...] = ()
        self.readable = True

    # ------------------------------------------------------------------ util
    def _add(self, code: str, sev, msg: str, where: str = "", part: str = "", *,
             item: dict[str, str | None] | None = None) -> None:
        extra = {"item": item} if item is not None else {}
        self.findings.append(Finding(code, sev, msg, where, part, extra))

    def _tree(self, name: str):
        return self.trees.get(name)

    def _document(self):
        """The main document tree, if it parsed and is Transitional WordprocessingML."""
        tree = self._tree(self.main)
        return tree if tree is not None and tree.tag == DOCUMENT else None

    @staticmethod
    def _xpath(el) -> str:
        try:
            return el.getroottree().getpath(el)
        except Exception:
            return ""

    # ------------------------------------------------------------------ load
    def _open(self) -> LoadedPackage | None:
        result = open_for_checks(self._source, self.limits)
        if isinstance(result, ReadFailure):
            self.findings.append(result.finding)
            self.readable = False
            return None
        return result

    def load(self) -> bool:
        pkg = self._open()
        if pkg is None:
            return False
        self._load_parts(pkg)
        return True

    def _load_parts(self, pkg: LoadedPackage) -> None:
        self.names = pkg.names
        self.parts = pkg.parts
        self.main = pkg.main
        self.stories = pkg.stories
        self.trees = pkg.trees
        failed = list(pkg.xml_errors.items())
        # Word 16.113 for Mac opened a package with an unreferenced text dump
        # named *.xml without a prompt. Such a part cannot break the document.
        reached = self._reachable() if failed else None
        for name, message in failed:
            if reached is not None and name not in reached:
                self._add("XML001", WARN,
                          f"{message} - no relationship reaches this part; "
                          f"{self.SAYS['unreached']}", part=name)
            else:
                self._add("XML001", ERROR, message, part=name)

    def _reachable(self) -> set[str] | None:
        """Parts reached from the package through internal relationships.

        None when a relationship part on the way cannot be read: the parts it
        relates are then unknown.
        """
        if self._tree("_rels/.rels") is None:
            return None
        names = {name.translate(ASCII_LOWER): name for name in self.names}
        reached = {"[Content_Types].xml"}
        todo = [""]
        while todo:
            source = todo.pop()
            rels = relationships_part(source)
            if rels not in self.parts:
                continue
            tree = self._tree(rels)
            if tree is None:
                return None
            reached.add(rels)
            for rel in tree.findall(f"{{{NS['rel']}}}Relationship"):
                if rel.get("TargetMode") == "External" or not rel.get("Target"):
                    continue
                for candidate in self._target_candidates(source, rel.get("Target")):
                    part = names.get(candidate.translate(ASCII_LOWER))
                    if part is not None:
                        if part not in reached:
                            reached.add(part)
                            todo.append(part)
                        break
        return reached

    # ---------------------------------------------------------------- checks
    def check_content_types(self) -> None:
        ct = self._tree("[Content_Types].xml")
        if ct is None:
            self._add("PKG003", ERROR, "missing [Content_Types].xml")
            return
        self._repeated_content_types(ct)
        self._escaped_part_names(ct)
        defaults = {
            d.get("Extension", "").lower() for d in ct.findall(f"{{{NS['ct']}}}Default")
        }
        overrides = {covered(o.get("PartName"))
                     for o in ct.findall(f"{{{NS['ct']}}}Override")}
        if "rels" not in defaults:
            # An Override covers a relationship part as well as any other part.
            # Only relationship parts left without any content type break the
            # package; Override-only declarations are OPC-legal.
            uncovered = [
                name for name in self.names
                if name.endswith(".rels")
                and (name.startswith("_rels/") or "/_rels/" in name)
                and covered("/" + name) not in overrides
            ]
            if uncovered:
                self._add(
                    "PKG004", ERROR,
                    'no <Default Extension="rels"> and no Override for '
                    f"{len(uncovered)} relationship part(s), e.g. {uncovered[0]} "
                    f"- {self.SAYS['corrupt']}",
                    part="[Content_Types].xml",
                )
            else:
                self._add(
                    "PKG004", WARN,
                    'no <Default Extension="rels">; every relationship part is '
                    "declared by Override instead - OPC-legal",
                    part="[Content_Types].xml",
                )
        for name in self.names:
            if name.endswith("/"):          # zip directory entry, not an OPC part
                continue
            if name == "[Content_Types].xml":  # the stream itself, not an OPC part
                continue
            if name.startswith("_rels/") or "/_rels/" in name:
                continue
            ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
            if covered("/" + name) in overrides or ext in defaults:
                continue
            self._add("PKG005", ERROR,
                      f"part not covered by content types: {name} - "
                      f"{self.SAYS['recover']}", part=name)

    def _escaped_part_names(self, ct) -> None:
        """PKG012: an Override whose PartName has an escape Word does not accept.

        Word for Mac refuses a package with such an Override even when it names
        no part (evidence/docx-escaped-part-names): an escape that is not two
        hex digits, or that stands for an unreserved character (OPC forbids
        escaping those), a slash, a backslash or a byte of a non-ASCII
        character. Escapes of other ASCII characters, such as %20, it opens.
        """
        for el in ct.findall(f"{{{NS['ct']}}}Override"):
            name = el.get("PartName") or ""
            bad = [why for why in map(_refused_escape, _ESCAPE.finditer(name)) if why]
            if not bad:
                continue
            self.findings.append(Finding(
                "PKG012", ERROR,
                f"Override for {name} {'; '.join(dict.fromkeys(bad))} - "
                f"{self.SAYS['recover']}",
                self._xpath(el), "[Content_Types].xml",
                extra={"part_name": name},
            ))

    def _repeated_content_types(self, ct) -> None:
        """PKG011: a second Default for an extension, or Override for a part name.

        OPC allows one of each, compared ASCII-case-insensitively (a part name
        also unescaped). Word for Mac refuses the package even when the second
        declaration repeats the first.
        """
        groups: dict[tuple[str, str], list] = {}
        for el in ct:
            if el.tag == f"{{{NS['ct']}}}Default":
                key = ("Default", (el.get("Extension") or "").translate(ASCII_LOWER))
            elif el.tag == f"{{{NS['ct']}}}Override":
                key = ("Override", part_key(el.get("PartName")))
            else:
                continue
            groups.setdefault(key, []).append(el)
        for (kind, _), els in groups.items():
            if len(els) < 2:
                continue
            attr = "Extension" if kind == "Default" else "PartName"
            names = [el.get(attr) or "" for el in els]
            types = list(dict.fromkeys(el.get("ContentType") or "" for el in els))
            what = (f'extension "{names[0]}"' if kind == "Default"
                    else f"part {names[0]}")
            spelled = (f" ({', '.join(names)})" if len(set(names)) > 1 else "")
            differ = (f" with different content types ({', '.join(types)})"
                      if len({media_type(t) for t in types}) > 1 else "")
            self.findings.append(Finding(
                "PKG011", ERROR,
                f"{kind} for {what} declared {len(els)} times{spelled}{differ} - "
                f"{self.SAYS['recover']}",
                self._xpath(els[1]), "[Content_Types].xml",
                extra={"declaration": kind, "names": names, "content_types": types},
            ))

    def check_related_content_types(self) -> None:
        """PKG010: a part the main document relates, declared with another type.

        Only relationship types whose part Word writes with one content type,
        and only from a plain document main part: templates, macro-enabled
        documents and Strict are not checked. A missing part (REL002) or one
        without a content type (PKG005) is left to those rules.
        """
        reported: set[str] = set()
        for pair in related_content_types(
            self.parts, self.trees, self.main, names=set(self.names),
        ).pairs:
            if not pair.mismatch or pair.part in reported:
                continue
            reported.add(pair.part)
            kind = pair.relationship_type.rsplit("/", 1)[-1]
            self.findings.append(Finding(
                "PKG010", ERROR,
                f"{pair.part} is declared as {pair.declared[0]}, but its {kind} "
                f"relationship requires {pair.expected} - Word can refuse the "
                "document as unreadable",
                part=pair.part,
                extra={"relationship": pair.relationship,
                       "relationship_type": pair.relationship_type,
                       "declared": pair.declared[0], "expected": pair.expected,
                       "relationships_part": relationships_part(self.main)},
            ))

    def _rels_for(self, part: str) -> tuple[dict[str, tuple], str]:
        d, _, base = part.rpartition("/")
        rels = f"{d}/_rels/{base}.rels" if d else f"_rels/{base}.rels"
        t = self._tree(rels)
        out: dict[str, tuple] = {}
        if t is not None:
            for rel in t.findall(f"{{{NS['rel']}}}Relationship"):
                out[rel.get("Id")] = (
                    rel.get("Target"), rel.get("TargetMode"), rel.get("Type") or "",
                )
        return out, rels

    @staticmethod
    def _source_for_rels(rels: str) -> str | None:
        """The package part that owns a relationship part.

        `_rels/.rels` belongs to the package itself, represented by an empty
        string. `word/_rels/header1.xml.rels` belongs to `word/header1.xml`.
        A name that is not a relationship part returns None.
        """
        if rels == "_rels/.rels":
            return ""
        if rels.startswith("_rels/"):
            directory, leaf = "", rels[len("_rels/"):]
        else:
            directory, marker, leaf = rels.rpartition("/_rels/")
            if not marker:
                return None
        if not leaf.endswith(".rels"):
            return None
        source_leaf = leaf[:-len(".rels")]
        if not source_leaf:
            return None
        return f"{directory}/{source_leaf}" if directory else source_leaf

    @staticmethod
    def _target_candidates(source: str, target: str) -> tuple[str, ...]:
        """Package-part names an internal relationship target may denote.

        OPC targets are URI references. Resolve them relative to the owning
        part, strip a fragment, and accept both the spelling in the zip and its
        percent-decoded spelling. Producers in the wild use both for names
        containing spaces.
        """
        try:
            parsed = urlsplit(target)
        except ValueError:
            return ()
        raw = parsed.path
        if not raw:
            return (source,) if source and parsed.fragment else ()
        if raw.startswith("/"):
            joined = raw.lstrip("/")
        else:
            base = posixpath.dirname(source) if source else ""
            joined = posixpath.join(base, raw) if base else raw
        resolved = posixpath.normpath(joined).lstrip("/")
        if resolved in ("", ".", "..") or resolved.startswith("../"):
            return ()
        decoded = unquote(resolved)
        return ((resolved, decoded) if decoded != resolved else (resolved,))

    def _repeated_relationship_ids(self, relsname: str, tree) -> set[str]:
        """REL004: an Id used by more than one relationship of the same part.

        A reference by that Id is ambiguous, and Word for Mac refuses the
        package even when the second relationship repeats the first.
        """
        groups: dict[str, list] = {}
        for rel in tree.findall(f"{{{NS['rel']}}}Relationship"):
            if rel.get("Id"):
                groups.setdefault(rel.get("Id"), []).append(rel)
        repeated: set[str] = set()
        for rid, rels in groups.items():
            if len(rels) < 2:
                continue
            repeated.add(rid)
            targets = {(r.get("Type") or "", r.get("Target") or "", r.get("TargetMode") or "")
                       for r in rels}
            differ = " for different targets or types" if len(targets) > 1 else ""
            self.findings.append(Finding(
                "REL004", ERROR,
                f"{rid} is the Id of {len(rels)} relationships{differ} - "
                f"{self.SAYS['recover']}",
                self._xpath(rels[1]), relsname,
                extra={"id": rid, "targets": [r.get("Target") or "" for r in rels]},
            ))
        return repeated

    def _check_main_part(self, tree, strict: bool) -> None:
        """PKG006 and PKG009: the main part is Transitional WordprocessingML."""
        if tree is None and self.main in self.names:
            # XML001 names the reason; the part exists.
            self._add("PKG006", ERROR, f"{self.main} could not be parsed, so the "
                      "Word checks were not run")
        elif tree is None:
            self._add("PKG006", ERROR, f"missing {self.main}")
        elif strict:
            # Word opens Strict files; the rules below cannot read them.
            self._add("PKG009", ERROR,
                      f"{STRICT}, so the Word checks were NOT run - only the "
                      "package structure was checked", part=self.main)
        elif tree.tag in SPREADSHEET_DOCUMENTS:
            self._add(
                "PKG006", ERROR,
                f"{self.main} is a SpreadsheetML workbook ({tree.tag!r}); "
                "spreadsheet checks (.xlsx/.xlsm) are not supported - "
                "only .docx and .pptx are checked",
                part=self.main,
            )
        elif tree.tag != DOCUMENT:
            self._add("PKG006", ERROR,
                      f"{self.main} is the main document part but has root "
                      f"{tree.tag!r}", part=self.main)

    def check_relationships(self) -> None:
        tree = self._tree(self.main)
        strict = tree is not None and tree.tag == STRICT_DOCUMENT
        if self.WORDPROCESSING:
            self._check_main_part(tree, strict)

        # A DOCX is entered through the package-level officeDocument
        # relationship, and its target is the main part every story check
        # reads. A name such as word/document.xml is only a convention.
        root_rels = self._tree("_rels/.rels")
        if root_rels is None:
            if "_rels/.rels" not in self.parts:  # malformed XML already has XML001
                self._add(
                    "REL001", ERROR,
                    "missing _rels/.rels - the package has no officeDocument "
                    "entry point",
                    part="_rels/.rels",
                )
        else:
            office_rels = [
                rel for rel in root_rels.findall(
                    f"{{{NS['rel']}}}Relationship")
                if (rel.get("Type") or "").endswith("/officeDocument")
            ]
            if not office_rels:
                self._add(
                    "REL001", ERROR,
                    "_rels/.rels has no officeDocument relationship - "
                    f"{self.SAYS['no entry']}",
                    part="_rels/.rels",
                )
            elif not any(
                rel.get("TargetMode") != "External" and rel.get("Target")
                for rel in office_rels
            ):
                self._add(
                    "REL001", ERROR,
                    "the package officeDocument relationship must have an "
                    "internal target",
                    part="_rels/.rels",
                )
            elif len(targets := office_documents(self.parts, names=set(self.names))) > 1:
                self._add(
                    "REL001", ERROR,
                    f"_rels/.rels has officeDocument relationships to "
                    f"{len(targets)} different parts - the main document is "
                    "ambiguous",
                    part="_rels/.rels",
                )

        # Relationship ids are scoped to the XML part that contains them. Scan
        # every successfully parsed XML part, not only the main document: headers,
        # footers, footnotes and custom parts may all own images or hyperlinks.
        used_by_source: dict[str, set[str]] = {}
        for source, tree in self.trees.items():
            if source.endswith(".rels"):
                continue
            rels, relsname = self._rels_for(source)
            used: set[str] = set()
            for el in tree.iter():
                for attr in (_r("id"), _r("embed"), _r("link")):
                    rid = el.get(attr)
                    if not rid:
                        continue
                    used.add(rid)
                    if rid not in rels:
                        self._add(
                            "REL001", ERROR,
                            f"relationship {rid} not found in {relsname} - "
                            f"{self.SAYS['dangling']}",
                            self._xpath(el), source, item={"id": rid, "attribute": attr},
                        )
            used_by_source[source] = used

        # Every relationship part is still useful even when its source is binary
        # or malformed: an internal target must name a package part. REL003 is
        # deliberately narrower. It is only meaningful when the owning XML part
        # parsed and could be searched; root relationships and relationships of a
        # binary source are implicit and must not be called unused.
        equivalent_names = {name.translate(ASCII_LOWER) for name in self.names}
        for relsname, tree in self.trees.items():
            if not relsname.endswith(".rels"):
                continue
            repeated_ids = self._repeated_relationship_ids(relsname, tree)
            owner = self._source_for_rels(relsname)
            if owner is None:
                continue
            declared: dict[str | None, tuple[str | None, str | None, str]] = {}
            for rel in tree.findall(f"{{{NS['rel']}}}Relationship"):
                rid = rel.get("Id")
                target = rel.get("Target")
                mode = rel.get("TargetMode")
                rtype = rel.get("Type") or ""
                declared[rid] = (target, mode, rtype)
                if mode == "External":
                    continue
                item = {"id": rid}
                if not rid or rid in repeated_ids:
                    item["target"] = target
                if not target:
                    self._add(
                        "REL002", ERROR,
                        f"{rid} has no internal target",
                        part=relsname, item=item,
                    )
                    continue
                candidates = self._target_candidates(owner, target)
                if not candidates or not any(
                    c.translate(ASCII_LOWER) in equivalent_names for c in candidates
                ):
                    optional = rtype.endswith(self.OPTIONAL_TARGETS)
                    self._add(
                        "REL002", WARN if optional else ERROR,
                        f"{rid} points at a missing part: {target}"
                        + (f" - {self.SAYS['optional']}" if optional else ""),
                        part=relsname, item=item,
                    )

            # Strict relationship attributes are not recognised, so every
            # relationship would look unused.
            if (not self.WORDPROCESSING or strict or not owner
                    or owner not in used_by_source):
                continue
            used = used_by_source[owner]
            for rid, (_, _, rtype) in declared.items():
                if rid in used:
                    continue
                if any(k in rtype for k in _IMPLICIT_RELS):
                    continue
                self._add(
                    "REL003", INFO,
                    f"{rid} declared but never referenced",
                    part=relsname, item={"id": rid},
                )

    def check_styles(self) -> None:
        doc = self._document()
        if doc is None:
            return
        try:
            part = styles_part(self.parts, names=set(self.names), main=self.main)
        except (ValueError, etree.XMLSyntaxError) as e:
            self._add("STY003", ERROR, f"styles could not be resolved: {e}",
                      part=relationships_part(self.main))
            return
        st = self._tree(part) if part is not None else None
        if st is None and part is not None:
            # Parsing already produced XML001. Unknown definitions must not
            # become a cascade of supposedly undefined references.
            return
        if st is not None and st.tag != _w("styles"):
            self._add("STY003", ERROR,
                      f"{part} is related as styles but has the wrong root {st.tag!r}",
                      part=part or "")
            return
        # An absent styles part defines nothing; references still need checking.
        styles = st.findall(_w("style")) if st is not None else []
        defined = {s.get(_w("styleId")) for s in styles}
        for tag in ("pStyle", "rStyle", "tblStyle"):
            for el in doc.iter(_w(tag)):
                v = el.get(_w("val"))
                if v and v not in defined:
                    # Paragraph/table styles can carry numbering and structure;
                    # an undefined character style is a formatting warning.
                    self._add(
                        "STY001", WARN if tag == "rStyle" else ERROR,
                        f'{tag} references undefined style "{v}" - formatting is '
                        "silently lost",
                        self._xpath(el), self.main,
                    )
        # ISO/IEC 29500-1 17.7.4.3, 17.7.4.6 and 17.7.4.10 ignore each of these
        # when the style is undefined. Only a lost parent changes formatting.
        consequences = {
            "basedOn": (WARN, "the style inherits no formatting from it"),
            "next": (INFO, "a new paragraph after this style keeps it"),
            "link": (INFO, "the style is not paired with another"),
        }
        for s in styles:
            for tag, (severity, consequence) in consequences.items():
                el = s.find(_w(tag))
                if el is not None and el.get(_w("val")) not in defined:
                    self._add(
                        "STY002", severity,
                        f'style {s.get(_w("styleId"))}: {tag} -> '
                        f'"{el.get(_w("val"))}" is undefined; ISO/IEC 29500 '
                        f"ignores it, so {consequence}",
                        part=part or "",
                        item={"styleId": s.get(_w("styleId")), "attribute": tag},
                    )

    def check_numbering(self) -> None:
        doc = self._document()
        if doc is None:
            return
        try:
            part = numbering_part(self.parts, names=set(self.names), main=self.main)
        except (ValueError, etree.XMLSyntaxError) as e:
            self._add("NUM005", ERROR, f"numbering could not be resolved: {e}",
                      part=relationships_part(self.main))
            return
        num = self._tree(part) if part is not None else None
        try:
            style_part = styles_part(self.parts, names=set(self.names), main=self.main)
            styles = self._tree(style_part) if style_part is not None else None
            if styles is not None and styles.tag != _w("styles"):
                styles = None
        except (ValueError, etree.XMLSyntaxError):
            # check_styles reports a broken relationship as its own failure;
            # the lists that paragraphs name themselves can still be checked.
            styles = style_part = None
        if num is None and part is not None:
            # Parsing already produced XML001. Do not report every list as if
            # the related numbering part were absent.
            return
        if num is not None and num.tag != _w("numbering"):
            self._add("NUM005", ERROR,
                      f"{part} is related as numbering but has the wrong root {num.tag!r}",
                      part=part or "")
            return
        # Keyed by number, so of two definitions with one number the last counts.
        # The values of `nums` and all messages keep the ids as written. Every
        # part of a list may stand in mc:AlternateContent; FID019 resolves lists
        # through the same functions.
        nums: dict[str | None, str | None] = {}
        abstracts: dict[str | None, set] = {}
        overrides: dict[str | None, set] = {}
        if num is not None:
            for n in word_children(num, _w("num")):
                a = word_find(n, _w("abstractNumId"))
                number = _number(n.get(_w("numId")))
                nums[number] = a.get(_w("val")) if a is not None else None
                # a w:lvlOverride may carry a complete w:lvl for this instance
                overrides[number] = {
                    _number(o.get(_w("ilvl"))) for o in word_children(n, _w("lvlOverride"))
                    if word_find(o, _w("lvl")) is not None
                }
            nums.pop("0", None)  # numId 0 is no list, even if one is defined
            for a in word_children(num, _w("abstractNum")):
                abstracts[_number(a.get(_w("abstractNumId")))] = {
                    _number(lv.get(_w("ilvl"))) for lv in word_children(a, _w("lvl"))
                }
            self._inherit_numbering_style_levels(num, nums, abstracts, styles)

        def undefined(nid: str | None) -> tuple[str, str] | None:
            """The code and the reason when a named list is not defined."""
            if num is None:
                return "NUM001", (f"references numId={nid} but no numbering "
                                  "part is related - the list becomes plain text")
            if _number(nid) not in nums:
                return "NUM002", f"numId={nid} undefined in numbering.xml - numbering disappears"
            aid = nums[_number(nid)]
            if _number(aid) not in abstracts:
                return "NUM003", f"numId={nid} -> abstractNumId={aid}, which does not exist"
            return None

        # Reading which paragraphs use a style takes longer than asking whether
        # any style names a list that is not there.
        if styles is not None and any(undefined(nid) for _, nid in numbering_references(styles)):
            for style, number in sorted(lists_by_style(doc, num, styles), key=str):
                found = undefined(number)
                if found is not None:
                    code, reason = found
                    self._add(code, ERROR,
                              (f'style "{style}"' if style else "a style") + " of a paragraph "
                              + ("" if code == "NUM001" else "names a list: ") + reason,
                              part=style_part or "", item={"style": style, "numId": number})

        for npr, nid in numbering_references(doc):
            where = self._xpath(npr)
            found = undefined(nid)
            if found is not None:
                code, reason = found
                self._add(code, ERROR, ("paragraph " if code == "NUM001" else "") + reason, where)
                continue
            number, aid = _number(nid), nums[_number(nid)]
            ilvl_el = word_find(npr, _w("ilvl"))
            lvl = ilvl_el.get(_w("val")) if ilvl_el is not None else "0"
            if _number(lvl) not in abstracts[_number(aid)] | overrides.get(number, set()):
                self._add("NUM004", WARN,
                          f"level ilvl={lvl} undefined in abstractNum {aid}", where)

    def _inherit_numbering_style_levels(self, num, nums: dict, abstracts: dict,
                                        styles) -> None:
        """Give an abstractNum with w:numStyleLink the levels of its list style.

        Word stores a list style's levels once, in the abstractNum whose
        w:styleLink names the style; abstractNums that use the style carry only
        w:numStyleLink. Resolve through w:styleLink first, then through the
        numbering style's own numId in styles.xml.
        """
        definitions = {_number(a.get(_w("abstractNumId"))): a
                       for a in word_children(num, _w("abstractNum"))}
        by_style: dict[str, set] = {}
        for aid, a in definitions.items():
            link = word_find(a, _w("styleLink"))
            if link is not None and link.get(_w("val")):
                by_style[link.get(_w("val"))] = abstracts.get(aid, set())
        for aid, a in definitions.items():
            link = word_find(a, _w("numStyleLink"))
            if link is None or not link.get(_w("val")):
                continue
            name = link.get(_w("val"))
            levels = by_style.get(name)
            if levels is None and styles is not None:
                for style in word_children(styles, _w("style")):
                    if style.get(_w("styleId")) != name:
                        continue
                    nid = word_find(style, _w("pPr"), _w("numPr"), _w("numId"))
                    target = (_number(nums.get(_number(nid.get(_w("val")))))
                              if nid is not None else None)
                    if target is not None and target != aid:
                        levels = abstracts.get(target)
                    break
            if levels:
                abstracts[aid] = abstracts.get(aid, set()) | levels

    def check_footnotes(self) -> None:
        self._check_notes("footnote", FOOTNOTES_TYPE, footnote_tree, ("FTN001", "FTN002", "FTN003"))

    def check_endnotes(self) -> None:
        self._check_notes("endnote", ENDNOTES_TYPE, endnote_tree, ("END001", "END002", "END003"))

    def _check_notes(self, kind: str, relationship_type: str,
                     read_tree: Callable[[dict[str, etree._Element], str | None], etree._Element | None],
                     codes: tuple[str, str, str]) -> None:
        doc = self._document()
        if doc is None:
            return
        missing_ref, orphan, unreadable = codes
        part = None
        try:
            part = related_part(self.parts, relationship_type,
                                names=set(self.names), main=self.main)
            root = read_tree(self.trees, part)
        except (ValueError, etree.XMLSyntaxError) as e:
            self._add(unreadable, ERROR, f"{kind}s could not be resolved or parsed: {e}",
                      part=part or relationships_part(self.main))
            return
        notes = root.findall(_w(kind)) if root is not None else []
        defined: set[str] = set()
        ordinary: list[tuple[str | None, str | None]] = []
        for note in notes:
            raw = note.get(_w("id"))
            note_id = decimal_id(raw)
            if note_id is not None:
                defined.add(note_id)
            if note.get(_w("type")) in (None, "normal"):
                ordinary.append((note_id, raw))
        filename = f"{kind}s.xml"
        label = filename if part == f"word/{filename}" else part
        missing = f"has no entry in {label}" if label else f"has no related {kind}s part"
        used: set[str] = set()
        for ref in doc.iter(_w(f"{kind}Reference")):
            if alternative_branch(ref):
                continue
            raw = ref.get(_w("id"))
            note_id = decimal_id(raw)
            if note_id is None:
                self._add(missing_ref, ERROR, f"{kind} reference has {_invalid_id(raw)}",
                          self._xpath(ref))
                continue
            used.add(note_id)
            if note_id not in defined:
                self._add(missing_ref, ERROR, f"{kind} reference id={raw} {missing}", self._xpath(ref))
        first_spelling: dict[str, str | None] = {}
        unreferenced: list[tuple[str | None, str | None]] = []
        for note_id, raw in ordinary:
            if kind == "footnote" and note_id == "-1":
                continue
            if note_id is None or note_id not in used:
                unreferenced.append((note_id, raw))
            elif first_spelling.setdefault(note_id, raw) != raw:
                # A reference reaches the first spelling of its decimal ID.
                unreferenced.append((note_id, raw))
        for note_id, raw in sorted(unreferenced, key=lambda pair: (pair[0] is None, pair[0], pair[1] or "")):
            if note_id is None:
                message = f"{kind} definition has {_invalid_id(raw)}"
                item = {"id": raw}
            else:
                message = (f"{kind} id={raw} is defined but never referenced - "
                           f"the {kind} no longer appears")
                item = {"id": note_id}
                if note_id in used:
                    # A referenced definition is reported only for a colliding spelling.
                    item["spelling"] = raw
            self._add(orphan, ERROR, message, part=part or "", item=item)

    def check_comments(self) -> None:
        doc = self._document()
        if doc is None:
            return
        cm = None
        cm_part = None
        name_set = set(self.names)
        try:
            cm_part = comment_part(self.parts, names=name_set, main=self.main)
            if cm_part is not None:
                cached = self._tree(cm_part)
                cm = (
                    check_comment_root(cached, cm_part)
                    if cached is not None else comment_tree(self.parts, cm_part)
                )
        except (ValueError, etree.XMLSyntaxError) as e:
            self._add("CMT006", ERROR,
                      f"comments could not be resolved or parsed: {e}",
                      part=relationships_part(self.main))
        cm_label = ("comments.xml" if cm_part == "word/comments.xml"
                    else cm_part or "the related comments part")

        def comment_id(el: etree._Element, kind: str, part: str) -> str | None:
            raw = el.get(_w("id"))
            cid = decimal_id(raw)
            if cid is None:
                self._add("CMT009", ERROR, f"{kind} has {_invalid_id(raw)}",
                          self._xpath(el), part, item={"kind": kind, "id": raw})
            return cid

        definitions: Counter[str] = Counter()
        if cm is not None:
            for comment in cm.iterchildren(_w("comment")):
                cid = comment_id(comment, "comment", cm_part or "")
                if cid is not None:
                    definitions[cid] += 1
        defined = definitions.keys()
        # A range and its reference belong to one story: the main part, or a
        # header, footer or note part it relates. A comment is orphaned only
        # when no story refers to it. An unreadable story hides its anchors, so
        # orphans are not decided then; XML001 already reports that part.
        referenced: set[str] = set()
        unread = False
        for part in story_parts(self.parts, self.main, names=name_set):
            tree = doc if part == self.main else self._tree(part)
            if tree is None:
                unread = True
                continue
            # Walk the primary markers once in XML order. Paragraph boundaries
            # do not break a range, but separate notes and text boxes do.
            marker_counts: dict[str, Counter[str]] = {k: Counter() for k in _COMMENT_MARKERS.values()}
            containers: dict[str, etree._Element | None] = {}
            split: set[str] = set()
            reversed_ranges: set[str] = set()
            for marker in tree.iter(*_COMMENT_MARKERS):
                if alternative_branch(marker):
                    continue
                kind = _COMMENT_MARKERS[marker.tag]
                cid = comment_id(marker, kind, part)
                if cid is None:
                    continue
                marker_counts[kind][cid] += 1
                container = next(marker.iterancestors(*_COMMENT_CONTAINERS), None)
                if containers.setdefault(cid, container) is not container:
                    split.add(cid)
                if kind == "commentRangeStart" and marker_counts["commentRangeEnd"][cid]:
                    reversed_ranges.add(cid)
            starts = marker_counts["commentRangeStart"].keys()
            ends = marker_counts["commentRangeEnd"].keys()
            refs = marker_counts["commentReference"].keys()
            referenced.update(refs)
            for i in sorted(starts - ends):
                self._add("CMT001", ERROR,
                          f"commentRangeStart id={i} with no commentRangeEnd - "
                          "malformed range", part=part, item={"id": i})
            for i in sorted(ends - starts):
                self._add("CMT002", ERROR,
                          f"commentRangeEnd id={i} with no commentRangeStart",
                          part=part, item={"id": i})
            for i in sorted(starts - refs):
                self._add("CMT003", ERROR,
                          f"comment range id={i} has no commentReference - the "
                          "comment will not render", part=part, item={"id": i})
            for i in sorted(refs - defined):
                self._add("CMT004", ERROR,
                          f"commentReference id={i} not found in {cm_label}",
                          part=part, item={"id": i})
            # One comment has one range and one reference. An edit that writes
            # the markers again without removing the old ones leaves a second
            # start, end or reference for the id; it pairs with the first, so
            # CMT001-CMT003 do not see it.
            for i in sorted(starts | ends | refs):
                repeated = [f"{counts[i]} {kind}" for kind, counts in marker_counts.items()
                            if counts[i] > 1]
                if repeated:
                    self._add("CMT007", ERROR,
                              f"comment id={i} is marked more than once: "
                              f"{', '.join(repeated)} - a comment has one range "
                              "and one reference, so its anchor is ambiguous",
                              part=part, item={"id": i})
                elif i in reversed_ranges and i not in split and i in refs and definitions[i] == 1:
                    self._add("CMT010", WARN,
                              f"comment id={i} has commentRangeEnd before commentRangeStart - "
                              "Word may show the comment at a point instead of a selection",
                              part=part, item={"id": i})
        # An unreferenced id already has one CMT005. A reference to a repeated
        # definition cannot identify the reviewer whose note it should show.
        for i in sorted(defined & referenced):
            if definitions[i] > 1:
                self._add("CMT008", ERROR,
                          f"comment id={i} has {definitions[i]} definitions in {cm_label} - "
                          "its reference is ambiguous", part=cm_part or "", item={"id": i})
        if unread:
            return
        for i in sorted(defined - referenced):
            self._add("CMT005", ERROR,
                      f"comment id={i} is orphaned - present in {cm_label} but "
                      "anchored to nothing - the reviewer's note is invisible in Word",
                      part=cm_part or "", item={"id": i})

    def check_revisions(self) -> None:
        doc = self._document()
        if doc is None:
            return
        self._check_part_revisions(self.main, doc)
        stories = revision_stories(self.main, self.trees, self.names)
        for part in stories.parts:
            self._check_part_revisions(part, self.trees[part])
        self.findings.extend(stories.failures)

    def _check_part_revisions(self, part: str, doc: etree._Element) -> None:
        if next(doc.iter(*REVISION_TAGS), None) is None:
            return
        # A revision ID belongs to its XML part. Two notes in one part
        # share this namespace, two headers in different parts do not.
        by_id: dict[str, list[etree._Element]] = {}
        for tag in ("ins", "del", "moveFrom", "moveTo"):
            for el in doc.iter(_w(tag)):
                if alternative_branch(el):
                    continue
                raw = el.get(_w("id"))
                revision_id = decimal_id(raw)
                if revision_id is None:
                    self._add("REV004", ERROR, f"w:{tag} has {_invalid_id(raw)}",
                              self._xpath(el), part, item={"kind": tag, "id": raw})
                    # Preserve REV001 for identical invalid spellings. They are
                    # still collisions, but fix cannot assign them a numeric id.
                    if raw is None:
                        continue
                    revision_id = raw
                by_id.setdefault(revision_id, []).append(el)
        for i, elements in by_id.items():
            n = len(elements)
            if n > 1 and not _paragraph_revision_pair(elements):
                self._add("REV001", ERROR,
                          f"revision id {i} used {n} times - outside the verified "
                          "paragraph-mark/content pair; review for an ID collision",
                          part=part, item={"id": i})

        # w:del must carry w:delText, not w:t.
        # w:ins > w:del nesting (and the reverse) is legal and means "inserted by
        # one author, deleted by another before acceptance", so test the NEAREST
        # revision ancestor rather than any ancestor.
        # Preserve the XPath-only baseline keys for the original main checks.
        text_part = part if part != self.main else ""
        boundaries: tuple[str, ...] = (_w("ins"), _w("del"))
        if text_part:
            # Deleting a drawing in a related part does not mark its text
            # as deleted. Keep the original main-document traversal intact.
            boundaries += (_w("txbxContent"),)

        def nearest_rev(el):
            parent = next(el.iterancestors(*boundaries), None)
            return parent.tag if parent is not None else None

        for t in doc.iter(_w("t")):
            if nearest_rev(t) == _w("del"):
                self._add("REV002", ERROR,
                          "w:t inside w:del instead of w:delText - deleted text "
                          "reappears when changes are accepted", self._xpath(t), text_part)
        for t in doc.iter(_w("delText")):
            if nearest_rev(t) == _w("ins"):
                self._add("REV003", ERROR,
                          "w:delText inside w:ins with no nested w:del",
                          self._xpath(t), text_part)

    def _story_trees(self) -> Iterable[tuple[str, etree._Element]]:
        if self._document() is not None:
            for part in self.stories:
                root = self._tree(part)
                if root is not None:  # Unreadable parts already have XML001.
                    yield part, root

    def check_moves(self) -> None:
        for part, root in self._story_trees():
            self.findings.extend(move_findings(root, part))

    def check_deleted_whitespace(self) -> None:
        for part, root in self._story_trees():
            self.findings.extend(deleted_whitespace(root, part))

    def check_tables(self) -> None:
        doc = self._document()
        if doc is None:
            return
        for ti, tbl in enumerate(doc.iter(_w("tbl")), 1):
            grid = tbl.find(_w("tblGrid"))
            if grid is None:
                self._add("TBL001", ERROR, f"table {ti}: missing w:tblGrid",
                          f"tbl[{ti}]")
                continue
            ncols = len(grid.findall(_w("gridCol")))
            for ri, tr in enumerate(tbl.findall(_w("tr")), 1):
                span = 0
                for tc in self._row_cells(tr):
                    gs = tc.find(f'{_w("tcPr")}/{_w("gridSpan")}')
                    try:
                        span += int(gs.get(_w("val"))) if gs is not None else 1
                    except (TypeError, ValueError):
                        span += 1
                # Grid columns skipped before the first or after the last cell
                # (ragged rows) are part of the row's width, not missing cells.
                trpr = tr.find(_w("trPr"))
                for tag in ("gridBefore", "gridAfter"):
                    skipped = trpr.find(_w(tag)) if trpr is not None else None
                    if skipped is not None:
                        try:
                            span += int(skipped.get(_w("val")))
                        except (TypeError, ValueError):
                            pass
                if span != ncols:
                    self._add("TBL002", WARN,
                              f"table {ti}, row {ri}: {span} cells vs {ncols} "
                              "tblGrid columns - Word will re-lay out the table",
                              f"tbl[{ti}]/tr[{ri}]")

    @staticmethod
    def _row_cells(container) -> list:
        """A row's cells, including cells wrapped in content controls or custom XML."""
        cells = []
        for child in container:
            if child.tag == _w("tc"):
                cells.append(child)
            elif child.tag == _w("sdt"):
                content = child.find(_w("sdtContent"))
                if content is not None:
                    cells.extend(Inspector._row_cells(content))
            elif child.tag == _w("customXml"):
                cells.extend(Inspector._row_cells(child))
        return cells

    def check_sdt(self) -> None:
        doc = self._document()
        if doc is None:
            return
        for i, sdt in enumerate(doc.iter(_w("sdt")), 1):
            if sdt.find(_w("sdtPr")) is None:
                self._add("SDT001", ERROR, f"content control {i}: no sdtPr",
                          f"sdt[{i}]")
            if sdt.find(_w("sdtContent")) is None:
                self._add("SDT002", ERROR, f"content control {i}: no sdtContent element",
                          f"sdt[{i}]")

    def check_whitespace(self) -> None:
        """XML edge whitespace without effective preservation risks being lost."""
        doc = self._document()
        if doc is None:
            return
        # Ordinary clean documents need no paths at all. Avoid a full path
        # traversal when every edge-space node already declares preservation.
        xml_space = "{http://www.w3.org/XML/1998/namespace}space"
        if not any(
            (t.text or "") != (t.text or "").strip(" \t\r\n")
            and t.get(xml_space) != "preserve"
            for t in doc.iter(_w("t"))
        ):
            return
        for t, where, space in text_contexts(doc, _w("t")):
            txt = t.text or ""
            if txt != txt.strip(" \t\r\n") and space != "preserve":
                self._add("TXT001", WARN,
                          'run has edge whitespace without xml:space="preserve" - '
                          f"it will vanish: {txt[:40]!r}", where)

    def check_literal_entities(self) -> None:
        for part, node, text in entity_surfaces(
            self.parts, self.trees, self.main, names=set(self.names),
        ):
            tokens = entity_spellings(text)
            if tokens:
                examples = ', '.join(repr(token) for token in tokens[:4])
                self._add(
                    'TXT002', WARN,
                    f'literal numeric punctuation/symbol spelling after XML '
                    f'decoding: {examples}; possible double escaping '
                    '(a deliberate literal example is also possible)',
                    self._xpath(node), part,
                )

    CHECKS: tuple[Callable[[Inspector], None], ...] = (
        check_content_types, check_related_content_types, check_relationships,
        check_styles, check_numbering,
        check_footnotes, check_endnotes, check_comments, check_revisions, check_moves,
        check_tables, check_sdt, check_whitespace, check_deleted_whitespace, check_literal_entities,
    )

    # ------------------------------------------------------------------- run
    def run(self) -> list[Finding]:
        pkg = self._open()
        if pkg is None:
            return self.findings
        if check_route(pkg) == "macro-deck":
            self.findings.extend(refuse_macro_deck(pkg))
            return self.findings
        return self._inspect(pkg)

    def _inspect(self, pkg: LoadedPackage) -> list[Finding]:
        self._load_parts(pkg)
        for c in self.CHECKS:
            try:
                c(self)
            except Exception as e:  # a broken check must not hide the others
                self.findings.append(check_failed(c.__name__, e))
        return self.findings


class PresentationInspector(Inspector):
    """The package checks of a .pptx: XML, content types and relationships.

    PowerPoint for Mac asked to repair a deck, and opened nothing on Cancel,
    for every package defect Word refuses, and opened the decks Word opens
    (evidence/pptx-package-rules); a picture whose relationship is missing or
    names a missing part it showed as one it can't display. A missing thumbnail
    or SmartArt drawing it does without: it draws SmartArt from its data. The
    rules that read the main part as WordprocessingML, its related content
    types (PKG010) and relationships nothing references (REL003) are Word's and
    are not run: PowerPoint relates slide layouts, masters and properties
    without naming them in the source part.
    """

    SAYS = {
        "unreached": "PowerPoint opens such a package without a prompt",
        "corrupt": "PowerPoint asks to repair the presentation",
        "recover": "PowerPoint asks to repair the presentation",
        "no entry": "PowerPoint asks to repair the presentation",
        "dangling": "PowerPoint asks to repair the presentation or shows the "
                    "object as missing",
        "optional": "PowerPoint opens the deck without it",
    }
    WORDPROCESSING = False
    OPTIONAL_TARGETS = ("/metadata/thumbnail", "/diagramDrawing")
    CHECKS = (Inspector.check_content_types, Inspector.check_relationships)


def refuse_macro_deck(pkg: LoadedPackage) -> list[Finding]:
    """Check the OPC package and report why presentation checks were skipped."""
    inspector = PresentationInspector(pkg, pkg.limits)
    inspector._add("PKG006", ERROR, MACRO_DECK_REFUSAL, part=pkg.main)
    return inspector._inspect(pkg)


def check(path: PackageSource | LoadedPackage, *,
          limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS) -> list[Finding]:
    """Inspect one .docx for internal consistency. Returns every finding."""
    return Inspector(path, limits).run()


def check_many(paths: Iterable[PackageSource | LoadedPackage], *,
               limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS
               ) -> dict[str, list[Finding]]:
    """Inspect each input once and return one entry per input, in order.

    Keys use the path as given, package label, stream name, `<bytes>` or
    `<stream>`. Repeated names get suffixes like ` #1` and ` #2`, skipping
    names already in the batch. The first `str` or `Path` input with a given
    name keeps the plain key even when another input uses that label.
    Use distinct `LoadedPackage.open(..., label=...)` labels for stable keys.
    """
    # A generator can close a stream or replace a file before its next yield.
    # Check it now, retaining only names and findings until all names are known.
    rows: list[tuple[str, list[Finding]]] = []
    counts: Counter[str] = Counter()
    first_path: dict[str, int] = {}
    for source in paths:
        name = _default_label(source)
        if isinstance(source, (str, Path)):
            first_path.setdefault(name, len(rows))
        counts[name] += 1
        rows.append((name, check(source, limits=limits)))

    results: dict[str, list[Finding]] = {}
    next_number: dict[str, int] = {}
    for index, (name, findings) in enumerate(rows):
        key = name
        if counts[name] > 1 and first_path.get(name) != index:
            number = next_number.get(name, 2 if name in first_path else 1)
            # A later input may itself be named e.g. "upload #2".
            while (key := f"{name} #{number}") in counts:
                number += 1
            next_number[name] = number + 1
        results[key] = findings
    return results
