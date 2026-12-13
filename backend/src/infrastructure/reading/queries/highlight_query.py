"""Reads one highlight for the response a tag change answers with."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, noload

from src.application.common.queries.highlight_row import HighlightRow
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId
from src.infrastructure.common.queries.row_mappers import highlight_row
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class HighlightQuery:
    """Serves one highlight from one select plus label resolution."""

    def __init__(self, db: AsyncSession, label_resolution_service: LabelResolutionService) -> None:
        self.db = db
        self.label_resolution_service = label_resolution_service

    async def get_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightRow | None:
        """The chapter is not loaded: the tag responses have never named it.

        populate_existing, so links a statement wrote earlier in the request are read as
        stored; call it only after the request's writes commit.
        """
        result = await self.db.execute(
            select(HighlightORM)
            .options(
                joinedload(HighlightORM.flashcards),
                joinedload(HighlightORM.tags),
                noload(HighlightORM.chapter),
            )
            .where(HighlightORM.id == highlight_id.value, HighlightORM.user_id == user_id.value),
            execution_options={"populate_existing": True},
        )
        row = result.unique().scalar_one_or_none()
        if row is None:
            return None
        labels = await self.label_resolution_service.resolve_for_book(user_id, BookId(row.book_id))
        return highlight_row(row, labels)
