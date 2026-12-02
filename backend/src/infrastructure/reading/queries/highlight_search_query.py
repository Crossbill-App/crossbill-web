"""Query adapter for the in-book highlight search.

The old path loaded each match as a full ``Highlight`` aggregate plus the
book, chapter, tags and flashcards behind it, mapped every one through a
domain entity, and then threw the book away. Here the rows go straight to view
DTOs. The one rule-derived value on the page -- a highlight's effective label
-- is delegated to ``LabelResolutionService`` rather than re-encoded in SQL.

Relevance decides which highlights match; the matches are listed in book
order. Grouping stays in Python rather than becoming a ``GROUP BY``, because
the chapter rows arrive on the join anyway.
"""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, noload

from src.application.reading.queries.highlight_search import (
    BookHighlightSearchView,
    SearchChapterView,
)
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.highlight_style_resolver import ResolvedLabel
from src.infrastructure.common.queries.row_mappers import highlight_row
from src.infrastructure.common.sql import LIKE_ESCAPE_CHAR, escape_like_pattern
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class HighlightSearchQuery:
    """Serves the in-book highlight search from one select plus label resolution."""

    def __init__(self, db: AsyncSession, label_resolution_service: LabelResolutionService) -> None:
        self.db = db
        self.label_resolution_service = label_resolution_service

    async def search_in_book(
        self, book_id: BookId, user_id: UserId, search_text: str, limit: int = 100
    ) -> BookHighlightSearchView | None:
        """Return the matches grouped by chapter, or ``None`` if the user has no such book."""
        if not await self._owns_book(book_id, user_id):
            return None

        matches = await self._fetch_matches(book_id, user_id, search_text, limit)
        labels = await self.label_resolution_service.resolve_for_book(user_id, book_id)
        chapters = _group_by_chapter(matches, labels)
        return BookHighlightSearchView(
            chapters=chapters,
            total=sum(len(chapter.highlights) for chapter in chapters),
        )

    async def _owns_book(self, book_id: BookId, user_id: UserId) -> bool:
        """Report whether the book exists and belongs to the user."""
        stmt = select(BookORM.id).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).first() is not None

    async def _fetch_matches(
        self, book_id: BookId, user_id: UserId, search_text: str, limit: int
    ) -> Sequence[HighlightORM]:
        """Load the ``limit`` most relevant of the book's live matching highlights, in book order.

        PostgreSQL ranks by its full-text index; SQLite has none, so tests and
        local runs fall back to a LIKE scan ranked by recency.
        """
        is_postgresql = self.db.bind.dialect.name == "postgresql"
        matching = select(HighlightORM.id).where(
            HighlightORM.user_id == user_id.value,
            HighlightORM.book_id == book_id.value,
            HighlightORM.deleted_at.is_(None),
        )

        if search_text and is_postgresql:
            search_query = func.plainto_tsquery("english", search_text)
            matching = matching.where(
                HighlightORM.text_search_vector.op("@@")(search_query)
            ).order_by(func.ts_rank(HighlightORM.text_search_vector, search_query).desc())
        else:
            if search_text:
                escaped = escape_like_pattern(search_text)
                matching = matching.where(
                    HighlightORM.text.ilike(f"%{escaped}%", escape=LIKE_ESCAPE_CHAR)
                )
            matching = matching.order_by(HighlightORM.created_at.desc())

        stmt = (
            select(HighlightORM)
            .options(
                joinedload(HighlightORM.chapter),
                joinedload(HighlightORM.tags),
                joinedload(HighlightORM.flashcards),
                # Highlight.reading_sessions is lazy="selectin" and unused here.
                noload(HighlightORM.reading_sessions),
            )
            .where(HighlightORM.id.in_(matching.limit(limit).scalar_subquery()))
            .order_by(*BOOK_ORDER)
        )
        return (await self.db.execute(stmt)).unique().scalars().all()


def _group_by_chapter(
    matches: Sequence[HighlightORM], labels: dict[int, ResolvedLabel]
) -> tuple[SearchChapterView, ...]:
    """Bucket matches into their chapters, ordered by chapter number.

    A match whose chapter is unknown is dropped: the response lists chapters,
    and there is no chapter to list it under.
    """
    grouped: dict[int, list[HighlightORM]] = defaultdict(list)
    chapters: dict[int, ChapterORM] = {}
    for row in matches:
        if row.chapter is None:
            continue
        grouped[row.chapter.id].append(row)
        chapters[row.chapter.id] = row.chapter

    ordered = sorted(chapters.values(), key=lambda chapter: chapter.chapter_number or 0)
    return tuple(_chapter_view(chapter, grouped[chapter.id], labels) for chapter in ordered)


def _chapter_view(
    chapter: ChapterORM,
    matches: list[HighlightORM],
    labels: dict[int, ResolvedLabel],
) -> SearchChapterView:
    """Map a chapter and the matches inside it to the view DTO."""
    return SearchChapterView(
        id=chapter.id,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        highlights=tuple(highlight_row(row, labels) for row in matches),
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )
