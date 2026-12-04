"""Per-file checked, absent, estimated, skipped and unsupported declarations."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from lxml import etree

from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageSource,
    read_package,
)
from .finding import Finding
from .package import LoadedPackage
from .comments import (
    DOCUMENT,
    FOOTNOTES_TYPE,
    SPREADSHEET_DOCUMENTS,
    STRICT,
    STRICT_DOCUMENT,
    check_comment_root,
    check_footnote_root,
    check_main_document_root,
    comment_part,
    comment_tree,
    footnote_part,
    footnote_part_tree,
    footnote_tree,
    main_document,
    main_part,
    related_part,
    story_parts,
)
from .content_types import related as related_content_types
from .revision_growth import inventory as pending_inventory, assess as assess_insertion_growth
from .literal_entities import surfaces as entity_surfaces
from .fidelity import (
    assess_note_revisions, assess_revision_text_views, note_revision_inventory,
    revision_text_views, story_reference_count,
)
from .fonts import resolve_face
from .paths import DECK_SUFFIXES
from .pptx_layout import Deck, layout_shape, read_deck
from .xmlutil import alternative_branch, fromstring as parse_xml, split_fallback


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ENDNOTE_PARTS = {"word/endnotes.xml"}


class CoverageStatus(str, Enum):
    CHECKED = "checked"
    NOT_PRESENT = "not-present"
    ESTIMATED = "estimated"
    SKIPPED = "skipped"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class CoverageItem:
    id: str
    status: CoverageStatus
    reason: str
    count: int | None = None

    def as_dict(self) -> dict[str, object]:
        out: dict[str, object] = {
            "id": self.id,
            "status": self.status.value,
            "reason": self.reason,
        }
        if self.count is not None:
            out["count"] = self.count
        return out


@dataclass(frozen=True)
class CoverageReport:
    items: tuple[CoverageItem, ...]

    def summary(self) -> dict[str, int]:
        counts = Counter(item.status.value for item in self.items)
        return {status.value: counts[status.value] for status in CoverageStatus}

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "summary": self.summary(),
            "items": [item.as_dict() for item in self.items],
        }


def _item(identifier: str, status: CoverageStatus, reason: str,
          count: int | None = None) -> CoverageItem:
    return CoverageItem(identifier, status, reason, count)


#: Coverage items each check function evaluates. The inventory below counts
#: what is present, not what a check got through, so a check that raised
#: (`INT001`) would otherwise leave its surface reported as `checked`.
CHECK_SURFACES: dict[str, tuple[str, ...]] = {
    "check_content_types": ("package.content-types", "pptx.package-integrity"),
    "check_related_content_types": ("package.related-content-types",),
    "check_relationships": ("package.relationships", "pptx.package-integrity"),
    "check_styles": ("docx.styles",),
    "check_numbering": ("docx.numbering",),
    "check_footnotes": ("docx.footnotes",),
    "check_comments": ("docx.comments",),
    "check_revisions": ("docx.revisions",),
    "check_tables": ("docx.tables",),
    "check_sdt": ("docx.content-controls",),
    "check_whitespace": ("docx.text-whitespace",),
    "check_literal_entities": ("docx.literal-entities",),
    "check_measurable": ("pptx.font-metrics", "pptx.text-overflow"),
    "check_text_overflow": ("pptx.text-overflow",),
    "check_offcanvas": ("pptx.off-slide-geometry",),
    "check_overlap": ("pptx.text-shape-overlap",),
    "check_font_availability": ("pptx.font-metrics",),
}


def _report(items: list[CoverageItem],
            findings: list[Finding]) -> CoverageReport:
    """Mark the surfaces of checks that raised as skipped."""
    failed: dict[str, str] = {}
    for finding in findings:
        if finding.code == "INT001":
            for identifier in CHECK_SURFACES.get(finding.extra.get("check", ""), ()):
                failed.setdefault(identifier, f"{finding.message} (INT001)")
    return CoverageReport(tuple(
        _item(item.id, CoverageStatus.SKIPPED, failed[item.id], item.count)
        if item.id in failed else item
        for item in items
    ))


def _unreadable(reason: str) -> CoverageReport:
    return CoverageReport((
        _item(
            "package.read", CoverageStatus.SKIPPED,
            f"coverage inventory could not read the package: {reason}",
        ),
    ))


def _element_surface(root, tag: str, identifier: str, singular: str,
                     plural: str | None = None, *, gap: str) -> CoverageItem:
    if root is None:
        return _item(identifier, CoverageStatus.SKIPPED, gap)
    count = len(list(root.iter(W + tag)))
    if not count:
        return _item(identifier, CoverageStatus.NOT_PRESENT,
                     f"no {plural or singular + 's'} were present", 0)
    label = singular if count == 1 else (plural or singular + "s")
    return _item(identifier, CoverageStatus.CHECKED,
                 f"evaluated {count} {label}", count)


def _combined_surface(stories, supporting, tag: str, supporting_tag: str,
                      identifier: str, label: str, *, gap: str) -> CoverageItem:
    """Describe checks that consider both references and definitions."""
    if stories is None:
        return _item(identifier, CoverageStatus.SKIPPED, gap)
    references = sum(1 for root in stories for node in root.iter(W + tag)
                     if not alternative_branch(node))
    definitions = (
        len(supporting.findall(W + supporting_tag))
        if supporting is not None else 0
    )
    count = references + definitions
    if not count:
        return _item(
            identifier, CoverageStatus.NOT_PRESENT,
            f"no {label} references or definitions were present", 0,
        )
    return _item(
        identifier, CoverageStatus.CHECKED,
        f"evaluated {references} reference(s) and {definitions} definition(s)",
        count,
    )


def docx_coverage(path: PackageSource | LoadedPackage, findings: list[Finding], *,
                  source: PackageSource | LoadedPackage | None = None,
                  limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
                  ) -> CoverageReport:
    """Inventory the DOCX surfaces reached by the current implementation."""
    pkg: LoadedPackage | None = None
    if isinstance(path, LoadedPackage):
        pkg = path
        names = list(pkg.names)
        name_set = set(names)
        parts = pkg.parts
        trees = pkg.trees
        failed_xml = list(pkg.xml_errors)
        main = pkg.main
        stories = list(pkg.stories)
        story_set = set(stories)
        xml_names = [name for name in parts
                     if name.endswith((".xml", ".rels")) or name in story_set]
    else:
        try:
            parts = read_package(path, limits)
        except Exception as e:
            return _unreadable(str(e))

        names = list(parts)
        name_set = set(names)
        trees = {}
        failed_xml = []
        main = main_part(parts)
        stories = story_parts(parts, main)
        xml_names = [name for name in parts
                     if name.endswith((".xml", ".rels")) or name in stories]
        for name in xml_names:
            try:
                trees[name] = parse_xml(parts[name])
            except Exception:
                failed_xml.append(name)

    items: list[CoverageItem] = [
        _item(
            "package.read", CoverageStatus.CHECKED,
            f"archive budgets passed and {len(names)} members were loaded",
            len(names),
        ),
        _item(
            "package.xml",
            CoverageStatus.SKIPPED if failed_xml else CoverageStatus.CHECKED,
            (f"{len(failed_xml)} of {len(xml_names)} XML parts could not be "
             "safely parsed" if failed_xml else
             f"safely parsed {len(xml_names)} XML parts"),
            len(xml_names),
        ),
    ]

    content_types = trees.get("[Content_Types].xml")
    items.append(_item(
        "package.content-types",
        CoverageStatus.CHECKED if content_types is not None
        else CoverageStatus.SKIPPED,
        "content-type coverage was evaluated" if content_types is not None
        else "[Content_Types].xml was missing or could not be parsed",
    ))

    rel_names = [name for name in parts if name.endswith(".rels")]
    bad_rels = [name for name in rel_names if name not in trees]
    root_rels = trees.get("_rels/.rels")
    relationships_ok = root_rels is not None and not bad_rels
    items.append(_item(
        "package.relationships",
        CoverageStatus.CHECKED if relationships_ok else CoverageStatus.SKIPPED,
        (f"evaluated {len(rel_names)} relationship parts" if relationships_ok
         else "the root or another relationship part was missing or malformed"),
        len(rel_names),
    ))

    related = related_content_types(parts, trees, main, names=name_set)
    items.append(_item(
        "package.related-content-types",
        CoverageStatus.SKIPPED if related.skipped else
        CoverageStatus.UNSUPPORTED if related.unsupported else
        CoverageStatus.CHECKED if related.pairs else CoverageStatus.NOT_PRESENT,
        related.skipped or related.unsupported or (
            f"compared {len(related.pairs)} parts the main document relates with "
            "the content type their relationship type requires" if related.pairs
            else "the main document relates no part whose type PKG010 reads"),
        len(related.pairs),
    ))

    document = trees.get(main)
    strict = document is not None and document.tag == STRICT_DOCUMENT
    gap = f"{main} was missing or could not be safely parsed"
    if strict:
        document = None
        gap = f"{main}: {STRICT}"
    elif document is not None and document.tag in SPREADSHEET_DOCUMENTS:
        document = None
        gap = (f"{main} is a SpreadsheetML workbook; spreadsheet checks "
               "(.xlsx/.xlsm) are not supported")
    elif document is not None and document.tag != DOCUMENT:
        document = None
        gap = (f"{main} is the main document part but is not a "
               "WordprocessingML document")
    style_tree = trees.get("word/styles.xml")
    style_refs = sum(
        len(list(document.iter(W + tag))) for tag in ("pStyle", "rStyle", "tblStyle")
    ) if document is not None else 0
    style_defs = (
        len(list(style_tree.iter(W + "style"))) if style_tree is not None else 0
    )
    if document is None:
        styles = _item("docx.styles", CoverageStatus.SKIPPED, gap)
    elif style_tree is None and "word/styles.xml" in parts:
        styles = _item(
            "docx.styles", CoverageStatus.SKIPPED,
            "word/styles.xml could not be safely parsed; style references "
            "and definitions were not evaluated",
            style_refs,
        )
    elif not style_refs and not style_defs:
        styles = _item("docx.styles", CoverageStatus.NOT_PRESENT,
                       "no style references or definitions were present", 0)
    elif style_tree is None:
        styles = _item(
            "docx.styles", CoverageStatus.CHECKED,
            f"evaluated {style_refs} reference(s) against no definitions: "
            "styles.xml is missing",
            style_refs,
        )
    else:
        styles = _item(
            "docx.styles", CoverageStatus.CHECKED,
            f"evaluated {style_refs} reference(s) and {style_defs} definition(s)",
            style_refs + style_defs,
        )
    items.append(styles)

    try:
        comments = comment_part(parts, names=name_set, main=main)
        if comments is not None:
            cm_cached = trees.get(comments)
            comments_tree = (
                check_comment_root(cm_cached, comments)
                if cm_cached is not None else comment_tree(parts, comments)
            )
        else:
            comments_tree = None
        unread = [part for part in stories[1:] if part not in trees]
        if document is not None and unread:
            comments_surface = _item(
                "docx.comments", CoverageStatus.SKIPPED,
                f"{unread[0]} could not be safely parsed; comment anchors in "
                "it were not evaluated",
            )
        else:
            comments_surface = _combined_surface(
                None if document is None
                else [document, *(trees[part] for part in stories[1:])],
                comments_tree, "commentReference", "comment", "docx.comments",
                "comment", gap=gap,
            )
    except (ValueError, etree.XMLSyntaxError) as e:
        comments_surface = _item(
            "docx.comments", CoverageStatus.SKIPPED,
            f"comments could not be resolved or parsed: {e}",
        )

    if document is None:
        footnotes_surface = _item("docx.footnotes", CoverageStatus.SKIPPED, gap)
    else:
        try:
            footnotes = related_part(parts, FOOTNOTES_TYPE, names=name_set, main=main)
            footnotes_surface = _combined_surface(
                [document], footnote_tree(trees, footnotes), "footnoteReference",
                "footnote", "docx.footnotes", "footnote", gap=gap,
            )
        except (ValueError, etree.XMLSyntaxError) as e:
            footnotes_surface = _item("docx.footnotes", CoverageStatus.SKIPPED,
                                      f"footnotes could not be resolved or parsed: {e}")

    items.extend((
        _element_surface(document, "numPr", "docx.numbering",
                         "numbered-list property", "numbered-list properties",
                         gap=gap),
        footnotes_surface,
        comments_surface,
    ))

    if document is None:
        revisions = _item("docx.revisions", CoverageStatus.SKIPPED, gap)
    else:
        revision_count = sum(
            len(list(document.iter(W + tag)))
            for tag in ("ins", "del", "moveFrom", "moveTo")
        )
        revisions = _item(
            "docx.revisions",
            CoverageStatus.CHECKED if revision_count else CoverageStatus.NOT_PRESENT,
            (f"evaluated {revision_count} tracked revisions" if revision_count
             else "no tracked insertions or deletions were present"),
            revision_count,
        )
    items.append(revisions)
    items.extend((
        _element_surface(document, "tbl", "docx.tables", "table", gap=gap),
        _element_surface(document, "sdt", "docx.content-controls",
                         "content control", gap=gap),
        _element_surface(document, "t", "docx.text-whitespace", "text run",
                         gap=gap),
    ))
    entity_count = sum(1 for _ in entity_surfaces(parts, trees, main, names=name_set))
    entity_parts = set(stories) | {'word/numbering.xml'}
    entity_failed = sorted(entity_parts.intersection(name_set).difference(trees))
    items.append(_item(
        'docx.literal-entities',
        CoverageStatus.SKIPPED if document is None or entity_failed else (
            CoverageStatus.CHECKED if entity_count else CoverageStatus.NOT_PRESENT),
        (gap if document is None else
         f'{entity_failed[0]} could not be parsed for literal entity spellings'
         if entity_failed else
         f'evaluated {entity_count} Word text/numbering values for literal numeric '
         'punctuation/symbol spellings; deliberate examples and split-node '
         'spellings cannot be classified'),
        entity_count,
    ))

    story_names = [
        name for name in parts
        if re.match(r"word/(?:header|footer)[^/]*\.xml$", name)
    ]
    items.append(_item(
        "docx.header-footer-semantics",
        CoverageStatus.UNSUPPORTED if story_names else CoverageStatus.NOT_PRESENT,
        ("header/footer XML and relationships were checked, but their Word "
         "semantics and layout were not" if story_names else
         "no header or footer parts were present"),
        len(story_names),
    ))

    media = [
        name for name in names
        if name.startswith(("word/media/", "word/embeddings/"))
    ]
    items.append(_item(
        "docx.media-content",
        CoverageStatus.UNSUPPORTED if media else CoverageStatus.NOT_PRESENT,
        ("relationships to media were checked, but media bytes and rendering "
         "were not" if media else "no Word media or embedded-object parts were present"),
        len(media),
    ))

    items.append(_item(
        "docx.strict-wordprocessingml",
        CoverageStatus.UNSUPPORTED if strict else CoverageStatus.NOT_PRESENT,
        ("Strict WordprocessingML namespaces are outside the current rules"
         if strict else "Strict WordprocessingML was not encountered"),
        1 if strict else 0,
    ))

    source_pkg = source if isinstance(source, LoadedPackage) else None
    comparison_failure = next((f for f in findings if f.code == "FID000"), None)
    if source is None:
        fidelity_status = CoverageStatus.SKIPPED
        fidelity_reason = "source comparison was not requested"
        source_parts: dict[str, bytes] = {}
    elif comparison_failure is not None:
        fidelity_status = CoverageStatus.SKIPPED
        fidelity_reason = comparison_failure.message
        source_parts = {}
    else:
        fidelity_status = CoverageStatus.CHECKED
        fidelity_reason = "source and edited main-story fidelity was compared"
        if isinstance(source, LoadedPackage):
            source_parts = source.parts
            source_names: set[str] = set(source.names)
        else:
            try:
                source_parts = read_package(source, limits)
            except Exception:
                source_parts = {}
            source_names = set(source_parts)

    items.append(_item(
        "docx.fidelity.main-story", fidelity_status, fidelity_reason,
    ))
    edited_primary: etree._Element | None = None
    edited_fallback: etree._Element | None = None
    source_primary: etree._Element | None = None
    source_fallback: etree._Element | None = None
    doc_split_error: Exception | None = None
    if fidelity_status is CoverageStatus.CHECKED:
        try:
            if document is None:
                raise ValueError('edited main document could not be parsed')
            if pkg is not None:
                edited_primary, edited_fallback = pkg.split_tree(main)
            else:
                edited_primary, edited_fallback = split_fallback(document)
            if source_pkg is not None:
                smain = source_pkg.main
                if smain in source_pkg.xml_errors:
                    parse_xml(source_parts[smain])
                raw_src = source_pkg.trees.get(smain)
                if raw_src is None:
                    source_primary, source_fallback = split_fallback(
                        main_document(source_parts, smain))
                else:
                    check_main_document_root(raw_src, smain)
                    source_primary, source_fallback = source_pkg.split_tree(smain)
            else:
                source_primary, source_fallback = split_fallback(
                    main_document(source_parts, main_part(source_parts)))
        except (KeyError, ValueError, etree.XMLSyntaxError) as e:
            doc_split_error = e

    if fidelity_status is CoverageStatus.CHECKED:
        try:
            if doc_split_error is not None:
                raise doc_split_error
            text_result = assess_revision_text_views(
                revision_text_views(source_primary, source_fallback),
                revision_text_views(edited_primary, edited_fallback),
            )
            if not text_result.source_count:
                text_status = CoverageStatus.NOT_PRESENT
                text_reason = 'no source insertion/deletion text to compare'
            elif text_result.skipped:
                text_status = (CoverageStatus.ESTIMATED if text_result.compared
                               else CoverageStatus.SKIPPED)
                text_reason = (f'compared {text_result.compared} source revision '
                               'payload(s); ' + '; '.join(text_result.skipped))
            else:
                text_status = CoverageStatus.CHECKED
                text_reason = (f'compared {text_result.compared} source revision '
                               'payload(s) as literal text; identity, metadata, '
                               'order and formatting are not checked')
            text_surface = _item('docx.fidelity.revision-text', text_status,
                                 text_reason, text_result.compared)
        except (KeyError, ValueError, etree.XMLSyntaxError) as e:
            text_surface = _item('docx.fidelity.revision-text', CoverageStatus.SKIPPED,
                                 f'revision text comparison unavailable: {e}')
    else:
        text_surface = _item('docx.fidelity.revision-text', fidelity_status, fidelity_reason)
    items.append(text_surface)
    if fidelity_status is CoverageStatus.CHECKED:
        try:
            if doc_split_error is not None:
                raise doc_split_error
            growth = assess_insertion_growth(
                pending_inventory(source_primary), pending_inventory(edited_primary),
            )
            if not growth.source_count:
                growth_status = CoverageStatus.NOT_PRESENT
                growth_reason = 'no source main-story insertions to compare'
            elif growth.skipped:
                growth_status = (CoverageStatus.ESTIMATED if growth.compared
                                 else CoverageStatus.SKIPPED)
                growth_reason = (f'assessed {growth.compared} source insertion(s); '
                                 + '; '.join(dict.fromkeys(growth.skipped)))
            else:
                growth_status = CoverageStatus.CHECKED
                growth_reason = (f'assessed {growth.compared} source insertion(s) '
                                 'for preserved text plus surplus under old '
                                 'author/date contexts; identity and edit intent '
                                 'are not established')
            growth_surface = _item('docx.fidelity.insertion-attribution', growth_status,
                                   growth_reason, growth.compared)
        except (KeyError, ValueError, etree.XMLSyntaxError) as e:
            growth_surface = _item('docx.fidelity.insertion-attribution', CoverageStatus.SKIPPED,
                                   f'insertion attribution comparison unavailable: {e}')
    else:
        growth_surface = _item('docx.fidelity.insertion-attribution', fidelity_status, fidelity_reason)
    items.append(growth_surface)
    if fidelity_status is CoverageStatus.CHECKED:
        try:
            if not source_parts:
                raise ValueError('source package unavailable for note revision coverage')
            if doc_split_error is not None:
                raise doc_split_error
            src_main = (
                source_pkg.main
                if source_pkg is not None
                else main_part(source_parts, names=source_names)
            )
            src_footnotes = footnote_part(source_parts, names=source_names, main=src_main)
            if (
                src_footnotes is None
                and source_primary is not None
                and next(source_primary.iter(W + 'footnoteReference'), None) is not None
            ):
                raise ValueError('document has footnote references but no footnotes relationship')
            ed_footnotes = footnote_part(parts, names=name_set, main=main)
            if (
                ed_footnotes is None
                and edited_primary is not None
                and next(edited_primary.iter(W + 'footnoteReference'), None) is not None
            ):
                raise ValueError('document has footnote references but no footnotes relationship')
            note_result = assess_note_revisions(
                note_revision_inventory(
                    source_parts,
                    trees=source_pkg.trees if source_pkg is not None else None,
                    footnotes=src_footnotes,
                ),
                note_revision_inventory(parts, trees=trees, footnotes=ed_footnotes),
            )
            if not note_result.source_count:
                note_status = CoverageStatus.NOT_PRESENT
                note_reason = 'no source note insertion/deletion presence to compare'
            elif note_result.skipped:
                note_status = (CoverageStatus.ESTIMATED if note_result.compared
                               else CoverageStatus.SKIPPED)
                note_reason = (f'compared {note_result.compared} source note/kind '
                               'record(s); ' + '; '.join(note_result.skipped))
            else:
                note_status = CoverageStatus.CHECKED
                note_reason = (f'compared {note_result.compared} source note/kind '
                               'record(s) by revision presence in equal text groups; '
                               'partial removal, identity and metadata are not checked')
            note_surface = _item('docx.fidelity.note-revisions', note_status,
                                 note_reason, note_result.compared)
        except (KeyError, ValueError, etree.XMLSyntaxError) as e:
            note_surface = _item('docx.fidelity.note-revisions', CoverageStatus.SKIPPED,
                                 f'note revision comparison unavailable: {e}')
    else:
        note_surface = _item('docx.fidelity.note-revisions', fidelity_status, fidelity_reason)
    items.append(note_surface)
    if fidelity_status is CoverageStatus.CHECKED:
        note_parts = ENDNOTE_PARTS.intersection(parts).union(
            ENDNOTE_PARTS.intersection(source_parts)
        )
        try:
            if doc_split_error is not None:
                raise doc_split_error
            src_main = (
                source_pkg.main
                if source_pkg is not None
                else main_part(source_parts, names=source_names)
            )
            for package, pkg_names, pkg_trees, pkg_main, pkg_primary in (
                (parts, name_set, trees, main, edited_primary),
                (
                    source_parts,
                    source_names,
                    source_pkg.trees if source_pkg is not None else None,
                    src_main,
                    source_primary,
                ),
            ):
                comments = comment_part(package, names=pkg_names, main=pkg_main)
                if (
                    comments is None
                    and pkg_primary is not None
                    and next(pkg_primary.iter(W + "commentReference"), None) is not None
                ):
                    raise ValueError("document has comment references but no comments relationship")
                if comments is not None:
                    cm_cached = pkg_trees.get(comments) if pkg_trees is not None else None
                    if cm_cached is not None:
                        check_comment_root(cm_cached, comments)
                    else:
                        comment_tree(package, comments)
                    note_parts.add(comments)
                footnotes = footnote_part(package, names=pkg_names, main=pkg_main)
                if (
                    footnotes is None
                    and pkg_primary is not None
                    and next(pkg_primary.iter(W + "footnoteReference"), None) is not None
                ):
                    raise ValueError("document has footnote references but no footnotes relationship")
                if footnotes is not None:
                    fn_cached = pkg_trees.get(footnotes) if pkg_trees is not None else None
                    if fn_cached is not None:
                        check_footnote_root(fn_cached, footnotes)
                    else:
                        footnote_part_tree(package, footnotes)
                    note_parts.add(footnotes)
            items.append(_item(
                "docx.fidelity.note-bodies",
                CoverageStatus.CHECKED if note_parts else CoverageStatus.NOT_PRESENT,
                ("comment, footnote and endnote bodies were compared as multisets"
                 if note_parts else "neither file contained note-body parts"),
                len(note_parts),
            ))
        except (KeyError, ValueError, etree.XMLSyntaxError) as e:
            items.append(_item("docx.fidelity.note-bodies", CoverageStatus.SKIPPED,
                               f"note bodies could not be resolved or parsed: {e}"))
        try:
            story_count = (
                story_reference_count(parts, pkg=pkg)
                + story_reference_count(source_parts, pkg=source_pkg)
            )
        except Exception:
            story_count = 0
        items.append(_item(
            "docx.fidelity.headers-footers",
            CoverageStatus.CHECKED if story_count else CoverageStatus.NOT_PRESENT,
            ("effective first/even/default header and footer story text and "
             "tracked constructs were compared" if story_count else
             "neither file referenced a header or footer story"),
            story_count,
        ))
    else:
        items.extend((
            _item("docx.fidelity.note-bodies", fidelity_status, fidelity_reason),
            _item("docx.fidelity.headers-footers", fidelity_status, fidelity_reason),
        ))

    return _report(items, findings)


def _font_coverage(deck: Deck, findings: list[Finding]) -> CoverageItem:
    eligible = [
        shape for shape in deck.shapes
        if shape.has_text and not shape.vertical_text
    ]
    if not eligible:
        return _item(
            "pptx.font-metrics", CoverageStatus.NOT_PRESENT,
            "no supported text runs required font metrics", 0,
        )
    unavailable = [finding for finding in findings if finding.code == "PPT000"]
    if unavailable:
        return _item(
            "pptx.font-metrics", CoverageStatus.SKIPPED,
            unavailable[0].message, len(unavailable),
        )

    requests = {
        (run.font, run.bold, run.italic)
        for shape in eligible for para in shape.paragraphs for run in para.runs
        if run.text.strip()
    }
    matches: Counter[str] = Counter()
    try:
        for family, bold, italic in requests:
            matches[resolve_face(family, bold, italic).match] += 1
    except Exception as e:
        return _item(
            "pptx.font-metrics", CoverageStatus.SKIPPED,
            f"font metrics could not be resolved: {e}",
        )
    if not matches:
        return _item(
            "pptx.font-metrics", CoverageStatus.NOT_PRESENT,
            "no ordinary text runs required font metrics", 0,
        )
    detail = ", ".join(f"{key}={value}" for key, value in sorted(matches.items()))
    if any(key != "exact" for key in matches):
        return _item(
            "pptx.font-metrics", CoverageStatus.ESTIMATED,
            f"font substitution reduced confidence ({detail})", sum(matches.values()),
        )
    return _item(
        "pptx.font-metrics", CoverageStatus.CHECKED,
        f"all requested font faces were exact ({detail})", sum(matches.values()),
    )


def _feature(deck: Deck, key: str, identifier: str, label: str) -> CoverageItem:
    count = deck.features.get(key, 0)
    return _item(
        identifier,
        CoverageStatus.UNSUPPORTED if count else CoverageStatus.NOT_PRESENT,
        (f"{count} {label} were encountered but are outside the layout model"
         if count else f"no {label} were present"),
        count,
    )


def pptx_coverage(path: PackageSource | LoadedPackage, findings: list[Finding], *,
                  source: PackageSource | LoadedPackage | None = None,
                  limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
                  ) -> CoverageReport:
    """Inventory supported and recognised-unsupported PPTX surfaces."""
    try:
        deck = read_deck(path, limits=limits)
    except Exception as e:
        return _unreadable(str(e))

    features = deck.features
    items: list[CoverageItem] = [
        _item(
            "package.read", CoverageStatus.CHECKED,
            f"archive budgets passed and {features.get('entries', 0)} members were loaded",
            features.get("entries", 0),
        ),
        _item(
            "pptx.package-integrity", CoverageStatus.CHECKED,
            "XML well-formedness, content types and relationships of every member "
            "were checked; relationship-type content types (PKG010) and unused "
            "relationships (REL003) are Word rules and were not",
            features.get("entries", 0),
        ),
    ]

    order_count = features.get("presentation_order_entries", 0)
    items.append(_item(
        "pptx.slide-order",
        CoverageStatus.CHECKED if order_count else CoverageStatus.NOT_PRESENT,
        (f"resolved {order_count} slides through presentation.xml sldIdLst in "
         "presentation order, including hidden slides; unlisted parts were excluded"
         if order_count else "the main presentation slide list is absent or empty"),
        order_count,
    ))

    font_item = _font_coverage(deck, findings)
    items.append(font_item)
    grow_count = sum(
        1 for shape in deck.shapes
        if shape.has_text and shape.autofit == "spAutoFit"
    )
    eligible_text = [
        shape for shape in deck.shapes
        if shape.has_text and not shape.vertical_text
        and shape.autofit != "spAutoFit"
    ]
    unread = features.get("unread_text_shapes", 0)
    vertical = features.get("vertical_text_shapes", 0)
    if vertical and not eligible_text and not unread:
        overflow_status = CoverageStatus.UNSUPPORTED
        overflow_reason = (
            f"{vertical} vertical-text shapes were outside the layout model"
        )
    elif not eligible_text and not unread:
        overflow_status = (CoverageStatus.SKIPPED if grow_count
                           else CoverageStatus.NOT_PRESENT)
        overflow_reason = ("no plain text shapes were eligible for an overflow verdict"
                           if grow_count else "no supported plain text shapes were present")
    elif unread:
        overflow_status = CoverageStatus.SKIPPED
        overflow_reason = f"{unread} text shapes had no usable geometry"
    else:
        overflow_status = font_item.status
        overflow_reason = (
            "text overflow was evaluated with the reported font confidence"
            if font_item.status in (CoverageStatus.CHECKED, CoverageStatus.ESTIMATED)
            else font_item.reason
        )
        if overflow_status is CoverageStatus.CHECKED:
            try:
                approximate = sum(
                    1 for shape in eligible_text
                    if (result := layout_shape(shape)) is not None and not result.confident
                )
            except Exception:
                overflow_status = CoverageStatus.SKIPPED
                overflow_reason = "text layout confidence could not be evaluated"
            else:
                if approximate:
                    overflow_status = CoverageStatus.ESTIMATED
                    overflow_reason = (
                        f"{approximate} shape(s) had approximate font metrics or "
                        "unmodelled/borderline character wrapping"
                    )
    if grow_count:
        overflow_reason += (
            f"; {grow_count} spAutoFit grow-shape(s) excluded; "
            "see pptx.autofit-grow-shape"
        )
    items.append(_item(
        "pptx.text-overflow", overflow_status, overflow_reason,
        len(eligible_text),
    ))
    items.append(_item(
        "pptx.autofit-grow-shape",
        CoverageStatus.SKIPPED if grow_count else CoverageStatus.NOT_PRESENT,
        (f"{grow_count} text shape(s) request spAutoFit; their text overflow was "
         "not checked because grow-to-fit behaviour is outside the layout model; "
         "fit cannot be inferred from this setting" if grow_count else
         "no parsed text shapes requested spAutoFit grow-to-fit"),
        grow_count,
    ))

    items.append(_item(
        "pptx.off-slide-geometry",
        CoverageStatus.CHECKED if deck.shapes else CoverageStatus.NOT_PRESENT,
        (f"evaluated {len(deck.shapes)} ungrouped shape rectangles" if deck.shapes
         else "no supported shape rectangles were present"),
        len(deck.shapes),
    ))
    overlap_shapes = [
        shape for shape in deck.shapes
        if shape.has_text and not shape.rotation
    ]
    items.append(_item(
        "pptx.text-shape-overlap",
        CoverageStatus.CHECKED if len(overlap_shapes) >= 2
        else CoverageStatus.NOT_PRESENT,
        (f"evaluated {len(overlap_shapes)} unrotated text shapes"
         if len(overlap_shapes) >= 2 else
         "fewer than two supported unrotated text shapes were present"),
        len(overlap_shapes),
    ))

    items.extend((
        _feature(deck, "grouped_shapes", "pptx.grouped-shapes", "shape groups"),
        _feature(deck, "tables", "pptx.tables", "PowerPoint tables"),
        _feature(deck, "smartart", "pptx.smartart", "SmartArt graphics"),
        _feature(deck, "charts", "pptx.charts", "charts"),
        _feature(deck, "fields", "pptx.fields", "DrawingML fields"),
        _feature(deck, "rotated_shapes", "pptx.rotated-bounds", "rotated shapes"),
        _feature(deck, "vertical_text_shapes", "pptx.vertical-text",
                 "vertical-text shapes"),
        _feature(deck, "master_layout_text_shapes", "pptx.master-layout-objects",
                 "text objects defined only on masters or layouts"),
    ))

    items.append(_item(
        "pptx.fidelity.source",
        CoverageStatus.UNSUPPORTED if source is not None else CoverageStatus.SKIPPED,
        ("PPTX source comparison is not implemented" if source is not None
         else "source comparison was not requested"),
    ))
    return _report(items, findings)


def coverage_for(path: PackageSource | LoadedPackage, findings: list[Finding], *,
                 source: PackageSource | LoadedPackage | None = None,
                 limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
                 ) -> CoverageReport:
    if isinstance(path, LoadedPackage):
        if path.is_deck:
            return pptx_coverage(path, findings, source=source, limits=limits)
        return docx_coverage(path, findings, source=source, limits=limits)
    if isinstance(path, (str, Path)):
        suffix = Path(path).suffix.lower()
        if suffix in DECK_SUFFIXES:
            return pptx_coverage(path, findings, source=source, limits=limits)
        return docx_coverage(path, findings, source=source, limits=limits)
    try:
        pkg = LoadedPackage.open(path, limits=limits)
    except Exception as e:
        return _unreadable(str(e))
    if pkg.is_deck:
        return pptx_coverage(pkg, findings, source=source, limits=limits)
    return docx_coverage(pkg, findings, source=source, limits=limits)
