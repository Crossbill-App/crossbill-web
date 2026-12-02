"""Read model for the Readium locators stored on a book's highlights.

The highlights themselves belong to ``reading``; what this view answers is the
web reader's own question -- where in the EPUB do I draw this. R4.2's ingest
already derived and stored the answer, so nothing here parses a book: the read
serves a stored locator or says why there is none.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from src.application.web_reader.anchors import Locator
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId


class LocatorUnavailable(StrEnum):
    """Why a highlight has no locator, in terms a client can act on.

    ``no_ebook`` is the book's problem: it has no stored publication, so it
    cannot be opened in the reader at all and nothing is wrong with any of its
    highlights. ``unresolved`` is this one highlight's -- no locator could be
    derived for it.
    """

    NO_EBOOK = "no_ebook"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True)
class HighlightLocatorView:
    """Where one highlight is in the EPUB, or why that cannot be said.

    Exactly one of ``locator`` and ``unavailable`` is set. The locator is in
    *container* coordinates -- a router points its href at the serving URL.
    """

    highlight_id: int
    locator: Locator | None = None
    unavailable: LocatorUnavailable | None = None


@dataclass(frozen=True)
class StoredHighlightLocator:
    """One highlight's locator column, as an ingest left it."""

    highlight_id: int
    locator: Locator | None


@dataclass(frozen=True)
class BookHighlightLocators:
    """One book's live highlights in id order, and whether the book has a publication row.

    A book without one is distinct from the port answering ``None``, which
    means no such book.
    """

    has_publication: bool
    highlights: tuple[StoredHighlightLocator, ...]


@dataclass(frozen=True)
class HighlightLocatorInBook:
    """One highlight's stored locator, and whether its book has a publication row.

    A book without one is distinct from the port answering ``None``, which
    means no such highlight.
    """

    has_publication: bool
    highlight: StoredHighlightLocator


class HighlightLocatorQueryProtocol(Protocol):
    """Port reading the locator column and whether the book has a publication row."""

    async def locators_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> BookHighlightLocators | None:
        """Return the book's stored locators, or ``None`` if the user has no such book."""
        ...

    async def locator_for_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightLocatorInBook | None:
        """Return one highlight's stored locator, or ``None`` if the user has no live one."""
        ...


def locator_view(stored: StoredHighlightLocator, *, has_publication: bool) -> HighlightLocatorView:
    """Serve a highlight's stored locator, or say why there is none."""
    if not has_publication:
        return HighlightLocatorView(
            highlight_id=stored.highlight_id, unavailable=LocatorUnavailable.NO_EBOOK
        )
    if stored.locator is None:
        return HighlightLocatorView(
            highlight_id=stored.highlight_id, unavailable=LocatorUnavailable.UNRESOLVED
        )
    return HighlightLocatorView(highlight_id=stored.highlight_id, locator=stored.locator)
