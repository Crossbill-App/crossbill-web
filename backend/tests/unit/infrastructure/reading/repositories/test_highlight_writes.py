"""Writing highlights, which no endpoint can observe the cost of.

What an upload or an edit stores is covered through the endpoints; these pin how
many statements a write takes, that what it hands back is what it stored, and that
the store's writes wait for their caller's commit.
"""

from dataclasses import asdict, replace
from datetime import UTC, datetime

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.protocols.highlight_store import DeviceEdit
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    Placement,
    TagId,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.infrastructure.reading.repositories.highlight_repository import HighlightRepository
from src.infrastructure.reading.repositories.highlight_store import HighlightStore
from src.models import Book, Tag, User
from src.models import Highlight as HighlightORM
from tests.conftest import create_test_book, device_datetime, recorded_statements

READER = UserId(1)
MADE_AT = device_datetime("2026-03-01 09:00:00")
LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)


def a_highlight(book: Book, paragraph: int) -> Highlight:
    return Highlight.create(
        user_id=READER,
        book_id=BookId(book.id),
        text=f"Paragraph {paragraph}",
        device_datetime=MADE_AT,
        placement=Placement(
            XPointRange.parse(
                f"/body/DocFragment[1]/body/div/p[{paragraph}]/text().0",
                f"/body/DocFragment[1]/body/div/p[{paragraph}]/text().9",
            ),
            CharacterRange(CharacterOffset(paragraph * 100), CharacterOffset(paragraph * 100 + 9)),
        ),
        koreader_note=f"Note {paragraph}" if paragraph % 2 else None,
    )


@pytest.fixture
def highlights(db_session: AsyncSession) -> HighlightRepository:
    return HighlightRepository(db_session)


@pytest.fixture
def store(db_session: AsyncSession) -> HighlightStore:
    return HighlightStore(db_session)


async def test_an_insert_takes_one_statement_however_many_highlights(
    db_session: AsyncSession, store: HighlightStore, test_book: Book
) -> None:
    """Some with a note and some without, which must not split the batch."""
    with recorded_statements(db_session) as statements:
        await store.insert([a_highlight(test_book, paragraph) for paragraph in (1, 2, 3)])

    assert len(statements) == 1
    assert statements[0].startswith("INSERT INTO highlights")


async def test_an_insert_returns_the_stored_highlights_in_the_order_given(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    test_book: Book,
) -> None:
    saved = await store.insert([a_highlight(test_book, paragraph) for paragraph in (3, 1, 2)])

    assert [highlight.text for highlight in saved] == ["Paragraph 3", "Paragraph 1", "Paragraph 2"]
    assert len({highlight.id for highlight in saved}) == 3
    db_session.expire_all()
    for highlight in saved:
        stored = await highlights.find_by_id(highlight.id, READER)
        assert stored is not None
        assert asdict(stored) == asdict(highlight)


@pytest.fixture
async def highlight(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    test_book: Book,
) -> Highlight:
    """Last written long ago, so that a later write's time cannot coincide with it."""
    [inserted] = await store.insert([a_highlight(test_book, 1)])
    await db_session.execute(
        update(HighlightORM).where(HighlightORM.id == inserted.id.value).values(updated_at=LONG_AGO)
    )
    stored = await highlights.find_by_id(inserted.id, READER)
    assert stored is not None
    return stored


async def test_a_save_takes_one_statement(
    db_session: AsyncSession, store: HighlightStore, highlight: Highlight
) -> None:
    highlight.soft_delete()

    with recorded_statements(db_session) as statements:
        await store.save_all([highlight])

    assert len(statements) == 1
    assert statements[0].startswith("UPDATE highlights")


async def test_a_save_returns_the_highlight_as_stored(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    highlight: Highlight,
) -> None:
    """Down to the time of the write, which the database sets."""
    last_written = highlight.updated_at
    highlight.soft_delete()

    [saved] = await store.save_all([highlight])

    assert saved.deleted_at is not None
    assert saved.updated_at > last_written
    db_session.expire_all()
    stored = await highlights.find_by_id(highlight.id, READER)
    assert stored is not None
    assert asdict(stored) == asdict(saved)


async def test_a_save_changes_no_highlight_of_another_reader(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    highlight: Highlight,
) -> None:
    claimed_by_another = replace(highlight, user_id=UserId(READER.value + 1))
    claimed_by_another.soft_delete()

    with pytest.raises(HighlightNotFoundError):
        await store.save_all([claimed_by_another])

    db_session.expire_all()
    stored = await highlights.find_by_id(highlight.id, READER)
    assert stored is not None
    assert stored.deleted_at is None


async def test_the_store_leaves_every_write_for_its_caller_to_commit(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    test_book: Book,
    test_tag: Tag,
) -> None:
    first, second = await store.insert([a_highlight(test_book, 1), a_highlight(test_book, 2)])
    tag = TagId(test_tag.id)
    await store.add_tag_to_highlight(second.id, tag, READER)
    await db_session.commit()
    book_id = BookId(test_book.id)
    third = a_highlight(test_book, 3)

    await store.insert([third])
    second.soft_delete()
    await store.save_all([second])
    await store.withhold([first.id], READER, book_id)
    await store.apply_device_edits([DeviceEdit(first.id, "Edited", "red", "underscore", MADE_AT)])
    assert await store.add_tag_to_highlight(first.id, tag, READER)
    assert await store.remove_tag_from_highlight(second.id, tag, READER)
    assert await store.soft_delete_by_ids([first.id], READER, book_id) == [first.id]
    await db_session.rollback()

    db_session.expire_all()
    assert await store.find_by_content_hashes(READER, book_id, [third.content_hash]) == []
    for highlight in (first, second):
        stored = await highlights.find_by_id(highlight.id, READER)
        assert stored is not None
        assert (stored.deleted_at, stored.withheld_at) == (None, None)
        assert (stored.koreader_note, stored.color) == (highlight.koreader_note, "gray")
    tag_ids = {}
    for highlight in (first, second):
        with_relations = await highlights.find_by_id_with_relations(highlight.id, READER)
        assert with_relations is not None
        tag_ids[highlight.id] = [t.id.value for t in with_relations[2]]
    assert tag_ids == {first.id: [], second.id: [test_tag.id]}


async def test_linking_a_tag_takes_one_statement(
    db_session: AsyncSession, store: HighlightStore, test_book: Book, test_tag: Tag
) -> None:
    (highlight,) = await store.insert([a_highlight(test_book, 1)])

    with recorded_statements(db_session) as statements:
        first = await store.add_tag_to_highlight(highlight.id, TagId(test_tag.id), READER)
        again = await store.add_tag_to_highlight(highlight.id, TagId(test_tag.id), READER)

    assert (first, again) == (True, False)
    assert [statement.split()[0] for statement in statements] == ["INSERT", "INSERT"]


async def test_unlinking_a_tag_takes_one_statement(
    db_session: AsyncSession, store: HighlightStore, test_book: Book, test_tag: Tag
) -> None:
    (highlight,) = await store.insert([a_highlight(test_book, 1)])
    await store.add_tag_to_highlight(highlight.id, TagId(test_tag.id), READER)

    with recorded_statements(db_session) as statements:
        first = await store.remove_tag_from_highlight(highlight.id, TagId(test_tag.id), READER)
        again = await store.remove_tag_from_highlight(highlight.id, TagId(test_tag.id), READER)

    assert (first, again) == (True, False)
    assert [statement.split()[0] for statement in statements] == ["DELETE", "DELETE"]


async def test_no_link_is_made_or_taken_across_readers(
    db_session: AsyncSession,
    store: HighlightStore,
    highlights: HighlightRepository,
    test_book: Book,
    test_tag: Tag,
    other_user: User,
) -> None:
    (highlight,) = await store.insert([a_highlight(test_book, 1)])
    stranger = UserId(other_user.id)
    tag = TagId(test_tag.id)

    their_book = await create_test_book(db_session, other_user.id, title="Their Book")
    their_tag = Tag(book_id=their_book.id, user_id=other_user.id, name="Theirs")
    db_session.add(their_tag)
    await db_session.flush()

    assert await store.add_tag_to_highlight(highlight.id, tag, stranger) is False
    assert await store.add_tag_to_highlight(highlight.id, TagId(their_tag.id), READER) is False
    await store.add_tag_to_highlight(highlight.id, tag, READER)
    assert await store.remove_tag_from_highlight(highlight.id, tag, stranger) is False

    with_relations = await highlights.find_by_id_with_relations(highlight.id, READER)
    assert with_relations is not None
    assert [t.id.value for t in with_relations[2]] == [test_tag.id]
