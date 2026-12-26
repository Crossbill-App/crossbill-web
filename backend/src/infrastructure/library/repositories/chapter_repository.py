from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import BookId, ChapterId, UserId
from src.domain.library.entities.chapter import Chapter, TocChapter
from src.infrastructure.library.mappers.chapter_mapper import ChapterMapper
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM


class ChapterRepository:
    """Domain-centric repository for Chapter persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.mapper = ChapterMapper()

    async def find_by_id(self, chapter_id: ChapterId, user_id: UserId) -> Chapter | None:
        """Find a chapter by ID with ownership verification."""
        stmt = (
            select(ChapterORM)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(ChapterORM.id == chapter_id.value)
            .where(BookORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()
        return self.mapper.to_domain(orm_model) if orm_model else None

    async def find_by_ids(self, chapter_ids: list[int], user_id: UserId) -> list[Chapter]:
        """Find chapters by ids with ownership verification (via the owning book)."""
        if not chapter_ids:
            return []
        stmt = (
            select(ChapterORM)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(ChapterORM.id.in_(chapter_ids))
            .where(BookORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_models = result.scalars().all()
        return [self.mapper.to_domain(m) for m in orm_models]

    async def find_all_by_book(self, book_id: BookId, user_id: UserId) -> list[Chapter]:
        """Find all chapters for a book, ordered by chapter_number."""
        stmt = (
            select(ChapterORM)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(BookORM.id == book_id.value)
            .where(BookORM.user_id == user_id.value)
            .order_by(ChapterORM.chapter_number)
        )
        result = await self.db.execute(stmt)
        orm_models = result.scalars().all()
        return [self.mapper.to_domain(m) for m in orm_models]

    async def add_chapters(self, book_id: BookId, chapters: list[TocChapter]) -> None:
        """Insert a book's table of contents in order, all chapters or none."""
        try:
            rows: list[ChapterORM] = []
            for chapter in chapters:
                row = _chapter_row(book_id, chapter, _parent_id(chapter, rows))
                self.db.add(row)
                await self.db.flush()
                rows.append(row)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

    async def save_star(self, chapter: Chapter) -> None:
        """Store whether, and since when, the chapter is starred."""
        await self.db.execute(
            update(ChapterORM)
            .where(ChapterORM.id == chapter.id.value)
            .values(starred_at=chapter.starred_at)
        )
        await self.db.commit()


def _parent_id(chapter: TocChapter, earlier: list[ChapterORM]) -> int | None:
    if chapter.parent_index is None:
        return None
    if not 0 <= chapter.parent_index < len(earlier):
        raise ValueError(
            f"Entry {len(earlier)} names parent {chapter.parent_index}, not an earlier entry"
        )
    return earlier[chapter.parent_index].id


def _chapter_row(book_id: BookId, chapter: TocChapter, parent_id: int | None) -> ChapterORM:
    return ChapterORM(
        book_id=book_id.value,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        parent_id=parent_id,
        start_xpoint=chapter.start_xpoint,
        end_xpoint=chapter.end_xpoint,
        start_offset=chapter.offsets.start,
        end_offset=chapter.offsets.end,
    )
