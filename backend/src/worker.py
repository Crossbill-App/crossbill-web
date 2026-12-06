"""SAQ worker that runs the background tasks inside the app process."""

import signal
from typing import ClassVar

from saq import Queue, Worker
from saq.types import Context
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.commands.book_files.recompute_book_offsets_use_case import (
    RecomputeBookOffsetsUseCase,
)
from src.application.semantic.commands.generate_content_embeddings_use_case import (
    GenerateContentEmbeddingsUseCase,
)
from src.application.semantic.content_type import ContentType
from src.application.web_reader.commands.backfill_book_locators_use_case import (
    BackfillBookLocatorsUseCase,
)
from src.config import get_settings
from src.core import container
from src.database import bind_db_session, get_session_factory
from src.infrastructure.jobs.repositories.job_batch_repository import JobBatchRepository
from src.infrastructure.jobs.tasks.digest_task_handler import DigestTaskHandler
from src.infrastructure.jobs.tasks.embedding_task_handler import EmbeddingTaskHandler
from src.infrastructure.jobs.tasks.job_lifecycle_handler import JobLifecycleHandler
from src.infrastructure.library.repositories.book_offsets_store import BookOffsetsStore
from src.infrastructure.library.repositories.file_repository_factory import build_file_repository
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from src.infrastructure.reading.repositories.highlight_repository import HighlightRepository
from src.infrastructure.reading.repositories.reading_session_repository import (
    ReadingSessionRepository,
)
from src.infrastructure.semantic.clients.openai_embedding_client import build_embedding_client
from src.infrastructure.semantic.content.content_source import ContentSource
from src.infrastructure.semantic.repositories.embedding_repository import EmbeddingRepository


def _new_session() -> AsyncSession:
    # One session per task: concurrent tasks must not share a session.
    return get_session_factory()()


async def generate_chapter_digest(
    ctx: Context, *, batch_id: int, book_id: int, chapter_id: int, user_id: int
) -> None:
    """SAQ task: generate digest for a single chapter."""
    async with _new_session() as db:
        with bind_db_session(db):
            use_case = container.reading.generate_chapter_digest_use_case()
        await DigestTaskHandler(generate_digest_use_case=use_case).generate(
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
    """SAQ task: embed a slice of content units of one type.

    ``user_id`` is carried for symmetry with the other batch tasks and the
    ``after_process`` progress hook even though the use case does not need it.

    ``batch_id`` is optional: a live enqueue on a single edit is one job, with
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
        await EmbeddingTaskHandler(generate_embeddings_use_case=use_case).generate(
            ctx,
            batch_id=batch_id,
            content_type=ContentType(content_type),
            content_ids=content_ids,
        )


async def recompute_book_offsets(ctx: Context) -> None:
    """SAQ task: recompute the offsets of every book an older counting rule left behind.

    Enqueued once each time the app starts; a book already counted by the current rule
    is skipped, so a run after the first does nothing.
    """
    async with _new_session() as db:
        await RecomputeBookOffsetsUseCase(
            store=BookOffsetsStore(db=db),
            file_repository=build_file_repository(get_settings()),
            book_locations_service=CrossbillLocationBookLocationsService(),
            backfill_book_locators_use_case=BackfillBookLocatorsUseCase(
                highlight_repository=HighlightRepository(db=db),
                session_repository=ReadingSessionRepository(db=db),
            ),
        ).recompute_outdated()


async def after_process(ctx: Context) -> None:
    """SAQ after_process hook: update batch progress."""
    async with _new_session() as db:
        handler = JobLifecycleHandler(batch_repo=JobBatchRepository(db=db))
        await handler.after_process(ctx)


class EmbeddedWorker(Worker[Context]):
    """SAQ Worker that leaves SIGINT/SIGTERM to uvicorn; the app lifespan stops it."""

    SIGNALS: ClassVar[list[signal.Signals]] = []


def create_embedded_worker(queue: Queue, concurrency: int) -> EmbeddedWorker:
    """Create the worker that runs the background tasks on the app's connected queue."""
    return EmbeddedWorker(
        queue=queue,
        functions=[generate_chapter_digest, generate_content_embeddings, recompute_book_offsets],
        concurrency=concurrency,
        after_process=after_process,
    )
