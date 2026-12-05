"""What one read of an uploaded EPUB yields."""

from dataclasses import dataclass

from src.application.web_reader.publications import ParsedPublication
from src.domain.library.entities.epub_metadata import EpubMetadata


@dataclass(frozen=True)
class ParsedEpub:
    """Everything an upload takes from an EPUB's package, read from one open archive.

    Attributes:
        metadata: The fields the book is named by.
        cover: The cover image's bytes, or ``None`` when the EPUB names none or
            the one it names cannot be read.
        publication: The web reader's index, whose table of contents the book's
            chapters are read from.
    """

    metadata: EpubMetadata
    cover: bytes | None
    publication: ParsedPublication
