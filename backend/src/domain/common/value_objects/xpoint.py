"""
XPoint value objects for EPUB position tracking.

An xpoint is KOReader's string for a position in an EPUB, such as
``/body/DocFragment[12]/body/div/p[88]/text().223``. The domain keeps the string
as stored; whether it names a place in a book is for the book's locations to say.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Self


@dataclass(frozen=True)
class XPoint:
    """A KOReader xpoint string, kept verbatim: KOReader recognises its own highlights
    by comparing the strings, so the spelling it sent is the one handed back."""

    value: str

    @classmethod
    def parse(cls, xpoint: str) -> Self:
        return cls(xpoint)

    def to_string(self) -> str:
        return self.value


@dataclass(frozen=True)
class XPointRange:
    """The xpoints a highlight or a reading session starts and ends at."""

    start: XPoint
    end: XPoint

    @classmethod
    def parse(cls, start_xpoint_str: str, end_xpoint_str: str) -> Self:
        return cls(start=XPoint.parse(start_xpoint_str), end=XPoint.parse(end_xpoint_str))
