"""
Use case for removing a tag from a highlight.
"""

import structlog

from src.application.common.transaction import Transaction
from src.application.reading.commands.tag_associations.tagged_highlight import (
    TaggedHighlight,
    load_tagged_highlight,
    require_highlight_in_book,
)
from src.application.reading.protocols.highlight_repository import (
    HighlightRepositoryProtocol,
)
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, HighlightId, TagId, UserId

logger = structlog.get_logger(__name__)


class RemoveTagFromHighlightUseCase:
    """Use case for removing a tag from a highlight."""

    def __init__(
        self,
        highlight_repository: HighlightRepositoryProtocol,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        label_resolution_service: LabelResolutionService | None = None,
    ) -> None:
        self.highlight_repository = highlight_repository
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.label_resolution_service = label_resolution_service

    async def remove_tag(
        self, book_id: int, highlight_id: int, tag_id: int, user_id: int
    ) -> TaggedHighlight:
        """
        Remove a tag from a highlight.

        Args:
            book_id: ID of the book the highlight is in
            highlight_id: ID of the highlight
            tag_id: ID of the tag to remove
            user_id: ID of the user

        Returns:
            Tuple of (Highlight, Flashcards, Tags, Labels)

        Raises:
            HighlightNotFoundError: If the user has no such highlight in the book
        """
        highlight_id_vo = HighlightId(highlight_id)
        tag_id_vo = TagId(tag_id)
        user_id_vo = UserId(user_id)

        await require_highlight_in_book(
            self.highlight_repository, BookId(book_id), highlight_id_vo, user_id_vo
        )

        # Remove association via repository
        removed = await self.highlight_store.remove_tag_from_highlight(
            highlight_id_vo, tag_id_vo, user_id_vo
        )
        await self.transaction.commit()
        if removed:
            logger.info("removed_tag_from_highlight", highlight_id=highlight_id, tag_id=tag_id)

        return await load_tagged_highlight(
            self.highlight_repository, self.label_resolution_service, highlight_id_vo, user_id_vo
        )
