"""Freeze chapters' flashcard generation inputs, so they stay fixed while the prompt changes.

Reads the database and book storage the backend is configured for and writes
one JSON file per chapter under ``data/fixtures/``.

Usage: ``uv run python -m evals.flashcards.freeze CHAPTER_ID [CHAPTER_ID ...]``
"""

import argparse
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# The container's modules import each other in a cycle that only resolves when
# this package is imported before the container.
import src.infrastructure.identity  # noqa: F401  # pyright: ignore[reportUnusedImport]
from evals.flashcards.storage import Fixture, save_fixture
from src.config import get_settings
from src.core import container
from src.database import (
    bind_db_session,
    dispose_engine,
    get_session_factory,
    initialize_database,
)
from src.domain.common.value_objects.ids import ChapterId, UserId

_CHAPTER = text(
    "SELECT books.id, books.user_id, books.title, chapters.name "
    "FROM chapters JOIN books ON books.id = chapters.book_id "
    "WHERE chapters.id = :chapter_id"
)


async def _freeze(session: AsyncSession, chapter_id: int) -> Fixture:
    row = (await session.execute(_CHAPTER, {"chapter_id": chapter_id})).one_or_none()
    if row is None:
        raise LookupError(f"no chapter with id {chapter_id}")
    book_id, user_id, book_title, chapter_name = row
    builder = container.learning.chapter_generation_input_builder()
    generation_input = await builder.build(ChapterId(chapter_id), UserId(user_id))
    return Fixture(
        chapter_id=chapter_id,
        book_id=book_id,
        book_title=book_title,
        chapter_name=chapter_name,
        generation_input=generation_input,
    )


async def _main(chapter_ids: list[int]) -> None:
    initialize_database(get_settings())
    try:
        async with get_session_factory()() as session:
            with bind_db_session(session):
                for chapter_id in chapter_ids:
                    fixture = await _freeze(session, chapter_id)
                    path = save_fixture(fixture)
                    context = fixture.generation_input.context
                    print(
                        f"{path.name}: {fixture.book_title} / {fixture.chapter_name} "
                        f"({len(fixture.generation_input.text)} chars, "
                        f"{len(context.highlights)} highlights, "
                        f"{len(context.flashcard_questions)} flashcards)"
                    )
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chapter_ids", nargs="+", type=int, metavar="CHAPTER_ID")
    asyncio.run(_main(parser.parse_args().chapter_ids))
