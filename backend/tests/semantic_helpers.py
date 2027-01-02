"""Shared setup for the API tests over the embeddings index.

The global-search/related suite and the backfill suite both plant highlights, index
them, and drive endpoints gated by the embeddings feature flag. Keeping that
here stops the two files repeating each other -- and stops them drifting on what
"an embedded highlight" means.
"""

import hashlib
from collections.abc import Generator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from httpx._types import PrimitiveData
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.config import get_settings
from src.containers import container
from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.notes.orm.associations import note_books, note_chapters
from src.models import Book, Chapter, ChapterDigest, Chunk, Embedding, Highlight, Note, TextIndex
from tests.conftest import create_test_chapter, create_test_highlight
from tests.fakes import EnqueuedJob, FakeJobQueue

#: Where FakeEmbeddingClient puts every query, a place a little further away, and one far off.
CLOSE = [1.0, 0.0]
LESS_CLOSE = [0.8, 0.6]
UNRELATED = [0.0, 1.0]

EMBEDDING_JOB_FUNCTION = "generate_content_embeddings"

#: The model an "embedded" fixture is embedded under, and the one the gate below
#: configures. One constant rather than whatever the ambient config happens to
#: say: an embedding planted under a different model name is model-stale by
#: definition, so plant and check have to agree or every fixture reads as stale.
TEST_MODEL_NAME = "test-embedding-model"


@contextmanager
def _embedding_provider(provider: str | None, *, book_text_index: bool = False) -> Generator[None]:
    """Switch embeddings, and the index of book text, on or off for the duration of the block.

    Production reads these settings through two doors, and this closes both: the
    feature flags read the lru-cached module-level settings, while the DI container
    holds the ``Settings`` object it snapshotted at import. Moving only one leaves a
    test asserting an enqueue that never happens -- or, worse, passing while
    asserting one does not.

    Both directions are forced explicitly because the ambient value is not the
    same everywhere: a developer with EMBEDDING_PROVIDER in a ``.env`` above the
    repo runs the suite with embeddings on, CI runs it with them off. A test
    that leant on the default would pass on one and fail on the other.

    The embedding client is a Singleton, so a cached instance built from the
    real settings would survive the override and defeat the point.
    """
    settings = get_settings().model_copy(
        update={
            "EMBEDDING_PROVIDER": provider,
            "EMBEDDING_MODEL_NAME": TEST_MODEL_NAME,
            "EMBEDDING_BASE_URL": "http://localhost:11434",
            "BOOK_TEXT_INDEX_ENABLED": book_text_index,
        }
    )
    container.settings.override(settings)
    container.shared.reset_singletons()
    try:
        with pytest.MonkeyPatch.context() as flags:
            flags.setattr("src.feature_flags.get_settings", lambda: settings)
            yield
    finally:
        container.settings.reset_last_overriding()
        container.shared.reset_singletons()


def embeddings_enabled(*, book_text_index: bool = False) -> AbstractContextManager[None]:
    """Embeddings are configured inside this block: routers answer, writes enqueue."""
    return _embedding_provider("ollama", book_text_index=book_text_index)


def embeddings_disabled() -> AbstractContextManager[None]:
    """No embedding provider inside this block: routers refuse, writes enqueue nothing."""
    return _embedding_provider(None)


_HIGHLIGHT_DATETIME = "2024-01-15 14:30:22"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def embed_highlight(
    db: AsyncSession,
    book: Book,
    highlight: Highlight,
    *,
    vector: list[float] | None = None,
    hashed_text: str | None = None,
) -> None:
    """Store an embedding for a highlight, current for the configured model.

    Keys the row by the highlight's foreign key, so an embedding cannot be
    planted for content that does not exist.

    ``hashed_text`` overrides what the stored hash is taken over, so a caller can
    simulate content that changed after it was embedded.
    """
    settings = get_settings()
    db.add(
        Embedding(
            user_id=highlight.user_id,
            highlight_id=highlight.id,
            book_id=book.id,
            embedding=vector if vector is not None else [0.1, 0.2],
            model_name=TEST_MODEL_NAME,
            model_version=settings.EMBEDDING_MODEL_VERSION,
            content_hash=content_hash(hashed_text if hashed_text is not None else highlight.text),
        )
    )
    await db.commit()


async def plant_embedded_highlight(
    db: AsyncSession,
    book: Book,
    text: str,
    *,
    vector: list[float] | None = None,
    hashed_text: str | None = None,
    deleted: bool = False,
    chapter: Chapter | None = None,
    highlight_note: str | None = None,
) -> Highlight:
    """Create a highlight and its embedding — the shape most of these tests need."""
    highlight = await create_test_highlight(
        db,
        book,
        book.user_id,
        text=text,
        datetime_str=_HIGHLIGHT_DATETIME,
        deleted_at=datetime.now(UTC) if deleted else None,
        chapter_id=chapter.id if chapter else None,
    )
    highlight.highlight_note = highlight_note
    await embed_highlight(db, book, highlight, vector=vector, hashed_text=hashed_text)
    return highlight


async def plant_embedded_note(
    db: AsyncSession,
    user_id: int,
    title: str,
    *,
    body: str = "",
    kind: str | None = None,
    books: tuple[Book, ...] = (),
    chapters: tuple[Chapter, ...] = (),
    vector: list[float] | None = None,
) -> Note:
    """Create a note, link it to books and chapters, and index it.

    ``book_id`` on the embedding follows the production rule: set only when the
    note links to exactly one book, because no single value is correct otherwise.
    """
    settings = get_settings()
    note = Note(user_id=user_id, title=title, body=body, kind=kind)
    db.add(note)
    await db.commit()
    await db.refresh(note)
    for linked in books:
        await db.execute(note_books.insert().values(note_id=note.id, book_id=linked.id))
    for chapter in chapters:
        await db.execute(note_chapters.insert().values(note_id=note.id, chapter_id=chapter.id))
    await db.commit()

    db.add(
        Embedding(
            user_id=user_id,
            note_id=note.id,
            book_id=books[0].id if len(books) == 1 else None,
            embedding=vector if vector is not None else [0.1, 0.2],
            model_name=TEST_MODEL_NAME,
            model_version=settings.EMBEDDING_MODEL_VERSION,
            content_hash=content_hash(f"{title}\n\n{body}" if body else title),
        )
    )
    await db.commit()
    return note


async def plant_embedded_digest(
    db: AsyncSession,
    book: Book,
    chapter_name: str,
    *,
    chapter_number: int | None = None,
    summary: str = "A summary",
    keypoints: list[str] | None = None,
    vector: list[float] | None = None,
) -> tuple[Chapter, ChapterDigest]:
    """Create a chapter with a digest and index the digest."""
    settings = get_settings()
    points = keypoints if keypoints is not None else ["one", "two"]
    chapter = await create_test_chapter(db, book, chapter_name, chapter_number)

    digest = ChapterDigest(
        chapter_id=chapter.id,
        summary=summary,
        keypoints=points,
        questions=[],
        generated_at=datetime.now(UTC),
        ai_model="test",
    )
    db.add(digest)
    await db.commit()
    await db.refresh(digest)

    joined = "\n".join(points)
    db.add(
        Embedding(
            user_id=book.user_id,
            digest_id=digest.id,
            book_id=book.id,
            embedding=vector if vector is not None else [0.1, 0.2],
            model_name=TEST_MODEL_NAME,
            model_version=settings.EMBEDDING_MODEL_VERSION,
            content_hash=content_hash(f"{summary}\n\n{joined}" if joined else summary),
        )
    )
    await db.commit()
    return chapter, digest


async def plant_text_index(
    db: AsyncSession,
    book: Book,
    *,
    model_name: str = TEST_MODEL_NAME,
    model_version: str | None = None,
) -> None:
    """Index a Book, under the configured model unless another is named. It has no Chunks yet."""
    db.add(
        TextIndex(
            book_id=book.id,
            chunking_version=1,
            offsets_version=1,
            model_name=model_name,
            model_version=model_version or get_settings().EMBEDDING_MODEL_VERSION,
        )
    )
    await db.commit()


async def plant_chunk(
    db: AsyncSession,
    book: Book,
    text: str,
    *,
    start: int = 0,
    chapter: Chapter | None = None,
    vector: list[float] = CLOSE,
) -> Chunk:
    """Add a Chunk of 100 characters to an indexed Book, whatever the length of its text."""
    chunk = Chunk(
        book_id=book.id,
        user_id=book.user_id,
        chapter_id=chapter.id if chapter else None,
        start_xpoint=f"/body/DocFragment[1]/body/p[{start + 1}]/text().0",
        end_xpoint=f"/body/DocFragment[1]/body/p[{start + 1}]/text().100",
        start_offset=CharacterOffset(start),
        end_offset=CharacterOffset(start + 100),
        text=text,
        embedding=vector,
    )
    db.add(chunk)
    await db.commit()
    return chunk


async def plant_one_of_each_type(
    db: AsyncSession, book: Book
) -> tuple[Highlight, Note, ChapterDigest]:
    """Embed one content unit of every content type, fanned out along one arc of vectors.

    Ranking is driven by the vectors alone, so the texts are arbitrary; what
    matters is that the three sort in the returned order against ``[1.0, 0.0]``
    and land in three different groups.
    """
    highlight = await plant_embedded_highlight(db, book, "a highlight", vector=[1.0, 0.0])
    note = await plant_embedded_note(db, book.user_id, "A Note", books=(book,), vector=[0.9, 0.1])
    _, digest = await plant_embedded_digest(
        db, book, "Chapter One", chapter_number=1, vector=[0.8, 0.2]
    )
    return highlight, note, digest


async def push_highlights(
    plugin_client: AsyncClient, ereader_book_id: str, *texts: str
) -> dict[str, PrimitiveData]:
    """Push highlights through the API -- the one write path that opens a batch."""
    response = await plugin_client.post(
        "/api/v1/highlights/push",
        json={
            "ereader_book_id": ereader_book_id,
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": text,
                    "datetime": f"2024-01-15 14:30:{index:02d}",
                }
                for index, text in enumerate(texts)
            ],
        },
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def get_search(client: AsyncClient, **params: PrimitiveData) -> Response:
    """GET /search with the feature flag forced on. Status not asserted."""
    with embeddings_enabled():
        return await client.get("/api/v1/search", params={"query_text": "idea", **params})


async def search_groups(client: AsyncClient, **params: PrimitiveData) -> dict[str, Any]:
    """Search and return the grouped body, asserting the request succeeded."""
    response = await get_search(client, **params)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def search_books(client: AsyncClient, **params: PrimitiveData) -> list[dict[str, Any]]:
    """Search and return the books matched by title or author, in title order."""
    return (await search_groups(client, **params))["books"]


async def search_highlight_ids(client: AsyncClient, **params: PrimitiveData) -> list[int]:
    """Search and return the matched highlight ids, in ranking order."""
    return [item["id"] for item in (await search_groups(client, **params))["highlights"]]


async def get_related(client: AsyncClient, **params: PrimitiveData) -> Response:
    """GET /semantic/related with the feature flag forced on."""
    with embeddings_enabled():
        return await client.get("/api/v1/semantic/related", params=params)


async def related_groups(client: AsyncClient, **params: PrimitiveData) -> dict[str, Any]:
    """Fetch related content and return the grouped body, asserting the request succeeded."""
    response = await get_related(client, **params)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def backfill_enqueued_ids(client: AsyncClient, queue: FakeJobQueue) -> set[int]:
    """Run a backfill and return the content ids it enqueued, across every slice.

    Also pins the invariant that the batch is sized to the number of *jobs*
    enqueued -- one per slice, not one per content unit -- so callers only have to assert
    *which* content units were picked up.
    """
    with embeddings_enabled():
        response = await client.post("/api/v1/semantic/backfill")

    assert response.status_code == status.HTTP_202_ACCEPTED, response.text
    jobs = queue.jobs(EMBEDDING_JOB_FUNCTION)
    assert response.json()["total_jobs"] == len(jobs)
    return embedded_ids(jobs)


def embedded_ids(jobs: list[EnqueuedJob]) -> set[int]:
    """Every content id the given embedding jobs cover."""
    return {content_id for job in jobs for content_id in job_content_ids(job)}


def job_content_ids(job: EnqueuedJob) -> list[int]:
    content_ids = job.kwargs["content_ids"]
    assert isinstance(content_ids, list)
    return [int(content_id) for content_id in content_ids]
