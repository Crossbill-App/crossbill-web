"""Writes of Reading Sessions inside a transaction the calling use case commits."""

from collections.abc import Sequence

from sqlalchemy import and_, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import ReadingSessionNotFoundError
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

        await self._insert_page_views(
            [(session_id, session_by_hash[content_hash]) for session_id, content_hash in created]
        )
        return len(created)

    async def find_latest(
        self, book_id: BookId, user_id: UserId, device_id: str
    ) -> ReadingSession | None:
        orm = await self.db.scalar(
            select(ReadingSessionORM)
            .where(
                ReadingSessionORM.book_id == book_id.value,
                ReadingSessionORM.user_id == user_id.value,
                ReadingSessionORM.device_id == device_id,
            )
            .order_by(ReadingSessionORM.start_time.desc(), ReadingSessionORM.id.desc())
            .limit(1)
        )
        return self.mapper.to_domain(orm) if orm else None

    async def insert(self, session: ReadingSession, stop: Locator) -> ReadingSessionId:
        session_id = await self.db.scalar(
            insert(ReadingSessionORM)
            .values(
                user_id=session.user_id.value,
                **self.mapper.row_values(session),
                end_locator=stop.to_dict(),
            )
            .returning(ReadingSessionORM.id)
        )
        assert session_id is not None
        await self._insert_page_views([(session_id, session)])
        return ReadingSessionId(session_id)

    async def update(self, session: ReadingSession, stop: Locator) -> None:
        updated = await self.db.scalar(
            update(ReadingSessionORM)
            .where(
                ReadingSessionORM.id == session.id.value,
                ReadingSessionORM.user_id == session.user_id.value,
            )
            .values(**self.mapper.row_values(session), end_locator=stop.to_dict())
            .returning(ReadingSessionORM.id)
        )
        if updated is None:
            raise ReadingSessionNotFoundError(session.id.value)
        await self._insert_page_views([(session.id.value, session)])

    async def _insert_page_views(self, sessions: Sequence[tuple[int, ReadingSession]]) -> None:
        """Insert each stored session's new Page Views, and link it to the highlights on them."""
        rows = [
            self.mapper.page_view_values(session_id, page_view)
            for session_id, session in sessions
            for page_view in session.new_page_views
        ]
        if rows:
            await self.db.execute(insert(PageViewORM), rows)
            await self._link_highlights_on_page_views([session_id for session_id, _ in sessions])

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
