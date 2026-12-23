"""Writing highlights, which no endpoint can observe the cost of.

What an upload or an edit stores is covered through the endpoints; these pin how
many statements a write takes, that what it hands back is what it stored, and that
the store's writes wait for their caller's commit.
"""

from dataclasses import asdict, replace
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.protocols.highlight_store import EreaderEdit
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    HighlightId,
    Placement,
    TagId,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import HighlightNotFoundError
from src.infrastructure.reading.orm.associations import highlight_tags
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
        highlight_note=f"Note {paragraph}" if paragraph % 2 else None,
    )


@pytest.fixture
def store(db_session: AsyncSession) -> HighlightStore:
    return HighlightStore(db_session)


async def tag_ids_of(db_session: AsyncSession, highlight_id: HighlightId) -> list[int]:
    linked = await db_session.scalars(
        select(highlight_tags.c.tag_id).where(highlight_tags.c.highlight_id == highlight_id.value)
    )
    return list(linked)


async def test_an_insert_takes_one_statement_however_many_highlights(
    db_session: AsyncSession, store: HighlightStore, test_book: Book
) -> None:
    """Some with a Highlight Note and some without, which must not split the batch."""
    with recorded_statements(db_session) as statements:
        await store.insert([a_highlight(test_book, paragraph) for paragraph in (1, 2, 3)])

    assert len(statements) == 1
    assert statements[0].startswith("INSERT INTO highlights")


async def test_an_insert_returns_the_stored_highlights_in_the_order_given(
    db_session: AsyncSession,
    store: HighlightStore,
    test_book: Book,
) -> None:
    saved = await store.insert([a_highlight(test_book, paragraph) for paragraph in (3, 1, 2)])

    assert [highlight.text for highlight in saved] == ["Paragraph 3", "Paragraph 1", "Paragraph 2"]
    assert len({highlight.id for highlight in saved}) == 3
    db_session.expire_all()
    for highlight in saved:
        stored = await store.find_by_id(highlight.id, READER)
        assert stored is not None
        assert asdict(stored) == asdict(highlight)


async def test_an_insert_unless_stored_returns_the_highlight_as_stored(
    db_session: AsyncSession, store: HighlightStore, test_book: Book
) -> None:
    saved = await store.insert_unless_stored(a_highlight(test_book, 1))

    assert saved is not None
    assert (saved.text, saved.highlight_note) == ("Paragraph 1", "Note 1")
    db_session.expire_all()
    stored = await store.find_by_id(saved.id, READER)
    assert stored is not None
    assert asdict(stored) == asdict(saved)


async def test_an_insert_unless_stored_leaves_the_stored_highlight_of_a_passage_as_it_is(
    db_session: AsyncSession, store: HighlightStore, highlight: Highlight, test_book: Book
) -> None:
    again = replace(a_highlight(test_book, 1), highlight_note="Another note")

    assert await store.insert_unless_stored(again) is None

    db_session.expire_all()
    stored = await store.find_by_id(highlight.id, READER)
    assert stored is not None
    assert asdict(stored) == asdict(highlight)


@pytest.fixture
async def highlight(
    db_session: AsyncSession,
    store: HighlightStore,
    test_book: Book,
) -> Highlight:
    """Last written long ago, so that a later write's time cannot coincide with it."""
    [inserted] = await store.insert([a_highlight(test_book, 1)])
    await db_session.execute(
        update(HighlightORM).where(HighlightORM.id == inserted.id.value).values(updated_at=LONG_AGO)
    )
    stored = await store.find_by_id(inserted.id, READER)
    assert stored is not None
    return stored


async def test_a_save_takes_one_statement(
    db_session: AsyncSession, store: HighlightStore, highlight: Highlight
) -> None:
    highlight.delete()

    with recorded_statements(db_session) as statements:
        await store.save_all([highlight])

    assert len(statements) == 1
    assert statements[0].startswith("UPDATE highlights")


async def test_a_save_returns_the_highlight_as_stored(
    db_session: AsyncSession,
    store: HighlightStore,
    highlight: Highlight,
) -> None:
    """Down to the time of the write, which the database sets."""
    last_written = highlight.updated_at
    highlight.delete()

    [saved] = await store.save_all([highlight])

    assert saved.deleted_at is not None
    assert saved.updated_at > last_written
    db_session.expire_all()
    stored = await store.find_by_id(highlight.id, READER)
    assert stored is not None
    assert asdict(stored) == asdict(saved)


async def test_a_save_changes_no_highlight_of_another_reader(
    db_session: AsyncSession,
    store: HighlightStore,
    highlight: Highlight,
) -> None:
    claimed_by_another = replace(highlight, user_id=UserId(READER.value + 1))
    claimed_by_another.delete()

    with pytest.raises(HighlightNotFoundError):
        await store.save_all([claimed_by_another])

    db_session.expire_all()
    stored = await store.find_by_id(highlight.id, READER)
    assert stored is not None
    assert stored.deleted_at is None


async def test_the_store_leaves_every_write_for_its_caller_to_commit(
    db_session: AsyncSession,
    store: HighlightStore,
    test_book: Book,
    test_tag: Tag,
) -> None:
    first, second = await store.insert([a_highlight(test_book, 1), a_highlight(test_book, 2)])
    tag = TagId(test_tag.id)
    await store.add_tag_to_highlight(second.id, tag, READER)
    await db_session.commit()
    book_id = BookId(test_book.id)
    third = a_highlight(test_book, 3)
    fourth = a_highlight(test_book, 4)

    await store.insert([third])
    await store.insert_unless_stored(fourth)
    second.delete()
    first.withhold()
    await store.save_all([first, second])
    await store.apply_ereader_edits([EreaderEdit(first.id, "Edited", "red", "underscore", MADE_AT)])
    assert await store.add_tag_to_highlight(first.id, tag, READER)
    assert await store.remove_tag_from_highlight(second.id, tag, READER)
    assert await store.delete_by_ids([first.id], READER, book_id) == [first.id]
    await db_session.rollback()

    db_session.expire_all()
    unsaved = [third.content_hash, fourth.content_hash]
    assert await store.find_by_content_hashes(READER, book_id, unsaved) == []
    for highlight in (first, second):
        stored = await store.find_by_id(highlight.id, READER)
        assert stored is not None
        assert (stored.deleted_at, stored.withheld_at) == (None, None)
        assert (stored.highlight_note, stored.color) == (highlight.highlight_note, "gray")
    assert await tag_ids_of(db_session, first.id) == []
    assert await tag_ids_of(db_session, second.id) == [tag.value]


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

    assert await tag_ids_of(db_session, highlight.id) == [test_tag.id]
