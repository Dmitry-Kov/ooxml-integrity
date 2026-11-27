"""Document path handling shared by the checker and its commands."""
from __future__ import annotations

import os
import stat
import unicodedata
from pathlib import Path

DECK_SUFFIXES = (".pptx", ".potx", ".ppsx")


def same_file(a: Path, b: Path) -> bool:
    """Whether `b` is `a`: the same path once resolved, or the same file
    through a symbolic or hard link, a case-insensitive name or a mount.

    Two paths that are not files yet are the same when writing one would
    create the other: there is nothing to compare, so two reports named
    `Report.json` and `report.json` are told apart by what their directory
    does with case. Names that differ only in how their accented letters are
    composed always count as one, as APFS and HFS+ read them.
    """
    try:
        first, second = a.resolve(), b.resolve()
    except (OSError, RuntimeError):
        return False
    if first == second:
        return True
    found, other = _stat(a), _stat(b)
    if found is None or other is None:
        # With only one of them present the other name found nothing, so it
        # is not a second spelling of the first.
        return found is None and other is None and _same_new_file(first, second)
    return (found.st_dev, found.st_ino) == (other.st_dev, other.st_ino)


def _stat(path: Path) -> os.stat_result | None:
    try:
        return os.stat(path)
    except OSError:
        return None


def _same_new_file(a: Path, b: Path) -> bool:
    """Whether resolved `a` and `b`, neither of which exists, would be one
    file once written: one directory, and one name as that directory reads it."""
    composed = [unicodedata.normalize("NFC", path.name) for path in (a, b)]
    if (composed[0].casefold() != composed[1].casefold()
            or not same_file(a.parent, b.parent)):
        return False
    # The same letters in the same case. Whether a directory tells a composed
    # letter from a decomposed one cannot be seen without writing, so they are
    # never treated as two names.
    return composed[0] == composed[1] or _ignores_case(a.parent)


def _other_case(name: str) -> str | None:
    """`name` with its case swapped, if that is sure to be another spelling
    of it: only ASCII letters change case the same way on every file system."""
    swapped = name.swapcase()
    return swapped if name.isascii() and swapped != name else None


def _ignores_case(directory: Path) -> bool:
    """Whether `directory` finds a name in any case. Nothing is created to
    find out.

    A name that exists is looked up in the other case: a case-sensitive
    directory does not find it, unless it holds both spellings. A directory
    with no such name is judged by its own name in its parent, then by the
    parent in the same way, as far up as its device goes. With no evidence at
    all the answer is yes: a refused report path costs less than a report
    written over another one.
    """
    try:
        device = os.stat(directory).st_dev
    except OSError:
        return True
    current = directory
    while True:
        try:
            names = os.listdir(current)
        except OSError:
            names = []
        present = set(names)
        for name in names:
            swapped = _other_case(name)
            if swapped is not None:
                return swapped not in present and os.path.lexists(current / swapped)

        parent = current.parent
        try:
            if parent == current or os.stat(parent).st_dev != device:
                return True
            here = os.lstat(current)
        except OSError:
            return True
        swapped = _other_case(current.name)
        if swapped is not None:
            try:
                there = os.lstat(parent / swapped)
            except OSError:
                return False
            return (here.st_dev, here.st_ino) == (there.st_dev, there.st_ino)
        current = parent


def check_report_destination(destination: Path, inputs: list[Path]) -> None:
    """Refuse run inputs, shared files and existing documents as report destinations."""
    for source in inputs:
        if same_file(source, destination):
            raise ValueError(f"{destination} points to input file {source}. "
                             "Choose a separate report path.")

    try:
        existing = destination.stat()
    except FileNotFoundError:
        return
    # Another name for the file may be a document outside this run.
    if existing.st_nlink > 1 and not stat.S_ISDIR(existing.st_mode):
        raise ValueError(f"{destination} has multiple hard links. Choose a separate report path.")

    # A shell-expanded glob can put the first document in the output argument.
    if stat.S_ISREG(existing.st_mode):
        suffixes = (".docx", *DECK_SUFFIXES)
        if destination.suffix.lower() in suffixes or destination.resolve().suffix.lower() in suffixes:
            raise ValueError(f"refusing to overwrite {destination}. "
                             "Put the input files first and use a separate report path.")
