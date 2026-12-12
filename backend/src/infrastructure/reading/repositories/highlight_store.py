"""Writes of highlights inside a transaction the calling use case commits."""

from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, raiseload

from src.application.reading.protocols.highlight_store import DeviceEdit
from src.domain.common.value_objects import BookId, ContentHash, HighlightId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.infrastructure.reading.mappers.highlight_mapper import HighlightMapper
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM

_mapper = HighlightMapper()
# The domain entity carries neither collection; raiseload keeps a write from loading them.
_UNLOADED_COLLECTIONS = (raiseload(HighlightORM.tags), raiseload(HighlightORM.reading_sessions))


def _column_values(orm: HighlightORM) -> dict[str, Any]:
    """The columns set on an unsaved highlight, as a statement's values."""
    columns = inspect(HighlightORM).column_attrs
    return {key: value for key, value in vars(orm).items() if key in columns}


async def update_highlight(db: AsyncSession, highlight: Highlight) -> Highlight:
    """Write changes to a highlight its user owns, without committing.

    Raises:
        HighlightNotFoundError: If the highlight's user owns no highlight with its id
    """
    # populate_existing makes the returned row, not a copy already in the session, the answer.
    result = await db.scalars(
        update(HighlightORM)
        .where(
            HighlightORM.id == highlight.id.value,
            HighlightORM.user_id == highlight.user_id.value,
        )
        .values(_column_values(_mapper.to_orm(highlight, HighlightORM())))
        .returning(HighlightORM)
        .options(*_UNLOADED_COLLECTIONS),
        execution_options={"populate_existing": True},
    )
    row = result.one_or_none()
    if row is None:
        raise HighlightNotFoundError(highlight.id.value)
    return _mapper.to_domain(row)


class HighlightStore:
    """No method commits: the caller's transaction does."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: Collection[ContentHash]
    ) -> list[Highlight]:
        """populate_existing, so a row a bulk UPDATE changed earlier in the request is
        read as it now is."""
        if not hashes:
            return []

        result = await self.db.scalars(
            select(HighlightORM)
            .where(
                HighlightORM.user_id == user_id.value,
                HighlightORM.book_id == book_id.value,
                HighlightORM.content_hash.in_([h.value for h in hashes]),
            )
            .options(*_UNLOADED_COLLECTIONS)
            .with_for_update(),
            execution_options={"populate_existing": True},
        )
        return [_mapper.to_domain(orm) for orm in result.all()]

    async def insert(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """One statement however many highlights."""
        if not highlights:
            return []

        # None is written as NULL so that every row has the same columns and the
        # batch stays one statement; noload leaves the new rows with the empty
        # tags and reading sessions they have, without a query to find that out.
        result = await self.db.scalars(
            insert(HighlightORM)
            .returning(HighlightORM)
            .options(noload(HighlightORM.tags), noload(HighlightORM.reading_sessions)),
            [_insert_values(new) for new in highlights],
            execution_options={"render_nulls": True},
        )
        # RETURNING promises no order; the unique key puts the rows back in the caller's.
        stored = {(orm.user_id, orm.book_id, orm.content_hash): orm for orm in result.all()}
        return [
            _mapper.to_domain(stored[(h.user_id.value, h.book_id.value, h.content_hash.value)])
            for h in highlights
        ]

    async def save_all(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        return [await update_highlight(self.db, highlight) for highlight in highlights]

    async def mark_removed_from_devices(
        self, highlight_ids: Collection[HighlightId], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """One UPDATE ... RETURNING holds the eligibility check, so of two concurrent
        removals of one highlight only the first reports it."""
        if not highlight_ids:
            return []

        marked = await self.db.scalars(
            update(HighlightORM)
            .where(
                HighlightORM.id.in_([hid.value for hid in highlight_ids]),
                HighlightORM.book_id == book_id.value,
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
                HighlightORM.removed_from_devices_at.is_(None),
            )
            .values(removed_from_devices_at=datetime.now(UTC))
            .returning(HighlightORM.id)
            .execution_options(synchronize_session=False)
        )
        return [HighlightId(hid) for hid in marked.all()]

    async def apply_device_edits(self, edits: Sequence[DeviceEdit]) -> None:
        if not edits:
            return

        await self.db.execute(
            update(HighlightORM),
            [
                {
                    "id": edit.highlight_id.value,
                    "koreader_note": edit.koreader_note,
                    "color": edit.color,
                    "drawing_style": edit.drawing_style,
                    "koreader_updated_at": edit.koreader_updated_at,
                }
                for edit in edits
            ],
        )


def _insert_values(highlight: Highlight) -> dict[str, Any]:
    """The columns the mapper sets for a new highlight; the database fills in the rest."""
    values = _column_values(_mapper.to_orm(highlight))
    if values["id"] is None:
        del values["id"]
    return values
