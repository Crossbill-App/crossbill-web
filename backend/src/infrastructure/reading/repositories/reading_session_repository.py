"""
Domain-centric repository for ReadingSession aggregate.

Returns domain entities instead of ORM models.
Uses ReadingSessionMapper internally for conversions.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import replace

from sqlalchemy import and_, delete, func, insert, literal, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.application.reading.protocols.reading_session_repository import BulkCreateResult
from src.domain.common.value_objects import (
    BookId,
    ReadingSessionId,
    UserId,
)
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import ReadingSessionNotFoundError
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.reading.mappers.reading_session_mapper import ReadingSessionMapper
from src.infrastructure.reading.orm.associations import reading_session_highlights
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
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

    async def bulk_create(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator | None]],
    ) -> BulkCreateResult:
        """
        Bulk create reading sessions with deduplication, and the new Page Views of those created.

        Uses PostgreSQL ON CONFLICT DO NOTHING or SQLite INSERT OR IGNORE
        to skip sessions with duplicate content_hash. A skipped session's
        Page Views are not stored.

        Args:
            user_id: User ID value object
            sessions: Each session with the Locator of where it stopped, if one was derived

        Returns:
            BulkCreateResult with the created count and the sessions passed in that were
            created, carrying their stored ids
        """
        if not sessions:
            return BulkCreateResult(created_count=0, created_sessions=[])

        # First wins, as the insert keeps the first row of a hash.
        stop_by_hash: dict[str, tuple[ReadingSession, Locator | None]] = {}
        for session, end_locator in sessions:
            stop_by_hash.setdefault(session.content_hash.value, (session, end_locator))
        session_by_hash = {key: session for key, (session, _) in stop_by_hash.items()}

        values = [
            {
                "user_id": user_id.value,
                **self.mapper.row_values(session),
                "end_locator": end_locator.to_dict() if end_locator else None,
            }
            for session, end_locator in stop_by_hash.values()
        ]

        if is_postgres(self.db):
            result = await self.db.execute(
                pg_insert(ReadingSessionORM)
                .values(values)
                .on_conflict_do_nothing(index_elements=["user_id", "content_hash"])
                .returning(ReadingSessionORM.id)
            )
            created_ids = [row[0] for row in result.fetchall()]
        else:
            already_stored = set(
                (
                    await self.db.scalars(
                        select(ReadingSessionORM.content_hash).where(
                            ReadingSessionORM.user_id == user_id.value,
                            ReadingSessionORM.content_hash.in_(session_by_hash),
                        )
                    )
                ).all()
            )
            await self.db.execute(insert(ReadingSessionORM).values(values).prefix_with("OR IGNORE"))
            created_ids = list(
                (
                    await self.db.scalars(
                        select(ReadingSessionORM.id).where(
                            ReadingSessionORM.user_id == user_id.value,
                            ReadingSessionORM.content_hash.in_(
                                session_by_hash.keys() - already_stored
                            ),
                        )
                    )
                ).all()
            )

        created_orms = (
            list(
                (
                    await self.db.scalars(
                        select(ReadingSessionORM).where(ReadingSessionORM.id.in_(created_ids))
                    )
                ).all()
            )
            if created_ids
            else []
        )

        page_view_rows = [
            self.mapper.page_view_values(orm.id, page_view)
            for orm in created_orms
            for page_view in session_by_hash[orm.content_hash].new_page_views
        ]
        if page_view_rows:
            await self.db.execute(insert(PageViewORM), page_view_rows)
            await self._link_highlights_on_page_views([orm.id for orm in created_orms])

        # One commit for the sessions and their Page Views: a session stored without
        # them is skipped by its content_hash on the re-send, and they would be lost.
        await self.db.commit()
        return BulkCreateResult(
            created_count=len(created_orms),
            created_sessions=[
                replace(session_by_hash[orm.content_hash], id=ReadingSessionId(orm.id))
                for orm in created_orms
            ],
        )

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

    async def find_by_id(
        self, session_id: ReadingSessionId, user_id: UserId
    ) -> ReadingSession | None:
        """Get one of the user's reading sessions by id.

        The ``user_id`` filter is not decoration: this is reached from a row that
        merely names a session id, and somebody else's session must read as absent.
        """
        stmt = select(ReadingSessionORM).where(
            ReadingSessionORM.id == session_id.value,
            ReadingSessionORM.user_id == user_id.value,
        )
        orm = (await self.db.execute(stmt)).scalar_one_or_none()
        return self.mapper.to_domain(orm) if orm else None

    async def save(self, session: ReadingSession) -> ReadingSession:
        """Insert a session, or update the one it already is, returning it with its real id."""
        if session.id.value == 0:
            orm = self.mapper.to_orm(session)
            self.db.add(orm)
        else:
            stored = await self.db.get(ReadingSessionORM, session.id.value)
            if stored is None:
                raise ReadingSessionNotFoundError(session.id.value)
            identity = stored.content_hash
            orm = self.mapper.to_orm(session, stored)
            # None of what identifies a session changes as it is extended, but the entity
            # recomputes the hash from a `start_time` whose zone the store may have
            # dropped -- and a rewritten one no longer de-duplicates against anything.
            orm.content_hash = identity

        if session.new_page_views:
            await self.db.flush()
            await self._insert_page_views(orm.id, session)
            await self._link_highlights_on_page_views([orm.id])
        await self.db.commit()
        return self.mapper.to_domain(orm)

    async def add_page_views(self, session: ReadingSession) -> None:
        """Insert the session's new Page Views, leaving the stored session row as it is."""
        if session.new_page_views:
            await self._insert_page_views(session.id.value, session)
            await self._link_highlights_on_page_views([session.id.value])
            await self.db.commit()

    async def _insert_page_views(self, reading_session_id: int, session: ReadingSession) -> None:
        await self.db.execute(
            insert(PageViewORM),
            [
                self.mapper.page_view_values(reading_session_id, page_view)
                for page_view in session.new_page_views
            ],
        )

    async def has_page_views(self, session_id: ReadingSessionId) -> bool:
        stored = await self.db.scalar(
            select(PageViewORM.id)
            .where(PageViewORM.reading_session_id == session_id.value)
            .limit(1)
        )
        return stored is not None

    async def _link_highlights_on_page_views(self, reading_session_ids: Sequence[int]) -> None:
        """Link each session to its book's highlights whose start lies inside one of its
        Page Views, read or not: a highlight is made on the screen that is showing."""
        starts = HighlightORM.start_offset
        shown = (
            select(PageViewORM.reading_session_id, HighlightORM.id)
            .join(ReadingSessionORM, ReadingSessionORM.id == PageViewORM.reading_session_id)
            .join(
                HighlightORM,
                and_(
                    HighlightORM.book_id == ReadingSessionORM.book_id,
                    HighlightORM.user_id == ReadingSessionORM.user_id,
                    starts >= PageViewORM.start_offset,
                    starts < PageViewORM.end_offset,
                ),
            )
            .where(PageViewORM.reading_session_id.in_(reading_session_ids))
        )
        insert_links = pg_insert if is_postgres(self.db) else sqlite_insert
        await self.db.execute(
            insert_links(reading_session_highlights)
            .from_select(["reading_session_id", "highlight_id"], shown)
            .on_conflict_do_nothing()
        )

    async def delete(self, session_id: ReadingSessionId, user_id: UserId) -> None:
        """Delete one of the user's sessions; its Page Views go with it by cascade."""
        await self.db.execute(
            delete(ReadingSessionORM).where(
                ReadingSessionORM.id == session_id.value,
                ReadingSessionORM.user_id == user_id.value,
            )
        )
        await self.db.commit()

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, tuple[Locator | None, Locator | None]],
    ) -> None:
        """Write both endpoints' derived Locators onto stored sessions.

        Rolled back before it is re-raised: the caller carries on after a failure,
        and an uncleared failed statement would abort the write that follows it.
        """
        if not locators:
            return

        try:
            await self.db.execute(
                update(ReadingSessionORM),
                [
                    {
                        "id": session_id.value,
                        "start_locator": start.to_dict() if start else None,
                        "end_locator": end.to_dict() if end else None,
                    }
                    for session_id, (start, end) in locators.items()
                ],
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def record_locator(self, session_id: ReadingSessionId, locator: Locator) -> None:
        """Write where a session has reached, seeding its start the first time."""
        # Typed from the column: inside `coalesce` there is nothing for the driver to
        # infer a JSON bind from, and a bare dict reaches SQLite as an unsupported type.
        reached = literal(locator.to_dict(), ReadingSessionORM.start_locator.type)
        await self.db.execute(
            update(ReadingSessionORM)
            .where(ReadingSessionORM.id == session_id.value)
            .values(
                start_locator=func.coalesce(ReadingSessionORM.start_locator, reached),
                end_locator=reached,
            )
        )
        await self.db.commit()
