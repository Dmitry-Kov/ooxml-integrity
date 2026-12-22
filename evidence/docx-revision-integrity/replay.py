"""Replay the Redlines captures against the checkout, leaving the 0.15.0 record intact."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
KIT = HERE.parent / "docx-redlines-320"


def expected(row):
    """Predict only the additions from independently recorded XML observations.

    Each comparison here has at most one named move and one range per side.
    All bare deletions in this set have unprotected literal trailing spaces.
    """
    sides = row["moveFrom"], row["moveTo"]
    additions = ["TXT003/warn"] * int(row["bare_del"])
    additions += ["REV005/error" for side in sides if side.endswith("-missing")]
    if bool(sides[0]) != bool(sides[1]):
        additions.append("REV006/error")
    return dict(
        row,
        findings=" ".join(sorted(row["findings"].split() + additions)),
        exit="1" if any(a.endswith("/error") for a in additions) else row["exit"],
    )


def check_outputs(probe, runs=None):
    """Keep every original field check, including all previous findings and hashes."""
    rows = probe["read_csv"]("observations.csv")
    index = {(r["engine"], r["case"]): r for r in rows}
    if len(index) != len(rows):
        raise ValueError("Duplicate comparison")
    if runs is None:
        engines = probe["read_json"](KIT / "engines.json")
        paths = [p for engine in engines for p in (probe["FILES"] / engine).glob("*.docx")]
    else:
        paths = [runs / engine / (case + ".docx") for engine, case in index]

    stats = {}
    for path in sorted(paths):
        engine, case = path.parent.name, path.stem
        row = index[engine, case]
        result = probe["measure"](probe["original"](case), path)
        probe["check_row"](expected(row), result)
        counts = stats.setdefault(engine, Counter())
        counts["outputs"] += 1
        codes = {pair.split("/")[0] for pair in result["findings"].split()}
        hits = codes.intersection({"TXT003", "REV005", "REV006", "REV007"})
        counts.update(hits)
        counts["any"] += bool(hits)
        counts["new_exit_1"] += row["exit"] == "0" and result["exit"] == 1
    return stats


def replay(runs=None):
    probe = runpy.run_path(str(KIT / "evaluate.py"))
    probe["check_archive"]()
    probe["check_controls"]()
    probe["check_word"]()
    result = {"archived": check_outputs(probe)}
    if runs is not None:
        result["captures"] = check_outputs(probe, runs)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, help="Parent directory of the five engine captures")
    with redirect_stdout(sys.stderr):
        measurements = replay(parser.parse_args().runs)
    print(json.dumps(measurements, indent=2, sort_keys=True))
