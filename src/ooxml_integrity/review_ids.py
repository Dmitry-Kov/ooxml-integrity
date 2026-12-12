"""Numeric identity of WordprocessingML comments, notes and revisions."""
from __future__ import annotations

import re

_DECIMAL_ID = re.compile(r"\A[+-]?[0-9]+\Z")


def decimal_id(value: str | None) -> str | None:
    """Canonical decimal spelling, or None for a missing or invalid w:id."""
    if value is None:
        return None
    stripped = value.strip(" \t\r\n")
    if not _DECIMAL_ID.fullmatch(stripped):
        return None
    digits = stripped.lstrip("+-").lstrip("0")
    if not digits:
        return "0"
    return "-" + digits if stripped.startswith("-") else digits
