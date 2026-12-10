"""Every write of a Reading Session, flushed for the calling use case to commit."""

from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import BigInteger, and_, cast, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.domain.common.value_objects import ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession, StoredPageViews
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.reading.mappers.reading_session_mapper import ReadingSessionMapper
from src.infrastructure.reading.orm.associations import reading_session_highlights
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


class ReadingSessionStore:
    """Persistence for the recorder. No method commits: one use case's writes to
    several stores land in the one commit that use case makes."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.mapper = ReadingSessionMapper()

    async def create_sessions(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator]],
    ) -> int:
        """Insert the sessions whose content hash is new, with their Page Views.

        Uses PostgreSQL ON CONFLICT DO NOTHING or SQLite INSERT OR IGNORE to skip a
        session with a duplicate content_hash. A skipped session's Page Views are not
        stored. Sessions and Page Views must reach one commit: a session stored
        without them is skipped by its content_hash on the re-send, and they would be
        lost.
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
            created = [(row[0], row[1]) for row in result.fetchall()]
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
            created = [
                (row[0], row[1])
                for row in (
                    await self.db.execute(
                        select(ReadingSessionORM.id, ReadingSessionORM.content_hash).where(
                            ReadingSessionORM.user_id == user_id.value,
                            ReadingSessionORM.content_hash.in_(
                                session_by_hash.keys() - already_stored
                            ),
                        )
                    )
                ).all()
            ]

        page_view_rows = [
            self.mapper.page_view_values(session_id, page_view)
            for session_id, content_hash in created
            for page_view in session_by_hash[content_hash].new_page_views
        ]
        if page_view_rows:
            await self.db.execute(insert(PageViewORM), page_view_rows)
            await self._link_highlights_on_page_views([session_id for session_id, _ in created])
        return len(created)

    async def load(self, session_id: ReadingSessionId, user_id: UserId) -> ReadingSession | None:
        """One of the user's sessions, with what the store holds of its Page Views.

        The ``user_id`` filter is not decoration: this is reached from a row that
        merely names a session id, and somebody else's session must read as absent.
        """
        its_page_views = PageViewORM.reading_session_id == ReadingSessionORM.id
        row = (
            await self.db.execute(
                select(
                    ReadingSessionORM,
                    select(func.count(PageViewORM.id)).where(its_page_views).scalar_subquery(),
                    # Postgres sums a bigint to a numeric, which arrives as a Decimal.
                    select(cast(func.sum(PageViewORM.duration_ms), BigInteger))
                    .where(its_page_views)
                    .scalar_subquery(),
                ).where(
                    ReadingSessionORM.id == session_id.value,
                    ReadingSessionORM.user_id == user_id.value,
                )
            )
        ).one_or_none()
        if row is None:
            return None
        orm, count, stored_ms = row
        return self.mapper.to_domain(
            orm, StoredPageViews(count=count, reading_time=timedelta(milliseconds=stored_ms or 0))
        )

    async def insert(self, session: ReadingSession, stop: Locator) -> ReadingSessionId:
        orm = self.mapper.to_orm(session)
        orm.end_locator = stop.to_dict()
        self.db.add(orm)
        await self.db.flush()
        await self._insert_page_views(orm.id, session)
        return ReadingSessionId(orm.id)

    async def update(self, session: ReadingSession, stop: Locator | None) -> bool:
        """Rewrite the stored session, or return ``False`` if its row is gone.

        One statement, so a row another request deleted since it was loaded is seen
        here rather than at a later flush. The content hash is left as stored:
        nothing it is built from changes as a session is extended, but the entity
        recomputes it from a `start_time` whose zone the store may have dropped, and
        a rewritten one no longer de-duplicates against anything.
        """
        values = self.mapper.row_values(session)
        del values["content_hash"]
        if stop is not None:
            values["end_locator"] = stop.to_dict()
        updated = await self.db.scalar(
            update(ReadingSessionORM)
            .where(
                ReadingSessionORM.id == session.id.value,
                ReadingSessionORM.user_id == session.user_id.value,
            )
            .values(values)
            .returning(ReadingSessionORM.id)
        )
        if updated is None:
            return False
        await self._insert_page_views(session.id.value, session)
        return True

    async def add_page_views(self, session: ReadingSession) -> None:
        await self._insert_page_views(session.id.value, session)

    async def delete(self, session: ReadingSession) -> None:
        """Delete the session; its Page Views go with it by cascade."""
        await self.db.execute(
            delete(ReadingSessionORM).where(
                ReadingSessionORM.id == session.id.value,
                ReadingSessionORM.user_id == session.user_id.value,
            )
        )

    async def _insert_page_views(self, reading_session_id: int, session: ReadingSession) -> None:
        if not session.new_page_views:
            return
        await self.db.execute(
            insert(PageViewORM),
            [
                self.mapper.page_view_values(reading_session_id, page_view)
                for page_view in session.new_page_views
            ],
        )
        await self._link_highlights_on_page_views([reading_session_id])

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
