"""The unit the scanner reads: one piece of text with an id people can look up."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Record:
    """One text. ``field`` is a column name, ``path`` a file path relative to the scanned folder."""

    id: str
    text: str
    field: str = ""
    path: str = ""
    markdown: bool = False
