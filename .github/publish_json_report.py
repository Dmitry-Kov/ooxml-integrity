"""Publish the Action's reports after checking their destinations."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from ooxml_integrity.paths import check_report_destination, check_report_spelling, same_file


def publish(report: Path, sarif: Path) -> None:
    with report.open("rb") as stream:
        data = json.load(stream)
    inputs = [Path(entry["path"]) for entry in data["files"]]
    against = os.environ["OOXML_AGAINST"]
    if against:
        inputs.append(Path(against))
    # In discovery mode the checker records the config it actually selected.
    config = os.environ["OOXML_CONFIG"]
    if config == "none":
        config = ""
    elif not config:
        config = data["config"] or ""
    inputs.extend(Path(name) for name in (os.environ["OOXML_BASELINE"], config) if name)

    copies: list[tuple[str, Path, Path]] = []
    for option, source, name in (("--sarif", sarif, os.environ["OOXML_SARIF"]),
                                 ("json-report", report, os.environ["OOXML_JSON_REPORT"])):
        if not name:
            continue
        destination = Path(name)
        try:
            # `Path` has already dropped a trailing separator or `/.`.
            check_report_spelling(name)
            check_report_destination(destination, inputs)
        except ValueError as exc:
            raise ValueError(f"{option}: {exc}") from exc
        if destination.is_dir():
            raise ValueError(f"{option}: {destination} is a directory")
        if any(same_file(destination, other) for _, _, other in copies):
            raise ValueError("json-report and --sarif must use separate paths")
        copies.append((option, source, destination))

    written: list[tuple[str, Path]] = []
    for option, source, destination in copies:
        for previous_option, previous_destination in written:
            try:
                same = os.path.samefile(previous_destination, destination)
            except FileNotFoundError:
                same = False
            if same:
                raise ValueError(
                    f"{option}: {destination} is the same file as {previous_option} "
                    f"{previous_destination}; {option} report was not written"
                )
        shutil.copyfile(source, destination)
        written.append((option, destination))


if __name__ == "__main__":
    try:
        publish(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"ooxml-integrity: {exc}")
