from typing import Protocol

from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange


class BookOffsets(Protocol):
    """The Character Offsets of one opened book."""

    @property
    def length(self) -> CharacterOffset: ...

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        """The offset the xpoint names, or ``None`` when it names no place in this book."""
        ...

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        """The characters between the two xpoints, or ``None`` when either names no
        place in this book or the end comes before the start."""
        ...


class BookOffsetsServiceProtocol(Protocol):
    def open(self, epub_content: bytes) -> BookOffsets:
        """Raises UnreadableEpubError when the EPUB cannot be read."""
        ...
