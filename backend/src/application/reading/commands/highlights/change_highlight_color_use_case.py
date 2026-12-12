"""Change the colour one highlight is drawn in."""

import structlog

from src.application.common.ownership import require_book
from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.reading.protocols.highlight_repository import HighlightRepositoryProtocol
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects import BookId, HighlightId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.domain.reading.value_objects.highlight_label import LabelableColor

logger = structlog.get_logger(__name__)


class ChangeHighlightColorUseCase:
    """Draw one highlight in another of the labelable colours.

    The colour is the highlight's own, so only this highlight changes; its label
    follows from the colour.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        highlight_repository: HighlightRepositoryProtocol,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        label_resolution_service: LabelResolutionService,
    ) -> None:
        self.book_repository = book_repository
        self.highlight_repository = highlight_repository
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.label_resolution_service = label_resolution_service

    async def execute(
        self,
        book_id: int,
        highlight_id: int,
        user_id: int,
        color: LabelableColor,
        drawing_style: str | None = None,
    ) -> tuple[Highlight, str | None]:
        """Recolour one highlight, and say which label it now wears.

        Args:
            book_id: The book the highlight is in.
            highlight_id: The highlight to recolour.
            user_id: Whose highlight it is.
            color: The colour to draw it in.
            drawing_style: The drawing style to draw it with; the highlight keeps its
                own when this is omitted.

        Returns:
            The stored highlight and the label its colour resolves to in the book.

        Raises:
            BookNotFoundError: If the user has no such book.
            HighlightNotFoundError: If the book holds no such live highlight.
        """
        user = UserId(user_id)
        book = BookId(book_id)
        await require_book(self.book_repository, book, user)

        highlight = await self.highlight_repository.find_by_id(HighlightId(highlight_id), user)
        # A highlight of another book is as good as missing: from here the two
        # are indistinguishable, which is the answer a wrong book_id deserves.
        if highlight is None or highlight.book_id != book or highlight.is_deleted():
            raise HighlightNotFoundError(highlight_id)

        highlight.recolor(color, drawing_style)
        [saved] = await self.highlight_store.save_all([highlight])
        await self.transaction.commit()

        logger.info(
            "highlight_recoloured", book_id=book_id, highlight_id=highlight_id, color=color.value
        )

        labels = await self.label_resolution_service.resolve_for_book(user, book)
        return saved, labels.get(saved.color)
