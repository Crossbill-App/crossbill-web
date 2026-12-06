"""Read model for the Readium locators stored on a book's highlights.

The highlights themselves belong to ``reading``; what this view answers is the
web reader's own question -- where in the EPUB do I draw this. Every write of a
highlight stores its locator, so nothing here parses a book: the read serves the
stored locator, or none for a highlight whose range has no single locator.
"""

from dataclasses import dataclass
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId


@dataclass(frozen=True)
class HighlightLocatorView:
    """Where one highlight is in the EPUB; ``locator`` is ``None`` when the highlight's
    range has no single locator, its ends lying in two documents of the book.

    The locator is in *container* coordinates -- a router points its href at
    the serving URL.
    """

    highlight_id: int
    locator: Locator | None


class HighlightLocatorQueryProtocol(Protocol):
    """Port reading the locator column of a book's highlights."""

    async def locators_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> list[HighlightLocatorView] | None:
        """Return each live highlight's stored locator in id order, or ``None`` if no such book."""
        ...

    async def locator_for_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightLocatorView | None:
        """Return one highlight's stored locator, or ``None`` if the user has no live one."""
        ...
