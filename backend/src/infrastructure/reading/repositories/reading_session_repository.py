"""
Domain-centric repository for ReadingSession aggregate.

Returns domain entities instead of ORM models.
Uses ReadingSessionMapper internally for conversions.
"""

import logging
from collections.abc import Mapping

from sqlalchemy import delete, func, insert, literal, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.protocols.reading_session_repository import BulkCreateResult
from src.application.web_reader.anchors import Locator
from src.domain.common.value_objects import BookId, HighlightId, ReadingSessionId, UserId
from src.domain.common.value_objects.position import Position
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import ReadingSessionNotFoundError
from src.infrastructure.common.character_offset_type import offset_columns
from src.infrastructure.reading.mappers.reading_session_mapper import ReadingSessionMapper
from src.infrastructure.reading.orm.associations import reading_session_highlights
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
        self, user_id: UserId, sessions: list[ReadingSession]
    ) -> BulkCreateResult:
        """
        Bulk create reading sessions with deduplication, and the new Page Views of those created.

        Uses PostgreSQL ON CONFLICT DO NOTHING or SQLite INSERT OR IGNORE
        to skip sessions with duplicate content_hash. A skipped session's
        Page Views are not stored.

        Args:
            user_id: User ID value object
            sessions: List of ReadingSession domain entities

        Returns:
            BulkCreateResult with created count and created domain entities
        """
        if not sessions:
            return BulkCreateResult(created_count=0, created_sessions=[])

        # First wins, as the insert keeps the first row of a hash.
        session_by_hash: dict[str, ReadingSession] = {}
        for session in sessions:
            session_by_hash.setdefault(session.content_hash.value, session)

        values = [
            {
                "book_id": s.book_id.value,
                "user_id": user_id.value,
                "content_hash": s.content_hash.value,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "start_xpoint": s.start_xpoint.start.to_string() if s.start_xpoint else None,
                "end_xpoint": s.start_xpoint.end.to_string() if s.start_xpoint else None,
                "start_page": s.start_page,
                "end_page": s.end_page,
                "start_position": s.start_position.to_json() if s.start_position else None,
                "end_position": s.end_position.to_json() if s.end_position else None,
                **offset_columns(s.offsets)._asdict(),
                "device_id": s.device_id,
            }
            for s in session_by_hash.values()
        ]

        if self.db.bind.dialect.name == "postgresql":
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

        # One commit for the sessions and their Page Views: a session stored without
        # them is skipped by its content_hash on the re-send, and they would be lost.
        await self.db.commit()
        return BulkCreateResult(
            created_count=len(created_orms),
            created_sessions=[self.mapper.to_domain(orm) for orm in created_orms],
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
        await self.db.commit()
        return self.mapper.to_domain(orm)

    async def add_page_views(self, session: ReadingSession) -> None:
        """Insert the session's new Page Views, leaving the stored session row as it is."""
        if session.new_page_views:
            await self._insert_page_views(session.id.value, session)
            await self.db.commit()

    async def _insert_page_views(self, reading_session_id: int, session: ReadingSession) -> None:
        await self.db.execute(
            insert(PageViewORM),
            [
                self.mapper.page_view_values(reading_session_id, page_view)
                for page_view in session.new_page_views
            ],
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

    async def bulk_update_positions(
        self,
        position_updates: list[tuple[ReadingSessionId, Position, Position]],
    ) -> int:
        """Bulk update start/end positions for reading sessions."""
        if not position_updates:
            return 0

        for session_id, start_pos, end_pos in position_updates:
            await self.db.execute(
                update(ReadingSessionORM)
                .where(ReadingSessionORM.id == session_id.value)
                .values(
                    start_position=start_pos.to_json(),
                    end_position=end_pos.to_json(),
                )
            )

        await self.db.commit()
        return len(position_updates)

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, tuple[Locator | None, Locator | None]],
        source_hash: str,
    ) -> None:
        """Write both endpoints' derived Locators and their source digest onto stored sessions.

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
                        "locator_source_hash": source_hash,
                    }
                    for session_id, (start, end) in locators.items()
                ],
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def record_locator(
        self, session_id: ReadingSessionId, locator: Locator, source_hash: str
    ) -> None:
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
                locator_source_hash=source_hash,
            )
        )
        await self.db.commit()

    async def link_highlights_to_sessions(
        self,
        session_highlight_pairs: list[tuple[ReadingSessionId, HighlightId]],
    ) -> int:
        """
        Bulk link highlights to reading sessions via join table.

        Args:
            session_highlight_pairs: List of (session_id, highlight_id) tuples to link

        Returns:
            Number of links created
        """
        if not session_highlight_pairs:
            return 0

        # Build list of dicts for bulk insert
        links_to_insert = [
            {
                "reading_session_id": session_id.value,
                "highlight_id": highlight_id.value,
            }
            for session_id, highlight_id in session_highlight_pairs
        ]

        # Bulk insert into join table
        await self.db.execute(reading_session_highlights.insert(), links_to_insert)
        await self.db.commit()

        return len(links_to_insert)
