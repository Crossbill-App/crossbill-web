"""What one read of an uploaded EPUB yields."""

from dataclasses import dataclass

from src.domain.library.entities.epub_metadata import EpubMetadata


@dataclass(frozen=True)
class TocEntry:
    """One line of the EPUB's table of contents, with the lines nested under it.

    Attributes:
        title: The entry's text.
        href: Where it points: a path inside the EPUB container, relative to the
            container root and percent-encoded, possibly carrying a fragment.
            ``None`` for a heading that links nowhere.
        children: The entries nested below this one, in reading order.
    """

    title: str
    href: str | None
    children: tuple["TocEntry", ...] = ()


@dataclass(frozen=True)
class ParsedEpub:
    """Everything an upload takes from an EPUB's package, read from one open archive.

    Attributes:
        metadata: The fields the book is named by.
        cover: The cover image's bytes, or ``None`` when the EPUB names none or
            the one it names cannot be read.
        toc: The table of contents the book's chapters are read from, nested.
    """

    metadata: EpubMetadata
    cover: bytes | None
    toc: tuple[TocEntry, ...]
