"""Finding the highlight a command on one book changes."""

from src.application.common.ownership import require_belongs_to_book
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError


async def require_highlight_in_book(
    highlight_store: HighlightStoreProtocol,
    book_id: BookId,
    highlight_id: HighlightId,
    user_id: UserId,
) -> Highlight:
    """Load a user's highlight, raising ``HighlightNotFoundError`` unless it is in the book."""
    highlight = await highlight_store.find_by_id(highlight_id, user_id)
    if not highlight:
        raise HighlightNotFoundError(highlight_id.value)
    require_belongs_to_book(highlight, book_id, lambda: HighlightNotFoundError(highlight_id.value))
    return highlight


async def require_live_highlight_for_update(
    highlight_store: HighlightStoreProtocol,
    book_id: BookId,
    highlight_id: HighlightId,
    user_id: UserId,
) -> Highlight:
    """Load and lock a highlight to change, raising ``HighlightNotFoundError`` unless it is live.

    ``save_all`` writes every column, so without the lock a concurrent change to
    the highlight would be written back to what it was.
    """
    found = await highlight_store.find_by_ids_in_book(user_id, book_id, [highlight_id])
    highlight = next(iter(found), None)
    if highlight is None or highlight.is_deleted():
        raise HighlightNotFoundError(highlight_id.value)
    return highlight
