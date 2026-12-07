"""Writing highlights, which no endpoint can observe the cost of.

What an upload or an edit stores is covered through the endpoints; these pin how
many statements a write takes and that what it hands back is what it stored.
"""

from dataclasses import asdict, replace
from datetime import UTC, datetime

import pytest
from sqlalchemy import update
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
from src.domain.reading.exceptions import HighlightNotFoundError
from src.infrastructure.reading.repositories.highlight_repository import HighlightRepository
from src.models import Book
from src.models import Highlight as HighlightORM
from tests.conftest import device_datetime, recorded_statements

READER = UserId(1)
MADE_AT = device_datetime("2026-03-01 09:00:00")
LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)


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


@pytest.fixture
def highlights(db_session: AsyncSession) -> HighlightRepository:
    return HighlightRepository(db_session)


async def test_an_insert_takes_one_statement_however_many_highlights(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    """Some with a note and some without, which must not split the batch."""
    with recorded_statements(db_session) as statements:
        await highlights.insert(
            [NewHighlight(a_highlight(test_book, paragraph), None) for paragraph in (1, 2, 3)]
        )

    assert len(statements) == 1
    assert statements[0].startswith("INSERT INTO highlights")


async def test_an_insert_returns_the_stored_highlights_in_the_order_given(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    saved = await highlights.insert(
        [NewHighlight(a_highlight(test_book, paragraph), None) for paragraph in (3, 1, 2)]
    )

    assert [highlight.text for highlight in saved] == ["Paragraph 3", "Paragraph 1", "Paragraph 2"]
    assert len({highlight.id for highlight in saved}) == 3
    db_session.expire_all()
    for highlight in saved:
        stored = await highlights.find_by_id(highlight.id, READER)
        assert stored is not None
        assert asdict(stored) == asdict(highlight)


async def a_stored_highlight(
    db_session: AsyncSession, highlights: HighlightRepository, book: Book
) -> Highlight:
    """Last written long ago, so that a later write's time cannot coincide with it."""
    [inserted] = await highlights.insert([NewHighlight(a_highlight(book, 1), None)])
    await db_session.execute(
        update(HighlightORM).where(HighlightORM.id == inserted.id.value).values(updated_at=LONG_AGO)
    )
    stored = await highlights.find_by_id(inserted.id, READER)
    assert stored is not None
    return stored


async def test_a_save_takes_one_statement(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    highlight = await a_stored_highlight(db_session, highlights, test_book)
    highlight.soft_delete()

    with recorded_statements(db_session) as statements:
        await highlights.save(highlight)

    assert len(statements) == 1
    assert statements[0].startswith("UPDATE highlights")


async def test_a_save_returns_the_highlight_as_stored(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    """Down to the time of the write, which the database sets."""
    highlight = await a_stored_highlight(db_session, highlights, test_book)
    last_written = highlight.updated_at
    highlight.soft_delete()

    saved = await highlights.save(highlight)

    assert saved.deleted_at is not None
    assert saved.updated_at > last_written
    db_session.expire_all()
    stored = await highlights.find_by_id(highlight.id, READER)
    assert stored is not None
    assert asdict(stored) == asdict(saved)


async def test_a_save_changes_no_highlight_of_another_reader(
    db_session: AsyncSession, highlights: HighlightRepository, test_book: Book
) -> None:
    highlight = await a_stored_highlight(db_session, highlights, test_book)
    claimed_by_another = replace(highlight, user_id=UserId(READER.value + 1))
    claimed_by_another.soft_delete()

    with pytest.raises(HighlightNotFoundError):
        await highlights.save(claimed_by_another)

    db_session.expire_all()
    stored = await highlights.find_by_id(highlight.id, READER)
    assert stored is not None
    assert stored.deleted_at is None
