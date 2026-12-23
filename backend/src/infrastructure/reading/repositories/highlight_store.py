"""Highlights, written inside a transaction the calling use case commits."""

from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, insert, inspect, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, raiseload

from src.application.reading.protocols.highlight_store import EreaderEdit
from src.domain.common.value_objects import BookId, ContentHash, HighlightId, TagId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.infrastructure.common.sql import dialect_insert
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.reading.mappers.highlight_mapper import HighlightMapper
from src.infrastructure.reading.orm.associations import highlight_tags
from src.infrastructure.reading.orm.bookmark_model import Bookmark as BookmarkORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.tagging.orm.tag_model import Tag as TagORM

_mapper = HighlightMapper()
# The domain entity carries neither collection; raiseload keeps a read from loading them.
_UNLOADED_COLLECTIONS = (raiseload(HighlightORM.tags), raiseload(HighlightORM.reading_sessions))


def _column_values(orm: HighlightORM) -> dict[str, Any]:
    """The columns set on an unsaved highlight, as a statement's values."""
    columns = inspect(HighlightORM).column_attrs
    return {key: value for key, value in vars(orm).items() if key in columns}


async def _update_highlight(db: AsyncSession, highlight: Highlight) -> Highlight:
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

    async def find_by_id(self, highlight_id: HighlightId, user_id: UserId) -> Highlight | None:
        orm_model = await self.db.scalar(
            select(HighlightORM)
            .where(HighlightORM.id == highlight_id.value, HighlightORM.user_id == user_id.value)
            .options(*_UNLOADED_COLLECTIONS)
        )
        return _mapper.to_domain(orm_model) if orm_model else None

    async def find_by_ids(self, highlight_ids: list[int], user_id: UserId) -> list[Highlight]:
        if not highlight_ids:
            return []
        result = await self.db.scalars(
            select(HighlightORM)
            .where(HighlightORM.id.in_(highlight_ids), HighlightORM.user_id == user_id.value)
            .options(*_UNLOADED_COLLECTIONS)
        )
        return [_mapper.to_domain(orm) for orm in result.all()]

    async def find_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: Collection[ContentHash]
    ) -> list[Highlight]:
        if not hashes:
            return []
        return await self._lock_in_book(
            user_id, book_id, HighlightORM.content_hash.in_([h.value for h in hashes])
        )

    async def find_by_ids_in_book(
        self, user_id: UserId, book_id: BookId, highlight_ids: Collection[HighlightId]
    ) -> list[Highlight]:
        if not highlight_ids:
            return []
        return await self._lock_in_book(
            user_id, book_id, HighlightORM.id.in_([hid.value for hid in highlight_ids])
        )

    async def _lock_in_book(
        self, user_id: UserId, book_id: BookId, condition: ColumnElement[bool]
    ) -> list[Highlight]:
        """The book's highlights that meet the condition, locked in id order so that two
        of these reads cannot deadlock each other.

        key_share, so an insert that references a highlight, such as a flashcard's,
        does not wait for the lock.

        populate_existing, so a row a bulk UPDATE changed earlier in the request is
        read as it now is."""
        result = await self.db.scalars(
            select(HighlightORM)
            .where(
                HighlightORM.user_id == user_id.value,
                HighlightORM.book_id == book_id.value,
                condition,
            )
            .order_by(HighlightORM.id)
            .options(*_UNLOADED_COLLECTIONS)
            .with_for_update(key_share=True),
            execution_options={"populate_existing": True},
        )
        return [_mapper.to_domain(orm) for orm in result.all()]

    async def insert(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """One statement however many highlights."""
        if not highlights:
            return []

        # None is written as NULL so that every row has the same columns and the
        # insert stays one statement; noload leaves the new rows with the empty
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

    async def insert_unless_stored(self, highlight: Highlight) -> Highlight | None:
        row = await self.db.scalar(
            dialect_insert(self.db, HighlightORM)
            .values(_insert_values(highlight))
            .on_conflict_do_nothing(index_elements=["user_id", "book_id", "content_hash"])
            .returning(HighlightORM)
            .options(*_UNLOADED_COLLECTIONS)
        )
        return _mapper.to_domain(row) if row else None

    async def save_all(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        return [await _update_highlight(self.db, highlight) for highlight in highlights]

    async def apply_ereader_edits(self, edits: Sequence[EreaderEdit]) -> None:
        if not edits:
            return

        await self.db.execute(
            update(HighlightORM),
            [
                {
                    "id": edit.highlight_id.value,
                    "highlight_note": edit.highlight_note,
                    "color": edit.color,
                    "drawing_style": edit.drawing_style,
                    "ereader_updated_at": edit.ereader_updated_at,
                }
                for edit in edits
            ],
        )

    async def delete_by_ids(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """
        Delete highlights by IDs with value objects.

        Cascades to delete bookmarks and flashcards.

        Args:
            highlight_ids: List of highlight IDs to delete
            user_id: User ID for authorization check
            book_id: Book ID for validation

        Returns:
            The IDs actually deleted -- those of the requested IDs that
            belong to this user's book and were still live. Callers cleaning up
            data derived from a highlight must use these, never the requested
            IDs, which are unverified and may name another user's highlight.
        """
        # Convert value objects to primitives for query
        highlight_id_values = [hid.value for hid in highlight_ids]

        # Resolve the deletable IDs up front rather than as a subquery: the
        # caller needs them back, and once the UPDATE lands the predicate that
        # selects them no longer matches.
        stmt_valid_ids = select(HighlightORM.id).where(
            HighlightORM.id.in_(highlight_id_values),
            HighlightORM.book_id == book_id.value,
            HighlightORM.user_id == user_id.value,
            HighlightORM.deleted_at.is_(None),
        )
        valid_ids = list((await self.db.execute(stmt_valid_ids)).scalars().all())
        if not valid_ids:
            return []

        # Bulk delete all bookmarks for valid highlights
        await self.db.execute(delete(BookmarkORM).where(BookmarkORM.highlight_id.in_(valid_ids)))

        # Bulk delete all flashcards for valid highlights
        await self.db.execute(delete(FlashcardORM).where(FlashcardORM.highlight_id.in_(valid_ids)))

        # Mark all valid highlights deleted in a single query
        stmt_delete = (
            update(HighlightORM)
            .where(HighlightORM.id.in_(valid_ids))
            .values(deleted_at=datetime.now(UTC))
        )
        await self.db.execute(stmt_delete)
        return [HighlightId(hid) for hid in valid_ids]

    async def add_tag_to_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool:
        """Add the tag to the highlight; False if either is not the user's or the highlight has it."""
        owned_pair = (
            select(HighlightORM.id, TagORM.id)
            .join(
                TagORM,
                and_(TagORM.id == tag_id.value, TagORM.user_id == HighlightORM.user_id),
            )
            .where(HighlightORM.id == highlight_id.value, HighlightORM.user_id == user_id.value)
        )
        linked = await self.db.scalar(
            dialect_insert(self.db, highlight_tags)
            .from_select(["highlight_id", "tag_id"], owned_pair)
            .on_conflict_do_nothing()
            .returning(highlight_tags.c.highlight_id)
        )
        return linked is not None

    async def remove_tag_from_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool:
        """Remove the tag from the highlight; False if the highlight is not the user's or lacks the tag."""
        owned_highlight = (
            select(HighlightORM.id)
            .where(HighlightORM.id == highlight_id.value, HighlightORM.user_id == user_id.value)
            .exists()
        )
        unlinked = await self.db.scalar(
            delete(highlight_tags)
            .where(
                highlight_tags.c.highlight_id == highlight_id.value,
                highlight_tags.c.tag_id == tag_id.value,
                owned_highlight,
            )
            .returning(highlight_tags.c.highlight_id)
        )
        return unlinked is not None


def _insert_values(highlight: Highlight) -> dict[str, Any]:
    """The columns the mapper sets for a new highlight; the database fills in the rest."""
    values = _column_values(_mapper.to_orm(highlight))
    if values["id"] is None:
        del values["id"]
    return values
