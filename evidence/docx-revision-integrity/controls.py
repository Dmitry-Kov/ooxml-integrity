"""Paired controls and mutations of existing public DOCX files, entirely in memory."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree

from corpus import CODES, REDLINES, SNAPSHOT, documents
from ooxml_integrity import LoadedPackage, check
from ooxml_integrity.archive import read_package
from ooxml_integrity.comments import W, main_part, story_parts
from ooxml_integrity.xmlutil import alternative_branch, fromstring

SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def repack(parts, part, root):
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_DEFLATED) as output:
        for name, data in parts.items():
            if name == part:
                data = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
            output.writestr(name, data)
    return result.getvalue()


def variations(parts):
    """Use one directly protected edge per file and the single-move fixture family."""
    tested_space = False
    for part in story_parts(parts, main_part(parts)):
        root = fromstring(parts[part])
        if not tested_space:
            for node in root.iter(W + "delText"):
                text = node.text or ""
                if (node.get(SPACE) != "preserve" or text == text.strip(" \t\r\n")
                        or alternative_branch(node)):
                    continue
                parent = node.getparent()
                if parent is None or parent.tag != W + "r":
                    raise ValueError("Expected deleted text inside a run")
                del node.attrib[SPACE]
                parent.set(SPACE, "preserve")
                yield "inherited", part, root, []
                node.set(SPACE, "default")
                yield "override", part, root, ["TXT003/warn"]
                tested_space = True
                root = fromstring(parts[part])
                break

        def primary(tag):
            return [n for n in root.iter(W + tag) if not alternative_branch(n)]

        sources = primary("moveFromRangeStart")
        if not sources:
            continue
        start, = sources
        target, = primary("moveToRangeStart")
        end, = primary("moveFromRangeEnd")
        if (start.get(W + "name") != target.get(W + "name")
                or start.get(W + "id") != end.get(W + "id")):
            raise ValueError("Expected the intact Word move")
        start.set(W + "id", "+000201")
        end.set(W + "id", "201")
        for node in (start, target):
            node.set(W + "name", "newPair")
        yield "renamed", part, root, []
        end.getparent().remove(end)
        yield "no_end", part, root, ["REV005/error"]
        start.getparent().remove(start)
        yield "no_boundaries", part, root, ["REV006/error", "REV007/error"]
        for node in primary("moveFrom"):
            node.getparent().remove(node)
        yield "no_source", part, root, ["REV006/error"]


def measure():
    seen = set()
    controls, mutations = Counter(), Counter()
    mismatches = []
    for path, data in documents():
        digest = sha256(data).digest()
        if path.startswith(REDLINES) or digest in seen:
            continue
        seen.add(digest)
        parts = read_package(data)
        for case, part, root, expected in variations(parts):
            package = LoadedPackage.open(repack(parts, part, root))
            found = check(package)
            if (any(name not in package.trees for name in package.stories)
                    or any(f.code == "INT001" for f in found)):
                raise ValueError(f"Incomplete check at {path} / {case}")
            observed = sorted((f"{f.code}/{f.severity.value}", f.part)
                              for f in found if f.code in CODES)
            group = mutations if expected else controls
            group[case] += 1
            if observed != [(code, part) for code in expected]:
                mismatches.append([path, case, part, expected, observed])
    return {
        "snapshot": SNAPSHOT, "distinct_screened": len(seen),
        "controls": controls, "mutations": mutations,
        "control_count": sum(controls.values()), "mutation_count": sum(mutations.values()),
        "mismatches": mismatches,
    }


if __name__ == "__main__":
    results = measure()
    print(json.dumps(results, indent=2, sort_keys=True))
    if results["mismatches"]:
        raise SystemExit(1)
