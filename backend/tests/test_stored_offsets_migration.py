"""Tests for the run that recomputes every stored Character Offset, which only migrations call.

The run is driven through the composition root the migration calls, on the API
tests' in-memory schema, with only the file store faked. Every assertion reads the
stored row.

The book is ``minimal.epub``, 272 characters long. Chapter one's text runs "Chapter
One" (0-11), then paragraphs starting at 11, 44, 103 and 136; chapter two's starts
at 182 with "Chapter Two", its first paragraph at 193.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.application.library.migrations.migrate_stored_offsets_use_case import (
    RowCount,
    StoredOffsetsReport,
)
from src.database import Base
from src.domain.common.value_objects import CharacterOffset
from src.domain.library.exceptions import EbookFileNotFoundError, UnreadableEpubError
from src.infrastructure.library.migrations.stored_offsets_migration import migrate_stored_offsets
from tests.conftest import (
    MINIMAL_EPUB,
    create_test_book,
    create_test_highlight,
    create_test_reading_session,
)
from tests.fakes import EpubsByName
from tests.test_locator_ingest import (
    NOT_WELL_FORMED_EPUB,
    PAGELESS_TEXT,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    SESSION_END,
    SESSION_START,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
    UNPLACEABLE_TEXT,
)

EPUB_FILE = "minimal.epub"
BROKEN_FILE = "broken.epub"
EPUBS = EpubsByName({EPUB_FILE: MINIMAL_EPUB, BROKEN_FILE: NOT_WELL_FORMED_EPUB})

CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"
CH2_START = "/body/DocFragment[2]/body/div/h1/text().0"
NOT_AN_XPOINT = "chapter two, somewhere"
SHOWN_AT = datetime(2024, 1, 15, 10, 5, tzinfo=UTC)

# Offsets no rule would count for the rows they are planted on.
STALE = CharacterOffset(1), CharacterOffset(2)


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


async def plant[R](db_session: AsyncSession, row: R, **columns: object) -> R:
    for name, value in columns.items():
        setattr(row, name, value)
    await db_session.commit()
    return row


async def book(db_session: AsyncSession, user_id: int, ebook_file: str | None) -> models.Book:
    return await plant(
        db_session,
        await create_test_book(
            db_session=db_session, user_id=user_id, title="Book", ebook_file=ebook_file
        ),
        total_characters=CharacterOffset(9999),
    )


async def chapter(db_session: AsyncSession, of: models.Book, xpoint: str | None) -> models.Chapter:
    row = models.Chapter(
        book_id=of.id, name="Chapter", start_xpoint=xpoint, start_offset=CharacterOffset(5)
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def highlight(
    db_session: AsyncSession, of: models.Book, text: str, start: str | None, end: str | None
) -> models.Highlight:
    row = await create_test_highlight(
        db_session=db_session,
        book=of,
        user_id=of.user_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        page=1,
        start_xpoint=start,
        end_xpoint=end,
    )
    if start is None:
        return row
    return await plant(db_session, row, start_offset=STALE[0], end_offset=STALE[1])


async def session(
    db_session: AsyncSession, of: models.Book, device_id: str, start: str, end: str
) -> models.ReadingSession:
    row = await create_test_reading_session(
        db_session=db_session,
        book=of,
        user_id=of.user_id,
        start_time=datetime(2024, 1, 15, 10, tzinfo=UTC),
        start_xpoint=start,
        end_xpoint=end,
        device_id=device_id,
    )
    return await plant(db_session, row, start_offset=STALE[1], end_offset=STALE[0])


async def page_view(
    db_session: AsyncSession, of: models.ReadingSession, start: str, end: str
) -> models.PageView:
    row = models.PageView(
        reading_session_id=of.id,
        start_xpoint=start,
        end_xpoint=end,
        start_offset=STALE[0],
        end_offset=STALE[1],
        shown_at=SHOWN_AT,
        duration_ms=30_000,
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def position(
    db_session: AsyncSession, of: models.Book, xpoint: str
) -> models.WebReadingPosition:
    row = models.WebReadingPosition(
        user_id=of.user_id,
        book_id=of.id,
        locator={"href": "OEBPS/chapter1.xhtml"},
        xpoint=xpoint,
        offset=STALE[0],
        locator_source_hash="0" * 64,
        updated_at=SHOWN_AT,
        recorded_at=SHOWN_AT,
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def stored[R: Base](db_session: AsyncSession, row: R) -> R:
    """The row as stored now; its identity outlives the expiry a rolled-back run leaves."""
    return await db_session.get_one(type(row), inspect(row).identity, populate_existing=True)


def offsets(
    row: models.Highlight | models.ReadingSession | models.PageView,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


async def page_view_ids(db_session: AsyncSession) -> list[int]:
    result = await db_session.execute(select(models.PageView.id).order_by(models.PageView.id))
    return list(result.scalars())


@pytest.fixture
async def minimal_book(db_session: AsyncSession, test_user: models.User) -> models.Book:
    return await book(db_session, test_user.id, EPUB_FILE)


async def test_every_offset_of_a_book_is_recomputed_from_its_epub(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    second_chapter = await chapter(db_session, minimal_book, CH2_START)
    untitled_chapter = await chapter(db_session, minimal_book, None)
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )
    pageless = await highlight(db_session, minimal_book, PAGELESS_TEXT, None, None)
    forwards = await session(db_session, minimal_book, "kobo-1", SESSION_START, SESSION_END)
    backwards = await session(db_session, minimal_book, "kobo-2", CH1_P4, CH1_P1)
    screen = await page_view(db_session, forwards, CH1_P1, PLACEABLE_END)
    reached = await position(db_session, minimal_book, CH1_P4)

    report = await migrate_stored_offsets(db_session, EPUBS)

    assert (await stored(db_session, minimal_book)).total_characters == CharacterOffset(272)
    assert (await stored(db_session, second_chapter)).start_offset == CharacterOffset(182)
    assert (await stored(db_session, untitled_chapter)).start_offset is None
    assert offsets(await stored(db_session, placed)) == at(103, 135)
    assert offsets(await stored(db_session, pageless)) == (None, None)
    assert offsets(await stored(db_session, forwards)) == at(11, 193)
    assert offsets(await stored(db_session, backwards)) == at(136, 11)
    assert offsets(await stored(db_session, screen)) == at(11, 135)
    assert (await stored(db_session, reached)).offset == CharacterOffset(136)
    assert report == StoredOffsetsReport(
        books=1,
        chapters=RowCount(placed=1, left_null=1),
        highlights=RowCount(placed=1, left_null=1),
        sessions=RowCount(placed=2, left_null=0),
        positions=RowCount(placed=1, left_null=0),
        page_views_placed=1,
        page_views_deleted=0,
    )


async def test_an_xpoint_that_names_no_place_in_the_book_leaves_its_row_without_offsets(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    lost_chapter = await chapter(db_session, minimal_book, UNPLACEABLE_START)
    garbled_chapter = await chapter(db_session, minimal_book, NOT_AN_XPOINT)
    lost = await highlight(
        db_session, minimal_book, UNPLACEABLE_TEXT, UNPLACEABLE_START, UNPLACEABLE_END
    )
    half_lost = await session(db_session, minimal_book, "kobo-1", SESSION_START, UNPLACEABLE_START)
    reached = await position(db_session, minimal_book, NOT_AN_XPOINT)

    report = await migrate_stored_offsets(db_session, EPUBS)

    assert (await stored(db_session, lost_chapter)).start_offset is None
    assert (await stored(db_session, garbled_chapter)).start_offset is None
    assert offsets(await stored(db_session, lost)) == (None, None)
    assert offsets(await stored(db_session, half_lost)) == (None, None)
    assert (await stored(db_session, reached)).offset is None
    assert report.chapters == RowCount(placed=0, left_null=2)
    assert report.highlights == RowCount(placed=0, left_null=1)
    assert report.sessions == RowCount(placed=0, left_null=1)
    assert report.positions == RowCount(placed=0, left_null=1)


async def test_a_page_view_the_book_cannot_place_is_deleted_and_its_session_kept(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    sitting = await session(db_session, minimal_book, "kobo-1", SESSION_START, SESSION_END)
    kept = await page_view(db_session, sitting, CH1_P1, PLACEABLE_END)
    await page_view(db_session, sitting, CH1_P1, UNPLACEABLE_END)
    await page_view(db_session, sitting, NOT_AN_XPOINT, PLACEABLE_END)

    report = await migrate_stored_offsets(db_session, EPUBS)

    assert await page_view_ids(db_session) == [kept.id]
    assert offsets(await stored(db_session, sitting)) == at(11, 193)
    assert (report.page_views_placed, report.page_views_deleted) == (1, 2)


async def test_the_books_of_every_user_are_recomputed(
    db_session: AsyncSession, minimal_book: models.Book, other_user: models.User
) -> None:
    their_book = await book(db_session, other_user.id, EPUB_FILE)
    mine = await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)
    theirs = await highlight(db_session, their_book, PLACEABLE_TEXT, CH1_P1, PLACEABLE_END)

    report = await migrate_stored_offsets(db_session, EPUBS)

    assert offsets(await stored(db_session, mine)) == at(103, 135)
    assert offsets(await stored(db_session, theirs)) == at(11, 135)
    assert (await stored(db_session, their_book)).total_characters == CharacterOffset(272)
    assert report.books == 2


async def test_a_book_whose_epub_cannot_be_read_fails_the_run_and_changes_no_book(
    db_session: AsyncSession, minimal_book: models.Book, test_user: models.User
) -> None:
    """The readable book comes first, so a store that committed per book would keep it."""
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )
    sitting = await session(db_session, minimal_book, "kobo-1", SESSION_START, SESSION_END)
    lost_screen_id = (await page_view(db_session, sitting, CH1_P1, UNPLACEABLE_END)).id
    await book(db_session, test_user.id, BROKEN_FILE)

    with pytest.raises(UnreadableEpubError):
        await migrate_stored_offsets(db_session, EPUBS)

    assert (await stored(db_session, minimal_book)).total_characters == CharacterOffset(9999)
    assert offsets(await stored(db_session, placed)) == STALE
    assert offsets(await stored(db_session, sitting)) == (STALE[1], STALE[0])
    assert await page_view_ids(db_session) == [lost_screen_id]


async def test_a_book_with_no_epub_fails_the_run(
    db_session: AsyncSession, minimal_book: models.Book, test_user: models.User
) -> None:
    fileless = await book(db_session, test_user.id, None)

    with pytest.raises(EbookFileNotFoundError, match=str(fileless.id)):
        await migrate_stored_offsets(db_session, EPUBS)

    assert (await stored(db_session, minimal_book)).total_characters == CharacterOffset(9999)


async def test_a_library_with_no_books_is_migrated_without_error(db_session: AsyncSession) -> None:
    assert await migrate_stored_offsets(db_session, EPUBS) == StoredOffsetsReport()


async def test_a_second_run_stores_what_the_first_did(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )
    sitting = await session(db_session, minimal_book, "kobo-1", CH1_P4, CH1_P1)
    screen = await page_view(db_session, sitting, CH1_P1, PLACEABLE_END)
    await page_view(db_session, sitting, CH1_P1, UNPLACEABLE_END)

    first = await migrate_stored_offsets(db_session, EPUBS)
    second = await migrate_stored_offsets(db_session, EPUBS)

    assert offsets(await stored(db_session, placed)) == at(103, 135)
    assert offsets(await stored(db_session, sitting)) == at(136, 11)
    assert offsets(await stored(db_session, screen)) == at(11, 135)
    assert await page_view_ids(db_session) == [screen.id]
    assert (first.page_views_deleted, second.page_views_deleted) == (1, 0)
    assert second == StoredOffsetsReport(
        books=1,
        highlights=RowCount(placed=1),
        sessions=RowCount(placed=1),
        page_views_placed=1,
    )
