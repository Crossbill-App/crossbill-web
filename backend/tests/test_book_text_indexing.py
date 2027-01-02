"""Tests for the background job that gives every Book a Text Index.

No endpoint reaches the job's use case, so it is driven directly with the real store and
library; only the file store and the embedding model are faked. That an upload enqueues
the job is tested through the API.
"""

from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from src.application.library.stored_epub import BookFile
from src.application.semantic.chunking import CHUNKING_VERSION
from src.application.semantic.commands.index_book_text_use_case import IndexBookTextUseCase
from src.application.semantic.protocols.embedding_client import EmbeddingClientError, Embeddings
from src.application.semantic.protocols.text_index_store import EmbeddedChunk, TextIndexVersions
from src.config import get_settings
from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.common.transaction import SqlAlchemyTransaction
from src.infrastructure.library.repositories.book_row_lock import BookRowLock
from src.infrastructure.library.repositories.chapter_repository import ChapterRepository
from src.infrastructure.library.services.crossbill_location_book_opener import (
    CrossbillLocationBookOpener,
)
from src.infrastructure.semantic.repositories.text_index_store import TextIndexStore
from src.models import Book, Chunk, TextIndex, User
from tests.conftest import (
    MINIMAL_EPUB,
    OFFSETS_VERSION,
    chapter_row,
    create_test_book,
    upload_epub,
)
from tests.epub_builders import epub_of_bodies
from tests.fakes import EpubsByName, FakeEmbeddingClient, FakeJobQueue
from tests.minimal_epub import CH1_START, CH2_START
from tests.semantic_helpers import TEST_MODEL_NAME, embeddings_enabled

JOB = "index_book_text"
TITLE = "A title that is private"

EPUBS = EpubsByName(
    {"minimal.epub": MINIMAL_EPUB, "images.epub": epub_of_bodies('<img src="a.png" alt=""/>')}
)


@dataclass
class EventfulEmbeddingClient(FakeEmbeddingClient):
    """Runs ``on_first_call`` before it answers for the first time."""

    on_first_call: Callable[[], Awaitable[None]] | None = None

    async def embed(self, texts: list[str]) -> Embeddings:
        if self.on_first_call is not None and not self.calls:
            await self.on_first_call()
        return await super().embed(texts)


async def run_job(
    db_session: AsyncSession,
    client: FakeEmbeddingClient,
    *,
    store: TextIndexStore | None = None,
    enabled: bool = True,
) -> None:
    await IndexBookTextUseCase(
        store=store or TextIndexStore(db_session),
        chapter_repository=ChapterRepository(db_session),
        book_lock=BookRowLock(db_session),
        transaction=SqlAlchemyTransaction(db_session),
        file_repository=EPUBS,
        book_opener=CrossbillLocationBookOpener(),
        client=client,
        settings=get_settings().model_copy(
            update={
                "BOOK_TEXT_INDEX_ENABLED": enabled,
                "EMBEDDING_MODEL_NAME": TEST_MODEL_NAME,
                "EMBEDDING_MODEL_VERSION": "1",
            }
        ),
    ).index_books_needing_it()


async def add_book(
    db_session: AsyncSession, *, epub_file: str = "minimal.epub", user_id: int = 1
) -> int:
    """A Book with two Chapters, whose stored offsets are not those of its EPUB."""
    book = await create_test_book(
        db_session=db_session, user_id=user_id, title=TITLE, epub_file=epub_file
    )
    for number, start in enumerate((CH1_START, CH2_START), start=1):
        db_session.add(
            chapter_row(
                book_id=book.id, name=f"Chapter {number}", chapter_number=number, start_xpoint=start
            )
        )
    await db_session.commit()
    return book.id


async def chunks_of_book(db_session: AsyncSession, book_id: int) -> list[Chunk]:
    rows = await db_session.scalars(
        select(Chunk).where(Chunk.book_id == book_id).order_by(Chunk.start_offset)
    )
    return list(rows)


async def indexed_books(db_session: AsyncSession) -> list[int]:
    return list(await db_session.scalars(select(TextIndex.book_id).order_by(TextIndex.book_id)))


async def delete_book_row(db_session: AsyncSession, book_id: int) -> None:
    await db_session.execute(delete(Book).where(Book.id == book_id))
    await db_session.commit()


async def test_a_book_is_indexed_by_chapter_with_its_places_text_and_vectors(
    db_session: AsyncSession, test_user: User
) -> None:
    book_id = await add_book(db_session)

    await run_job(db_session, FakeEmbeddingClient(vector=[0.3, 0.4]))

    first, second = await chunks_of_book(db_session, book_id)
    assert (first.start_offset, first.end_offset) == (CharacterOffset(0), CharacterOffset(182))
    assert (second.start_offset, second.end_offset) == (CharacterOffset(182), CharacterOffset(272))
    assert first.chapter_id is not None
    assert second.chapter_id is not None
    assert first.chapter_id < second.chapter_id
    assert first.text.startswith("Chapter One\n")
    assert second.text.startswith("Chapter Two\n")
    assert second.start_xpoint.startswith("/body/DocFragment[2]/")
    assert second.end_xpoint.startswith("/body/DocFragment[2]/")
    assert (second.user_id, second.embedding) == (test_user.id, [0.3, 0.4])


async def test_every_users_books_are_indexed_and_a_current_one_is_left_alone(
    db_session: AsyncSession, test_user: User, other_user: User
) -> None:
    books = [await add_book(db_session), await add_book(db_session, user_id=other_user.id)]
    await run_job(db_session, FakeEmbeddingClient())
    second_run = FakeEmbeddingClient()

    await run_job(db_session, second_run)

    assert await indexed_books(db_session) == books
    assert second_run.calls == []


@pytest.mark.parametrize(
    "outdated",
    [
        {"chunking_version": CHUNKING_VERSION - 1},
        {"offsets_version": OFFSETS_VERSION - 1},
        {"model_name": "another-model"},
        {"model_version": "0"},
    ],
)
async def test_a_book_is_indexed_again_when_any_version_is_old(
    db_session: AsyncSession, test_user: User, outdated: dict[str, object]
) -> None:
    book_id = await add_book(db_session)
    await run_job(db_session, FakeEmbeddingClient(vector=[1.0, 0.0]))
    await db_session.execute(update(TextIndex).values(**outdated))
    await db_session.commit()

    await run_job(db_session, FakeEmbeddingClient(vector=[0.0, 1.0]))

    assert await indexed_books(db_session) == [book_id]
    chunks = await chunks_of_book(db_session, book_id)
    assert [chunk.embedding for chunk in chunks] == [[0.0, 1.0], [0.0, 1.0]]


async def test_a_book_that_fails_keeps_its_old_index_and_is_tried_once_in_a_run(
    db_session: AsyncSession, test_user: User
) -> None:
    book_id = await add_book(db_session)
    await run_job(db_session, FakeEmbeddingClient(vector=[1.0, 0.0]))
    await db_session.execute(update(TextIndex).values(model_version="0"))
    await db_session.commit()
    broken = FakeEmbeddingClient(error=EmbeddingClientError("the provider is away"))

    with capture_logs() as logs:
        await run_job(db_session, broken)

    assert len(broken.calls) == 1
    chunks = await chunks_of_book(db_session, book_id)
    assert [chunk.embedding for chunk in chunks] == [[1.0, 0.0], [1.0, 0.0]]
    [failure] = [log for log in logs if log["log_level"] == "error"]
    assert (failure["event"], failure["book_id"]) == ("book_text_not_indexed", book_id)
    assert failure["exc_info"]


async def test_a_book_whose_epub_is_lost_does_not_stop_the_others(
    db_session: AsyncSession, test_user: User
) -> None:
    await add_book(db_session, epub_file="lost.epub")
    readable = await add_book(db_session)

    await run_job(db_session, FakeEmbeddingClient())

    assert await indexed_books(db_session) == [readable]


class HalfWritingStore(TextIndexStore):
    """Fails after writing, for one Book."""

    def __init__(self, db: AsyncSession, fails_for: int) -> None:
        super().__init__(db)
        self._fails_for = fails_for

    async def replace(
        self, book: BookFile, versions: TextIndexVersions, chunks: list[EmbeddedChunk]
    ) -> None:
        await super().replace(book, versions, chunks)
        if book.id.value == self._fails_for:
            raise RuntimeError("the database is away")


async def test_a_failed_write_leaves_nothing_of_the_new_index(
    db_session: AsyncSession, test_user: User
) -> None:
    unwritten = await add_book(db_session)
    written = await add_book(db_session)

    await run_job(
        db_session, FakeEmbeddingClient(), store=HalfWritingStore(db_session, fails_for=unwritten)
    )

    assert await indexed_books(db_session) == [written]
    assert await chunks_of_book(db_session, unwritten) == []


async def test_a_book_deleted_while_it_is_indexed_leaves_nothing_and_is_no_error(
    db_session: AsyncSession, test_user: User
) -> None:
    deleted = await add_book(db_session)
    kept = await add_book(db_session)
    client = EventfulEmbeddingClient(on_first_call=lambda: delete_book_row(db_session, deleted))

    with capture_logs() as logs:
        await run_job(db_session, client)

    assert await indexed_books(db_session) == [kept]
    assert await chunks_of_book(db_session, deleted) == []
    assert [log for log in logs if log["log_level"] == "error"] == []


async def test_no_transaction_is_open_while_a_book_is_embedded(
    db_session: AsyncSession, test_user: User
) -> None:
    await add_book(db_session)
    open_transactions: list[bool] = []

    async def look() -> None:
        open_transactions.append(db_session.in_transaction())

    await run_job(db_session, EventfulEmbeddingClient(on_first_call=look))

    assert open_transactions == [False]


async def test_a_book_created_during_the_run_is_indexed_in_it(
    db_session: AsyncSession, test_user: User
) -> None:
    books = [await add_book(db_session)]

    async def upload_another() -> None:
        books.append(await add_book(db_session))

    await run_job(db_session, EventfulEmbeddingClient(on_first_call=upload_another))

    assert await indexed_books(db_session) == books


async def test_a_book_whose_chapters_are_not_stored_yet_waits(
    db_session: AsyncSession, test_user: User
) -> None:
    await create_test_book(
        db_session=db_session, user_id=test_user.id, title=TITLE, epub_file="minimal.epub"
    )

    await run_job(db_session, FakeEmbeddingClient())

    assert await indexed_books(db_session) == []


async def test_a_book_with_no_text_has_an_index_with_no_chunks(
    db_session: AsyncSession, test_user: User
) -> None:
    book_id = await add_book(db_session, epub_file="images.epub")

    await run_job(db_session, FakeEmbeddingClient())

    assert await indexed_books(db_session) == [book_id]
    assert await chunks_of_book(db_session, book_id) == []


async def test_a_job_left_in_the_queue_does_nothing_once_the_index_is_off(
    db_session: AsyncSession, test_user: User
) -> None:
    await add_book(db_session)
    client = FakeEmbeddingClient()

    await run_job(db_session, client, enabled=False)

    assert client.calls == []
    assert await indexed_books(db_session) == []


async def test_the_logs_count_the_work_and_hold_no_title_or_text(
    db_session: AsyncSession, test_user: User
) -> None:
    books = [await add_book(db_session), await add_book(db_session)]

    with capture_logs() as logs:
        await run_job(db_session, FakeEmbeddingClient(tokens_per_text=7))

    started, *finished = logs
    assert (started["event"], started["books"]) == ("book_text_indexing_started", 2)
    assert [(log["event"], log["book_id"], log["chunks"], log["tokens"]) for log in finished] == [
        ("book_text_indexed", book_id, 2, 14) for book_id in books
    ]
    assert all(log["seconds"] >= 0 for log in finished)
    assert TITLE not in str(logs)
    assert "Chapter One" not in str(logs)


async def test_deleting_a_book_deletes_its_index(
    client: AsyncClient, db_session: AsyncSession, test_user: User
) -> None:
    book_id = await add_book(db_session)
    await run_job(db_session, FakeEmbeddingClient())

    response = await client.delete(f"/api/v1/books/{book_id}")

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert await indexed_books(db_session) == []
    assert await db_session.scalar(select(func.count()).select_from(Chunk)) == 0


@pytest.fixture
def index_on() -> Iterator[None]:
    with embeddings_enabled(book_text_index=True):
        yield


async def upload_in_browser(client: AsyncClient) -> int:
    response = await client.post(
        "/api/v1/books/", files={"epub": ("book.epub", MINIMAL_EPUB, "application/epub+zip")}
    )
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


@pytest.mark.usefixtures("storage_dir")
class TestEnqueueing:
    @pytest.mark.usefixtures("index_on")
    @pytest.mark.parametrize("upload", [upload_in_browser, upload_epub])
    async def test_a_new_book_enqueues_the_one_job(
        self,
        plugin_client: AsyncClient,
        job_queue: FakeJobQueue,
        upload: Callable[[AsyncClient], Awaitable[int]],
    ) -> None:
        await upload(plugin_client)

        assert len(job_queue.jobs(JOB)) == 1
        assert job_queue.unique_keys == {JOB}

    async def test_a_new_book_enqueues_nothing_while_the_index_is_off(
        self, client: AsyncClient, job_queue: FakeJobQueue
    ) -> None:
        with embeddings_enabled():
            await upload_in_browser(client)

        assert job_queue.jobs(JOB) == []

    @pytest.mark.usefixtures("index_on")
    async def test_a_queue_that_is_down_does_not_fail_the_upload(
        self, client: AsyncClient, job_queue: FakeJobQueue
    ) -> None:
        job_queue.fail_after = 0

        book_id = await upload_in_browser(client)

        assert (await client.get(f"/api/v1/books/{book_id}")).is_success
