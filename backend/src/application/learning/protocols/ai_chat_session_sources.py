"""The Sources a reply in an AI Chat Session can cite."""

from dataclasses import dataclass
from typing import Literal, NewType

#: Names a Source within one AI Chat Session, such as ``s3``.
SourceId = NewType("SourceId", str)


@dataclass(frozen=True)
class SourceBook:
    """The Book a Source is opened in."""

    id: int
    title: str


@dataclass(frozen=True)
class HighlightSource:
    highlight_id: int
    book: SourceBook
    chapter_name: str | None
    text: str
    kind: Literal["highlight"] = "highlight"


@dataclass(frozen=True)
class NoteSource:
    """A Note. Without a book it has no view to open in."""

    note_id: int
    book: SourceBook | None
    title: str
    text: str
    kind: Literal["note"] = "note"


@dataclass(frozen=True)
class DigestSource:
    """A Chapter Digest, named by its Chapter, which is where it opens."""

    chapter_id: int
    book: SourceBook
    chapter_name: str
    text: str
    kind: Literal["digest"] = "digest"


@dataclass(frozen=True)
class BookTextSource:
    """A Chunk, named by its xpoints, so that it still opens once the Book is indexed again."""

    book: SourceBook
    chapter_name: str | None
    start_xpoint: str
    end_xpoint: str
    text: str
    overlaps_highlight: bool
    kind: Literal["book_text"] = "book_text"


Source = HighlightSource | NoteSource | DigestSource | BookTextSource


@dataclass(frozen=True)
class CitedSource:
    """A Source with the id that the reply's markers name it by."""

    id: SourceId
    source: Source
