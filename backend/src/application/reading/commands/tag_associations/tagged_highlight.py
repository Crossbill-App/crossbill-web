"""What the tag association use cases share: finding the highlight and reading it back."""

from src.application.common.ownership import require_belongs_to_book
from src.application.reading.protocols.highlight_repository import (
    HighlightRepositoryProtocol,
)
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId
from src.domain.learning.entities.flashcard import Flashcard
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.domain.reading.services.highlight_style_resolver import ResolvedLabel
from src.domain.tagging.entities.tag import Tag

TaggedHighlight = tuple[Highlight, list[Flashcard], list[Tag], dict[int, ResolvedLabel]]


async def require_highlight_in_book(
    highlight_repository: HighlightRepositoryProtocol,
    book_id: BookId,
    highlight_id: HighlightId,
    user_id: UserId,
) -> Highlight:
    """Load a user's highlight, raising ``HighlightNotFoundError`` unless it is in the book."""
    highlight = await highlight_repository.find_by_id(highlight_id, user_id)
    if not highlight:
        raise HighlightNotFoundError(highlight_id.value)
    require_belongs_to_book(highlight, book_id, lambda: HighlightNotFoundError(highlight_id.value))
    return highlight


async def load_tagged_highlight(
    highlight_repository: HighlightRepositoryProtocol,
    label_resolution_service: LabelResolutionService | None,
    highlight_id: HighlightId,
    user_id: UserId,
) -> TaggedHighlight:
    """Read a highlight back with its flashcards, tags and the book's labels."""
    result = await highlight_repository.find_by_id_with_relations(highlight_id, user_id)
    if not result:
        raise HighlightNotFoundError(highlight_id.value)
    highlight, flashcards, tags = result

    labels: dict[int, ResolvedLabel] = {}
    if label_resolution_service is not None:
        labels = await label_resolution_service.resolve_for_book(user_id, highlight.book_id)

    return highlight, flashcards, tags, labels
