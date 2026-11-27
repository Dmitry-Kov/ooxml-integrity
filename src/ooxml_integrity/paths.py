"""Document path handling shared by the checker and its commands."""
from __future__ import annotations

import contextlib
import errno
import os
import stat
from pathlib import Path
from typing import BinaryIO

DECK_SUFFIXES = (".pptx", ".potx", ".ppsx")


def same_file(a: Path, b: Path) -> bool:
    """Whether `b` is `a`: the same path once resolved, or one existing file
    under two names - a symbolic or hard link, a name its directory reads as
    the other, a mount.

    The file system answers, not the spelling. A path that names nothing is
    no other file; whether two paths that both name nothing yet would be one
    file once written is what `ReportFiles` finds out. A path that cannot be
    examined raises OSError, so that "cannot tell" never reads as "different".
    """
    try:
        if a.resolve() == b.resolve():
            return True
    except RuntimeError:
        pass  # a link loop, before Python 3.13: such a path names nothing
    first, second = _stat(a), _stat(b)
    if first is None or second is None:
        return False
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _stat(path: Path) -> os.stat_result | None:
    """What `path` names now; None if it names nothing, as `Path.exists()`
    reads that: a missing name, a file used as a directory, a link loop, a
    name Windows cannot spell (error 123). Any other failure is raised."""
    try:
        return os.stat(path)
    except OSError as e:
        if (e.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP)
                or getattr(e, "winerror", None) == 123):
            return None
        raise


class SameReportFile(ValueError):
    """Two report destinations that the file system opened as one file."""

    def __init__(self, destination: Path, other: Path) -> None:
        super().__init__(f"{destination} is the same file as {other}")
        self.destination = destination
        self.other = other


class ReportFiles:
    """Report destinations, opened together before any report is written.

    Whether two names are one file is the file system's to say, and of two
    names that do not exist yet it can say so only once one of them does. So
    each destination is opened as it is, created when it has to be and not
    emptied, and the open files are compared. Nothing is predicted from how
    the names are spelled or from what lies beside them.
    """

    def __init__(self) -> None:
        # Each open file with the file created for it, if one was.
        self._opened: list[tuple[BinaryIO, Path | None]] = []
        # The destination each opened file was asked for under, by device and inode.
        self._known: dict[tuple[int, int], Path] = {}

    def open(self, destination: Path) -> BinaryIO:
        """Open one more destination and leave what it holds in place; pass
        the result to `emptied` when its report is about to be written.

        Raises SameReportFile if it is a file already opened here, OSError if
        it cannot be opened or compared. Either way everything opened here is
        closed again, so a refused run leaves nothing behind and nothing
        changed.
        """
        try:
            handle, created = _open_as_is(destination)
            self._opened.append((handle, created))
            found = os.fstat(handle.fileno())
            identity = found.st_dev, found.st_ino
            if identity in self._known:
                raise SameReportFile(destination, self._known[identity])
            self._known[identity] = destination
        except BaseException:
            self.close()
            raise
        return handle

    def close(self) -> None:
        """Close what is still open, and remove a file that was created here
        and given nothing: its report was refused or could not be written.

        Whoever writes a report flushes it, so nothing is left here that
        could fail to reach the file.
        """
        opened, self._opened = self._opened, []
        self._known = {}
        for handle, _ in opened:
            with contextlib.suppress(OSError):
                handle.close()
        for _, created in opened:
            with contextlib.suppress(OSError):
                if created is not None and os.path.getsize(created) == 0:
                    os.unlink(created)


def emptied(handle: BinaryIO) -> BinaryIO:
    """A destination from `ReportFiles.open`, emptied to take its report."""
    if stat.S_ISREG(os.fstat(handle.fileno()).st_mode):  # not a pipe or a terminal
        handle.truncate(0)
    return handle


def _open_as_is(path: Path) -> tuple[BinaryIO, Path | None]:
    """Open `path` for writing without emptying it. The second value is the
    file that doing so created, if it created one."""
    try:
        return open(path, "xb"), path
    except FileExistsError:
        pass
    # The name is taken: by a file to write over, or by a link to a file that
    # does not exist yet and is created now.
    target = None if os.path.exists(path) else Path(os.path.realpath(path))
    return open(path, "ab"), target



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
