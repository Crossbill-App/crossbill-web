"""Writes of Reading Sessions inside a transaction the calling use case commits."""

from collections.abc import Sequence

from sqlalchemy import and_, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import ReadingSessionNotFoundError
from src.infrastructure.common.sql import dialect_insert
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

    async def create_reading_sessions(
        self,
        user_id: UserId,
        reading_sessions: Sequence[ReadingSession],
    ) -> int:
        """Insert the Reading Sessions whose content hash is new, with their Page Views.

        A Duplicate's Page Views are not stored.
        """
        if not reading_sessions:
            return 0

        # First wins, as the insert keeps the first row of a hash.
        reading_session_by_hash: dict[str, ReadingSession] = {}
        for reading_session in reading_sessions:
            reading_session_by_hash.setdefault(reading_session.content_hash.value, reading_session)

        values = [
            {"user_id": user_id.value, **self.mapper.row_values(reading_session)}
            for reading_session in reading_session_by_hash.values()
        ]

        result = await self.db.execute(
            dialect_insert(self.db, ReadingSessionORM)
            .values(values)
            .on_conflict_do_nothing(index_elements=["user_id", "content_hash"])
            .returning(ReadingSessionORM.id, ReadingSessionORM.content_hash)
        )
        created = [(row.id, row.content_hash) for row in result]

        await self._insert_page_views(
            [
                (reading_session_id, reading_session_by_hash[content_hash])
                for reading_session_id, content_hash in created
            ]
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

    async def insert(self, reading_session: ReadingSession) -> ReadingSessionId:
        reading_session_id = await self.db.scalar(
            insert(ReadingSessionORM)
            .values(
                user_id=reading_session.user_id.value, **self.mapper.row_values(reading_session)
            )
            .returning(ReadingSessionORM.id)
        )
        assert reading_session_id is not None
        await self._insert_page_views([(reading_session_id, reading_session)])
        return ReadingSessionId(reading_session_id)

    async def update(self, reading_session: ReadingSession) -> None:
        updated = await self.db.scalar(
            update(ReadingSessionORM)
            .where(
                ReadingSessionORM.id == reading_session.id.value,
                ReadingSessionORM.user_id == reading_session.user_id.value,
            )
            .values(**self.mapper.row_values(reading_session))
            .returning(ReadingSessionORM.id)
        )
        if updated is None:
            raise ReadingSessionNotFoundError(reading_session.id.value)
        await self._insert_page_views([(reading_session.id.value, reading_session)])

    async def _insert_page_views(
        self, reading_sessions: Sequence[tuple[int, ReadingSession]]
    ) -> None:
        """Insert each stored Reading Session's new Page Views, and link it to the highlights
        on them."""
        rows = [
            self.mapper.page_view_values(reading_session_id, page_view)
            for reading_session_id, reading_session in reading_sessions
            for page_view in reading_session.new_page_views
        ]
        if rows:
            await self.db.execute(insert(PageViewORM), rows)
            await self._link_highlights_on_page_views(
                [reading_session_id for reading_session_id, _ in reading_sessions]
            )

    async def _link_highlights_on_page_views(self, reading_session_ids: Sequence[int]) -> None:
        """Link each Reading Session to its book's highlights whose start lies inside one of its
        Page Views, read or not: a highlight is made on the page on screen."""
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
        await self.db.execute(
            dialect_insert(self.db, reading_session_highlights)
            .from_select(["reading_session_id", "highlight_id"], shown)
            .on_conflict_do_nothing()
        )
