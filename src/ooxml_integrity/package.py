"""Single-pass cached OOXML package shared across check, compare and coverage.

Reading a ZIP archive and parsing every XML part once eliminates redundant I/O
and XML parsing across `check()`, `compare()`, `coverage_for()` and
`introduced()`, and prevents TOCTOU drift between those stages.

`LoadedPackage.open()` accepts filesystem paths, raw `bytes`/`bytearray`/
`memoryview`, or seekable binary streams (`io.BytesIO`, uploaded file objects),
applying the exact same `ArchiveLimits` preflight and safe XML parser to all of
them. Binary media/embedded members are stream-verified for ZIP integrity and
resource budgets without retaining their raw bytes in memory unless
`include_media=True` is requested.
"""
from __future__ import annotations

import posixpath
from dataclasses import dataclass, field, fields
from functools import cached_property
from pathlib import Path
from typing import Iterable, Literal
from urllib.parse import unquote

from lxml import etree

from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageIssue,
    PackageSource,
    _ArchiveMeasurements,
    read_package_for_loaded,
)
from .comments import (
    _existing, _relationships, _resolve, comment_part, main_part,
    office_documents, relationships_part, story_parts,
)
from .content_types import RELATED, declared_types, media_type
from .paths import DECK_SUFFIXES, MACRO_DECK_SUFFIXES
from .xmlutil import (
    UnsafeXML,
    fromstring as parse_xml,
    parser_limit,
    split_fallback,
)

_PRESENTATION_ROOTS = frozenset({
    "{http://schemas.openxmlformats.org/presentationml/2006/main}presentation",
    "{http://purl.oclc.org/ooxml/presentationml/main}presentation",
})


MACRO_DECK_REFUSAL = (
    "macro-enabled PowerPoint presentations (.pptm/.potm/.ppsm) are not supported; "
    "presentation checks were not run"
)
# [MS-OFFMACRO2] 2.3.1.1, compared using MIME type semantics.
_MACRO_DECK_TYPES = {
    media_type(f"application/vnd.ms-powerpoint.{kind}.macroEnabled.main+xml")
    for kind in ("presentation", "template", "slideshow")
}


def _default_label(source: PackageSource | LoadedPackage) -> str:
    if isinstance(source, LoadedPackage):
        return source.label
    if isinstance(source, (str, Path)):
        return str(source)
    if isinstance(source, (bytes, bytearray, memoryview)):
        return "<bytes>"
    name = getattr(source, "name", None)
    return str(name) if isinstance(name, (str, Path)) and str(name) else "<stream>"


def _extra_word_parts(names: set[str], parts: dict[str, bytes]) -> Iterable[str]:
    """Story/comment targets and XML-content parts that may not use `.xml`."""
    main = main_part(parts, names=names)
    wanted: list[str] = [main]
    wanted.extend(story_parts(parts, main, names=names))
    try:
        cm = comment_part(parts, names=names, main=main)
    except (ValueError, etree.XMLSyntaxError):
        cm = None
    if cm is not None:
        wanted.append(cm)
    seen = set(wanted)
    for name in sorted(_related_xml_parts(parts, names, main)):
        if name not in seen:
            wanted.append(name)
            seen.add(name)
    content_types = parts.get("[Content_Types].xml")
    if content_types is not None:
        try:
            declared = declared_types(parse_xml(content_types))
        except (UnsafeXML, etree.XMLSyntaxError):
            pass
        else:
            wanted.extend(
                name for name in sorted(names)
                if name not in seen
                and any(_is_xml_content_type(kind) for kind in declared(name))
            )
    return wanted


def _is_xml_content_type(value: str) -> bool:
    """Whether a declared content type is XML, but not image XML such as SVG."""
    kind = media_type(value)
    return kind.endswith("xml") and not kind.startswith("image/")


def _related_xml_parts(parts: dict[str, bytes], names: set[str], main: str) -> set[str]:
    """Existing main-document targets whose relationship type requires XML."""
    found: set[str] = set()
    for rel in _relationships(parts, relationships_part(main)):
        if (rel.get("TargetMode") or "Internal") != "Internal":
            continue
        if (rel.get("Type") or "") not in RELATED:
            continue
        resolved = _resolve(rel.get("Target") or "", posixpath.dirname(main))
        if resolved is None:
            continue
        candidates = [resolved]
        try:
            candidates.append(unquote(resolved, errors="strict"))
        except UnicodeDecodeError:
            pass
        part = _existing(candidates, names)
        if part is not None:
            found.add(part)
    return found


@dataclass
class LoadedPackage:
    """One validated OOXML archive with its SHA-256 digest and cached XML trees.

    `names` contains every member name in the archive (including binary media).
    `parts` holds the retained member bytes (all XML, `.rels`, story and comment
    parts by default; all members when opened with `include_media=True`).
    Cached trees in `trees` are read-only for callers; use `split_tree()` to
    obtain `(primary, fallback)` views without mutating the shared tree.
    """

    label: str
    sha256: str
    limits: ArchiveLimits
    names: tuple[str, ...]
    parts: dict[str, bytes]
    main: str
    stories: tuple[str, ...]
    trees: dict[str, etree._Element]
    xml_errors: dict[str, str]
    path: Path | None = None
    _split_cache: dict[str, tuple[etree._Element, etree._Element | None]] = field(
        default_factory=dict, repr=False,
    )
    _measurements: _ArchiveMeasurements | None = field(default=None, repr=False, compare=False)

    def _check_limits(self, limits: ArchiveLimits) -> None:
        if self._measurements is not None:
            self._measurements.check(limits)
            return
        # Older packages only record the bounds that were checked at opening.
        for budget in fields(ArchiveLimits):
            if getattr(limits, budget.name) < getattr(self.limits, budget.name):
                raise PackageIssue(
                    "PKG007",
                    f"cannot verify stricter {budget.name.replace('_', '-')} without archive "
                    "measurements; reopen the original input with LoadedPackage.open()",
                )

    @classmethod
    def open(
        cls,
        source: PackageSource | LoadedPackage,
        *,
        limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
        label: str | None = None,
        include_media: bool = False,
    ) -> LoadedPackage:
        """Open a package or check its original ZIP measurements against `limits`.

        A previous call's raised limits do not carry over. Only requesting
        missing media from a path requires another read of the original file.
        """
        expected_digest = None
        if isinstance(source, LoadedPackage):
            source._check_limits(limits)
            if not include_media or len(source.parts) == len(source.names):
                return source
            if source.path is not None:
                expected_digest = source.sha256
                if label is None:
                    label = source.label
                source = source.path
            else:
                raise ValueError(
                    "cannot load binary media for an in-memory LoadedPackage "
                    "opened with include_media=False; reopen the original "
                    "bytes or stream with include_media=True"
                )
        names, parts, digest, measurements = read_package_for_loaded(
            source, limits, include_media=include_media,
            extra_members=_extra_word_parts,
        )
        if expected_digest is not None and digest != expected_digest:
            raise PackageIssue("PKG002", "cannot load media: the package has changed since opening")
        name_set = set(names)
        main = main_part(parts, names=name_set)
        stories = tuple(story_parts(parts, main, names=name_set))
        story_set = set(stories)
        try:
            cm = comment_part(parts, names=name_set, main=main)
        except (ValueError, etree.XMLSyntaxError):
            cm = None
        if cm is not None:
            story_set.add(cm)
        trees: dict[str, etree._Element] = {}
        xml_errors: dict[str, str] = {}
        content_types_tree = None
        content_types_data = parts.get("[Content_Types].xml")
        if content_types_data is not None:
            try:
                content_types_tree = parse_xml(content_types_data)
            except (UnsafeXML, etree.XMLSyntaxError):
                content_types_tree = None
        declared = (declared_types(content_types_tree)
                    if content_types_tree is not None else None)
        related_xml = _related_xml_parts(parts, name_set, main)
        for name, data in parts.items():
            parse = name.lower().endswith((".xml", ".rels")) or name in story_set
            if not parse and declared is not None:
                parse = any(_is_xml_content_type(kind) for kind in declared(name))
            if not parse and name in related_xml:
                parse = True
            if parse:
                if name == "[Content_Types].xml" and content_types_tree is not None:
                    trees[name] = content_types_tree
                    continue
                try:
                    trees[name] = parse_xml(data)
                except UnsafeXML as e:
                    xml_errors[name] = f"XML could not be safely parsed: {e}"
                except etree.XMLSyntaxError as e:
                    limit = parser_limit(e)
                    xml_errors[name] = (
                        f"XML could not be safely parsed: {limit}"
                        if limit else f"XML is not well-formed: {e}"
                    )
        resolved_path = Path(source) if isinstance(source, (str, Path)) else None
        return cls(
            label=label if label is not None else _default_label(source),
            sha256=digest,
            limits=limits,
            names=names,
            parts=parts,
            main=main,
            stories=stories,
            trees=trees,
            xml_errors=xml_errors,
            path=resolved_path,
            _measurements=measurements,
        )

    def tree(self, name: str) -> etree._Element | None:
        """Return the cached immutable XML root for `name`, or None."""
        return self.trees.get(name)

    def split_tree(
        self, name: str,
    ) -> tuple[etree._Element | None, etree._Element | None]:
        """Return cached ``(primary, fallback)`` trees for `name` without mutating `trees`."""
        cached = self._split_cache.get(name)
        if cached is not None:
            return cached
        root = self.trees.get(name)
        if root is None:
            return None, None
        result = split_fallback(root)
        self._split_cache[name] = result
        return result

    @property
    def is_deck(self) -> bool:
        """Whether the presentation checker handles this input."""
        return check_route(self) == "deck"

    @cached_property
    def _macro_main(self) -> bool:
        types = self.tree("[Content_Types].xml")
        if types is None or self.main not in self.parts:
            return False
        declared = declared_types(types)
        if not any(media_type(t) in _MACRO_DECK_TYPES for t in declared(self.main)):
            return False
        # main_part() also supplies a conventional name for broken packages.
        # Only a part actually named by the package can select the macro route.
        return office_documents(self.parts, names=set(self.names)) == [self.main]


def check_route(source: PackageSource | LoadedPackage) -> Literal["word", "deck", "macro-deck"]:
    """Select the checker for an opened package, or by path if opening failed."""
    pkg = source if isinstance(source, LoadedPackage) else None
    path = Path(source) if isinstance(source, (str, Path)) else None
    if pkg is not None:
        path = pkg.path
    suffix = path.suffix.lower() if path is not None else ""
    if suffix in MACRO_DECK_SUFFIXES or (pkg is not None and pkg._macro_main):
        return "macro-deck"
    if path is not None:
        return "deck" if suffix in DECK_SUFFIXES else "word"
    if pkg is not None:
        for name in (pkg.main, "ppt/presentation.xml"):
            root = pkg.tree(name)
            if root is not None and root.tag in _PRESENTATION_ROOTS:
                return "deck"
    return "word"
