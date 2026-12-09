"""Shared scaffolding for the infrastructure-level read-model tests.

Every query test wires its query service against the real in-memory SQLite
session, so they all need the same three things: the label resolution service
the container injects, a second user to prove ownership scoping, and chapters
to hang highlights off.
"""

from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.infrastructure.reading.repositories.highlight_label_repository import (
    HighlightLabelRepository,
)
from src.models import Book, Chapter, HighlightLabel, User
from tests.conftest import create_test_chapter, create_test_highlight_label

DEFAULT_USER_ID = 1
OTHER_USER_ID = 2
LABEL_TEXT = "Key idea"
LABEL_COLOR = "yellow"

AddChapter = Callable[..., Awaitable[Chapter]]


@pytest.fixture
def label_resolution_service(db_session: AsyncSession) -> LabelResolutionService:
    """The label resolution service wired the way the container wires it."""
    return LabelResolutionService(highlight_label_repository=HighlightLabelRepository(db_session))


@pytest.fixture
async def other_user(db_session: AsyncSession) -> User:
    """A second user, to check ownership scoping."""
    user = User(id=OTHER_USER_ID, email="other@test.com")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def add_chapter(db_session: AsyncSession) -> AddChapter:
    """Attach a chapter to a book."""

    async def _add_chapter(
        book: Book,
        name: str,
        chapter_number: int | None = None,
        parent_id: int | None = None,
    ) -> Chapter:
        return await create_test_chapter(db_session, book, name, chapter_number, parent_id)

    return _add_chapter


@pytest.fixture
async def labelled_colour(db_session: AsyncSession, test_book: Book) -> HighlightLabel:
    """The book's label for a colour, which the resolution service is expected to surface."""
    return await create_test_highlight_label(
        db_session, DEFAULT_USER_ID, test_book.id, LABEL_COLOR, LABEL_TEXT
    )
