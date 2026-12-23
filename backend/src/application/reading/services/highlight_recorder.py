"""Recording the highlights every reader makes through one set of rules."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

import structlog

from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    CharacterRange,
    ContentHash,
    HighlightId,
    Placement,
    UserId,
)
from src.domain.library.services.chapter_offsets import chapter_at
from src.domain.reading.entities.highlight import Highlight

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PlacedHighlight:
    """A highlight a reader made, already placed in the book's EPUB.

    ``revive`` says the reader marked the passage on purpose, so a Duplicate of a deleted
    or Withheld highlight brings it back.
    """

    text: str
    placement: Placement
    device_datetime: datetime
    origin_device_id: str | None
    revive: bool
    color: str | None = None
    drawing_style: str | None = None
    ereader_updated_at: datetime | None = None
    highlight_note: str | None = None

    @cached_property
    def content_hash(self) -> ContentHash:
        return Highlight.content_hash_of(self.text)


@dataclass(frozen=True)
class RecordedHighlights:
    """What HighlightRecorder.record stored, and the stored highlights its Duplicates matched."""

    created: list[Highlight]
    # As they are after any revival.
    matched: list[Highlight]
    # Of a stored highlight or of one ahead of it in the same call.
    duplicates: int
    revived: int
    # Created or revived after a delete in Crossbill; a Withheld one kept its embedding.
    to_embed: list[HighlightId]


@dataclass(frozen=True)
class RecordedHighlight:
    """The highlight created, or the stored one its Duplicate matched, as it is after any
    revival."""

    highlight: Highlight
    created: bool
    # Holds the highlight when it was created, or revived after a delete in Crossbill.
    to_embed: list[HighlightId]


@dataclass(frozen=True)
class _Revival:
    highlights: list[Highlight]
    revived: int
    deleted: list[HighlightId]


class HighlightRecorder:
    """Attributes, deduplicates, revives and inserts the highlights readers make.

    Nothing here commits: the calling use case does.
    """

    def __init__(
        self, store: HighlightStoreProtocol, chapter_repository: ChapterRepositoryProtocol
    ) -> None:
        self.store = store
        self.chapter_repository = chapter_repository

    async def record(
        self, book_id: BookId, user_id: UserId, placed: Sequence[PlacedHighlight]
    ) -> RecordedHighlights:
        """Store the highlights that are not Duplicates; of one passage, the first wins."""
        stored = await self.store.find_by_content_hashes(
            user_id, book_id, {made.content_hash for made in placed}
        )

        seen = {highlight.content_hash for highlight in stored}
        unique: list[PlacedHighlight] = []
        for made in placed:
            if made.content_hash not in seen:
                unique.append(made)
                seen.add(made.content_hash)

        revival = await self._revive(
            book_id, stored, {made.content_hash for made in placed if made.revive}
        )
        created = await self.store.insert(await self._created(book_id, user_id, unique))
        return RecordedHighlights(
            created=created,
            matched=revival.highlights,
            duplicates=len(placed) - len(unique),
            revived=revival.revived,
            to_embed=[highlight.id for highlight in created] + revival.deleted,
        )

    async def revive_stored_highlight_of(
        self, book_id: BookId, user_id: UserId, text: str
    ) -> RecordedHighlight | None:
        """The book's stored highlight of this text, revived, or ``None`` if it has none.

        After ``None``, ``create_or_revive`` stores the highlight without looking again.
        """
        content_hash = Highlight.content_hash_of(text)
        stored = await self.store.find_by_content_hashes(user_id, book_id, [content_hash])
        if not stored:
            return None
        return await self._matched(book_id, stored, {content_hash})

    async def create_or_revive(
        self, book_id: BookId, user_id: UserId, made: PlacedHighlight
    ) -> RecordedHighlight:
        """Store a highlight the book was found not to hold.

        One another request stored since then is the answer, revived if ``made`` asks for it.
        """
        [new] = await self._created(book_id, user_id, [made])
        created = await self.store.insert_unless_stored(new)
        if created is not None:
            return RecordedHighlight(highlight=created, created=True, to_embed=[created.id])
        stored = await self.store.find_by_content_hashes(user_id, book_id, [made.content_hash])
        return await self._matched(book_id, stored, {made.content_hash} if made.revive else set())

    async def _matched(
        self, book_id: BookId, stored: list[Highlight], wanted: Collection[ContentHash]
    ) -> RecordedHighlight:
        revival = await self._revive(book_id, stored, wanted)
        [highlight] = revival.highlights
        return RecordedHighlight(highlight=highlight, created=False, to_embed=revival.deleted)

    async def _created(
        self, book_id: BookId, user_id: UserId, placed: Sequence[PlacedHighlight]
    ) -> list[Highlight]:
        """Each new highlight under the Chapter whose range holds its start."""
        if not placed:
            return []
        chapters = await self.chapter_repository.find_all_by_book(book_id, user_id)
        chapter_ranges = {chapter.id: chapter.offsets for chapter in chapters}
        return [_new_highlight(user_id, book_id, made, chapter_ranges) for made in placed]

    async def _revive(
        self, book_id: BookId, stored: list[Highlight], wanted: Collection[ContentHash]
    ) -> _Revival:
        """Revive the stored highlights of the wanted hashes that are deleted or withheld.

        What a delete in Crossbill cascaded away -- flashcards, bookmarks, the embedding -- stays
        gone; the highlight's own place in the book is left as it was stored.
        """
        due = [
            highlight
            for highlight in stored
            if highlight.content_hash in wanted and highlight.is_revivable()
        ]
        if not due:
            return _Revival(highlights=stored, revived=0, deleted=[])

        deleted = [highlight.id for highlight in due if highlight.is_deleted()]
        for highlight in due:
            highlight.revive()
        saved = {highlight.id: highlight for highlight in await self.store.save_all(due)}

        logger.info(
            "highlights_revived",
            book_id=book_id.value,
            withheld=sum(highlight.is_withheld() for highlight in due),
            deleted=len(deleted),
        )
        return _Revival(
            highlights=[saved.get(highlight.id, highlight) for highlight in stored],
            revived=len(due),
            deleted=deleted,
        )


def _new_highlight(
    user_id: UserId,
    book_id: BookId,
    made: PlacedHighlight,
    chapter_ranges: dict[ChapterId, CharacterRange],
) -> Highlight:
    return Highlight.create(
        user_id=user_id,
        book_id=book_id,
        text=made.text,
        chapter_id=chapter_at(chapter_ranges, made.placement.offsets.start),
        placement=made.placement,
        color=made.color,
        drawing_style=made.drawing_style,
        device_datetime=made.device_datetime,
        ereader_updated_at=made.ereader_updated_at,
        highlight_note=made.highlight_note,
        origin_device_id=made.origin_device_id,
    )
