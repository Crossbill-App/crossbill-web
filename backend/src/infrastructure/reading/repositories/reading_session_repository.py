"""
Domain-centric repository for ReadingSession aggregate.

Returns domain entities instead of ORM models.
Uses ReadingSessionMapper internally for conversions.
"""

import logging
from collections.abc import Mapping

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.domain.common.value_objects import (
    BookId,
    ReadingSessionId,
    UserId,
)
from src.domain.reading.entities.reading_session import ReadingSession
from src.infrastructure.reading.mappers.reading_session_mapper import ReadingSessionMapper
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM

logger = logging.getLogger(__name__)


class ReadingSessionRepository:
    """Repository for ReadingSession persistence (domain-centric)."""

    def __init__(self, db: AsyncSession) -> None:
        """
        Initialize repository.

        Args:
            db: SQLAlchemy async database session
        """
        self.db = db
        self.mapper = ReadingSessionMapper()

    async def find_by_book_id(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> list[ReadingSession]:
        """
        Get reading sessions for a book with pagination.

        Ordered by start_time DESC.
        Does NOT load highlights (application layer's responsibility).

        Args:
            book_id: Book ID value object
            user_id: User ID value object
            limit: Maximum number of results
            offset: Number of results to skip

        Returns:
            List of ReadingSession domain entities
        """
        stmt = (
            select(ReadingSessionORM)
            .where(
                ReadingSessionORM.book_id == book_id.value,
                ReadingSessionORM.user_id == user_id.value,
            )
            .order_by(ReadingSessionORM.start_time.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        orms = result.scalars().all()
        return [self.mapper.to_domain(orm) for orm in orms]

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, Locator],
    ) -> None:
        """Write the derived Locator of where each session stopped onto stored sessions.

        Rolled back before it is re-raised: the caller carries on after a failure,
        and an uncleared failed statement would abort the write that follows it.
        """
        if not locators:
            return

        try:
            await self.db.execute(
                update(ReadingSessionORM),
                [
                    {"id": session_id.value, "end_locator": locator.to_dict()}
                    for session_id, locator in locators.items()
                ],
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
