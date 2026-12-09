"""Read model for the highlight-label lists.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.
"""

from dataclasses import dataclass
from typing import Protocol

from src.domain.common.value_objects.ids import BookId, UserId


@dataclass(frozen=True)
class BookHighlightLabelView:
    """One colour a book's live highlights are drawn in, with what it is called there.

    ``label`` is the book's own label for the colour and ``global_label`` the
    reader's global one, which the colour wears while the book has none.
    """

    color: str
    display_color: str
    label: str | None
    global_label: str | None
    highlight_count: int


@dataclass(frozen=True)
class GlobalHighlightLabelView:
    """One labelable colour with the reader's global label for it, if they gave one."""

    color: str
    display_color: str
    label: str | None


class HighlightLabelQueryProtocol(Protocol):
    """Port for reading highlight-label lists."""

    async def list_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[BookHighlightLabelView, ...] | None:
        """Return the colours in use in a book, or ``None`` if the user has no such book."""
        ...

    async def list_global(self, user_id: UserId) -> tuple[GlobalHighlightLabelView, ...]:
        """Return every labelable colour with the user's global label for it."""
        ...
