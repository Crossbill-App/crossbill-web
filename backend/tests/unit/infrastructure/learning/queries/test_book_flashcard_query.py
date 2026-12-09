"""Tests for the book-flashcards read model."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.learning.queries.book_flashcard_query import BookFlashcardQuery
from src.models import Book, Flashcard, Highlight, HighlightLabel, Note, Tag, User
from tests.conftest import create_test_book, create_test_highlight, device_datetime
from tests.unit.infrastructure.conftest import AddChapter

DEFAULT_USER_ID = 1


@pytest.fixture
def query(
    db_session: AsyncSession, label_resolution_service: LabelResolutionService
) -> BookFlashcardQuery:
    """The query service wired the way the container wires it."""
    return BookFlashcardQuery(db=db_session, label_resolution_service=label_resolution_service)


async def add_flashcard(
    db_session: AsyncSession,
    book: Book,
    question: str = "Q",
    answer: str = "A",
    user_id: int = DEFAULT_USER_ID,
    highlight: Highlight | None = None,
    highlight_id: int | None = None,
    chapter_id: int | None = None,
    note_id: int | None = None,
    created_at: datetime | None = None,
) -> Flashcard:
    """Persist a flashcard, optionally pointing at a highlight."""
    flashcard = Flashcard(
        user_id=user_id,
        book_id=book.id,
        highlight_id=highlight.id if highlight else highlight_id,
        chapter_id=chapter_id,
        note_id=note_id,
        question=question,
        answer=answer,
    )
    if created_at is not None:
        flashcard.created_at = created_at
    db_session.add(flashcard)
    await db_session.commit()
    await db_session.refresh(flashcard)
    return flashcard


async def add_highlight(
    db_session: AsyncSession,
    book: Book,
    text: str,
    chapter_id: int | None = None,
    user_id: int = DEFAULT_USER_ID,
    color: str = "gray",
    deleted_at: datetime | None = None,
) -> Highlight:
    """A highlight on the book, owned by the default user unless told otherwise."""
    return await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=user_id,
        chapter_id=chapter_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        color=color,
        deleted_at=deleted_at,
    )


async def tag_highlight(
    db_session: AsyncSession, book: Book, highlight: Highlight, name: str
) -> Tag:
    """Attach a new tag to a highlight."""
    tag = Tag(book_id=book.id, user_id=highlight.user_id, name=name)
    db_session.add(tag)
    await db_session.commit()
    highlight.tags.append(tag)
    await db_session.commit()
    await db_session.refresh(tag)
    return tag


async def test_flashcards_come_back_newest_first(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book
) -> None:
    await add_flashcard(
        db_session,
        test_book,
        question="Older",
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    await add_flashcard(
        db_session,
        test_book,
        question="Newer",
        created_at=datetime(2024, 6, 1, tzinfo=UTC),
    )

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert [card.question for card in view] == ["Newer", "Older"]


async def test_book_level_flashcard_has_no_highlight(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book, add_chapter: AddChapter
) -> None:
    chapter = await add_chapter(test_book, "Chapter", chapter_number=1)
    await add_flashcard(db_session, test_book, chapter_id=chapter.id)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert len(view) == 1
    assert view[0].highlight_id is None
    assert view[0].highlight is None
    assert view[0].note_id is None
    assert view[0].chapter_id == chapter.id


async def test_flashcard_made_from_a_note_carries_its_note_id(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book
) -> None:
    note = Note(user_id=DEFAULT_USER_ID, title="Raskolnikov", body="")
    note.books = [test_book]
    db_session.add(note)
    await db_session.commit()
    await db_session.refresh(note)
    await add_flashcard(db_session, test_book, note_id=note.id)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert view[0].note_id == note.id


async def test_highlight_carries_its_chapter_and_tags(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book, add_chapter: AddChapter
) -> None:
    chapter = await add_chapter(test_book, "Crime", chapter_number=3)
    highlight = await add_highlight(
        db_session, test_book, "Highlighted text", chapter_id=chapter.id
    )
    tag = await tag_highlight(db_session, test_book, highlight, "Motif")
    await add_flashcard(db_session, test_book, highlight=highlight)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    embedded = view[0].highlight
    assert embedded is not None
    assert (embedded.id, embedded.text, embedded.datetime) == (
        highlight.id,
        "Highlighted text",
        device_datetime("2024-01-15 14:30:22"),
    )
    assert (embedded.chapter_id, embedded.chapter_name, embedded.chapter_number) == (
        chapter.id,
        "Crime",
        3,
    )
    assert [(t.id, t.name, t.tag_group_id) for t in embedded.tags] == [(tag.id, "Motif", None)]


async def test_label_comes_from_the_label_resolution_service(
    query: BookFlashcardQuery,
    db_session: AsyncSession,
    test_book: Book,
    labelled_colour: HighlightLabel,
) -> None:
    """The rule-derived label is resolved by the shared service, not re-encoded in SQL."""
    highlight = await add_highlight(db_session, test_book, "Labelled", color=labelled_colour.color)
    await add_flashcard(db_session, test_book, highlight=highlight)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    embedded = view[0].highlight
    assert embedded is not None
    assert embedded.label is not None
    assert (embedded.label.color, embedded.label.text, embedded.label.display_color) == (
        labelled_colour.color,
        labelled_colour.label,
        "#F59E0B",
    )


async def test_a_highlight_in_an_unnamed_colour_carries_the_colour_and_no_label_text(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book
) -> None:
    highlight = await add_highlight(db_session, test_book, "Unnamed", color="blue")
    await add_flashcard(db_session, test_book, highlight=highlight)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    embedded = view[0].highlight
    assert embedded is not None
    assert embedded.label is not None
    assert (embedded.label.color, embedded.label.text) == ("blue", None)


async def test_soft_deleted_highlight_keeps_its_id_but_is_not_rendered(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book
) -> None:
    highlight = await add_highlight(db_session, test_book, "Gone", deleted_at=datetime.now(UTC))
    await add_flashcard(db_session, test_book, highlight=highlight)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert view[0].highlight_id == highlight.id
    assert view[0].highlight is None


async def test_highlight_owned_by_another_user_is_not_rendered(
    query: BookFlashcardQuery,
    db_session: AsyncSession,
    test_book: Book,
    other_user: User,
) -> None:
    other_book = await create_test_book(
        db_session=db_session, user_id=other_user.id, title="Their book"
    )
    their_highlight = await add_highlight(db_session, other_book, "Theirs", user_id=other_user.id)
    await add_flashcard(db_session, test_book, highlight_id=their_highlight.id)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert view[0].highlight_id == their_highlight.id
    assert view[0].highlight is None


async def test_another_users_flashcard_on_the_book_is_invisible(
    query: BookFlashcardQuery,
    db_session: AsyncSession,
    test_book: Book,
    other_user: User,
) -> None:
    await add_flashcard(db_session, test_book, question="Mine")
    await add_flashcard(db_session, test_book, question="Theirs", user_id=other_user.id)

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert [card.question for card in view] == ["Mine"]


async def test_flashcards_of_another_book_are_excluded(
    query: BookFlashcardQuery, db_session: AsyncSession, test_book: Book
) -> None:
    other_book = await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title="Another book"
    )
    await add_flashcard(db_session, test_book, question="This book")
    await add_flashcard(db_session, other_book, question="Other book")

    view = await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID))

    assert [card.question for card in view] == ["This book"]


async def test_book_without_flashcards_yields_an_empty_result(
    query: BookFlashcardQuery, test_book: Book
) -> None:
    assert await query.list_for_book(BookId(test_book.id), UserId(DEFAULT_USER_ID)) == ()
