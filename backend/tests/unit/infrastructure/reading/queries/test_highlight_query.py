"""Tests for the read model of one highlight, as the tag responses render it."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import HighlightId, UserId
from src.infrastructure.reading.queries.highlight_query import HighlightQuery
from src.models import Book, Chapter, Highlight, HighlightLabel, Tag, User
from tests.conftest import create_test_flashcard, create_test_highlight
from tests.unit.infrastructure.conftest import DEFAULT_USER_ID, LABEL_COLOR, LABEL_TEXT


@pytest.fixture
def query(
    db_session: AsyncSession, label_resolution_service: LabelResolutionService
) -> HighlightQuery:
    """The query service wired the way the container wires it."""
    return HighlightQuery(db=db_session, label_resolution_service=label_resolution_service)


@pytest.fixture
async def highlight(db_session: AsyncSession, test_book: Book) -> Highlight:
    return await create_test_highlight(
        db_session,
        test_book,
        DEFAULT_USER_ID,
        "A passage",
        "2024-01-15 14:30:22",
        color=LABEL_COLOR,
    )


async def test_a_highlight_reads_back_with_its_tags_flashcards_and_label(
    db_session: AsyncSession,
    query: HighlightQuery,
    test_book: Book,
    highlight: Highlight,
    test_tag: Tag,
    labelled_colour: HighlightLabel,
) -> None:
    await db_session.refresh(highlight, ["tags"])
    highlight.tags.append(test_tag)
    await db_session.commit()
    created = await create_test_flashcard(db_session, test_book, highlight_id=highlight.id)

    row = await query.get_highlight(HighlightId(highlight.id), UserId(DEFAULT_USER_ID))

    assert row is not None
    assert (row.id, row.text) == (highlight.id, "A passage")
    assert [(tag.id, tag.name) for tag in row.tags] == [(test_tag.id, "Test Tag")]
    assert [flashcard.id for flashcard in row.flashcards] == [created.id]
    assert row.label is not None
    assert (row.label.color, row.label.text) == (LABEL_COLOR, LABEL_TEXT)


async def test_a_highlight_in_a_chapter_reads_back_without_naming_it(
    db_session: AsyncSession, query: HighlightQuery, test_book: Book, test_chapter: Chapter
) -> None:
    highlight = await create_test_highlight(
        db_session,
        test_book,
        DEFAULT_USER_ID,
        "A passage",
        "2024-01-15 14:30:22",
        chapter_id=test_chapter.id,
    )

    row = await query.get_highlight(HighlightId(highlight.id), UserId(DEFAULT_USER_ID))

    assert row is not None
    assert (row.chapter_name, row.chapter_number) == (None, None)


async def test_another_users_highlight_is_not_found(
    query: HighlightQuery, highlight: Highlight, other_user: User
) -> None:
    assert await query.get_highlight(HighlightId(highlight.id), UserId(other_user.id)) is None
