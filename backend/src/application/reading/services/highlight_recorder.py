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
    UserId,
    XPointRange,
)
from src.domain.library.services.chapter_offsets import chapter_at
from src.domain.reading.entities.highlight import Highlight

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PlacedHighlight:
    """A highlight a reader made, already placed in the book's EPUB.

    ``revive`` says the reader marked the passage on purpose, so a stored copy that is
    deleted or Withheld comes back rather than staying gone.
    """

    text: str
    xpoints: XPointRange
    offsets: CharacterRange
    device_datetime: datetime
    origin_device_id: str | None
    revive: bool
    color: str | None = None
    drawing_style: str | None = None
    koreader_updated_at: datetime | None = None
    koreader_note: str | None = None

    @cached_property
    def content_hash(self) -> ContentHash:
        return Highlight.content_hash_of(self.text)


@dataclass(frozen=True)
class RecordedHighlights:
    """What record_highlights stored, and the stored highlights its Duplicates matched."""

    created: list[Highlight]
    # As they are after any revival.
    matched: list[Highlight]
    # Of a stored highlight or of one earlier in the batch.
    duplicates: int
    revived: int
    # Created and undeleted: a highlight only returned to devices kept its embedding.
    to_embed: list[HighlightId]


@dataclass(frozen=True)
class MatchedHighlight:
    """The stored highlight a Duplicate matched, as it is after any revival."""

    highlight: Highlight
    # Holds the highlight when the revival undid a web delete, which took its embedding.
    to_embed: list[HighlightId]


@dataclass(frozen=True)
class _Revival:
    highlights: list[Highlight]
    revived: int
    undeleted: list[HighlightId]


class HighlightRecorder:
    """Attributes, deduplicates, revives and inserts the highlights readers make.

    Nothing here commits: the calling use case does.
    """

    def __init__(
        self, store: HighlightStoreProtocol, chapter_repository: ChapterRepositoryProtocol
    ) -> None:
        self.store = store
        self.chapter_repository = chapter_repository

    async def record_highlights(
        self, book_id: BookId, user_id: UserId, placed: Sequence[PlacedHighlight]
    ) -> RecordedHighlights:
        """Store the highlights the book holds no copy of; of one passage, the first wins."""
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
            to_embed=[highlight.id for highlight in created] + revival.undeleted,
        )

    async def revive_stored_highlight_of(
        self, book_id: BookId, user_id: UserId, text: str
    ) -> MatchedHighlight | None:
        """The book's stored highlight of this text, revived, or ``None`` if it has none."""
        content_hash = Highlight.content_hash_of(text)
        stored = await self.store.find_by_content_hashes(user_id, book_id, [content_hash])
        if not stored:
            return None
        revival = await self._revive(book_id, stored, {content_hash})
        [highlight] = revival.highlights
        return MatchedHighlight(highlight=highlight, to_embed=revival.undeleted)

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

        What a web delete cascaded away -- flashcards, bookmarks, the embedding -- stays
        gone; the highlight's own place in the book is left as it was stored.
        """
        due = [
            highlight
            for highlight in stored
            if highlight.content_hash in wanted and not highlight.is_live()
        ]
        if not due:
            return _Revival(highlights=stored, revived=0, undeleted=[])

        undeleted = [highlight.id for highlight in due if highlight.is_deleted()]
        unwithheld = sum(highlight.is_withheld() for highlight in due)
        for highlight in due:
            highlight.revive()
        saved = {highlight.id: highlight for highlight in await self.store.save_all(due)}

        logger.info(
            "highlights_revived",
            book_id=book_id.value,
            unwithheld=unwithheld,
            undeleted=len(undeleted),
        )
        return _Revival(
            highlights=[saved.get(highlight.id, highlight) for highlight in stored],
            revived=len(due),
            undeleted=undeleted,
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
        chapter_id=chapter_at(chapter_ranges, made.offsets.start),
        xpoints=made.xpoints,
        offsets=made.offsets,
        color=made.color,
        drawing_style=made.drawing_style,
        device_datetime=made.device_datetime,
        koreader_updated_at=made.koreader_updated_at,
        koreader_note=made.koreader_note,
        origin_device_id=made.origin_device_id,
    )
