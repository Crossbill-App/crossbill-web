"""SAQ worker that runs the background jobs inside the app process."""

import signal
from typing import ClassVar

from saq import Queue, Worker
from saq.types import Context
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.semantic.commands.generate_content_embeddings_use_case import (
    GenerateContentEmbeddingsUseCase,
)
from src.application.semantic.content_type import ContentType
from src.config import get_settings
from src.containers import container
from src.database import bind_db_session, get_session_factory
from src.infrastructure.jobs.handlers.digest_job_handler import DigestJobHandler
from src.infrastructure.jobs.handlers.embedding_job_handler import EmbeddingJobHandler
from src.infrastructure.jobs.handlers.job_lifecycle_handler import JobLifecycleHandler
from src.infrastructure.jobs.job_heartbeat import beating
from src.infrastructure.jobs.repositories.job_batch_repository import JobBatchRepository
from src.infrastructure.semantic.clients.openai_embedding_client import build_embedding_client
from src.infrastructure.semantic.content.content_source import ContentSource
from src.infrastructure.semantic.repositories.embedding_repository import EmbeddingRepository


def _new_session() -> AsyncSession:
    # One session per job: concurrent jobs must not share a session.
    return get_session_factory()()


async def generate_chapter_digest(
    ctx: Context, *, batch_id: int, book_id: int, chapter_id: int, user_id: int
) -> None:
    """SAQ job: generate digest for a single chapter."""
    async with _new_session() as db:
        with bind_db_session(db):
            use_case = container.reading.generate_chapter_digest_use_case()
        await DigestJobHandler(generate_digest_use_case=use_case).generate(
            ctx, batch_id=batch_id, book_id=book_id, chapter_id=chapter_id, user_id=user_id
        )


async def generate_content_embeddings(
    ctx: Context,
    *,
    content_type: str,
    content_ids: list[int],
    user_id: int,
    batch_id: int | None = None,
) -> None:
    """SAQ job: embed a slice of content units of one type.

    ``user_id`` is carried for symmetry with the other batch jobs and the
    ``after_process`` progress hook even though the use case does not need it.

    ``batch_id`` is optional: embed on write for a single edit is one job, with
    no progress to report against.
    """
    settings = get_settings()
    async with _new_session() as db:
        use_case = GenerateContentEmbeddingsUseCase(
            content_source=ContentSource(db=db, settings=settings),
            # Built eagerly: a job exists, so a misconfigured provider should fail at
            # construction rather than part-way through embedding.
            client=build_embedding_client(settings),
            repo=EmbeddingRepository(db=db),
            settings=settings,
        )
        await EmbeddingJobHandler(generate_embeddings_use_case=use_case).generate(
            ctx,
            batch_id=batch_id,
            content_type=ContentType(content_type),
            content_ids=content_ids,
        )


async def recompute_book_offsets(ctx: Context) -> None:
    """SAQ job: recompute the offsets of every book an older counting rule left behind.

    Enqueued once each time the app starts; a book already counted by the current rule
    is skipped, so a run after the first does nothing.
    """
    async with _new_session() as db:
        with bind_db_session(db):
            use_case = container.library.recompute_book_offsets_use_case()
        await use_case.recompute_outdated()


async def index_book_text(ctx: Context) -> None:
    """SAQ job: index the text of every Book that needs it."""
    job = ctx["job"]  # pyright: ignore[reportTypedDictNotRequiredAccess]
    async with _new_session() as db, beating(job):
        with bind_db_session(db):
            use_case = container.semantic.index_book_text_use_case()
        await use_case.index_books_needing_it()


async def after_process(ctx: Context) -> None:
    """SAQ after_process hook: update batch progress."""
    async with _new_session() as db:
        handler = JobLifecycleHandler(batch_repo=JobBatchRepository(db=db))
        await handler.after_process(ctx)


class EmbeddedWorker(Worker[Context]):
    """SAQ Worker that leaves SIGINT/SIGTERM to uvicorn; the app lifespan stops it."""

    SIGNALS: ClassVar[list[signal.Signals]] = []


def create_embedded_worker(queue: Queue, concurrency: int) -> EmbeddedWorker:
    """Create the worker that runs the background jobs on the app's connected queue."""
    return EmbeddedWorker(
        queue=queue,
        functions=[
            generate_chapter_digest,
            generate_content_embeddings,
            recompute_book_offsets,
            index_book_text,
        ],
        concurrency=concurrency,
        after_process=after_process,
    )
