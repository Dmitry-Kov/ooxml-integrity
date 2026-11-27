"""Publish the Action's reports after checking their destinations."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from ooxml_integrity.paths import (
    ReportFiles, SameReportFile, check_report_destination, emptied,
)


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

    copies: list[tuple[Path, Path]] = []
    for option, source, name in (("--sarif", sarif, os.environ["OOXML_SARIF"]),
                                 ("json-report", report, os.environ["OOXML_JSON_REPORT"])):
        if not name:
            continue
        destination = Path(name)
        try:
            check_report_destination(destination, inputs)
        except ValueError as exc:
            raise ValueError(f"{option}: {exc}") from exc
        if destination.is_dir():
            raise ValueError(f"{option}: {destination} is a directory")
        copies.append((source, destination))

    # Both destinations are opened before either report is copied: only the
    # file system can say that two names, new ones included, are one file.
    reports = ReportFiles()
    try:
        try:
            opened = [(source, reports.open(destination)) for source, destination in copies]
        except SameReportFile as exc:
            raise ValueError("json-report and --sarif must use separate paths") from exc
        for source, handle in opened:
            with source.open("rb") as stream, emptied(handle):
                shutil.copyfileobj(stream, handle)
    finally:
        reports.close()


if __name__ == "__main__":
    try:
        publish(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"ooxml-integrity: {exc}")
