"""
Domain-centric repository for Highlight aggregate.

Returns domain entities instead of ORM models.
Uses HighlightMapper internally for conversions.
"""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.orm.attributes import InstrumentedAttribute

from src.application.reading.protocols.highlight_repository import (
    DeviceEdit,
    HighlightPlacement,
)
from src.application.web_reader.anchors import AnchorConfidence, Locator
from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    HighlightId,
    TagId,
    UserId,
)
from src.domain.common.value_objects.position import Position
from src.domain.learning.entities.flashcard import Flashcard
from src.domain.reading.entities.highlight import Highlight
from src.domain.tagging.entities.tag import Tag
from src.infrastructure.learning.mappers.flashcard_mapper import FlashcardMapper
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.reading.mappers.highlight_mapper import HighlightMapper
from src.infrastructure.reading.orm.bookmark_model import Bookmark as BookmarkORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.tagging.mappers.tag_mapper import TagMapper
from src.infrastructure.tagging.orm.tag_model import Tag as TagORM

logger = logging.getLogger(__name__)


class HighlightRepository:
    """Repository for Highlight persistence (domain-centric)."""

    def __init__(self, db: AsyncSession) -> None:
        """
        Initialize repository.

        Args:
            db: SQLAlchemy async database session
        """
        self.db = db
        self.mapper = HighlightMapper()
        self.tag_mapper = TagMapper()
        self.flashcard_mapper = FlashcardMapper()

    async def find_by_id(self, highlight_id: HighlightId, user_id: UserId) -> Highlight | None:
        """
        Load highlight by ID.

        Args:
            highlight_id: Highlight ID to find
            user_id: User ID for authorization check

        Returns:
            Highlight domain entity if found, None otherwise
        """
        stmt = (
            select(HighlightORM)
            .where(HighlightORM.id == highlight_id.value)
            .where(HighlightORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()

        if not orm_model:
            return None

        return self.mapper.to_domain(orm_model)

    async def find_by_ids(self, highlight_ids: list[int], user_id: UserId) -> list[Highlight]:
        """Load highlights by ids, scoped to the user."""
        if not highlight_ids:
            return []
        stmt = (
            select(HighlightORM)
            .where(HighlightORM.id.in_(highlight_ids))
            .where(HighlightORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_models = result.scalars().all()
        return [self.mapper.to_domain(m) for m in orm_models]

    async def find_by_id_with_relations(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> tuple[Highlight, list[Flashcard], list[Tag]] | None:
        """
        Load highlight by ID with its flashcards and tags eagerly loaded.

        Args:
            highlight_id: Highlight ID to find
            user_id: User ID for authorization check

        Returns:
            Tuple of (Highlight, list[Flashcard], list[Tag]) if found, None otherwise
        """
        stmt = (
            select(HighlightORM)
            .options(
                joinedload(HighlightORM.flashcards),
                joinedload(HighlightORM.tags),
            )
            .where(HighlightORM.id == highlight_id.value)
            .where(HighlightORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_model = result.unique().scalar_one_or_none()

        if not orm_model:
            return None

        highlight = self.mapper.to_domain(orm_model)
        flashcards = [self.flashcard_mapper.to_domain(fc_orm) for fc_orm in orm_model.flashcards]
        tags = [self.tag_mapper.to_domain(tag_orm) for tag_orm in orm_model.tags]

        return highlight, flashcards, tags

    async def save(self, highlight: Highlight) -> Highlight:
        """
        Persist highlight to database.

        If highlight has placeholder ID (0), creates new record and returns with real ID.
        Otherwise updates existing record.

        Args:
            highlight: Highlight domain entity to save

        Returns:
            Highlight with updated ID from database
        """
        if highlight.id.value == 0:
            # Create new highlight
            orm_model = self.mapper.to_orm(highlight)
            self.db.add(orm_model)
            await self.db.commit()
            await self.db.refresh(orm_model)

            # Return domain entity with real ID
            return self.mapper.to_domain(orm_model)
        # Update existing highlight
        stmt = select(HighlightORM).where(HighlightORM.id == highlight.id.value)
        result = await self.db.execute(stmt)
        existing_orm = result.scalar_one()

        # Update ORM model using mapper
        self.mapper.to_orm(highlight, existing_orm)
        await self.db.commit()
        await self.db.refresh(existing_orm)

        return self.mapper.to_domain(existing_orm)

    async def get_existing_hashes(
        self, user_id: UserId, book_id: BookId, hashes: list[ContentHash]
    ) -> set[ContentHash]:
        """
        Check which content hashes already exist for a user.

        Efficient deduplication check using unique constraint index.
        Includes both active and soft-deleted highlights to prevent
        recreating highlights that were previously deleted by the user.

        Args:
            user_id: User to check for
            book_id: Book containing the highlight
            hashes: List of ContentHash value objects to check

        Returns:
            Set of ContentHash value objects that already exist (including soft-deleted)
        """
        if not hashes:
            return set()

        # Convert value objects to strings for query
        hash_strings = [h.value for h in hashes]

        stmt = (
            select(HighlightORM.content_hash)
            .where(HighlightORM.user_id == user_id.value)
            .where(HighlightORM.book_id == book_id.value)
            .where(HighlightORM.content_hash.in_(hash_strings))
            # Include soft-deleted highlights to prevent recreation
        )

        result = await self.db.execute(stmt)
        existing = result.scalars().all()

        # Convert back to value objects
        return {ContentHash(hash_str) for hash_str in existing}

    async def find_by_content_hash(
        self, user_id: UserId, book_id: BookId, content_hash: ContentHash
    ) -> Highlight | None:
        """
        Load the one highlight of a book carrying this content hash, in any state.

        Soft-deleted and device-withheld rows are included: the unique
        constraint over (user_id, book_id, content_hash) means a writer that
        finds one has no second row it could create beside it, so it has to see
        the ones a reader has since deleted as well.

        Args:
            user_id: User to load for
            book_id: Book containing the highlight
            content_hash: The hash to match

        Returns:
            The matching Highlight domain entity, or None if the book has none
        """
        stmt = select(HighlightORM).where(
            HighlightORM.user_id == user_id.value,
            HighlightORM.book_id == book_id.value,
            HighlightORM.content_hash == content_hash.value,
        )
        result = await self.db.execute(stmt)
        orm = result.scalars().one_or_none()
        return self.mapper.to_domain(orm) if orm else None

    async def find_reconcilable_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: list[ContentHash]
    ) -> list[Highlight]:
        """
        Load the highlights of a book that a device push may write to.

        Unlike get_existing_hashes, soft-deleted highlights are excluded: callers
        act on the highlights they get back, and a deleted one must stay deleted.
        Highlights withheld from devices are excluded for the same reason -- the
        reader deleted them there, so the device's later edits must not land on
        them. Both predicates run in SQL, where a row withheld moments earlier in
        this same request cannot be missed through a stale identity map.

        Args:
            user_id: User to load for
            book_id: Book containing the highlights
            hashes: Content hashes to match

        Returns:
            List of Highlight domain entities open to a device's edits
        """
        if not hashes:
            return []

        stmt = select(HighlightORM).where(
            HighlightORM.user_id == user_id.value,
            HighlightORM.book_id == book_id.value,
            HighlightORM.content_hash.in_([h.value for h in hashes]),
            HighlightORM.deleted_at.is_(None),
            HighlightORM.removed_from_devices_at.is_(None),
        )
        result = await self.db.execute(stmt)
        return [self.mapper.to_domain(orm) for orm in result.scalars().all()]

    async def bulk_save(self, highlights: list[Highlight]) -> list[Highlight]:
        """
        Bulk save highlights efficiently.

        All highlights must have placeholder IDs (new highlights).

        Args:
            highlights: List of new Highlight domain entities

        Returns:
            List of highlights with updated IDs from database
        """
        if not highlights:
            return []

        # Convert all to ORM models
        orm_models = [self.mapper.to_orm(h) for h in highlights]

        # Bulk insert
        self.db.add_all(orm_models)
        await self.db.flush()
        await self.db.commit()

        # Refresh all ORM models to load database-generated attributes
        for orm in orm_models:
            await self.db.refresh(orm)

        # Convert back to domain entities with real IDs
        return [self.mapper.to_domain(orm) for orm in orm_models]

    async def bulk_update_positions(
        self,
        position_updates: list[tuple[HighlightId, Position]],
    ) -> int:
        """Bulk update positions for highlights."""
        if not position_updates:
            return 0

        await self.db.execute(
            update(HighlightORM),
            [
                {"id": highlight_id.value, "position": position.to_json()}
                for highlight_id, position in position_updates
            ],
        )
        await self.db.commit()
        return len(position_updates)

    async def bulk_apply_device_edits(self, edits: list[DeviceEdit]) -> int:
        """Write the e-reader's note, style and edit time onto stored highlights.

        Args:
            edits: The edits to apply, each naming the highlight it belongs to

        Returns:
            Number of highlights written
        """
        if not edits:
            return 0

        await self.db.execute(
            update(HighlightORM),
            [
                {
                    "id": edit.highlight_id.value,
                    "koreader_note": edit.koreader_note,
                    "highlight_style_id": edit.highlight_style_id.value
                    if edit.highlight_style_id
                    else None,
                    "koreader_updated_at": edit.koreader_updated_at,
                }
                for edit in edits
            ],
        )
        await self.db.commit()
        return len(edits)

    async def bulk_fill_placements(self, placements: list[HighlightPlacement]) -> int:
        """Write xpoints, offsets and position onto highlights stored without them.

        Returns:
            Number of highlights written
        """
        if not placements:
            return 0

        await self.db.execute(
            update(HighlightORM),
            [
                {
                    "id": placement.highlight_id.value,
                    "start_xpoint": placement.xpoints.start.to_string(),
                    "end_xpoint": placement.xpoints.end.to_string(),
                    "start_offset": placement.offsets.start if placement.offsets else None,
                    "end_offset": placement.offsets.end if placement.offsets else None,
                    "position": placement.position.to_json() if placement.position else None,
                }
                for placement in placements
            ],
        )
        await self.db.commit()
        return len(placements)

    async def bulk_update_locators(
        self, locators: Mapping[HighlightId, Locator | None], source_hash: str
    ) -> None:
        """Write the derived Locator and its source digest onto stored highlights.

        Alone among this class's writes, a failure here is rolled back before it
        is re-raised: the caller carries on after one, and an uncleared failed
        statement would fail its next one instead.
        """
        if not locators:
            return

        try:
            await self.db.execute(
                update(HighlightORM),
                [
                    {
                        "id": highlight_id.value,
                        "locator": locator.to_dict() if locator else None,
                        "locator_confidence": None,
                        "locator_source_hash": source_hash,
                    }
                    for highlight_id, locator in locators.items()
                ],
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def record_locator(
        self,
        highlight_id: HighlightId,
        locator: Locator,
        confidence: AnchorConfidence,
        source_hash: str,
    ) -> None:
        """Write the Locator a browser reported for one highlight, with its grade."""
        await self.db.execute(
            update(HighlightORM)
            .where(HighlightORM.id == highlight_id.value)
            .values(
                locator=locator.to_dict(),
                locator_confidence=int(confidence),
                locator_source_hash=source_hash,
            )
        )
        await self.db.commit()

    async def mark_removed_from_devices(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """
        Withhold highlights from every e-reader, keeping them whole on the web.

        Unlike soft_delete_by_ids this cascades to nothing: the flashcards,
        bookmarks and embeddings hanging off the highlight are exactly why the
        row cannot simply be deleted when a device drops it.

        Args:
            highlight_ids: List of highlight IDs to withhold
            user_id: User ID for authorization check
            book_id: Book ID for validation

        Returns:
            The IDs actually marked -- those of the requested IDs that belong to
            this user's book, were still live and were not already withheld.
            Everything else is silently skipped: a device re-sending a removal
            after an interrupted sync must not fail.

            A single UPDATE ... RETURNING carries the eligibility check, so two
            devices removing the same highlight at once cannot both report it:
            Postgres re-checks the predicate after waiting for the first writer,
            and the loser matches nothing.
        """
        if not highlight_ids:
            return []

        stmt_mark = (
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
        marked_ids = list((await self.db.execute(stmt_mark)).scalars().all())
        await self.db.commit()

        if marked_ids:
            logger.info(
                f"Removed {len(marked_ids)} highlights from devices for "
                f"book_id={book_id.value}, user_id={user_id.value}"
            )
        return [HighlightId(hid) for hid in marked_ids]

    async def restore_to_devices_by_content_hashes(
        self, hashes: list[ContentHash], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """
        Let the highlights matching these hashes reach e-readers again.

        Args:
            hashes: Content hashes of the highlights to let through
            user_id: User ID for authorization check
            book_id: Book ID for validation

        Returns:
            The IDs of the highlights this call let through -- those that were
            actually withheld. A hash matching a live highlight, another user's
            or none at all changes nothing.
        """
        return await self._clear_flag_by_content_hashes(
            HighlightORM.removed_from_devices_at, hashes, user_id, book_id
        )

    async def restore_deleted_by_content_hashes(
        self, hashes: list[ContentHash], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """
        Undo the soft delete of the highlights matching these hashes.

        What the web delete cascaded away -- flashcards, bookmarks, embeddings
        -- was really deleted then and stays gone; this brings back the
        highlight row alone.

        Args:
            hashes: Content hashes of the highlights to undelete
            user_id: User ID for authorization check
            book_id: Book ID for validation

        Returns:
            The IDs of the highlights this call undeleted -- those that were
            actually soft-deleted.
        """
        return await self._clear_flag_by_content_hashes(
            HighlightORM.deleted_at, hashes, user_id, book_id
        )

    async def _clear_flag_by_content_hashes(
        self,
        flag: InstrumentedAttribute[datetime | None],
        hashes: list[ContentHash],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """
        Clear one withholding timestamp on the rows that still carry it.

        A single UPDATE ... RETURNING carries the eligibility check, mirroring
        mark_removed_from_devices: two devices reviving the same highlight at
        once cannot both report it, and a row revived moments earlier in this
        same request cannot be missed through a stale identity map.
        """
        if not hashes:
            return []

        stmt = (
            update(HighlightORM)
            .where(
                HighlightORM.user_id == user_id.value,
                HighlightORM.book_id == book_id.value,
                HighlightORM.content_hash.in_([h.value for h in hashes]),
                flag.is_not(None),
            )
            .values({flag: None})
            .returning(HighlightORM.id)
            .execution_options(synchronize_session=False)
        )
        cleared_ids = list((await self.db.execute(stmt)).scalars().all())
        await self.db.commit()

        if cleared_ids:
            logger.info(
                f"Cleared {flag.key} on {len(cleared_ids)} highlights for "
                f"book_id={book_id.value}, user_id={user_id.value}"
            )
        return [HighlightId(hid) for hid in cleared_ids]

    async def soft_delete_by_ids(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """
        Soft delete highlights by IDs with value objects.

        Cascades to delete bookmarks and flashcards.

        Args:
            highlight_ids: List of highlight IDs to soft delete
            user_id: User ID for authorization check
            book_id: Book ID for validation

        Returns:
            The IDs actually soft deleted -- those of the requested IDs that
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
        stmt_delete_bookmarks = delete(BookmarkORM).where(BookmarkORM.highlight_id.in_(valid_ids))
        result = await self.db.execute(stmt_delete_bookmarks)
        bookmarks_deleted = getattr(result, "rowcount", 0) or 0

        # Bulk delete all flashcards for valid highlights
        stmt_delete_flashcards = delete(FlashcardORM).where(
            FlashcardORM.highlight_id.in_(valid_ids)
        )
        result = await self.db.execute(stmt_delete_flashcards)
        flashcards_deleted = getattr(result, "rowcount", 0) or 0

        # Bulk soft delete all valid highlights in a single query
        stmt_soft_delete = (
            update(HighlightORM)
            .where(HighlightORM.id.in_(valid_ids))
            .values(deleted_at=datetime.now(UTC))
        )
        await self.db.execute(stmt_soft_delete)

        await self.db.commit()
        logger.info(
            f"Soft deleted {len(valid_ids)} highlights, {bookmarks_deleted} associated bookmarks, "
            f"and {flashcards_deleted} associated flashcards for book_id={book_id.value}, user_id={user_id.value}"
        )
        return [HighlightId(hid) for hid in valid_ids]

    async def find_by_book_id(self, book_id: BookId, user_id: UserId) -> list[Highlight]:
        """
        Get all non-deleted highlights for a book.

        Args:
            book_id: Book ID value object
            user_id: User ID value object

        Returns:
            List of Highlight domain entities
        """
        stmt = select(HighlightORM).where(
            HighlightORM.book_id == book_id.value,
            HighlightORM.user_id == user_id.value,
            HighlightORM.deleted_at.is_(None),
        )
        result = await self.db.execute(stmt)
        orms = result.scalars().all()
        return [self.mapper.to_domain(orm) for orm in orms]

    # Tag-Highlight association methods

    async def add_tag_to_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool:
        """
        Add a tag to a highlight (manages the many-to-many association).

        Args:
            highlight_id: The highlight ID
            tag_id: The tag ID
            user_id: The user ID for authorization check

        Returns:
            True if added, False if already associated or not found
        """
        # Verify ownership and get ORM models
        result = await self.db.execute(
            select(HighlightORM)
            .options(selectinload(HighlightORM.tags))
            .where(
                HighlightORM.id == highlight_id.value,
                HighlightORM.user_id == user_id.value,
            )
        )
        highlight_orm = result.scalar_one_or_none()

        result = await self.db.execute(
            select(TagORM).where(
                TagORM.id == tag_id.value,
                TagORM.user_id == user_id.value,
            )
        )
        tag_orm = result.scalar_one_or_none()

        if not highlight_orm or not tag_orm:
            return False

        # Add association if not already present
        if tag_orm not in highlight_orm.tags:
            highlight_orm.tags.append(tag_orm)
            await self.db.commit()
            return True

        return False

    async def remove_tag_from_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool:
        """
        Remove a tag from a highlight (removes the many-to-many association).

        Args:
            highlight_id: The highlight ID
            tag_id: The tag ID
            user_id: The user ID for authorization check

        Returns:
            True if removed, False if not found or not associated
        """
        # Verify ownership and get ORM models
        result = await self.db.execute(
            select(HighlightORM)
            .options(selectinload(HighlightORM.tags))
            .where(
                HighlightORM.id == highlight_id.value,
                HighlightORM.user_id == user_id.value,
            )
        )
        highlight_orm = result.scalar_one_or_none()

        result = await self.db.execute(
            select(TagORM).where(
                TagORM.id == tag_id.value,
                TagORM.user_id == user_id.value,
            )
        )
        tag_orm = result.scalar_one_or_none()

        if not highlight_orm or not tag_orm:
            return False

        # Remove association if present
        if tag_orm in highlight_orm.tags:
            highlight_orm.tags.remove(tag_orm)
            await self.db.commit()
            return True

        return False
