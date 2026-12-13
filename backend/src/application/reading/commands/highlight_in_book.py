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
