"""Which branch of mc:AlternateContent Word reads, as every rule about lists asks."""
from __future__ import annotations

import json

import pytest

from conftest import ROOT, needs_evidence
from ooxml_integrity.xmlutil import KNOWN_TO_WORD, fromstring, word_branch, word_children, word_find, word_reads

OBSERVED = ROOT / "evidence/word-choice-namespaces/observed.json"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
SHAPE = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
SHAPE_2008 = "http://schemas.microsoft.com/office/word/2008/6/28/wordprocessingShape"
MAC_2008 = "http://schemas.microsoft.com/office/mac/drawingml/2008/main"


def group(*branches, **namespaces):
    """An AlternateContent of branches (what Requires says, or None for Fallback; content)."""
    declared = {"w14": W14, "wps": SHAPE, "old": SHAPE_2008, "mac": MAC_2008, "next": "urn:example:next", **namespaces}
    inside = "".join(f"<mc:Fallback>{content}</mc:Fallback>" if requires is None else
                     f'<mc:Choice Requires="{requires}">{content}</mc:Choice>' for requires, content in branches)
    return (f'<mc:AlternateContent xmlns:mc="{MC}" ' + " ".join(f'xmlns:{p}="{u}"' for p, u in declared.items())
            + f">{inside}</mc:AlternateContent>")


def read(xml):
    """The names of the elements Word reads in <r>xml</r>, asked in all three ways."""
    root = fromstring(f"<r>{xml}</r>".encode())
    names = [node.tag for node in root.iter() if node is not root and not node.tag.startswith("{") and word_reads(node)]
    for name in {node.tag for node in root.iter() if not node.tag.startswith("{")} - {"r"}:
        assert len(list(word_children(root, name))) == names.count(name)
        assert (word_find(root, name) is not None) is (name in names)
    return names


@needs_evidence
def test_every_known_namespace_was_seen_in_word():
    seen = json.loads(OBSERVED.read_text(encoding="utf-8"))
    choices = {uri for uri, row in seen["read"].items() if row["branch"] == "choice"}
    skipped = {uri for uri, row in seen["read"].items() if row["branch"] == "fallback"}
    assert KNOWN_TO_WORD == choices | set(seen["written"]["in_every_file"])
    assert skipped == {SHAPE_2008, MAC_2008} and not skipped & KNOWN_TO_WORD
    for uri, row in seen["read"].items():
        assert read(group(("x", "<a/>"), (None, "<b/>"), x=uri)) == (["a"] if row["branch"] == "choice" else ["b"])


@pytest.mark.parametrize("uri", [
    SHAPE + "/", SHAPE + "2", SHAPE[:-1], SHAPE.upper(), SHAPE.replace("http:", "https:"),
    "http://schemas.microsoft.com/office/word/2099/wordml", "http://schemas.microsoft.com/office/",
    "http://schemas.openxmlformats.org/wordprocessingml/2099/main", "urn:schemas-microsoft-com:next",
])
def test_a_namespace_that_only_looks_alike_is_not_known(uri):
    assert read(group(("x", "<a/>"), (None, "<b/>"), x=uri)) == ["b"]


@pytest.mark.parametrize(("branches", "expected"), [
    # The first choice Word can read, whatever stands before and after it.
    ([("w14", "<a/>"), ("wps", "<b/>"), (None, "<c/>")], ["a"]),
    ([("old", "<a/>"), ("wps", "<b/>"), ("w14", "<c/>"), (None, "<d/>")], ["b"]),
    ([("old", "<a/>"), ("mac", "<b/>"), (None, "<c/>")], ["c"]),
    # All of the namespaces a choice requires.
    ([("w14 wps", "<a/>"), (None, "<b/>")], ["a"]),
    ([("w14 old", "<a/>"), (None, "<b/>")], ["b"]),
    ([("next w14", "<a/>"), ("  wps   w14 ", "<b/>"), (None, "<c/>")], ["b"]),
    # A choice that names none, or an undeclared one, is not read.
    ([("", "<a/>"), (None, "<b/>")], ["b"]),
    ([("missing", "<a/>"), (None, "<b/>")], ["b"]),
    # Without a branch to read there is nothing.
    ([("old", "<a/>")], []),
    ([("old", "<a/>"), (None, "")], []),
    ([("w14", "<a/>")], ["a"]),
])
def test_the_branch_word_reads(branches, expected):
    assert read(group(*branches)) == expected
    # What stands beside the group is read in any case.
    assert read("<x/>" + group(*branches) + "<y/>") == ["x", *expected, "y"]


@pytest.mark.parametrize(("outer", "inner", "expected"), [
    ("w14", "wps", ["a"]), ("w14", "old", ["b"]), ("old", "wps", ["c"]), ("old", "old", ["c"]),
])
def test_groups_can_be_nested(outer, inner, expected):
    nested = group((outer, group((inner, "<a/>"), (None, "<b/>"))), (None, "<c/>"))
    assert read(nested) == expected
    in_fallback = group(("old", "<c/>"), (None, group((inner, "<a/>"), (None, "<b/>"))))
    assert read(in_fallback) == (["a"] if inner == "wps" else ["b"])


def test_a_prefix_means_what_the_choice_itself_declares():
    xml = group(("x", "<a/>"), (None, "<b/>"), x=SHAPE_2008)
    assert read(xml) == ["b"]
    assert read(xml.replace('Requires="x"', f'xmlns:x="{SHAPE}" Requires="x"')) == ["a"]


def test_no_branch_is_read_of_an_empty_group():
    assert word_branch(fromstring(group().encode())) is None
