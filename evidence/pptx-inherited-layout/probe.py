"""Make matched slide, layout and master examples and measure a PowerPoint PDF."""

from __future__ import annotations

import sys
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

from ooxml_integrity.archive import read_package
from ooxml_integrity.pptx_layout import A, P
from ooxml_integrity.xmlutil import fromstring

NS = {"p": P, "a": A}
MASTER = "ppt/slideMasters/slideMaster1.xml"
LAYOUT = "ppt/slideLayouts/slideLayout{}.xml"
SLIDE = "ppt/slides/slide{}.xml"
SCALE = ("normAutofit", {"fontScale": "60000", "lnSpcReduction": "10000"})
FIXED = ("noAutofit", {})
GROW = ("spAutoFit", {})
SHRINK = ("normAutofit", {})
ZERO = (0, 0, 0, 0)
MASTER_PAD = (18, 12, 34, 20)
LAYOUT_PAD = (30, 28, 45, 16)
STANDARD = dict(left=0, indent=0, bullet=False, before="0", after="0")
MASTER_STYLE = dict(left=36, indent=0, bullet=False, before="50%", after="25%")
LAYOUT_STYLE = dict(left=52, indent=0, bullet=False, before="100%", after="20%")
WORDS = ("Abc", "Xyz")
LONG = ("Abc quick brown fox jumps over the big red barn",)


def a(name):
    return f"{{{A}}}{name}"


def body(tx, *, pads=None, fit=None, wrap=None, anchor=None):
    obj = tx.find(a("bodyPr"))
    obj.clear()
    if pads is not None:
        for k, val in zip(("lIns", "tIns", "rIns", "bIns"), pads):
            if val is not None:
                obj.set(k, str(Pt(val)))
    if fit:
        etree.SubElement(obj, a(fit[0]), fit[1])
    if wrap:
        obj.set("wrap", wrap)
    if anchor:
        obj.set("anchor", anchor)


def style(
    obj, *, left=None, indent=None, right=None, bullet=None, before=None, after=None, line=None
):
    for key, v in (("marL", left), ("marR", right), ("indent", indent)):
        if v is not None:
            obj.set(key, str(Pt(v)))
    for field, amount in (("lnSpc", line), ("spcBef", before), ("spcAft", after)):
        if amount is not None:
            group = etree.SubElement(obj, a(field))
            if amount.endswith("%"):
                etree.SubElement(group, a("spcPct"), val=str(int(amount[:-1]) * 1000))
            else:
                etree.SubElement(group, a("spcPts"), val=str(int(amount) * 100))
    if bullet:
        etree.SubElement(obj, a("buChar"), char="•")
    elif bullet is False:
        etree.SubElement(obj, a("buNone"))


def cases():
    yield "plain", {}
    for label, fields in (("master", MASTER_STYLE), ("layout", LAYOUT_STYLE)):
        yield label + "-on-slide", dict(props=fields)
        yield label + "-inherited", dict(layout=2 if label == "master" else 8, props={})
        yield label + "-insets-direct", dict(pads=MASTER_PAD if label == "master" else LAYOUT_PAD)
        yield label + "-insets-inherited", dict(layout=1 if label == "master" else 3, pads=None)
        for tag, fit in (
            ("direct", SCALE),
            ("inherited", None),
            ("stop", FIXED),
            ("replace", SHRINK),
        ):
            yield label + "-scale-" + tag, dict(layout=1 if label == "master" else 4, fit=fit, h=30)
    yield "partial", dict(layout=3, pads=(None, 0, 0, None))
    yield "partial-direct", dict(pads=(30, 0, 0, 16))
    for layout, fit in ((5, GROW), (6, SHRINK)):
        for tag, active in (("direct", fit), ("inherited", None), ("stop", FIXED)):
            yield fit[0] + "-" + tag, dict(layout=layout, fit=active, h=30)
    for tag, wrap in (("direct", "none"), ("inherited", None), ("override", "square")):
        yield "wrap-" + tag, dict(layout=7, wrap=wrap, text=LONG, w=200)
    yield "list-default", dict(layout=2, props={}, local="defPPr")
    yield "list-level", dict(layout=2, props={}, local="lvl1pPr")
    yield "layout-default", dict(layout=9, props={})
    yield "layout-points", dict(layout=10, props={})
    yield "override-pts-with-zero", dict(layout=10, props=dict(before="0%", after="0%"))
    yield "override-pct-with-points", dict(layout=8, props=dict(before="7", after="5"))
    for pct in (20, 50, 100):
        for which in ("before", "after"):
            yield f"{which}-{pct}", dict(props={**STANDARD, which: f"{pct}%"})
    for name, sizes in (
        ("small", (10, 10)),
        ("large", (40, 40)),
        ("mixed", (10, 40)),
        ("reverse", (40, 10)),
    ):
        for key in ("plain", "before", "after"):
            change = {key: "50%"} if key != "plain" else {}
            yield f"{name}-{key}", dict(sizes=sizes, props={**STANDARD, **change})
    for name, line, fit in (
        ("scale", None, SCALE),
        ("reduced", None, ("normAutofit", {"lnSpcReduction": "20000"})),
        ("multiple", "150%", FIXED),
        ("exact", "30", FIXED),
    ):
        for kind, gap in (("plain", "0"), ("percent", "50%"), ("points", "12")):
            yield name + "-" + kind, dict(props=dict(STANDARD, line=line, before=gap), fit=fit)
    for tag, left, indent, bullet in (
        ("left", 40, 0, False),
        ("hanging", 40, -40, False),
        ("bullet", 40, -40, True),
        ("positive", 0, 40, False),
    ):
        yield (
            tag,
            dict(text=LONG, w=205, props=dict(STANDARD, left=left, indent=indent, bullet=bullet)),
        )
    yield "right", dict(text=LONG, w=205, props=dict(STANDARD, right=40))
    yield "bullet-inherited", dict(text=LONG, w=205, layout=11, props={})
    yield "padding-right", dict(text=LONG, w=205, pads=(0, 0, 40, 0))
    yield "padding-bottom", dict(anchor="b", pads=MASTER_PAD)
    yield "padding-bottom-inherited", dict(anchor="b", layout=1, pads=None)
    yield "padding-right-inherited", dict(text=LONG, w=235, pads=None, layout=3)
    yield "padding-right-direct", dict(text=LONG, w=235, pads=LAYOUT_PAD)

    # Find the size used for a percentage gap next to mixed and empty lines.
    for label, middle in (
        ("rising", (("Red", 10), None, ("Blue", 30))),
        ("falling", (("Red", 30), None, ("Blue", 10))),
        ("mixed-runs", (("Red", 10), ("Blue", 30), ("Grey", 10))),
        ("empty", ()),
    ):
        for edge in ("none", "before", "after"):
            yield f"{label}-{edge}", dict(text=("Abc", middle, "Xyz"), sizes=(20, 30, 20), gap=edge)
    for key, fields in (
        ("plain", {}),
        ("none", {"bullet": False}),
        ("reset", {"bullet": False, "indent": 0}),
        ("first", {"bullet": False, "indent": 16}),
    ):
        yield f"hang-{key}", dict(text=LONG, layout=11, props=fields, w=205)
    for key, fields in (("right", {}), ("reset", {"right": 0})):
        yield f"layout-{key}", dict(text=LONG, layout=10, props=fields, w=205)
    for key, fields in (
        ("margin", {"left": 0}),
        ("indent", {"indent": -24}),
        ("positive", {"indent": 16}),
    ):
        yield f"bullet-{key}", dict(text=LONG, layout=11, props=fields, w=205)
    for key, fit in (
        ("scale", ("normAutofit", {"fontScale": "70000"})),
        ("reduction", ("normAutofit", {"lnSpcReduction": "10000"})),
    ):
        for tag, active in (("direct", fit), ("inherited", None), ("stop", FIXED)):
            yield f"{key}-alone-{tag}", dict(layout=8 if key == "scale" else 9, fit=active, h=35)


def set_text(
    slide,
    *,
    gap=None,
    props=STANDARD,
    local=None,
    pads=ZERO,
    fit=FIXED,
    wrap="square",
    anchor="t",
    text=WORDS,
    sizes=(20, 20),
):
    shapes = slide.find("p:cSld/p:spTree", NS)
    shapes.remove(shapes.find("p:sp", NS))
    shape = shapes.find("p:sp", NS)
    tx = shape.find("p:txBody", NS)
    body(tx, pads=pads, fit=fit, wrap=wrap, anchor=anchor)
    if local:
        style(etree.SubElement(tx.find(a("lstStyle")), a(local)), **LAYOUT_STYLE)
    tx.remove(tx.find(a("p")))
    for s, size in zip(text, sizes):
        para = etree.SubElement(tx, a("p"))
        fields = props
        if isinstance(s, tuple) and gap in ("before", "after"):
            fields = {**props, gap: "50%"}
        style(etree.SubElement(para, a("pPr")), **fields)
        for fragment in s if isinstance(s, tuple) else ((s, size),):
            if fragment is None:
                etree.SubElement(para, a("br"))
                continue
            value, height = fragment
            run = etree.SubElement(para, a("r"))
            rpr = etree.SubElement(run, a("rPr"), lang="en-US", sz=str(100 * height))
            etree.SubElement(rpr, a("latin"), typeface="Calibri")
            etree.SubElement(run, a("t")).text = value
        if not s:
            etree.SubElement(para, a("endParaRPr"), sz=str(100 * size))


def build(target):
    deck = Presentation()
    for name, kwargs in cases():
        slot = deck.slides.add_slide(deck.slide_layouts[1]).placeholders[1]
        slot.name = name
        slot.left = slot.top = Pt(72)
        slot.width = Pt(kwargs.get("w", 270))
        slot.height = Pt(kwargs.get("h", 250))
        slot.line.color.rgb = RGBColor(0, 0, 0)
    buf = BytesIO()
    deck.save(buf)
    parts = read_package(buf.getvalue())

    def store(path, tree):
        parts[path] = etree.tostring(tree, encoding="UTF-8", xml_declaration=True)

    def pick(tree):
        return tree.xpath('.//p:sp[p:nvSpPr/p:nvPr/p:ph[@idx="1"]]/p:txBody', namespaces=NS)[0]

    master = fromstring(parts[MASTER])
    body(pick(master), pads=MASTER_PAD, fit=SCALE)
    level = master.find("p:txStyles/p:bodyStyle/a:lvl1pPr", NS)
    level.clear()
    style(level, **MASTER_STYLE)
    store(MASTER, master)
    template = fromstring(parts[LAYOUT.format(2)])
    # Each slide has the same content slot. The selected layout determines
    # which properties it inherits from this slot or the master.
    for number in range(1, 12):
        layout = deepcopy(template)
        layout.find("p:cSld", NS).set("name", f"Test layout {number}")
        tx = pick(layout)
        fit = {
            1: None,
            4: SCALE,
            5: GROW,
            6: SHRINK,
            8: ("normAutofit", {"fontScale": "70000"}),
            9: ("normAutofit", {"lnSpcReduction": "10000"}),
        }.get(number, FIXED)
        body(
            tx,
            pads=None if number == 1 else LAYOUT_PAD if number == 3 else ZERO,
            fit=fit,
            wrap="none" if number == 7 else "square",
        )
        styles = {
            8: LAYOUT_STYLE,
            9: LAYOUT_STYLE,
            10: dict(STANDARD, before="18", after="9", right=40),
            11: dict(STANDARD, left=40, indent=-40, bullet=True),
        }
        if number in styles:
            tag = a("defPPr" if number == 9 else "lvl1pPr")
            style(etree.SubElement(tx.find(a("lstStyle")), tag), **styles[number])
        store(LAYOUT.format(number), layout)
    for i, (_, kwargs) in enumerate(cases(), 1):
        slide = fromstring(parts[SLIDE.format(i)])
        idx = kwargs.get("layout", 2)
        set_text(slide, **{k: v for k, v in kwargs.items() if k not in ("layout", "w", "h")})
        store(SLIDE.format(i), slide)
        rel_path = f"ppt/slides/_rels/slide{i}.xml.rels"
        rel = fromstring(parts[rel_path])
        rel[0].set("Target", f"../slideLayouts/slideLayout{idx}.xml")
        store(rel_path, rel)
    with ZipFile(target, "x", ZIP_DEFLATED) as z:
        for key, data in parts.items():
            z.writestr(key, data)


def letters(text):
    for paragraph in text:
        if isinstance(paragraph, str):
            yield paragraph.replace(" ", "")
        else:
            for run in paragraph:
                if run is not None:
                    yield run[0]


def measure(pdf):
    """Report the stroked frame and alphabetic glyphs, omitting bullet labels."""
    import pdfplumber

    with pdfplumber.open(pdf) as doc:
        assert len(doc.pages) == len(list(cases()))
        print(
            "page",
            "case",
            "width",
            "height",
            "x",
            "right",
            "baseline",
            "size",
            "A-X",
            "bottom",
            "letters",
            sep="\t",
        )
        for page, (name, spec) in zip(doc.pages, cases()):
            (frame,) = [rect for rect in page.rects if rect["stroke"]]
            chars = [char for char in page.chars if char["text"].isalpha()]
            expected = "".join(letters(spec.get("text", WORDS)))
            assert "".join(c["text"] for c in chars) == expected, name
            assert round(frame["width"], 2) == spec.get("w", 270)
            assert round(frame["height"], 2) == spec.get("h", 250)
            rows = {}
            for char in chars:
                rows.setdefault(round(char["matrix"][5], 1), []).append(char)
            x = [round(row[0]["x0"] - frame["x0"], 2) for row in rows.values()]
            right = [round(row[-1]["x1"] - frame["x0"], 2) for row in rows.values()]
            lines = ["".join(c["text"] for c in row) for row in rows.values()]
            first = chars[0]["matrix"][5]
            last = next((c["matrix"][5] for c in chars if c["text"] == "X"), None)
            print(
                page.page_number,
                name,
                round(frame["width"], 2),
                round(frame["height"], 2),
                "/".join(map(str, x)),
                "/".join(map(str, right)),
                round(page.height - first - frame["top"], 2),
                round(chars[0]["size"], 2),
                round(first - last, 2) if last is not None else "-",
                round(max(c["bottom"] for c in chars) - frame["top"], 2),
                "/".join(lines),
                sep="\t",
            )
            page.close()


if __name__ == "__main__":
    path = Path(sys.argv[1])
    if path.suffix == ".pdf":
        measure(path)
    elif path.suffix == ".pptx":
        build(path)
    else:
        sys.exit("Pass a new .pptx path to build or an exported .pdf to measure.")
