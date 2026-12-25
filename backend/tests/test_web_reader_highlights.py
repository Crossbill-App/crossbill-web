"""Making a highlight by selecting text in the browser (M4.2, #751).

``minimal.epub`` throughout, as the Page View tests use it: each chapter
holds one sentence that occurs nowhere else in the book, and chapter one holds
the same sentence twice, which is what makes an ambiguous quote observable.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict, Unpack

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.library.repositories.file_repository import FileRepository
from tests.conftest import (
    chapter_row,
    create_test_book,
    create_test_highlight,
    create_test_highlight_label,
    plant_highlight,
    recorded_statements,
    store_epub,
)
from tests.fakes import ObservedReadiumBookOpener
from tests.minimal_epub import CH1_P4_SELECTOR
from tests.readium_helpers import another_users_book, fixture_bytes

CH1_HREF = "resources/OEBPS/chapter1.xhtml"
CH2_HREF = "resources/OEBPS/chapter2.xhtml"
MEDIA_TYPE = "application/xhtml+xml"

# One sentence per chapter that occurs nowhere else, and where each one sits.
CH1_QUOTE = "Nothing else in the house moved"
CH1_PARAGRAPH = "/body/DocFragment[1]/body/div/p[4]"
CH1_START_XPOINT = f"{CH1_PARAGRAPH}/text().0"
CH2_QUOTE = "Morning arrived without ceremony"
THE_SAME_TWICE = "The lantern went out at midnight"
# What runs into chapter one's second copy of that sentence, and so tells it from the first.
BEFORE_THE_SECOND = "She wrote the same sentence twice, and meant it both times."
SECOND_COPY_XPOINT = "/body/DocFragment[1]/body/div/p[3]/text().0"
# What surrounds chapter one's unique sentence, as a navigator sends a selection.
BEFORE_CH1_QUOTE = "The lantern went out at midnight."
AFTER_CH1_QUOTE = " until morning."

# Chapter two's quote starts 193 characters into the book's 272. A boundary drawn
# exactly there holds it in chapter two only if a chapter's range ends exclusively.
CHAPTER_TWO_STARTS_AT = CharacterOffset(193)
BOOK_LENGTH = CharacterOffset(272)

# When a highlight this test deletes was deleted; only that it is set matters.
DELETED_AT = datetime(2026, 2, 1, tzinfo=UTC)
# Helsinki in summer: a wall clock three hours off UTC, so a server stamping its own
# UTC clock, or keeping the instant rather than the reading, is caught.
MADE_AT = "2026-07-14T18:30:00+03:00"


def url(book_id: int) -> str:
    return f"/api/v1/books/{book_id}/highlights"


def selection(
    href: str = CH1_HREF,
    quote: str | None = CH1_QUOTE,
    before: str | None = None,
    after: str | None = None,
    selector: str | None = None,
) -> dict[str, Any]:
    """One Readium Locator as a navigator hands over a selection."""
    text: dict[str, str] = {}
    if before is not None:
        text["before"] = before
    if quote is not None:
        text["highlight"] = quote
    if after is not None:
        text["after"] = after
    locations = {"cssSelector": selector} if selector else {}
    return {"href": href, "type": MEDIA_TYPE, "locations": locations, "text": text}


class Fields(TypedDict, total=False):
    datetime: str
    highlight_note: str | None
    color: str | None
    drawing_style: str | None


async def post(
    client: AsyncClient,
    book: models.Book,
    locator: dict[str, Any] | None = None,
    **fields: Unpack[Fields],
) -> Response:
    body = {
        "locator": locator if locator is not None else selection(),
        "datetime": MADE_AT,
        **fields,
    }
    return await client.post(url(book.id), json=body)


async def created(
    client: AsyncClient,
    book: models.Book,
    locator: dict[str, Any] | None = None,
    **fields: Unpack[Fields],
) -> dict[str, Any]:
    response = await post(client, book, locator, **fields)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()


async def book_labels(client: AsyncClient, book: models.Book) -> list[dict[str, Any]]:
    response = await client.get(f"/api/v1/books/{book.id}/highlight-labels")
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()["items"]


async def stored_highlights(db_session: AsyncSession, book: models.Book) -> list[models.Highlight]:
    rows = await db_session.execute(
        select(models.Highlight)
        .filter_by(book_id=book.id)
        .order_by(models.Highlight.id)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars().all())


@pytest.fixture
async def readable_book(
    db_session: AsyncSession, test_book: models.Book, storage_dir: Path
) -> models.Book:
    """The user's own book, with ``minimal.epub`` on disk to place a selection in."""
    await store_epub(db_session, test_book, storage_dir, fixture_bytes("minimal"))
    return test_book


@pytest.fixture
async def chaptered_book(db_session: AsyncSession, readable_book: models.Book) -> models.Book:
    """The same book with its two chapters placed, so selections can be attributed."""
    db_session.add_all(
        [
            chapter_row(
                book_id=readable_book.id,
                name="One",
                chapter_number=1,
                start_offset=CharacterOffset(0),
                end_offset=CHAPTER_TWO_STARTS_AT,
            ),
            chapter_row(
                book_id=readable_book.id,
                name="Two",
                chapter_number=2,
                start_offset=CHAPTER_TWO_STARTS_AT,
                end_offset=BOOK_LENGTH,
            ),
        ]
    )
    await db_session.commit()
    return readable_book


async def test_a_selection_is_stored_as_a_highlight_the_e_reader_will_recognise(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    body = await created(client, readable_book)

    assert body["text"] == CH1_QUOTE
    assert body["start_xpoint"] == CH1_START_XPOINT
    assert body["end_xpoint"].startswith(f"{CH1_PARAGRAPH}/text().")

    rows = await stored_highlights(db_session, readable_book)
    assert len(rows) == 1
    assert rows[0].id == body["id"]
    assert rows[0].text == CH1_QUOTE
    assert rows[0].start_xpoint == CH1_START_XPOINT
    assert rows[0].origin_device_id == WEB_READER_DEVICE_ID


async def test_a_selection_made_without_a_colour_is_drawn_in_the_defaults(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    await created(client, readable_book)

    (row,) = await stored_highlights(db_session, readable_book)
    assert (row.color, row.drawing_style) == ("gray", "lighten")


async def test_a_selection_reads_the_book_once(
    client: AsyncClient,
    readable_book: models.Book,
    observed_book_opener: ObservedReadiumBookOpener,
) -> None:
    """What places the selection also derives the highlight's Locator."""
    await created(client, readable_book)

    assert observed_book_opener.opens == 1


async def test_a_selection_stores_the_characters_it_spans(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    await created(client, readable_book)

    [row] = await stored_highlights(db_session, readable_book)
    # Chapter one's fourth paragraph starts 136 characters in; the quote is 31 long.
    assert (row.start_offset, row.end_offset) == (CharacterOffset(136), CharacterOffset(167))


async def test_a_selection_is_stamped_with_the_browsers_wall_clock(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    body = await created(client, readable_book, datetime=MADE_AT)

    assert body["datetime"] == "2026-07-14T18:30:00"
    rows = await stored_highlights(db_session, readable_book)
    assert rows[0].datetime == datetime(2026, 7, 14, 18, 30)  # noqa: DTZ001 - a device clock


async def test_a_timestamp_without_an_offset_is_refused(
    client: AsyncClient, readable_book: models.Book
) -> None:
    response = await post(client, readable_book, datetime="2026-07-14T18:30:00")

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    assert [error["loc"][-1] for error in response.json()["detail"]] == ["datetime"]


async def test_a_new_highlights_locator_is_answered_as_derived_from_its_xpoints(
    client: AsyncClient, readable_book: models.Book
) -> None:
    """The selection's own Locator only places it, so its selector is not echoed."""
    body = await created(
        client,
        readable_book,
        selection(
            quote=CH1_QUOTE,
            before=BEFORE_CH1_QUOTE,
            after=AFTER_CH1_QUOTE,
            selector="#intro > p:nth-child(9)",
        ),
    )

    locator = body["locator"]
    assert locator["href"] == CH1_HREF
    assert locator["text"]["highlight"] == CH1_QUOTE
    assert locator["locations"]["cssSelector"] == CH1_P4_SELECTOR

    response = await client.get(f"/api/v1/highlights/{body['id']}/locator")

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["locator"] == locator


async def test_a_locator_that_cannot_be_derived_leaves_no_highlight_behind(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    broken_locators: ObservedReadiumBookOpener,
) -> None:
    with pytest.raises(RuntimeError, match="the locators broke"):
        await post(client, readable_book)

    # The request shares this session, so what it left uncommitted is still in it.
    await db_session.rollback()
    await db_session.refresh(readable_book)
    assert await stored_highlights(db_session, readable_book) == []


async def test_a_selection_is_attributed_to_the_chapter_whose_range_holds_it(
    client: AsyncClient, db_session: AsyncSession, chaptered_book: models.Book
) -> None:
    first = await created(client, chaptered_book, selection(CH1_HREF, CH1_QUOTE))
    second = await created(client, chaptered_book, selection(CH2_HREF, CH2_QUOTE))

    chapters = {row.name: row.id for row in await db_session.scalars(select(models.Chapter))}
    assert first["chapter_id"] == chapters["One"]
    assert second["chapter_id"] == chapters["Two"]


async def test_a_chapter_without_text_of_its_own_holds_no_highlight(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    db_session.add(chapter_row(book_id=readable_book.id, name="Plate", chapter_number=1))
    await db_session.commit()

    assert (await created(client, readable_book))["chapter_id"] is None


async def test_a_highlight_note_is_stored_with_the_highlight(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    body = await created(client, readable_book, highlight_note="Worth coming back to")

    assert body["highlight_note"] == "Worth coming back to"
    row = (await stored_highlights(db_session, readable_book))[0]
    assert row.highlight_note == "Worth coming back to"


async def test_a_highlight_made_in_a_colour_is_drawn_in_it_and_wears_its_label(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await create_test_highlight_label(db_session, test_user.id, None, "yellow", "Important")

    body = await created(client, readable_book, color="yellow")

    assert body["color"] == "yellow"
    (row,) = await stored_highlights(db_session, readable_book)
    assert (row.color, row.drawing_style) == ("yellow", "lighten")
    labels = await book_labels(client, readable_book)
    assert [
        (label["color"], label["global_label"], label["highlight_count"]) for label in labels
    ] == [("yellow", "Important", 1)]


async def test_a_drawing_style_sent_with_the_colour_is_what_the_highlight_is_drawn_with(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    await created(client, readable_book, color="yellow", drawing_style="underscore")

    (row,) = await stored_highlights(db_session, readable_book)
    assert (row.color, row.drawing_style) == ("yellow", "underscore")


async def test_a_duplicate_passage_sent_with_a_colour_keeps_the_colour_it_had(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    stored = await create_test_highlight(
        db_session,
        book=readable_book,
        user_id=test_user.id,
        text=CH1_QUOTE,
        datetime_str="2026-01-01 10:00:00",
        color="red",
    )

    response = await post(client, readable_book, color="yellow")

    assert response.status_code == status.HTTP_200_OK, response.text
    assert (response.json()["id"], response.json()["color"]) == (stored.id, "red")


@pytest.mark.parametrize(
    "fields",
    [
        {"drawing_style": "lighten"},
        {"color": "  "},
        {"color": "magenta"},
        {"color": "yellow", "drawing_style": "  "},
    ],
)
async def test_a_colour_outside_the_nine_or_a_drawing_style_without_one_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, fields: Fields
) -> None:
    response = await post(client, readable_book, **fields)

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_highlights(db_session, readable_book) == []


async def test_the_same_passage_marked_twice_stays_one_highlight(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    observed_book_opener: ObservedReadiumBookOpener,
) -> None:
    first = await created(client, readable_book)

    response = await post(client, readable_book)

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["id"] == first["id"]
    assert len(await stored_highlights(db_session, readable_book)) == 1
    # The second selection is answered without the EPUB, and so without a Locator.
    assert response.json()["locator"] is None
    assert observed_book_opener.opens == 1


async def test_a_new_highlight_is_looked_for_among_the_stored_ones_once(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    with recorded_statements(db_session) as statements:
        await created(client, readable_book)

    lookups = [s for s in statements if "FROM highlights" in s and "content_hash IN" in s]
    assert len(lookups) == 1


async def test_a_passage_stored_while_the_selection_is_placed_is_answered_as_stored(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    monkeypatch: pytest.MonkeyPatch,
    observed_book_opener: ObservedReadiumBookOpener,
) -> None:
    get_epub = FileRepository.get_epub

    async def get_epub_after_another_request(self: FileRepository, filename: str) -> bytes:
        await plant_highlight(db_session, readable_book, CH1_QUOTE)
        return await get_epub(self, filename)

    monkeypatch.setattr(FileRepository, "get_epub", get_epub_after_another_request)

    response = await post(client, readable_book)

    assert response.status_code == status.HTTP_200_OK, response.text
    [row] = await stored_highlights(db_session, readable_book)
    assert (response.json()["id"], response.json()["locator"]) == (row.id, None)
    assert observed_book_opener.locator_calls == 0


async def test_marking_a_passage_again_brings_back_the_highlight_that_was_deleted(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    # A deleted row cannot be replaced by a second one -- the content hash is unique
    # per book -- so a deliberate re-selection brings the stored one back, as an
    # e-reader Push flagged new on its device does.
    gone = await create_test_highlight(
        db_session,
        book=readable_book,
        user_id=test_user.id,
        text=CH1_QUOTE,
        datetime_str="2026-01-01 10:00:00",
        deleted_at=DELETED_AT,
        withheld_at=DELETED_AT,
    )

    response = await post(client, readable_book)

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["id"] == gone.id
    rows = await stored_highlights(db_session, readable_book)
    assert len(rows) == 1
    assert rows[0].deleted_at is None
    assert rows[0].withheld_at is None


async def test_a_highlight_brought_back_keeps_the_place_it_was_stored_at(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    first = await created(client, readable_book)
    [row] = await stored_highlights(db_session, readable_book)
    stored_place = (row.start_xpoint, row.end_xpoint, row.start_offset, row.end_offset)
    row.deleted_at = DELETED_AT
    await db_session.commit()

    response = await post(client, readable_book, selection(before=BEFORE_CH1_QUOTE))

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["id"] == first["id"]
    [row] = await stored_highlights(db_session, readable_book)
    assert row.deleted_at is None
    assert (row.start_xpoint, row.end_xpoint, row.start_offset, row.end_offset) == stored_place


async def test_a_quote_the_book_holds_twice_is_too_ambiguous_to_store(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    response = await post(client, readable_book, selection(CH1_HREF, THE_SAME_TWICE))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_highlights(db_session, readable_book) == []


async def test_a_quote_the_book_holds_twice_is_stored_once_its_context_settles_it(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    """The context is what a selection carries and an ambiguous quote alone does not."""
    ambiguous = await post(client, readable_book, selection(CH1_HREF, THE_SAME_TWICE))
    assert ambiguous.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    body = await created(
        client, readable_book, selection(CH1_HREF, THE_SAME_TWICE, before=BEFORE_THE_SECOND)
    )

    assert body["text"] == THE_SAME_TWICE
    assert body["start_xpoint"] == SECOND_COPY_XPOINT
    assert len(await stored_highlights(db_session, readable_book)) == 1


async def test_a_css_selector_does_not_settle_a_quote_the_book_holds_twice(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    """No element fallback: the selector names the second copy, and is ignored."""
    response = await post(
        client,
        readable_book,
        selection(CH1_HREF, THE_SAME_TWICE, selector="#intro > p:nth-child(4)"),
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_highlights(db_session, readable_book) == []


async def test_text_the_book_does_not_hold_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    response = await post(client, readable_book, selection(CH1_HREF, "Words from another book"))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_highlights(db_session, readable_book) == []


@pytest.mark.parametrize("quote", ["", "   ", None])
async def test_a_selection_quoting_nothing_is_not_a_highlight(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, quote: str | None
) -> None:
    response = await post(client, readable_book, selection(CH1_HREF, quote))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_highlights(db_session, readable_book) == []


async def test_a_selection_of_only_invisible_characters_is_not_a_highlight(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    """Its context alone would place it, as a caret over no characters."""
    response = await post(client, readable_book, selection(CH1_HREF, "\u200b", before=CH1_QUOTE))

    # The Locator did place, so this is a bad request, not a passage the book lacks.
    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.text
    assert await stored_highlights(db_session, readable_book) == []


async def test_surrounding_whitespace_is_not_part_of_what_was_selected(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book
) -> None:
    body = await created(client, readable_book, selection(CH1_HREF, f"\n  {CH1_QUOTE}  \n"))

    assert body["text"] == CH1_QUOTE
    # The same passage selected tidily is the same highlight, not a second row.
    assert (await post(client, readable_book)).status_code == status.HTTP_200_OK
    assert len(await stored_highlights(db_session, readable_book)) == 1


async def test_a_book_whose_file_cannot_be_read_is_answered_apart_from_a_bad_selection(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Corrupt")
    await store_epub(db_session, book, storage_dir, b"not an archive at all", "corrupt.epub")

    response = await post(client, book)

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE, response.text
    assert await stored_highlights(db_session, book) == []


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    theirs = await another_users_book(db_session)
    await store_epub(db_session, theirs, storage_dir, fixture_bytes("minimal"), "theirs.epub")

    response = await post(client, theirs)

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert await stored_highlights(db_session, theirs) == []
