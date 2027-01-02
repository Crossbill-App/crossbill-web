"""The Text Indexes of Books, as rows."""

from itertools import batched

from sqlalchemy import delete, exists, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.stored_epub import BookFile
from src.application.semantic.protocols.text_index_store import EmbeddedChunk, TextIndexVersions
from src.domain.common.value_objects import BookId, UserId
from src.infrastructure.library.orm.book_model import Book
from src.infrastructure.library.orm.chapter_model import Chapter
from src.infrastructure.reading.orm.range_columns import range_values
from src.infrastructure.semantic.orm.text_index_model import Chunk, TextIndex

# The vectors of one statement are turned into text on the event loop.
_CHUNKS_PER_INSERT = 100


class TextIndexStore:
    """No method commits: the caller's transaction does."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def books_needing_index(self, versions: TextIndexVersions) -> list[BookFile]:
        is_current = exists().where(
            TextIndex.book_id == Book.id,
            TextIndex.chunking_version == versions.chunking_version,
            TextIndex.offsets_version == versions.offsets_version,
            TextIndex.model_name == versions.model_name,
            TextIndex.model_version == versions.model_version,
        )
        rows = await self.db.execute(
            select(Book.id, Book.user_id, Book.epub_file)
            .where(~is_current, exists().where(Chapter.book_id == Book.id))
            .order_by(Book.id)
        )
        return [BookFile(BookId(row.id), UserId(row.user_id), row.epub_file) for row in rows]

    async def replace(
        self, book: BookFile, versions: TextIndexVersions, chunks: list[EmbeddedChunk]
    ) -> None:
        await self.db.execute(delete(TextIndex).where(TextIndex.book_id == book.id.value))
        await self.db.execute(
            insert(TextIndex).values(
                book_id=book.id.value,
                chunking_version=versions.chunking_version,
                offsets_version=versions.offsets_version,
                model_name=versions.model_name,
                model_version=versions.model_version,
            )
        )
        for group in batched(chunks, _CHUNKS_PER_INSERT):
            await self.db.execute(insert(Chunk), [_row(book, embedded) for embedded in group])


def _row(book: BookFile, embedded: EmbeddedChunk) -> dict[str, object]:
    chunk = embedded.chunk
    return {
        "user_id": book.user_id.value,
        "book_id": book.id.value,
        "chapter_id": chunk.chapter_id.value if chunk.chapter_id else None,
        **range_values(chunk.placement),
        "text": chunk.text,
        "embedding": embedded.vector,
    }
