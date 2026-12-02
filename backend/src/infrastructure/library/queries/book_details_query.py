"""Query adapter for the book-details view.

Reads map ORM rows straight to view DTOs: no aggregates are loaded and no
domain entities are built. Queries select, join, filter, order and group --
they never decide anything. The one rule-derived value on this page (a
highlight's effective label) is delegated to ``LabelResolutionService`` rather
than re-encoded in SQL.
"""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, noload

from src.application.common.queries.refs import BookmarkView, FlashcardRef, TagRef
from src.application.library.queries.book_details import (
    BookDetailsView,
    ChapterWithHighlightsView,
    TagGroupRef,
)
from src.application.reading.queries.chapter_coverage import ChapterCoverageQueryProtocol
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.library.entities.book import ReadingStage
from src.domain.reading.services.chapter_coverage import ChapterReadState
from src.domain.reading.services.highlight_style_resolver import ResolvedLabel
from src.domain.reading.services.reading_statistics_calculator import ReadingStatisticsCalculator
from src.infrastructure.common.queries.row_mappers import flashcard_ref, highlight_row
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.associations import note_tags
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.associations import highlight_tags
from src.infrastructure.reading.orm.bookmark_model import Bookmark as BookmarkORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.tagging.orm.tag_group_model import TagGroup as TagGroupORM
from src.infrastructure.tagging.orm.tag_model import Tag as TagORM


class BookDetailsQuery:
    """Serves the book-details read model from purpose-built selects."""

    def __init__(
        self,
        db: AsyncSession,
        label_resolution_service: LabelResolutionService,
        chapter_coverage_query: ChapterCoverageQueryProtocol,
        statistics_calculator: ReadingStatisticsCalculator,
    ) -> None:
        self.db = db
        self.label_resolution_service = label_resolution_service
        self.chapter_coverage_query = chapter_coverage_query
        self.statistics_calculator = statistics_calculator

    async def get_book_details(self, book_id: BookId, user_id: UserId) -> BookDetailsView | None:
        """Return the view for a user's book, or ``None`` when they have no such book."""
        book_row = await self._fetch_book(book_id, user_id)
        if book_row is None:
            return None
        book, reading_offset = book_row

        labels = await self.label_resolution_service.resolve_for_book(user_id, book_id)
        highlights = await self._fetch_highlight_rows(book_id, user_id)

        return BookDetailsView(
            id=book.id,
            client_book_id=book.client_book_id,
            title=book.title,
            author=book.author,
            isbn=book.isbn,
            cover_file=book.cover_file,
            cover_blurhash=book.cover_blurhash,
            description=book.description,
            language=book.language,
            page_count=book.page_count,
            reading_stage=ReadingStage(book.reading_stage) if book.reading_stage else None,
            review_at_session_start=book.review_at_session_start,
            tags=await self._fetch_tags(book_id, user_id),
            tag_groups=await self._fetch_tag_groups(book_id),
            bookmarks=await self._fetch_bookmarks(book_id),
            book_flashcards=await self._fetch_book_flashcards(book_id, user_id),
            chapters=await self._fetch_chapters(book_id, user_id, highlights, labels),
            highlight_count=len(highlights),
            reading_offset=reading_offset,
            progress_percent=self.statistics_calculator.progress_percent(
                reading_offset, book.total_characters
            ),
            created_at=book.created_at,
            updated_at=book.updated_at,
            last_viewed=book.last_viewed,
        )

    async def _fetch_book(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[BookORM, CharacterOffset | None] | None:
        """Load the book row plus the end offset of its latest reading session."""
        latest_offset = (
            select(ReadingSessionORM.end_offset)
            .where(
                ReadingSessionORM.book_id == book_id.value,
                ReadingSessionORM.user_id == user_id.value,
            )
            .order_by(ReadingSessionORM.start_time.desc())
            .limit(1)
            .scalar_subquery()
        )
        stmt = (
            select(BookORM, latest_offset)
            # Book.tag_groups is lazy="selectin"; the view loads groups itself.
            .options(noload(BookORM.tag_groups))
            .where(
                BookORM.id == book_id.value,
                BookORM.user_id == user_id.value,
            )
        )
        row = (await self.db.execute(stmt)).first()
        if row is None:
            return None
        return row[0], row[1]

    async def _fetch_tags(self, book_id: BookId, user_id: UserId) -> tuple[TagRef, ...]:
        """Load the book's tags that are in active use, ordered by name."""
        has_active_highlight = (
            select(highlight_tags.c.tag_id)
            .join(HighlightORM, HighlightORM.id == highlight_tags.c.highlight_id)
            .where(
                highlight_tags.c.tag_id == TagORM.id,
                HighlightORM.deleted_at.is_(None),
            )
            .exists()
        )
        has_note = select(note_tags.c.tag_id).where(note_tags.c.tag_id == TagORM.id).exists()
        stmt = (
            select(TagORM.id, TagORM.name, TagORM.tag_group_id)
            .where(
                TagORM.book_id == book_id.value,
                TagORM.user_id == user_id.value,
                or_(has_active_highlight, has_note),
            )
            .order_by(TagORM.name)
        )
        rows = (await self.db.execute(stmt)).all()
        return tuple(
            TagRef(id=row.id, name=row.name, tag_group_id=row.tag_group_id) for row in rows
        )

    async def _fetch_tag_groups(self, book_id: BookId) -> tuple[TagGroupRef, ...]:
        """Load the book's tag groups, ordered by name."""
        stmt = (
            select(TagGroupORM.id, TagGroupORM.name)
            .where(TagGroupORM.book_id == book_id.value)
            .order_by(TagGroupORM.name)
        )
        rows = (await self.db.execute(stmt)).all()
        return tuple(TagGroupRef(id=row.id, name=row.name) for row in rows)

    async def _fetch_bookmarks(self, book_id: BookId) -> tuple[BookmarkView, ...]:
        """Load the book's bookmarks, newest first."""
        stmt = (
            select(BookmarkORM)
            .where(BookmarkORM.book_id == book_id.value)
            .order_by(BookmarkORM.created_at.desc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return tuple(
            BookmarkView(
                id=row.id,
                book_id=row.book_id,
                highlight_id=row.highlight_id,
                created_at=row.created_at,
            )
            for row in rows
        )

    async def _fetch_book_flashcards(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[FlashcardRef, ...]:
        """Load the flashcards that hang off the book itself rather than a highlight."""
        stmt = (
            select(FlashcardORM)
            .where(
                FlashcardORM.book_id == book_id.value,
                FlashcardORM.user_id == user_id.value,
                FlashcardORM.highlight_id.is_(None),
            )
            .order_by(FlashcardORM.created_at.desc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return tuple(flashcard_ref(row) for row in rows)

    async def _fetch_chapters(
        self,
        book_id: BookId,
        user_id: UserId,
        highlights: Sequence[HighlightORM],
        labels: dict[int, ResolvedLabel],
    ) -> tuple[ChapterWithHighlightsView, ...]:
        """Load every chapter of the book with the highlights that sit in it.

        Chapters without highlights are kept, and highlight groups whose chapter
        is not among the book's chapters are appended at the end. A highlight with
        no chapter at all belongs to no group, so the tree holds fewer highlights
        than the book has -- hence ``BookDetailsView.highlight_count``.
        """
        chapters = await self._fetch_chapter_rows(book_id, user_id)
        read_states = {
            coverage.chapter_id.value: coverage.read_state
            for coverage in await self.chapter_coverage_query.get_chapter_coverage(book_id, user_id)
        }

        grouped: dict[int, list[HighlightORM]] = defaultdict(list)
        orphan_chapters: dict[int, ChapterORM] = {}
        chapters_by_id = {chapter.id: chapter for chapter in chapters}
        for highlight in highlights:
            chapter_id = highlight.chapter_id
            if chapter_id is None:
                continue
            grouped[chapter_id].append(highlight)
            if chapter_id not in chapters_by_id and highlight.chapter is not None:
                orphan_chapters[chapter_id] = highlight.chapter

        ordered = list(chapters) + sorted(
            orphan_chapters.values(), key=lambda chapter: chapter.chapter_number or 0
        )
        return tuple(
            _chapter_view(
                chapter,
                read_states.get(chapter.id, ChapterReadState.UNMEASURABLE),
                grouped.get(chapter.id, []),
                labels,
            )
            for chapter in ordered
        )

    async def _fetch_chapter_rows(self, book_id: BookId, user_id: UserId) -> Sequence[ChapterORM]:
        """Load every chapter of the book, ordered by chapter number."""
        stmt = (
            select(ChapterORM)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(
                BookORM.id == book_id.value,
                BookORM.user_id == user_id.value,
            )
            .order_by(ChapterORM.chapter_number)
        )
        return (await self.db.execute(stmt)).scalars().all()

    async def _fetch_highlight_rows(
        self, book_id: BookId, user_id: UserId
    ) -> Sequence[HighlightORM]:
        """Load the book's live highlights with their chapter, tags and flashcards, in book order."""
        stmt = (
            select(HighlightORM)
            .options(
                joinedload(HighlightORM.chapter),
                joinedload(HighlightORM.tags),
                joinedload(HighlightORM.flashcards),
                # Highlight.reading_sessions is lazy="selectin" and unused here.
                noload(HighlightORM.reading_sessions),
            )
            .where(
                HighlightORM.book_id == book_id.value,
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
            )
            .order_by(*BOOK_ORDER)
        )
        return (await self.db.execute(stmt)).unique().scalars().all()


def _chapter_view(
    chapter: ChapterORM,
    read_state: ChapterReadState,
    highlights: list[HighlightORM],
    labels: dict[int, ResolvedLabel],
) -> ChapterWithHighlightsView:
    """Map a chapter row and its highlights to the view DTO."""
    return ChapterWithHighlightsView(
        id=chapter.id,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        parent_id=chapter.parent_id,
        start_offset=chapter.start_offset,
        read_state=read_state,
        highlights=tuple(highlight_row(row, labels) for row in highlights),
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )
