"""Give every Book a current Text Index."""

import asyncio
import time
from collections.abc import Sequence

import structlog

from src.application.common.transaction import Transaction
from src.application.library.chapter_ranges import chapter_ranges
from src.application.library.protocols.book_lock import BookLockProtocol
from src.application.library.protocols.book_opener import OpenedBook, VersionedBookOpener
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import BookFile, read_stored_epub
from src.application.semantic.chunking import CHUNKING_VERSION, Chunk, chunks_of
from src.application.semantic.idempotency import current_model_name
from src.application.semantic.protocols.embedding_client import EmbeddingClientProtocol
from src.application.semantic.protocols.text_index_store import (
    EmbeddedChunk,
    TextIndexStoreProtocol,
    TextIndexVersions,
)
from src.config import Settings
from src.domain.common.value_objects import BookId, ChapterId, XPoint

logger = structlog.get_logger(__name__)


def _cut(opened_book: OpenedBook, chapters: Sequence[tuple[ChapterId, XPoint]]) -> list[Chunk]:
    # Placed anew, as the stored offsets may still be those of an older counting rule.
    return chunks_of(opened_book, chapter_ranges(opened_book, chapters))


class IndexBookTextUseCase:
    """Index the Books that need it, one at a time, committing each.

    A run that stops part-way resumes where it left off.
    """

    def __init__(
        self,
        *,
        store: TextIndexStoreProtocol,
        chapter_repository: ChapterRepositoryProtocol,
        book_lock: BookLockProtocol,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_opener: VersionedBookOpener,
        client: EmbeddingClientProtocol,
        settings: Settings,
    ) -> None:
        self._store = store
        self._chapter_repository = chapter_repository
        self._book_lock = book_lock
        self._transaction = transaction
        self._file_repository = file_repository
        self._book_opener = book_opener
        self._client = client
        self._enabled = settings.BOOK_TEXT_INDEX_ENABLED
        self._versions = TextIndexVersions(
            chunking_version=CHUNKING_VERSION,
            offsets_version=book_opener.offsets_version,
            model_name=current_model_name(settings),
            model_version=settings.EMBEDDING_MODEL_VERSION,
        )

    async def index_books_needing_it(self) -> None:
        """Index every Book that needs it, those created during the run included.

        A Book that fails is logged and left as it is, so the next run tries it again.
        """
        # A job enqueued before the index was switched off can still be in the queue.
        if not self._enabled:
            return
        waiting = await self._store.books_needing_index(self._versions)
        logger.info("book_text_indexing_started", books=len(waiting))
        attempted: set[BookId] = set()
        while book := await self._next_book(attempted):
            attempted.add(book.id)
            try:
                await self._index(book)
            except Exception:
                logger.exception("book_text_not_indexed", book_id=book.id.value)
                await self._transaction.rollback()

    async def _next_book(self, attempted: set[BookId]) -> BookFile | None:
        waiting = await self._store.books_needing_index(self._versions)
        return next((book for book in waiting if book.id not in attempted), None)

    async def _index(self, book: BookFile) -> None:
        started = time.monotonic()
        chapters = [
            (chapter.id, XPoint.parse(chapter.start_xpoint))
            for chapter in await self._chapter_repository.find_all_by_book(book.id, book.user_id)
        ]
        # Embedding can take many minutes, and an open transaction would hold a
        # database connection all that time.
        await self._transaction.commit()

        opened_book = await read_stored_epub(book, self._file_repository, self._book_opener)
        chunks = await asyncio.to_thread(_cut, opened_book, chapters)
        embeddings = await self._client.embed([chunk.text for chunk in chunks])

        if not await self._book_lock.lock(book.id, book.user_id):
            logger.info("book_deleted_while_indexing", book_id=book.id.value)
            return
        await self._store.replace(
            book,
            self._versions,
            [
                EmbeddedChunk(chunk, vector)
                for chunk, vector in zip(chunks, embeddings.vectors, strict=True)
            ],
        )
        await self._transaction.commit()
        logger.info(
            "book_text_indexed",
            book_id=book.id.value,
            chunks=len(chunks),
            seconds=round(time.monotonic() - started, 1),
            tokens=embeddings.tokens,
        )
