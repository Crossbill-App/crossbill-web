"""
Use case for adding a tag to a highlight by name (get-or-create pattern).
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
from src.domain.tagging.entities.tag import Tag

logger = structlog.get_logger(__name__)


class AddTagToHighlightByNameUseCase:
    """Use case for adding a tag to a highlight by name (get-or-create pattern)."""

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
        self, book_id: int, highlight_id: int, tag_name: str, user_id: int
    ) -> TaggedHighlight:
        """
        Add tag by name, creating if it doesn't exist (get-or-create pattern).

        Args:
            book_id: ID of the book
            highlight_id: ID of the highlight
            tag_name: Name of the tag
            user_id: ID of the user

        Returns:
            Tuple of (Highlight, Flashcards, Tags, Labels)

        Raises:
            HighlightNotFoundError: If the user has no such highlight in the book
        """
        highlight_id_vo = HighlightId(highlight_id)
        user_id_vo = UserId(user_id)
        book_id_vo = BookId(book_id)

        highlight = await require_highlight_in_book(
            self.highlight_repository, book_id_vo, highlight_id_vo, user_id_vo
        )

        # Get or create tag
        tag = await self.tag_repository.find_by_book_and_name(book_id_vo, tag_name, user_id_vo)
        if not tag:
            # Create new tag
            tag = Tag.create(
                user_id=user_id_vo,
                book_id=book_id_vo,
                name=tag_name,
            )

        # Use domain entity to validate
        highlight.add_tag(tag.book_id)

        # Persist association via repository
        tag = await self.tag_repository.save(tag)
        tag_id_vo = TagId(tag.id.value)
        added = await self.highlight_store.add_tag_to_highlight(
            highlight_id_vo, tag_id_vo, user_id_vo
        )
        await self.transaction.commit()
        if added:
            logger.info(
                "added_tag_to_highlight_by_name",
                highlight_id=highlight_id,
                tag_id=tag.id.value,
                tag_name=tag_name,
            )

        return await load_tagged_highlight(
            self.highlight_repository, self.label_resolution_service, highlight_id_vo, user_id_vo
        )
