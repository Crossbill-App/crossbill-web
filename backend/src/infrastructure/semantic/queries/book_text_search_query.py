"""Query adapter for the search of the text of Books."""

from collections.abc import Collection, Sequence

from sqlalchemy import Float, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.semantic.idempotency import current_model_name
from src.application.semantic.queries.book_text_search import ChunkView
from src.config import Settings
from src.domain.common.value_objects.ids import UserId
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.semantic.orm.text_index_model import Chunk as ChunkORM
from src.infrastructure.semantic.orm.text_index_model import TextIndex as TextIndexORM
from src.infrastructure.semantic.queries.cosine_similarity import cosine_similarity

_OVERLAPS_HIGHLIGHT = (
    exists()
    .where(
        HighlightORM.book_id == ChunkORM.book_id,
        HighlightORM.deleted_at.is_(None),
        HighlightORM.start_offset < ChunkORM.end_offset,
        HighlightORM.end_offset > ChunkORM.start_offset,
    )
    .label("overlaps_highlight")
)


class BookTextSearchQuery:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def indexed_book_ids(self, user_id: UserId) -> frozenset[int]:
        rows = await self.db.execute(
            select(TextIndexORM.book_id)
            .join(BookORM, BookORM.id == TextIndexORM.book_id)
            .where(
                BookORM.user_id == user_id.value,
                TextIndexORM.model_name == current_model_name(self.settings),
                TextIndexORM.model_version == self.settings.EMBEDDING_MODEL_VERSION,
            )
        )
        return frozenset(rows.scalars())

    async def closest_chunks(
        self,
        *,
        embedding: list[float],
        user_id: UserId,
        book_ids: Collection[int],
        limit: int,
    ) -> list[ChunkView]:
        in_scope = (ChunkORM.user_id == user_id.value, ChunkORM.book_id.in_(book_ids))
        if is_postgres(self.db):
            distance = ChunkORM.embedding.op("<=>", return_type=Float)(embedding)
            ranked = await self.db.execute(
                select(ChunkORM.id).where(*in_scope).order_by(distance, ChunkORM.id).limit(limit)
            )
            return await self._views(ranked.scalars().all())

        rows = await self.db.execute(select(ChunkORM.id, ChunkORM.embedding).where(*in_scope))
        closest_first = sorted(
            rows, key=lambda row: (-cosine_similarity(embedding, row.embedding), row.id)
        )
        return await self._views([row.id for row in closest_first[:limit]])

    async def _views(self, chunk_ids: Sequence[int]) -> list[ChunkView]:
        """The Chunks with these ids, in the same order."""
        rows = await self.db.execute(
            select(
                ChunkORM.id,
                ChunkORM.book_id,
                BookORM.title,
                ChunkORM.chapter_id,
                ChapterORM.name,
                ChunkORM.start_xpoint,
                ChunkORM.end_xpoint,
                ChunkORM.start_offset,
                ChunkORM.text,
                _OVERLAPS_HIGHLIGHT,
            )
            .join(BookORM, BookORM.id == ChunkORM.book_id)
            .outerjoin(ChapterORM, ChapterORM.id == ChunkORM.chapter_id)
            .where(ChunkORM.id.in_(chunk_ids))
        )
        views = {
            row.id: ChunkView(
                book_id=row.book_id,
                book_title=row.title,
                chapter_id=row.chapter_id,
                chapter_name=row.name,
                start_xpoint=row.start_xpoint,
                end_xpoint=row.end_xpoint,
                start_offset=row.start_offset.value,
                text=row.text,
                overlaps_highlight=row.overlaps_highlight,
            )
            for row in rows
        }
        # Indexing a Book again can replace its Chunks between the two statements.
        return [views[chunk_id] for chunk_id in chunk_ids if chunk_id in views]
