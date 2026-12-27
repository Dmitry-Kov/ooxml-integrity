"""Safe XML parsing shared by the OOXML readers.

OOXML parts do not need DTDs or external entities.  Accepting either would add
an input surface that has no legitimate use in an Office package and, on older
``lxml`` releases, can allow a document to read local files while it is being
checked.  Keep the policy explicit rather than inheriting version-dependent
parser defaults.
"""
from __future__ import annotations

from collections import Counter
import copy

from lxml import etree


class UnsafeXML(ValueError):
    """XML uses a feature that OOXML does not require and we deliberately reject."""


def _parser(recover: bool) -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
        recover=recover,
    )


def _only_namespace_names(log) -> bool:
    return bool(log) and all(e.type == etree.ErrorTypes.WAR_NS_URI for e in log)


def fromstring(data: bytes) -> etree._Element:
    """Parse one OOXML part without DTD/entity expansion or network access.

    A namespace name that is not a URI, such as the `$ListId:Shared Documents;`
    SharePoint writes into custom XML parts, does not make a part malformed:
    libxml2 2.14 reports it as a namespace warning at error level, and Word and
    PowerPoint open such parts (evidence/xml-namespace-names). A part whose
    parse reported nothing else is parsed again, recovering from it alone.
    """
    parser = _parser(recover=False)
    try:
        root = etree.fromstring(data, parser=parser)
    except etree.XMLSyntaxError as error:
        if not _only_namespace_names(parser.error_log):
            raise
        parser = _parser(recover=True)
        root = etree.fromstring(data, parser=parser)
        if root is None or not _only_namespace_names(parser.error_log):
            raise error
    if root.getroottree().docinfo.doctype:  # type: ignore[union-attr]  # not in lxml-stubs
        raise UnsafeXML("DOCTYPE declarations are not allowed in OOXML parts")
    return root


#: Without huge_tree, libxml2 stops at this nesting depth.
MAX_DEPTH = 256


def parser_limit(error: etree.XMLSyntaxError) -> str | None:
    """Why a parse stopped at a limit of the safe parser; None for broken XML."""
    if "Excessive depth" in str(error):
        return f"nesting deeper than {MAX_DEPTH} elements exceeds the safe parser's limit"
    code = error.code  # type: ignore[attr-defined]  # not in lxml-stubs
    if code == getattr(etree.ErrorTypes, "ERR_RESOURCE_LIMIT", None):
        return f"a resource limit of the safe parser was exceeded ({error})"
    return None


def text_contexts(root, tag: str, *other_tags: str):
    """Yield matching nodes, libxml-style paths and effective xml:space.

    getpath() recounts preceding siblings for every node; many warnings in a
    long main story otherwise take quadratic time. Count sibling names once
    per parent. libxml paths distinguish lexical prefixes (even aliases), and
    use positional wildcards for elements with a default namespace.
    """
    tags = (tag, *other_tags)
    xml_space = '{http://www.w3.org/XML/1998/namespace}space'

    def name(node):
        if node.prefix:
            return node.prefix + ':' + etree.QName(node).localname
        return '*' if node.tag.startswith('{') else node.tag

    def walk(node, path, inherited):
        space = node.get(xml_space, inherited)
        if node.tag in tags:
            yield node, path, space
        children = [(child, name(child)) for child in node if isinstance(child.tag, str)]
        totals = Counter(key for _, key in children)
        positions: Counter[str] = Counter()
        for ordinal, (child, key) in enumerate(children, 1):
            positions[key] += 1
            count = len(children) if key == '*' else totals[key]
            index = ordinal if key == '*' else positions[key]
            segment = key + (f'[{index}]' if count > 1 else '')
            yield from walk(child, path + '/' + segment, space)

    yield from walk(root, '/' + name(root), None)


ALTERNATE_CONTENT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"


def alternative_branch(el) -> bool:
    """True inside a branch of mc:AlternateContent other than its first.

    A reader takes one branch: its mc:Choice or, if it cannot, the
    mc:Fallback. Word writes a text box in both, with its paragraphs repeated
    in each, so a comment marker, a bookmark or a field in a later branch is a
    copy, not a second one. The first branch stands for the content.
    """
    child, parent = el, el.getparent()
    while parent is not None:
        if parent.tag == ALTERNATE_CONTENT:
            first = next((c for c in parent if isinstance(c.tag, str)), None)
            if child is not first:
                return True
        child, parent = parent, parent.getparent()
    return False


#: Namespaces Word reads, spelled in full. Any other makes an mc:Choice one it
#: skips, also when it looks alike: of the word processing shapes Word reads those
#: of 2010 and not those of 2008. Word for Mac 16.118 was asked about each with a
#: choice that requires it (evidence/word-choice-branches). That Word writes a
#: namespace itself is not enough: it declares two that it skips here.
KNOWN_TO_WORD = frozenset(f"http://schemas.microsoft.com/office/{name}" for name in """
    2019/extlst drawing/2007/8/2/chart drawing/2010/main drawing/2014/chartex
    drawing/2015/10/21/chartex drawing/2015/9/8/chartex drawing/2016/5/10/chartex
    drawing/2016/5/12/chartex drawing/2016/5/13/chartex drawing/2016/5/9/chartex
    drawing/2016/ink drawing/2017/model3d thememl/2012/main word/2006/wordml
    word/2010/wordml word/2010/wordprocessingCanvas word/2010/wordprocessingDrawing
    word/2010/wordprocessingGroup word/2010/wordprocessingInk word/2010/wordprocessingShape
    word/2012/wordml word/2015/wordml/symex word/2016/wordml/cid word/2018/wordml
    word/2018/wordml/cex word/2020/wordml/sdtdatahash word/2023/wordml/word16du
    word/2024/wordml/sdtformatlock
    """.split()) | frozenset(f"http://schemas.openxmlformats.org/{name}" for name in """
    drawingml/2006/chart drawingml/2006/chartDrawing drawingml/2006/diagram
    drawingml/2006/main drawingml/2006/picture drawingml/2006/spreadsheetDrawing
    drawingml/2006/wordprocessingDrawing markup-compatibility/2006 officeDocument/2006/math
    officeDocument/2006/relationships schemaLibrary/2006/main wordprocessingml/2006/main
    """.split()) | {"urn:schemas-microsoft-com:office:office", "urn:schemas-microsoft-com:office:word",
                    "urn:schemas-microsoft-com:vml"}


def word_branch(group):
    """The branch of an mc:AlternateContent that Word reads, or None.

    That is the first mc:Choice of whose required namespaces it knows every one,
    else the mc:Fallback. `alternative_branch` takes the first branch whatever it
    requires; where the choice decides what a reference resolves to, follow Word
    instead.
    """
    namespace = ALTERNATE_CONTENT.rpartition("}")[0] + "}"
    for branch in group:
        if branch.tag == namespace + "Fallback":
            return branch
        if branch.tag == namespace + "Choice":
            required = (branch.get("Requires") or "").split()
            if required and all(branch.nsmap.get(prefix) in KNOWN_TO_WORD for prefix in required):
                return branch
    return None


def word_children(node, tag: str):
    """Children of `node` with this tag, also those in a branch Word reads."""
    for child in node:
        if child.tag == tag:
            yield child
        elif child.tag == ALTERNATE_CONTENT:
            branch = word_branch(child)
            if branch is not None:
                yield from word_children(branch, tag)


def word_find(node, *tags: str):
    """The first descendant along a path of tags, as `word_children` finds them."""
    for tag in tags:
        if node is None:
            return None
        node = next(word_children(node, tag), None)
    return node


def word_reads(node) -> bool:
    """Whether Word reads `node`: no ancestor is a branch it skips."""
    child, parent = node, node.getparent()
    while parent is not None:
        if parent.tag == ALTERNATE_CONTENT and word_branch(parent) is not child:
            return False
        child, parent = parent, parent.getparent()
    return True


def extract_fallback(root):
    """Detach later representations into a separate tree, or return None.

    Choose all branch roots before detaching any. A nested group inside a
    discarded branch travels with it, so every element belongs to one view.
    """
    branches = [branch for group in root.iter(ALTERNATE_CONTENT) if not alternative_branch(group)
                for branch in group if isinstance(branch.tag, str) and alternative_branch(branch)]
    if len(branches) > 1:
        # The backup of a group nested in Choice precedes the outer backup.
        selected = set(branches)
        branches = [node for node in root.iter() if node in selected]
    if not branches:
        return None
    backup = root.makeelement(root.tag)
    backup.extend(branches)
    return backup


def split_fallback(root) -> tuple[etree._Element, etree._Element | None]:
    """Return ``(primary, fallback)`` views without mutating ``root``.

    When ``root`` contains no ``mc:AlternateContent``, returns ``(root, None)``
    with zero copying so cached package trees stay cheap and read-only.
    """
    if next(root.iter(ALTERNATE_CONTENT), None) is None:
        return root, None
    primary = copy.deepcopy(root)
    backup = extract_fallback(primary)
    return primary, backup
