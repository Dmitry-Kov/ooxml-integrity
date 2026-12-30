"""Paragraphs whose text an edit changed (FID014).

The loss rules say what an edit removed. They cannot say whether the edit
made the change it was asked for: a tool asked to replace "disputed amount"
inside another reviewer's pending insertion rewrote a different span of it,
lost nothing any rule counts, and in the review-history benchmark nothing
reported it. Only a caller who knows what the paragraph should now read can
tell. FID014 lists, as INFO, every paragraph whose text differs between the
source and the edited file, with both texts, so an expectation can require
the result: `FID014` with `after` set to the paragraph the edit was asked to
produce fails with `EXP001` when the edit produced something else.

A paragraph's text is read in two views, as a reader of the review sees it:
with every tracked change accepted (`before`, `after`) and with every tracked
change rejected (`before_original`, `after_original`). Run content reads as
`runtext` reads it for every text rule: a non-breaking hyphen as "-", a soft
hyphen as nothing, a symbol as its character code. Whitespace is normalised,
as the story rules normalise it: runs of spaces, tabs and breaks read as one
space, and none leads or trails, so a change of spacing alone is not a change
of text. A paragraph inside a text box is a paragraph of its own. An empty
paragraph has no text to change and is left out, so adding a
section break or a blank line is not reported; paragraph numbers still count
every paragraph in reading order. Both views take the first branch of
`mc:AlternateContent`. A header or footer story is read as the distinct texts
its section slots show, each once, in the order a reader meets them: splitting a
shared header part into two with the same text, or one more section showing
it, changes nothing. Paragraphs are aligned in reading order, per story, with the
unchanged ones as anchors. A changed paragraph is one that stands where a
source paragraph stood, one for one; a block whose length changed is
reported as paragraphs removed and added.

A removed paragraph of the main text is a WARN when its content is gone too
(`_lost`): a clause dropped from a long document is far below the text volume
FID003 needs. When FID003 reports the loss, the paragraph stays INFO unless
the baseline accepts the volume drop but not this removal.
A tracked deletion keeps the text, and a clause that was moved,
split, joined to another one or rewritten in place is not gone. The rule reads
words, not meaning: a clause replaced by one about another subject stands "one
for one" and stays INFO.
"""
from __future__ import annotations

import collections
import difflib
import re
from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from .finding import INFO, WARN, Finding
from .runtext import shown
from .xmlutil import alternative_branch

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
#: Content a reader sees only with tracked changes accepted, or only rejected.
_INSERTED = {W + "ins", W + "moveTo"}
_REMOVED = {W + "del", W + "moveFrom"}
#: Characters of each text the message quotes; `extra` has them whole.
SHOWN = 120
#: A shorter paragraph is a heading, a label or a table cell. It stays INFO.
LOST_LENGTH = 40
#: A paragraph is taken for rewritten when new text holds this share of its
#: words, each weighted by how few paragraphs of the source have it.
KEPT_SHARE = 0.25
_WORDS = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]{4,}")


class ParagraphText(NamedTuple):
    current: str
    original: str


def _own(paragraph):
    """A paragraph's own content: a paragraph nested in it (a text box) is not."""
    for node in paragraph.iter():
        if node is paragraph:
            continue
        owner = next(node.iterancestors(W + "p"), None)
        if owner is paragraph and node.tag != W + "p":
            yield node


def _token(node, view: str, skipped: Callable[[Any], bool]) -> str | None:
    text = shown(node)
    if text is None or skipped(node):
        return None
    ancestors = {a.tag for a in node.iterancestors()}
    if view == "current" and (node.tag == W + "delText" or ancestors & _REMOVED):
        return None
    if view == "original" and ancestors & _INSERTED:
        return None
    return text


def paragraph_text(paragraph, view: str, skipped: Callable[[Any], bool] = alternative_branch) -> str:
    """`skipped` tells which elements stand in a branch of mc:AlternateContent that is not read."""
    raw = "".join(t for t in (_token(n, view, skipped) for n in _own(paragraph)) if t is not None)
    return " ".join(raw.split())


def paragraph_views(root) -> list[ParagraphText]:
    """Both text views in reading order, taking the first branch of each AlternateContent."""
    return [ParagraphText(paragraph_text(p, "current"), paragraph_text(p, "original"))
            for p in root.iter(W + "p") if not alternative_branch(p)]


def _short(text: str) -> str:
    return text if len(text) <= SHOWN else text[:SHOWN - 3] + "..."


def _words(text: str) -> set[str]:
    """Numbers whole, and longer words by their first letters, so that
    "payable" and "payment" count as one."""
    return {w if w[0].isdigit() else w[:5] for w in _WORDS.findall(text.lower())}


def _suffix_start(values: list[ParagraphText], change: int) -> int:
    """Where SequenceMatcher first matches the text following a single edit."""
    suffix = values[change + 1:]
    if change >= len(suffix):
        # The common prefix wins (also on a tie). Only the changed position
        # itself remains as a possible earlier start for the suffix.
        if suffix and values[change:-1] == suffix:
            return change
        return change + 1

    # The suffix wins. Find its first occurrence even in a table of identical
    # rows. Knuth-Morris-Pratt reuses a matching prefix after a mismatch.
    prefix = [0] * len(suffix)

    def extend(length: int, text: ParagraphText) -> int:
        while length and suffix[length] != text:
            length = prefix[length - 1]
        return length + (suffix[length] == text)

    for i in range(1, len(suffix)):
        prefix[i] = extend(prefix[i - 1], suffix[i])
    matched = 0
    for i in range(len(values) - 1):
        matched = extend(matched, values[i])
        if matched == len(suffix):
            return i + 1 - matched
    return change + 1


def _single_edit(old: list[ParagraphText], new: list[ParagraphText]
                 ) -> Sequence[tuple[str, int, int, int, int]] | None:
    """The non-equal opcodes of SequenceMatcher, or None for a general diff."""
    n = len(old)
    if n != len(new):
        return None
    i = next((j for j in range(n) if old[j] != new[j]), n)
    if i == n:
        return []
    if any(old[j] != new[j] for j in range(i + 1, n)):
        return None

    def isolated(a: list[ParagraphText], b: list[ParagraphText]) -> bool:
        # If both unchanged runs have length >= 2, a lone matching cell
        # cannot win. A longer match has to share at least one neighbour.
        if min(i, n - i - 1) < 2:
            return a[i] not in b
        return all((j == 0 or b[j - 1] != a[i - 1]) and (j + 1 == n or b[j + 1] != a[i + 1])
                   for j, text in enumerate(b) if text == a[i])

    # On the isolated side the longest block must be the entire prefix or
    # suffix. Look for its earliest match on the other side.
    new_isolated = isolated(new, old)
    if not new_isolated and not isolated(old, new):
        return None
    start = _suffix_start(old if new_isolated else new, i)
    if start == i + 1:
        return [("replace", i, i + 1, i, i + 1)]

    # An earlier copy of the suffix won. Everything before it matches in
    # place, leaving a gap before that copy and another at the end.
    end = start + (n - i - 1)
    if new_isolated:
        return [("insert", start, start, start, i + 1), ("delete", end, n, n, n)]
    return [("delete", start, i + 1, start, start), ("insert", n, n, end, n)]


def _lost(old: list[ParagraphText], new: list[ParagraphText],
          blocks: Sequence[tuple[str, int, int, int, int]]) -> set[int]:
    """Which paragraphs of the source are gone with their content.

    One is still there when its text stands anywhere in the edited file, in
    either view, alone or inside another paragraph. It counts as rewritten when
    as many paragraphs stand in its place as before, or when the new text there,
    or one new paragraph elsewhere, holds enough of its words. New is a
    paragraph whose text the source does not have.
    """
    known = {text for p in old for text in p if text}
    fresh = {j: p.current for j, p in enumerate(new) if p.current and p.current not in known}
    shorter: list[tuple[int, set[str]]] = []
    everything: str | None = None
    for op, i1, i2, j1, j2 in blocks:
        if op in ("equal", "insert"):
            continue
        if everything is None:
            # The two views usually coincide. Search each distinct text once.
            everything = "\n".join({text for p in new for text in p if text})
        # Text that was only proposed has no original: FID001 and FID002 report its loss.
        gone = [i for i in range(i1, i2) if len(old[i].current) >= LOST_LENGTH and old[i].original
                and old[i].current not in everything
                and (old[i].original == old[i].current or old[i].original not in everything)]
        here = [fresh[j] for j in range(j1, j2) if j in fresh]
        if len(gone) > len(here):
            # All removals in a replacement share the same new text.
            beside = {w for text in here for w in _words(text)}
            shorter.extend((i, beside) for i in gone)
    if not shorter:
        return set()
    if not fresh:
        # No new text can retain any of the source words.
        return {i for i, _ in shorter if _words(old[i].current)}
    spread = collections.Counter(w for p in old for w in _words(p.current))
    holders = collections.defaultdict(list)
    for j, text in fresh.items():
        for w in _words(text):
            holders[w].append(j)
    out = set()
    for i, beside in shorter:
        words = _words(old[i].current)
        total = sum(1 / spread[w] for w in words)
        shares: collections.Counter = collections.Counter()
        # If this block holds all the new words, no single paragraph
        # anywhere in the edit can share more of the source text.
        if len(beside) < len(holders):
            for w in words:
                for j in holders.get(w, ()):
                    shares[j] += 1 / spread[w]  # type: ignore[assignment]
        best = max([*shares.values(), sum(1 / spread[w] for w in words & beside)], default=0)
        if best < KEPT_SHARE * total:
            out.add(i)
    return out


def _finding(story: str, change: str, number: int,
             before: ParagraphText | None, after: ParagraphText | None, lost: bool = False,
             volume_loss: bool = False) -> Finding:
    empty = ParagraphText("", "")
    b, a = before or empty, after or empty
    warn = lost and not volume_loss
    if change == "added":
        what = f"paragraph {number} added: {_short(a.current)!r}"
    elif warn:
        what = (f"source paragraph {number} is gone without a tracked deletion, and no new "
                f"text reads like it: {_short(b.current)!r}")
    elif change == "removed":
        what = f"source paragraph {number} removed: {_short(b.current)!r}"
    elif b.current != a.current:
        what = f"paragraph {number} changed: {_short(b.current)!r} -> {_short(a.current)!r}"
    else:
        what = (f"paragraph {number} changed with its tracked changes rejected: "
                f"{_short(b.original)!r} -> {_short(a.original)!r}")
    detail: dict[str, Any] = {}
    if lost:
        # Keep the original INFO report and v4 key while FID003 covers this
        # loss. Only the baseline needs to know which removals lost content.
        detail = {"item": {"covered_by": "FID003"}} if volume_loss else {"lost": True}
    return Finding(
        "FID014", WARN if warn else INFO, f"{story}: {what}",
        where=f"{story}/p{number}" + ("" if change != "removed" else " (source)"),
        extra={"story": story, "change": change,
               "before": b.current, "after": a.current,
               "before_original": b.original, "after_original": a.original,
               **detail},
    )


def assess(story: str, before: list[ParagraphText], after: list[ParagraphText], *,
           losses: bool = False, volume_loss: bool = False) -> list[Finding]:
    """FID014 for one story: the paragraphs that differ, in reading order.
    With `losses`, a removed one whose content is gone too is a WARN
    unless the main text volume finding already reports the loss."""
    # Align the paragraphs that hold text; number them as they stand.
    old = [(n, p) for n, p in enumerate(before, 1) if p.current or p.original]
    new = [(n, p) for n, p in enumerate(after, 1) if p.current or p.original]
    a, b = [p for _, p in old], [p for _, p in new]
    blocks = _single_edit(a, b)
    if blocks is None:
        blocks = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    if not blocks:
        return []
    lost = _lost(a, b, blocks) if losses else set()
    out: list[Finding] = []
    for op, i1, i2, j1, j2 in blocks:
        if op == "equal":
            continue
        if op == "replace" and i2 - i1 == j2 - j1:
            out.extend(_finding(story, "changed", new[j][0], old[i][1], new[j][1])
                       for i, j in zip(range(i1, i2), range(j1, j2)))
            continue
        out.extend(_finding(story, "removed", old[i][0], old[i][1], None,
                            lost=i in lost, volume_loss=volume_loss)
                   for i in range(i1, i2))
        out.extend(_finding(story, "added", new[j][0], None, new[j][1]) for j in range(j1, j2))
    return out
