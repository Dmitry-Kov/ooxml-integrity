"""FID020: list items that no longer show the number or bullet of their style.

A paragraph can be in a list because its style names one, as the numbered headings
of a contract are. FID001 counts the paragraphs that name a list themselves, so it
sees nothing when the style forgets its list, or when an item gets another style.

An item counts when a style alone put it in a list in the source, it showed a
marker there, and the same paragraph (see `paragraph_matching`) shows none in the
edited file. It is a WARN, as the loss of a w:numPr is: the text is still there,
and someone may have asked for it. One finding stands for all items of a style.

Left to others: a list that is not defined (NUM001-NUM003), and a change of
format that is tracked, which a reviewer sees. An item that shows another number
or bullet than before is not reported.
"""
from __future__ import annotations

import collections

from .finding import WARN, Finding
from .list_markers import DOCUMENT, ListMarkers, _Shown
from .paragraph_matching import Paragraph, certain, match

#: Characters of the first item the message quotes; `extra` has them all.
SHOWN = 60


def assess(source: ListMarkers, edited: ListMarkers) -> list[Finding]:
    if source.problem or edited.problem:
        return []  # FID000 says that the comparison was not completed
    old, new = (side.paragraphs.get(DOCUMENT, []) for side in (source, edited))
    if not source.by_style:
        return []
    # Most edits take no marker away. Then every paragraph without one had none
    # before, and nothing has to be paired.
    plain = collections.Counter(p.text for p in old if not p.marked)
    plain.subtract(p.text for p in new if p.text and not p.marked and not p.excused)
    if min(plain.values(), default=0) >= 0:
        return []
    before_lines, lines = ([Paragraph(p.text, p.id, p.marked) for p in side] for side in (old, new))
    pairs, _ = match(before_lines, lines, certain(before_lines, lines),
                     [p.marked for p in old], [p.marked for p in new])
    lost: dict[str, list[tuple[int, _Shown]]] = {}
    for n, m in sorted(pairs.items()):
        before, now = old[m], new[n]
        if before.style is not None and before.marked and now.text and not now.marked and not now.excused:
            lost.setdefault(before.style, []).append((n + 1, now))
    return [_finding(style, items) for style, items in lost.items()]


def _finding(style: str, items: list[tuple[int, _Shown]]) -> Finding:
    number, first = items[0]
    text = first.text if len(first.text) <= SHOWN else first.text[:SHOWN - 3] + "..."
    many = len(items) > 1
    source = f'style "{style}"' if style else "a style"
    return Finding(
        "FID020", WARN,
        f"{len(items)} list item{'s' if many else ''} no longer show{'' if many else 's'} the number "
        f"or bullet that {source} gave {'them' if many else 'it'} in the source: "
        f"{'first ' if many else ''}paragraph {number} {text!r}",
        where=f"document/p{number}",
        extra={"style": style, "paragraphs": [n for n, _ in items],
               # One more item without its number is another finding.
               "item": {"style": style, "lost": [p.text for _, p in items]}},
    )
