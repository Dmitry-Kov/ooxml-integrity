"""Resolve Word stories and their supporting parts through typed relationships."""
from __future__ import annotations

import posixpath
from urllib.parse import unquote, urlsplit

from lxml import etree

from .xmlutil import fromstring as parse_xml

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
REL = '{http://schemas.openxmlformats.org/package/2006/relationships}'
_OFFICE_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
COMMENTS_TYPE = _OFFICE_REL + 'comments'
FOOTNOTES_TYPE = _OFFICE_REL + 'footnotes'
ENDNOTES_TYPE = _OFFICE_REL + 'endnotes'
STYLES_TYPE = _OFFICE_REL + 'styles'
NUMBERING_TYPE = _OFFICE_REL + 'numbering'
ASCII_LOWER = str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')
MAIN_DOCUMENT = 'word/document.xml'
DOCUMENT = W + 'document'
# The rules only know Transitional names; a Strict document is reported, not checked.
STRICT_DOCUMENT = '{http://purl.oclc.org/ooxml/wordprocessingml/main}document'
STRICT = 'Strict Open XML (ISO/IEC 29500 Strict) is not supported'
SPREADSHEET_DOCUMENTS = frozenset({
    '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbook',
    '{http://purl.oclc.org/ooxml/spreadsheetml/main}workbook',
})


def relationships_part(part: str) -> str:
    """The relationship part that belongs to `part`."""
    directory, _, leaf = part.rpartition('/')
    return f'{directory}/_rels/{leaf}.rels' if directory else f'_rels/{leaf}.rels'


def _existing(candidates, names: set[str]) -> str | None:
    """The member a target denotes, exactly or ASCII-case-insensitively."""
    equivalents = {name.translate(ASCII_LOWER): name for name in names}
    for candidate in candidates:
        if candidate in names:
            return candidate
        matched = equivalents.get(candidate.translate(ASCII_LOWER))
        if matched is not None:
            return matched
    return None


def _resolve(target: str, base: str) -> str | None:
    """A relationship target as a part name, or None if it cannot name a member."""
    try:
        path = urlsplit(target).path
    except ValueError:
        return None
    if not path:
        return None
    resolved = posixpath.normpath(
        path.lstrip('/') if path.startswith('/') else posixpath.join(base, path))
    if resolved in ('.', '..') or resolved.startswith('../'):
        return None
    return resolved


def _relationships(parts: dict[str, bytes], name: str) -> list:
    """Relationship elements of one relationship part; unreadable ones have none."""
    blob = parts.get(name)
    if blob is None:
        return []
    try:
        root = parse_xml(blob)
    except (ValueError, etree.XMLSyntaxError):
        return []
    return root.findall(REL + 'Relationship')


def office_documents(parts: dict[str, bytes], *,
                     names: set[str] | None = None) -> list[str]:
    """Distinct parts named by internal package officeDocument relationships.

    A package is entered through this relationship, not through a part name:
    Word Online wrote docx4j's HelloWordOnline sample as /word/document22.xml.
    A missing target keeps its resolved name. Unreadable root relationships
    name nothing; the inspector reports them as XML001.
    """
    names = set(parts) if names is None else names
    found: dict[str, str] = {}
    for rel in _relationships(parts, '_rels/.rels'):
        if (not (rel.get('Type') or '').endswith('/officeDocument')
                or rel.get('TargetMode') == 'External'):
            continue
        resolved = _resolve(rel.get('Target') or '', '')
        if resolved is None:
            continue
        part = _existing((resolved, unquote(resolved)), names) or resolved
        found.setdefault(part.translate(ASCII_LOWER), part)
    return list(found.values())


def story_parts(parts: dict[str, bytes], main: str, *,
                names: set[str] | None = None) -> list[str]:
    """The main part, then the header, footer and note parts it relates.

    Comment ranges and references may be written in any of these stories, so
    a comment anchored only in a header is not orphaned. Only existing parts
    are returned, each once, in relationship order.
    """
    names = set(parts) if names is None else names
    stories = [main]
    for rel in _relationships(parts, relationships_part(main)):
        kind = (rel.get('Type') or '').rsplit('/', 1)[-1]
        if (kind not in ('header', 'footer', 'footnotes', 'endnotes')
                or rel.get('TargetMode') == 'External'):
            continue
        resolved = _resolve(rel.get('Target') or '', posixpath.dirname(main))
        part = (_existing((resolved, unquote(resolved)), names)
                if resolved is not None else None)
        if part is not None and part not in stories:
            stories.append(part)
    return stories


def main_part(parts: dict[str, bytes], *, names: set[str] | None = None) -> str:
    """The single officeDocument target, else the conventional word/document.xml.

    The fallback applies only when no single part is named (REL001 then reports
    the package), so a broken entry point still gets the other checks.
    """
    found = office_documents(parts, names=names)
    return found[0] if len(found) == 1 else MAIN_DOCUMENT


def check_main_document_root(root: etree._Element, part: str) -> etree._Element:
    """Validate an already-parsed main-document XML root element."""
    if root.tag == STRICT_DOCUMENT:
        raise ValueError(f'{part}: {STRICT}')
    if root.tag in SPREADSHEET_DOCUMENTS:
        raise ValueError(
            f'{part} is a SpreadsheetML workbook ({root.tag!r}); '
            'spreadsheet checks (.xlsx/.xlsm) are not supported - '
            'only .docx and .pptx are checked'
        )
    if root.tag != DOCUMENT:
        raise ValueError(f'{part} is the main document part but has root {root.tag!r}')
    return root


def main_document(parts: dict[str, bytes], part: str):
    return check_main_document_root(parse_xml(parts[part]), part)


def related_part(parts: dict[str, bytes], relationship_type: str, *,
                 names: set[str] | None = None, main: str | None = None,
                 missing_ok: bool = False) -> str | None:
    """Return an internal target, None when absent, or fail on ambiguity/damage.

    Never substitute an unlinked conventional filename for the related part.
    `names` permits fidelity to resolve metadata before loading the target.
    Archive validation already rejects equivalent duplicate member names.
    With `missing_ok`, a well-formed internal target that names no package
    part counts as absent; the package relationship check reports REL002.
    Ambiguous, invalid, external and duplicate relationships still raise.
    """
    main = main_part(parts, names=names) if main is None else main
    blob = parts.get(relationships_part(main))
    if blob is None:
        return None
    root = parse_xml(blob)
    if root.tag != REL + 'Relationships':
        raise ValueError('document relationships have an invalid root')
    relationships = [r for r in root if r.tag == REL + 'Relationship'
                     and r.get('Type') == relationship_type]
    if not relationships:
        return None
    kind = relationship_type.rsplit('/', 1)[-1]
    if len(relationships) != 1:
        raise ValueError(f'multiple main-document {kind} relationships')
    rel = relationships[0]
    rid = rel.get('Id')
    if not rid or sum(r.get('Id') == rid for r in root) != 1:
        raise ValueError(f'{kind} relationship has a missing or duplicate Id')
    candidates = internal_part_candidates(rel, main)
    names = set(parts) if names is None else names
    matched = _existing(candidates, names)
    if matched is not None:
        return matched
    if missing_ok:
        return None
    raise ValueError(f'{kind} relationship target is missing: {rel.get("Target")!r}')


def internal_part_candidates(rel: etree._Element, main: str) -> tuple[str, str]:
    """Resolve a typed internal relationship, preserving both ZIP spellings."""
    kind = (rel.get('Type') or '').rsplit('/', 1)[-1]
    if rel.get('TargetMode', 'Internal') != 'Internal':
        raise ValueError(f'{kind} relationship must be internal')
    target = rel.get('Target', '')
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not parsed.path or parsed.query or parsed.fragment:
        raise ValueError(f'invalid {kind} relationship target: {target!r}')
    resolved = posixpath.normpath(
        parsed.path.lstrip('/') if parsed.path.startswith('/')
        else posixpath.join(posixpath.dirname(main), parsed.path))
    candidates = (resolved, unquote(resolved, errors='strict'))
    if any(p in ('', '.', '..') or p.startswith('../') for p in candidates):
        raise ValueError(f'unsafe {kind} relationship target: {target!r}')
    return candidates


def comment_part(parts: dict[str, bytes], *, names: set[str] | None = None,
                 main: str | None = None) -> str | None:
    """The related comments part, None when absent, or an error for a broken relationship."""
    return related_part(parts, COMMENTS_TYPE, names=names, main=main)


def footnote_part(parts: dict[str, bytes], *, names: set[str] | None = None,
                  main: str | None = None) -> str | None:
    """The related footnotes part, None when absent, or an error for a broken relationship."""
    return related_part(parts, FOOTNOTES_TYPE, names=names, main=main)


def endnote_part(parts: dict[str, bytes], *, names: set[str] | None = None,
                 main: str | None = None) -> str | None:
    """The related endnotes part, None when absent, or an error for a broken relationship."""
    return related_part(parts, ENDNOTES_TYPE, names=names, main=main)


def styles_part(parts: dict[str, bytes], *, names: set[str] | None = None,
                main: str | None = None) -> str | None:
    """The related styles part, None when absent, or an error for a broken relationship."""
    return related_part(parts, STYLES_TYPE, names=names, main=main, missing_ok=True)


def numbering_part(parts: dict[str, bytes], *, names: set[str] | None = None,
                   main: str | None = None) -> str | None:
    """The related numbering part, None when absent, or an error for a broken relationship."""
    return related_part(parts, NUMBERING_TYPE, names=names, main=main, missing_ok=True)


def _check_note_root(root: etree._Element, part: str, kind: str) -> etree._Element:
    if root.tag != W + kind:
        raise ValueError(f'{part} is related as {kind} but has root {root.tag!r}')
    return root


def check_footnote_root(root: etree._Element, part: str) -> etree._Element:
    return _check_note_root(root, part, 'footnotes')


def check_endnote_root(root: etree._Element, part: str) -> etree._Element:
    return _check_note_root(root, part, 'endnotes')


def footnote_part_tree(parts: dict[str, bytes], part: str) -> etree._Element:
    return check_footnote_root(parse_xml(parts[part]), part)


def endnote_part_tree(parts: dict[str, bytes], part: str) -> etree._Element:
    return check_endnote_root(parse_xml(parts[part]), part)


def _note_tree(trees: dict[str, etree._Element], part: str | None, kind: str) -> etree._Element | None:
    """Fetch a related note part from the story trees parsed during package loading."""
    if part is None:
        return None
    root = trees.get(part)
    if root is None:
        raise ValueError(f'{part} could not be safely parsed')
    return _check_note_root(root, part, kind)


def footnote_tree(trees: dict[str, etree._Element], part: str | None) -> etree._Element | None:
    return _note_tree(trees, part, 'footnotes')


def endnote_tree(trees: dict[str, etree._Element], part: str | None) -> etree._Element | None:
    return _note_tree(trees, part, 'endnotes')


def check_comment_root(root: etree._Element, part: str) -> etree._Element:
    """Validate an already-parsed comments XML root element."""
    if root.tag != W + 'comments':
        raise ValueError(f'{part} is related as comments but has root {root.tag!r}')
    return root


def comment_tree(parts: dict[str, bytes], part: str):
    return check_comment_root(parse_xml(parts[part]), part)
