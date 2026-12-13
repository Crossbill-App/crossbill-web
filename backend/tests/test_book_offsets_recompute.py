"""Tests for recomputing every stored Character Offset of a book from its EPUB.

The worker recomputes the books an older counting rule left behind; it has no
endpoint, so its use case is driven directly with the real store and library, and
only the file store is faked. An upload records the rule it was counted by, through the API.
Every assertion reads the stored row.

The book is ``minimal.epub``, 272 characters long. Chapter one's text runs "Chapter
One" (0-11), then paragraphs starting at 11, 44, 103 and 136; chapter two's starts
at 182 with "Chapter Two", its first paragraph at 193.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from src import models
from src.application.library.commands.book_files.recompute_book_offsets_use_case import (
    RecomputeBookOffsetsUseCase,
)
from src.application.library.protocols.book_locations_service import (
    BookLocationsServiceProtocol,
)
from src.database import Base
from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.common.transaction import SqlAlchemyTransaction
from src.infrastructure.library.repositories.book_offsets_store import BookOffsetsStore
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from tests.conftest import (
    MINIMAL_EPUB,
    RULE_VERSION,
    chapter_row,
    create_test_book,
    create_test_flashcard,
    create_test_highlight,
    create_test_reading_session,
    upload_epub,
)
from tests.fakes import Breaks, EpubsByName, ObservedBookLocations
from tests.test_locator_ingest import (
    CH1_P1,
    CH1_P4,
    NOT_WELL_FORMED_EPUB,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    SESSION_END,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
    UNPLACEABLE_TEXT,
    at,
    offsets,
)

EPUB_FILE = "minimal.epub"
BROKEN_FILE = "broken.epub"
LOST_FILE = "lost.epub"
EPUBS = EpubsByName({EPUB_FILE: MINIMAL_EPUB, BROKEN_FILE: NOT_WELL_FORMED_EPUB})

CH1_START = "/body/DocFragment[1]/body/div/h1/text().0"
CH2_START = "/body/DocFragment[2]/body/div/h1/text().0"
NOT_AN_XPOINT = "chapter two, somewhere"
SHOWN_AT = datetime(2024, 1, 15, 10, 5, tzinfo=UTC)

# Offsets no rule would count for the rows they are planted on.
STALE = CharacterOffset(1), CharacterOffset(2)
BROWSER_LOCATOR = {"href": "OEBPS/chapter1.xhtml", "locations": {"progression": 0.5}}


async def plant[R](db_session: AsyncSession, row: R, **columns: object) -> R:
    for name, value in columns.items():
        setattr(row, name, value)
    await db_session.commit()
    return row


async def recompute_outdated(
    db_session: AsyncSession, book_locations_service: BookLocationsServiceProtocol | None = None
) -> None:
    await RecomputeBookOffsetsUseCase(
        store=BookOffsetsStore(db_session),
        transaction=SqlAlchemyTransaction(db_session),
        file_repository=EPUBS,
        book_locations_service=book_locations_service or CrossbillLocationBookLocationsService(),
    ).recompute_outdated()


async def book(db_session: AsyncSession, user_id: int, ebook_file: str) -> models.Book:
    return await plant(
        db_session,
        await create_test_book(
            db_session=db_session, user_id=user_id, title="Book", ebook_file=ebook_file
        ),
        total_characters=CharacterOffset(9999),
    )


async def chapter(
    db_session: AsyncSession, of: models.Book, xpoint: str, number: int | None = None
) -> models.Chapter:
    row = chapter_row(
        book_id=of.id,
        name=f"Chapter {number}",
        chapter_number=number,
        start_xpoint=xpoint,
        start_offset=STALE[0],
        end_offset=STALE[1],
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def highlight(
    db_session: AsyncSession, of: models.Book, text: str, start: str, end: str
) -> models.Highlight:
    row = await create_test_highlight(
        db_session=db_session,
        book=of,
        user_id=of.user_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        start_xpoint=start,
        end_xpoint=end,
    )
    return await plant(db_session, row, start_offset=STALE[0], end_offset=STALE[1])


async def session(
    db_session: AsyncSession, of: models.Book, device_id: str, stop: str
) -> models.ReadingSession:
    return await create_test_reading_session(
        db_session=db_session,
        book=of,
        user_id=of.user_id,
        start_time=datetime(2024, 1, 15, 10, tzinfo=UTC),
        stop_xpoint=stop,
        stop_offset=STALE[0].value,
        device_id=device_id,
    )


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
        locator=BROWSER_LOCATOR,
        xpoint=xpoint,
        offset=STALE[0],
        updated_at=SHOWN_AT,
        recorded_at=SHOWN_AT,
    )
    db_session.add(row)
    await db_session.commit()
    return row


async def stored[R: Base](db_session: AsyncSession, row: R) -> R:
    """The row as stored now; its identity outlives the expiry a rolled-back run leaves."""
    return await db_session.get_one(type(row), inspect(row).identity, populate_existing=True)


async def highlight_ids(db_session: AsyncSession) -> list[int]:
    result = await db_session.execute(select(models.Highlight.id).order_by(models.Highlight.id))
    return list(result.scalars())


async def page_view_ids(db_session: AsyncSession) -> list[int]:
    result = await db_session.execute(select(models.PageView.id).order_by(models.PageView.id))
    return list(result.scalars())


@pytest.fixture
async def minimal_book(db_session: AsyncSession, test_user: models.User) -> models.Book:
    return await book(db_session, test_user.id, EPUB_FILE)


async def test_every_offset_of_a_book_is_recomputed_from_its_epub(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    first_chapter = await chapter(db_session, minimal_book, CH1_START, number=1)
    second_chapter = await chapter(db_session, minimal_book, CH2_START, number=2)
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )
    reading_session = await session(db_session, minimal_book, "kobo-1", SESSION_END)
    viewed = await page_view(db_session, reading_session, CH1_P1, PLACEABLE_END)
    reached = await position(db_session, minimal_book, CH1_P4)

    await recompute_outdated(db_session)

    recomputed = await stored(db_session, minimal_book)
    assert recomputed.total_characters == CharacterOffset(272)
    assert recomputed.offsets_version == RULE_VERSION
    assert offsets(await stored(db_session, first_chapter)) == at(0, 182)
    assert offsets(await stored(db_session, second_chapter)) == at(182, 272)
    assert offsets(await stored(db_session, placed)) == at(103, 135)
    assert (await stored(db_session, reading_session)).stop_offset == CharacterOffset(193)
    assert offsets(await stored(db_session, viewed)) == at(11, 135)
    assert (await stored(db_session, reached)).offset == CharacterOffset(136)


async def test_a_highlight_is_moved_to_the_chapter_its_recomputed_start_falls_in(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    first_chapter = await chapter(db_session, minimal_book, CH1_START, number=1)
    second_chapter = await chapter(db_session, minimal_book, CH2_START, number=2)
    in_chapter_one = await plant(
        db_session,
        await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
        chapter_id=second_chapter.id,
    )

    await recompute_outdated(db_session)

    assert (await stored(db_session, in_chapter_one)).chapter_id == first_chapter.id


async def test_a_highlight_before_the_first_chapter_is_left_under_no_chapter(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    only_chapter = await chapter(db_session, minimal_book, CH2_START, number=1)
    in_chapter_one = await plant(
        db_session,
        await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
        chapter_id=only_chapter.id,
    )

    await recompute_outdated(db_session)

    assert (await stored(db_session, in_chapter_one)).chapter_id is None


@pytest.mark.parametrize("xpoint", [UNPLACEABLE_START, NOT_AN_XPOINT])
async def test_a_reading_session_whose_stop_the_book_cannot_place_keeps_its_offset(
    db_session: AsyncSession, minimal_book: models.Book, xpoint: str
) -> None:
    lost = await session(db_session, minimal_book, "kobo-1", xpoint)
    placed = await session(db_session, minimal_book, "kobo-2", SESSION_END)
    lost_id = lost.id

    with capture_logs() as logs:
        await recompute_outdated(db_session)

    assert (await stored(db_session, lost)).stop_offset == STALE[0]
    assert (await stored(db_session, placed)).stop_offset == CharacterOffset(193)
    assert [
        (entry["log_level"], entry["reading_session_id"])
        for entry in logs
        if entry["event"] == "reading_session_not_placed"
    ] == [("error", lost_id)]
    assert (await stored(db_session, minimal_book)).offsets_version == RULE_VERSION


@pytest.mark.parametrize("xpoint", [UNPLACEABLE_START, NOT_AN_XPOINT])
async def test_a_position_the_book_cannot_place_keeps_its_offset_and_is_reported_once(
    db_session: AsyncSession, minimal_book: models.Book, xpoint: str
) -> None:
    lost = await position(db_session, minimal_book, xpoint)
    lost_id = lost.id

    with capture_logs() as logs:
        await recompute_outdated(db_session)

    assert (await stored(db_session, lost)).offset == STALE[0]
    assert [
        (entry["log_level"], entry["position_id"])
        for entry in logs
        if entry["event"] == "position_not_placed"
    ] == [("error", lost_id)]
    assert (await stored(db_session, minimal_book)).offsets_version == RULE_VERSION


@pytest.mark.parametrize("xpoint", [UNPLACEABLE_START, NOT_AN_XPOINT])
async def test_a_chapter_the_book_cannot_place_keeps_its_offsets_and_is_reported(
    db_session: AsyncSession, minimal_book: models.Book, xpoint: str
) -> None:
    lost_chapter = await chapter(db_session, minimal_book, xpoint, number=1)
    placed_chapter = await chapter(db_session, minimal_book, CH2_START, number=2)
    lost_id = lost_chapter.id

    with capture_logs() as logs:
        await recompute_outdated(db_session)

    assert offsets(await stored(db_session, lost_chapter)) == STALE
    assert offsets(await stored(db_session, placed_chapter)) == at(182, 272)
    assert [
        (entry["log_level"], entry["chapter_id"])
        for entry in logs
        if entry["event"] == "chapter_not_placed"
    ] == [("error", lost_id)]


async def test_of_chapters_sharing_a_start_the_last_in_toc_order_owns_the_text(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    later_in_toc = await chapter(db_session, minimal_book, CH2_START, number=2)
    earlier_in_toc = await chapter(db_session, minimal_book, CH2_START, number=1)

    await recompute_outdated(db_session)

    assert offsets(await stored(db_session, earlier_in_toc)) == at(182, 182)
    assert offsets(await stored(db_session, later_in_toc)) == at(182, 272)


async def test_a_highlight_the_book_cannot_place_is_deleted_with_its_flashcards(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    kept = await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)
    lost = await highlight(
        db_session, minimal_book, UNPLACEABLE_TEXT, UNPLACEABLE_START, UNPLACEABLE_END
    )
    await create_test_flashcard(db_session, minimal_book, highlight_id=lost.id)

    await recompute_outdated(db_session)

    assert await highlight_ids(db_session) == [kept.id]
    assert (await db_session.scalars(select(models.Flashcard.id))).all() == []


async def test_a_page_view_the_book_cannot_place_is_deleted_and_its_reading_session_kept(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    reading_session = await session(db_session, minimal_book, "kobo-1", SESSION_END)
    kept = await page_view(db_session, reading_session, CH1_P1, PLACEABLE_END)
    await page_view(db_session, reading_session, CH1_P1, UNPLACEABLE_END)

    await recompute_outdated(db_session)

    assert await page_view_ids(db_session) == [kept.id]
    assert (await stored(db_session, reading_session)).stop_offset == CharacterOffset(193)


async def test_the_books_of_every_user_are_recomputed(
    db_session: AsyncSession, minimal_book: models.Book, other_user: models.User
) -> None:
    their_book = await book(db_session, other_user.id, EPUB_FILE)
    mine = await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)
    theirs = await highlight(db_session, their_book, PLACEABLE_TEXT, CH1_P1, PLACEABLE_END)

    await recompute_outdated(db_session)

    assert offsets(await stored(db_session, mine)) == at(103, 135)
    assert offsets(await stored(db_session, theirs)) == at(11, 135)
    assert (await stored(db_session, their_book)).total_characters == CharacterOffset(272)


@pytest.mark.parametrize(
    "ebook_file", [BROKEN_FILE, LOST_FILE], ids=["unreadable", "lost-from-storage"]
)
async def test_a_book_whose_epub_is_unreadable_or_lost_is_left_for_the_next_run(
    db_session: AsyncSession, test_user: models.User, ebook_file: str
) -> None:
    """The skipped book comes first, so a run that stopped at it would skip the other."""
    skipped = await book(db_session, test_user.id, ebook_file)
    stale = await highlight(db_session, skipped, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)
    readable = await book(db_session, test_user.id, EPUB_FILE)

    await recompute_outdated(db_session)

    left = await stored(db_session, skipped)
    assert (left.total_characters, left.offsets_version) == (CharacterOffset(9999), None)
    assert offsets(await stored(db_session, stale)) == STALE
    assert (await stored(db_session, readable)).offsets_version == RULE_VERSION


async def test_a_book_the_current_rule_recomputed_is_not_recomputed_again(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    await recompute_outdated(db_session)
    planted = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )

    await recompute_outdated(db_session)

    assert offsets(await stored(db_session, planted)) == STALE


async def test_a_book_an_older_rule_recomputed_gets_new_offsets(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    await plant(db_session, minimal_book, offsets_version=RULE_VERSION - 1)
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )
    reading_session = await session(db_session, minimal_book, "kobo-1", SESSION_END)

    await recompute_outdated(db_session)

    assert offsets(await stored(db_session, placed)) == at(103, 135)
    assert (await stored(db_session, reading_session)).stop_offset == CharacterOffset(193)
    assert (await stored(db_session, minimal_book)).offsets_version == RULE_VERSION


async def test_a_recompute_is_not_an_edit_of_the_highlights_it_rewrites(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    placed = await plant(
        db_session,
        await highlight(db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
        updated_at=SHOWN_AT,
    )

    await recompute_outdated(db_session)

    row = await stored(db_session, placed)
    assert offsets(row) == at(103, 135)
    assert row.updated_at.replace(tzinfo=UTC) == SHOWN_AT


async def test_a_book_whose_recompute_fails_is_left_unmarked_with_nothing_of_it_written(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    first_chapter = await chapter(db_session, minimal_book, CH1_START, number=1)
    placed = await highlight(
        db_session, minimal_book, PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END
    )

    with pytest.raises(RuntimeError, match="the offsets broke"):
        await recompute_outdated(db_session, ObservedBookLocations(breaks=Breaks.OFFSETS))
    await db_session.rollback()

    left = await stored(db_session, minimal_book)
    assert (left.total_characters, left.offsets_version) == (CharacterOffset(9999), None)
    assert offsets(await stored(db_session, first_chapter)) == STALE
    assert offsets(await stored(db_session, placed)) == STALE


async def test_the_browsers_own_position_keeps_the_locator_it_sent(
    db_session: AsyncSession, minimal_book: models.Book
) -> None:
    reached = await position(db_session, minimal_book, CH1_P4)

    await recompute_outdated(db_session)

    row = await stored(db_session, reached)
    assert (row.offset, row.locator) == (CharacterOffset(136), BROWSER_LOCATOR)


async def test_an_uploaded_book_is_counted_by_the_current_rule(
    plugin_client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    book_id = await upload_epub(plugin_client)

    uploaded = await db_session.get_one(models.Book, book_id)
    assert uploaded.offsets_version == RULE_VERSION
