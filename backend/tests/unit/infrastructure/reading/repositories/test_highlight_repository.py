"""Inserting a batch of highlights, which no endpoint can observe the cost of.

What an upload stores is covered through the endpoints; these pin how many
statements the insert takes and that what it hands back is what it stored.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.protocols.highlight_repository import NewHighlight
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.highlight import Highlight
from src.infrastructure.reading.repositories.highlight_repository import HighlightRepository
from src.models import Book
from tests.conftest import device_datetime

READER = UserId(1)
MADE_AT = device_datetime("2026-03-01 09:00:00")


def a_highlight(book: Book, paragraph: int) -> Highlight:
    return Highlight.create(
        user_id=READER,
        book_id=BookId(book.id),
        text=f"Paragraph {paragraph}",
        device_datetime=MADE_AT,
        xpoints=XPointRange.parse(
            f"/body/DocFragment[1]/body/div/p[{paragraph}]/text().0",
            f"/body/DocFragment[1]/body/div/p[{paragraph}]/text().9",
        ),
        offsets=CharacterRange(
            CharacterOffset(paragraph * 100), CharacterOffset(paragraph * 100 + 9)
        ),
        koreader_note=f"Note {paragraph}" if paragraph % 2 else None,
    )


@contextmanager
def recorded_statements(db_session: AsyncSession) -> Iterator[list[str]]:
    statements: list[str] = []

    def record(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


@pytest.fixture
def highlights(db_session: AsyncSession) -> HighlightRepository:
    return HighlightRepository(db_session)


async def test_bulk_save_takes_one_statement_however_many_highlights(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    """Some with a note and some without, which must not split the batch."""
    with recorded_statements(db_session) as statements:
        await highlights.bulk_save(
            [NewHighlight(a_highlight(test_book, paragraph), None) for paragraph in (1, 2, 3)]
        )

    assert len(statements) == 1
    assert statements[0].startswith("INSERT INTO highlights")


async def test_bulk_save_returns_the_stored_highlights_in_the_order_given(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    saved = await highlights.bulk_save(
        [NewHighlight(a_highlight(test_book, paragraph), None) for paragraph in (3, 1, 2)]
    )

    assert [highlight.text for highlight in saved] == ["Paragraph 3", "Paragraph 1", "Paragraph 2"]
    assert len({highlight.id for highlight in saved}) == 3
    db_session.expire_all()
    for highlight in saved:
        stored = await highlights.find_by_id(highlight.id, READER)
        assert stored is not None
        assert asdict(stored) == asdict(highlight)
