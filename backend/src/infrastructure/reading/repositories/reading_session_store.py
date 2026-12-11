"""Writes of Reading Sessions inside a transaction the calling use case commits."""

from collections.abc import Sequence

from sqlalchemy import and_, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.domain.common.value_objects import UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.reading.mappers.reading_session_mapper import ReadingSessionMapper
from src.infrastructure.reading.orm.associations import reading_session_highlights
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


class ReadingSessionStore:
    """No method commits: the caller's transaction does."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.mapper = ReadingSessionMapper()

    async def create_sessions(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator]],
    ) -> int:
        """Insert the sessions whose content hash is new, with their Page Views.

        Postgres skips a stored hash with ON CONFLICT DO NOTHING, SQLite with INSERT OR
        IGNORE. A skipped session's Page Views are not stored.
        """
        if not sessions:
            return 0

        # First wins, as the insert keeps the first row of a hash.
        stop_by_hash: dict[str, tuple[ReadingSession, Locator]] = {}
        for session, end_locator in sessions:
            stop_by_hash.setdefault(session.content_hash.value, (session, end_locator))
        session_by_hash = {key: session for key, (session, _) in stop_by_hash.items()}

        values = [
            {
                "user_id": user_id.value,
                **self.mapper.row_values(session),
                "end_locator": end_locator.to_dict(),
            }
            for session, end_locator in stop_by_hash.values()
        ]

        if is_postgres(self.db):
            result = await self.db.execute(
                pg_insert(ReadingSessionORM)
                .values(values)
                .on_conflict_do_nothing(index_elements=["user_id", "content_hash"])
                .returning(ReadingSessionORM.id, ReadingSessionORM.content_hash)
            )
            created = [(row.id, row.content_hash) for row in result]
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
            result = await self.db.execute(
                select(ReadingSessionORM.id, ReadingSessionORM.content_hash).where(
                    ReadingSessionORM.user_id == user_id.value,
                    ReadingSessionORM.content_hash.in_(session_by_hash.keys() - already_stored),
                )
            )
            created = [(row.id, row.content_hash) for row in result]

        page_view_rows = [
            self.mapper.page_view_values(session_id, page_view)
            for session_id, content_hash in created
            for page_view in session_by_hash[content_hash].new_page_views
        ]
        if page_view_rows:
            await self.db.execute(insert(PageViewORM), page_view_rows)
            await self._link_highlights_on_page_views([session_id for session_id, _ in created])
        return len(created)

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
