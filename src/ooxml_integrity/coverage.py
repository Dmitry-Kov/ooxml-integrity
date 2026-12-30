"""Per-file checked, absent, estimated, skipped and unsupported declarations."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum

from lxml import etree

from . import list_markers
from .archive import (
    DEFAULT_ARCHIVE_LIMITS,
    ArchiveLimits,
    PackageSource,
    read_package,
)
from .finding import Finding
from .package import MACRO_DECK_REFUSAL, LoadedPackage, check_route
from .comments import (
    DOCUMENT,
    SPREADSHEET_DOCUMENTS,
    STRICT,
    STRICT_DOCUMENT,
    check_comment_root,
    check_endnote_root,
    check_footnote_root,
    check_main_document_root,
    comment_part,
    comment_tree,
    endnote_part,
    endnote_part_tree,
    endnote_tree,
    footnote_part,
    footnote_part_tree,
    footnote_tree,
    main_document,
    main_part,
    numbering_part,
    styles_part,
)
from .content_types import related as related_content_types
from .revision_growth import inventory as pending_inventory, assess as assess_insertion_growth
from .inspector import ReadFailure, numbering_references
from .literal_entities import surfaces as entity_surfaces
from .revision_integrity import REVISION_TAGS, RevisionStories, move_nodes, revision_stories
from .fidelity import (
    NoteRevisionComparison, _RevisionCounts, _RevisionCoverage,
    assess_note_revisions, assess_revision_text_views, note_parts_for_comparison,
    note_revision_inventory, revision_text_views, story_reference_count,
)
from .fonts import resolve_face
from .pptx_checks import _DeckCheck
from .pptx_layout import Deck, layout_shape, read_deck
from .xmlutil import alternative_branch, fromstring as parse_xml, split_fallback


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_STORY_REVISIONS = {
    "footnotes": "docx.footnote-revisions",
    "endnotes": "docx.endnote-revisions",
    "header": "docx.header-revisions",
    "footer": "docx.footer-revisions",
}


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
    "check_endnotes": ("docx.endnotes",),
    "check_comments": ("docx.comments",),
    "check_revisions": ("docx.revisions", *_STORY_REVISIONS.values()),
    "check_moves": ("docx.move-ranges",),
    "check_deleted_whitespace": ("docx.deleted-whitespace",),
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
    try:
        pkg = LoadedPackage.open(path, limits=limits)
    except Exception as e:
        return _unreadable(str(e))
    return _docx_coverage(pkg, findings, source, limits)


def _docx_coverage(pkg: LoadedPackage, findings: list[Finding],
                   source: PackageSource | LoadedPackage | None, limits: ArchiveLimits,
                   comparison: _RevisionCoverage | None = None) -> CoverageReport:
    if check_route(pkg) == "macro-deck":
        return _macro_deck_coverage(pkg, findings)
    names = pkg.names
    name_set = set(names)
    parts = pkg.parts
    trees = pkg.trees
    failed_xml = pkg.xml_errors
    main = pkg.main
    stories = pkg.stories
    xml_names = [name for name in parts
                 if name in trees or name in failed_xml]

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
    style_part = None
    style_error = ""
    try:
        style_part = styles_part(parts, names=name_set, main=main)
    except (ValueError, etree.XMLSyntaxError) as e:
        style_error = str(e)
    style_tree = trees.get(style_part) if style_part is not None else None
    style_refs = sum(
        len(list(document.iter(W + tag))) for tag in ("pStyle", "rStyle", "tblStyle")
    ) if document is not None else 0
    style_defs = (
        len(list(style_tree.iter(W + "style")))
        if style_tree is not None and style_tree.tag == W + "styles" else 0
    )
    if document is None:
        styles = _item("docx.styles", CoverageStatus.SKIPPED, gap)
    elif style_error:
        styles = _item(
            "docx.styles", CoverageStatus.SKIPPED,
            f"styles could not be resolved: {style_error}",
            style_refs,
        )
    elif style_tree is None and style_part is not None:
        styles = _item(
            "docx.styles", CoverageStatus.SKIPPED,
            f"{style_part} could not be safely parsed; style references "
            "and definitions were not evaluated",
            style_refs,
        )
    elif style_tree is not None and style_tree.tag != W + "styles":
        styles = _item(
            "docx.styles", CoverageStatus.SKIPPED,
            f"{style_part} is related as styles but has the wrong root "
            f"{style_tree.tag!r}; style references and definitions were not "
            "evaluated",
            style_refs,
        )
    elif not style_refs and not style_defs:
        styles = _item("docx.styles", CoverageStatus.NOT_PRESENT,
                       "no style references or definitions were present", 0)
    elif style_tree is None:
        detail = ("styles.xml is missing" if "word/styles.xml" not in parts else
                  "no styles relationship reaches word/styles.xml")
        styles = _item(
            "docx.styles", CoverageStatus.CHECKED,
            f"evaluated {style_refs} reference(s) against no definitions: "
            f"{detail}",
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

    number_part = None
    number_error = ""
    try:
        number_part = numbering_part(parts, names=name_set, main=main)
    except (ValueError, etree.XMLSyntaxError) as e:
        number_error = str(e)
    number_tree = trees.get(number_part) if number_part is not None else None
    number_refs = sum(1 for _ in numbering_references(document)) if document is not None else 0
    by_style, style_gap = 0, ""
    if document is not None and not number_error and (
            number_part is None or number_tree is not None and number_tree.tag == W + "numbering"):
        try:
            style_part = styles_part(parts, names=name_set, main=main)
            style_tree = trees.get(style_part) if style_part is not None else None
            if style_part is not None and (style_tree is None or style_tree.tag != W + "styles"):
                raise ValueError(f"{style_part} could not be read as styles")
            by_style = len(list_markers.lists_by_style(document, number_tree, style_tree))
        except (ValueError, etree.XMLSyntaxError) as e:
            style_gap = f"; lists that only a style names were not evaluated: {e}"
    named = f" and {by_style} list(s) that only a style names" if by_style else ""
    if document is None:
        numbering = _item("docx.numbering", CoverageStatus.SKIPPED, gap)
    elif number_error:
        numbering = _item(
            "docx.numbering", CoverageStatus.SKIPPED,
            f"numbering could not be resolved: {number_error}", number_refs,
        )
    elif number_tree is None and number_part is not None:
        numbering = _item(
            "docx.numbering", CoverageStatus.SKIPPED,
            f"{number_part} could not be safely parsed; numbering references "
            "and definitions were not evaluated",
            number_refs,
        )
    elif number_tree is not None and number_tree.tag != W + "numbering":
        numbering = _item(
            "docx.numbering", CoverageStatus.SKIPPED,
            f"{number_part} is related as numbering but has the wrong root "
            f"{number_tree.tag!r}; numbering references and definitions were "
            "not evaluated",
            number_refs,
        )
    elif not number_refs and not by_style:
        numbering = _item(
            "docx.numbering", CoverageStatus.SKIPPED if style_gap else CoverageStatus.NOT_PRESENT,
            ("no numbered-list properties were present" if next(document.iter(W + "numPr"), None) is None else
             "no numbered-list property names a list where Word reads it") + style_gap, 0,
        )
    elif number_tree is None:
        numbering = _item(
            "docx.numbering", CoverageStatus.CHECKED,
            f"evaluated {number_refs} reference(s){named} against no definitions: "
            f"no numbering part is related{style_gap}",
            number_refs + by_style,
        )
    else:
        numbering = _item(
            "docx.numbering", CoverageStatus.CHECKED,
            f"evaluated {number_refs} numbered-list properties{named}{style_gap}", number_refs + by_style,
        )
    items.append(numbering)
    for kind, resolve_part, read_tree in (
        ("footnote", footnote_part, footnote_tree),
        ("endnote", endnote_part, endnote_tree),
    ):
        identifier = f"docx.{kind}s"
        if document is None:
            items.append(_item(identifier, CoverageStatus.SKIPPED, gap))
            continue
        try:
            note_part = resolve_part(parts, names=name_set, main=main)
            items.append(_combined_surface(
                [document], read_tree(trees, note_part), kind + "Reference", kind,
                identifier, kind, gap=gap,
            ))
        except (ValueError, etree.XMLSyntaxError) as e:
            items.append(_item(identifier, CoverageStatus.SKIPPED,
                               f"{kind}s could not be resolved or parsed: {e}"))
    items.append(comments_surface)

    if document is None:
        revisions = _item("docx.revisions", CoverageStatus.SKIPPED, gap)
    else:
        revision_count = sum(1 for _ in document.iter(*REVISION_TAGS))
        revisions = _item(
            "docx.revisions",
            CoverageStatus.CHECKED if revision_count else CoverageStatus.NOT_PRESENT,
            (f"found {revision_count} revision element(s) across all branches. "
             "Revision IDs were checked in the primary view only." if revision_count
             else "no tracked insertions, deletions or moves were present"),
            revision_count,
        )
    items.append(revisions)
    # Keep the existing main-document count stable. Missing, unreadable
    # and inspected-but-empty related parts are different outcomes.
    related_stories = (revision_stories(main, trees, names)
                       if document is not None else RevisionStories())
    for kind, identifier in _STORY_REVISIONS.items():
        if document is None or kind in related_stories.gaps:
            reason = gap if document is None else related_stories.gaps[kind]
            items.append(_item(identifier, CoverageStatus.SKIPPED, reason))
            continue
        targets = [p for p, k in related_stories.parts.items() if k == kind]
        if not targets:
            items.append(_item(identifier, CoverageStatus.NOT_PRESENT,
                               f"no related {kind} part", 0))
            continue
        count = sum(1 for p in targets for _ in trees[p].iter(*REVISION_TAGS))
        items.append(_item(
            identifier, CoverageStatus.CHECKED,
            f"checked {len(targets)} {kind} part(s) for revision markup across all "
            "branches and revision IDs in the primary view of each part", count,
        ))
    items.extend((
        _element_surface(document, "tbl", "docx.tables", "table", gap=gap),
        _element_surface(document, "sdt", "docx.content-controls",
                         "content control", gap=gap),
        _element_surface(document, "t", "docx.text-whitespace", "text run",
                         gap=gap),
    ))
    story_gap = gap if document is None else next(
        (f"{part} could not be safely parsed" for part in stories if part not in trees), ""
    )
    if story_gap:
        for identifier in ("docx.deleted-whitespace", "docx.move-ranges"):
            items.append(_item(identifier, CoverageStatus.SKIPPED, story_gap))
    else:
        deleted = sum(1 for part in stories for node in trees[part].iter(W + "delText")
                      if not alternative_branch(node))
        moves = sum(1 for part in stories for _ in move_nodes(trees[part]))
        for identifier, count, label in (
            ("docx.deleted-whitespace", deleted, "w:delText elements"),
            ("docx.move-ranges", moves, "move boundaries and inline move elements"),
        ):
            items.append(_item(
                identifier, CoverageStatus.CHECKED if count else CoverageStatus.NOT_PRESENT,
                f"found {count} {label} in the primary view of the Word stories", count,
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

    header_count = sum(kind in ("header", "footer") for kind in related_stories.parts.values())
    header_gap = gap if document is None else next(
        (related_stories.gaps[k] for k in ("header", "footer") if k in related_stories.gaps), ""
    )
    items.append(_item(
        "docx.header-footer-semantics",
        CoverageStatus.SKIPPED if header_gap else
        CoverageStatus.UNSUPPORTED if header_count else CoverageStatus.NOT_PRESENT,
        header_gap or ("header/footer Word semantics and layout are outside the model"
                       if header_count else "no related header or footer parts"),
        None if header_gap else header_count,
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
    # A failure that names a surface concerns that surface alone.
    comparison_failure = next((f for f in findings if f.code == "FID000" and "surface" not in f.extra), None)
    if comparison_failure is not None:
        fidelity_status = CoverageStatus.SKIPPED
        fidelity_reason = comparison_failure.message
        source_parts: dict[str, bytes] = {}
    elif source is None:
        fidelity_status = CoverageStatus.SKIPPED
        fidelity_reason = "source comparison was not requested"
        source_parts = {}
    else:
        fidelity_status = CoverageStatus.CHECKED
        fidelity_reason = "source and edited main-story fidelity was compared"
        try:
            if isinstance(source, LoadedPackage):
                source._check_limits(limits)
                source_parts = source.parts
                source_names = set(source.names)
            else:
                source_parts = read_package(source, limits)
                source_names = set(source_parts)
        except Exception as e:
            fidelity_status = CoverageStatus.SKIPPED
            fidelity_reason = f"could not read the source package: {e}"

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
            edited_primary, edited_fallback = pkg.split_tree(main)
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
            text_result = comparison.text if comparison is not None else assess_revision_text_views(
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
            growth = comparison.growth if comparison is not None else assess_insertion_growth(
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
            note_result: _RevisionCounts | NoteRevisionComparison
            if comparison is not None:
                note_result = comparison.notes
            else:
                src_main = (
                    source_pkg.main
                    if source_pkg is not None
                    else main_part(source_parts, names=source_names)
                )
                src_footnotes, src_endnotes = note_parts_for_comparison(
                    source_parts, source_primary, names=source_names, main=src_main,
                )
                ed_footnotes, ed_endnotes = note_parts_for_comparison(
                    parts, edited_primary, names=name_set, main=main,
                )
                note_result = assess_note_revisions(
                    note_revision_inventory(
                        source_parts,
                        trees=source_pkg.trees if source_pkg is not None else None,
                        footnotes=src_footnotes,
                        endnotes=src_endnotes,
                    ),
                    note_revision_inventory(
                        parts, trees=trees, footnotes=ed_footnotes, endnotes=ed_endnotes,
                    ),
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
        note_parts: set[str] = set()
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
                footnotes, endnotes = note_parts_for_comparison(
                    package, pkg_primary, names=pkg_names, main=pkg_main,
                )
                for body_part, validate_root, parse_part in (
                    (comments, check_comment_root, comment_tree),
                    (footnotes, check_footnote_root, footnote_part_tree),
                    (endnotes, check_endnote_root, endnote_part_tree),
                ):
                    if body_part is None:
                        continue
                    cached_root = pkg_trees.get(body_part) if pkg_trees is not None else None
                    if cached_root is not None:
                        validate_root(cached_root, body_part)
                    else:
                        parse_part(package, body_part)
                    note_parts.add(body_part)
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
        if source_pkg is None and not source_parts:
            before = list_markers.ListMarkers(problem="source package unavailable")
        else:
            before = list_markers.read(
                source_parts, source_pkg.trees if source_pkg is not None else None,
                names=source_names,
                main=source_pkg.main if source_pkg is not None else main_part(source_parts))
        after = list_markers.read(parts, trees, names=name_set, main=main)
        # The comparison knows more: which paragraphs show a marker.
        problem = next((f.message for f in findings if f.code == "FID000"
                        and f.extra.get("surface") == list_markers.SURFACE), "") or list_markers.incomplete(before, after)
        items.append(_item(
            list_markers.SURFACE,
            CoverageStatus.SKIPPED if problem else
            CoverageStatus.CHECKED if before.defined else CoverageStatus.NOT_PRESENT,
            problem or (
                "source list markers were compared for characters escaped again and, in the main "
                "text, for items that lost the one of their style; other marker changes are not "
                "reported" if before.defined else
                "the source defines no list markers"),
            len(before.defined),
        ))
    else:
        items.extend((
            _item("docx.fidelity.note-bodies", fidelity_status, fidelity_reason),
            _item("docx.fidelity.headers-footers", fidelity_status, fidelity_reason),
            _item("docx.fidelity.list-markers", fidelity_status, fidelity_reason),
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


def _pptx_package_items(entries: int) -> list[CoverageItem]:
    return [
        _item(
            "package.read", CoverageStatus.CHECKED,
            f"archive budgets passed and {entries} members were loaded",
            entries,
        ),
        _item(
            "pptx.package-integrity", CoverageStatus.CHECKED,
            "XML well-formedness, content types and relationships of every member "
            "were checked; relationship-type content types (PKG010) and unused "
            "relationships (REL003) are Word rules and were not",
            entries,
        ),
    ]

def _macro_deck_coverage(pkg: LoadedPackage, findings: list[Finding]) -> CoverageReport:
    items = _pptx_package_items(len(pkg.names))
    for identifier in (
        "pptx.slide-order", "pptx.font-metrics", "pptx.text-overflow", "pptx.autofit-grow-shape",
        "pptx.off-slide-geometry", "pptx.text-shape-overlap", "pptx.grouped-shapes", "pptx.tables",
        "pptx.smartart", "pptx.charts", "pptx.fields", "pptx.rotated-bounds", "pptx.vertical-text",
        "pptx.master-layout-objects", "pptx.fidelity.source",
    ):
        items.append(_item(identifier, CoverageStatus.UNSUPPORTED, MACRO_DECK_REFUSAL))
    return _report(items, findings)


def pptx_coverage(path: PackageSource | LoadedPackage, findings: list[Finding], *,
                  source: PackageSource | LoadedPackage | None = None,
                  limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
                  ) -> CoverageReport:
    """Inventory supported and recognised-unsupported PPTX surfaces."""
    try:
        pkg = LoadedPackage.open(path, limits=limits)
        if check_route(pkg) == "macro-deck":
            return _macro_deck_coverage(pkg, findings)
        deck = read_deck(pkg, limits=limits)
    except Exception as e:
        return _unreadable(str(e))
    return _deck_coverage(deck, findings, source is not None)


def _deck_coverage(deck: Deck, findings: list[Finding], source_requested: bool,
                   approximate: int | None = None) -> CoverageReport:
    features = deck.features
    items = _pptx_package_items(features.get("entries", 0))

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
        # _report marks the failed check skipped. Never retry a partial layout.
        if overflow_status is CoverageStatus.CHECKED and not any(
            f.code == "INT001" and f.extra.get("check") == "check_text_overflow" for f in findings
        ):
            try:
                if approximate is None:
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

    requested = source_requested or any(f.code == "FID000" for f in findings)
    items.append(_item(
        "pptx.fidelity.source",
        CoverageStatus.UNSUPPORTED if requested else CoverageStatus.SKIPPED,
        ("PPTX source comparison is not implemented" if requested
         else "source comparison was not requested"),
    ))
    return _report(items, findings)


def coverage_for_checks(
    target: LoadedPackage | ReadFailure, findings: list[Finding],
    source: LoadedPackage | ReadFailure | None, limits: ArchiveLimits,
    *, results: _RevisionCoverage | _DeckCheck | None = None,
) -> CoverageReport:
    """Inventory only packages that the checks could read."""
    if isinstance(target, ReadFailure):
        return _unreadable(target.finding.message)
    source_pkg = source if isinstance(source, LoadedPackage) else None
    if isinstance(results, _DeckCheck):
        if results.deck is None:
            return _unreadable(results.read_error)
        return _deck_coverage(results.deck, findings, source_pkg is not None, results.approximate)
    if results is not None:
        return _docx_coverage(target, findings, source_pkg, limits, results)
    return coverage_for(target, findings, limits=limits, source=source_pkg)


def coverage_for(path: PackageSource | LoadedPackage, findings: list[Finding], *,
                 source: PackageSource | LoadedPackage | None = None,
                 limits: ArchiveLimits = DEFAULT_ARCHIVE_LIMITS,
                 ) -> CoverageReport:
    try:
        pkg = LoadedPackage.open(path, limits=limits)
    except Exception as e:
        return _unreadable(str(e))
    if check_route(pkg) in ("deck", "macro-deck"):
        return pptx_coverage(pkg, findings, source=source, limits=limits)
    return docx_coverage(pkg, findings, source=source, limits=limits)
