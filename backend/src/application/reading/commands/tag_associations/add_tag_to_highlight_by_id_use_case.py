"""
Use case for adding an existing tag to a highlight by ID.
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
from src.application.tagging.protocols.tag_repository import (
    TagRepositoryProtocol,
)
from src.domain.common.value_objects.ids import BookId, HighlightId, TagId, UserId
from src.domain.tagging.exceptions import TagNotFoundError

logger = structlog.get_logger(__name__)


class AddTagToHighlightByIdUseCase:
    """Use case for adding an existing tag to a highlight by ID."""

    def __init__(
        self,
        highlight_repository: HighlightRepositoryProtocol,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        tag_repository: TagRepositoryProtocol,
        label_resolution_service: LabelResolutionService | None = None,
    ) -> None:
        self.highlight_repository = highlight_repository
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.tag_repository = tag_repository
        self.label_resolution_service = label_resolution_service

    async def add_tag(
        self, book_id: int, highlight_id: int, tag_id: int, user_id: int
    ) -> TaggedHighlight:
        """
        Add an existing tag to a highlight.

        Args:
            book_id: ID of the book the highlight is in
            highlight_id: ID of the highlight
            tag_id: ID of the tag to add
            user_id: ID of the user

        Returns:
            Tuple of (Highlight, Flashcards, Tags, Labels)

        Raises:
            HighlightNotFoundError: If the user has no such highlight in the book
            TagNotFoundError: If the user has no such tag
            TagFromAnotherBookError: If the tag belongs to another book
        """
        highlight_id_vo = HighlightId(highlight_id)
        tag_id_vo = TagId(tag_id)
        user_id_vo = UserId(user_id)

        highlight = await require_highlight_in_book(
            self.highlight_repository, BookId(book_id), highlight_id_vo, user_id_vo
        )

        tag = await self.tag_repository.find_by_id(tag_id_vo, user_id_vo)
        if not tag:
            raise TagNotFoundError(tag_id)

        # Use domain entity to validate
        highlight.add_tag(tag.book_id)

        # Persist association via repository
        added = await self.highlight_store.add_tag_to_highlight(
            highlight_id_vo, tag_id_vo, user_id_vo
        )
        await self.transaction.commit()
        if added:
            logger.info("added_tag_to_highlight", highlight_id=highlight_id, tag_id=tag_id)

        return await load_tagged_highlight(
            self.highlight_repository, self.label_resolution_service, highlight_id_vo, user_id_vo
        )
