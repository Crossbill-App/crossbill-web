"""A book whose stored EPUB is missing or unreadable answers 503 on every endpoint that opens it.

The book is ``minimal.epub``, uploaded by the e-reader, with a highlight and a Reading Session
pushed while its EPUB was whole, so each endpoint reaches the point of opening the EPUB before it fails.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from tests.test_locator_ingest import (
    CH1_P4,
    CH1_P4_END,
    NOT_WELL_FORMED_EPUB,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    highlight,
    push_ereader_highlights,
    push_ereader_sessions,
    reading_session,
    stored,
)
from tests.test_readium_reading_position import CH1_HREF, CH1_QUOTE, locator

LOCATOR = locator(CH1_HREF, quote=CH1_QUOTE)


@dataclass(frozen=True)
class PushedBook:
    client: AsyncClient
    plugin_client: AsyncClient
    book_id: int
    highlight_id: int
    chapter_id: int
    epub: Path


type Request = Callable[[PushedBook], Awaitable[Response]]


BREAKAGES: dict[str, Callable[[Path], object]] = {
    "missing": Path.unlink,
    "unreadable": lambda path: path.write_bytes(NOT_WELL_FORMED_EPUB),
}

TEXT_REQUESTS: dict[str, Request] = {
    "highlight push": lambda book: push_ereader_highlights(
        book.plugin_client, [highlight("Another passage", CH1_P4, CH1_P4_END)]
    ),
    "reading session push": lambda book: push_ereader_sessions(
        book.plugin_client, [reading_session("kobo-2")]
    ),
    "highlight create": lambda book: book.client.post(
        f"/api/v1/books/{book.book_id}/highlights",
        json={"locator": LOCATOR, "datetime": "2026-07-14T18:30:00+03:00"},
    ),
    "reading position write": lambda book: book.client.put(
        f"/api/v1/readium/books/{book.book_id}/reading-position",
        json={"locator": LOCATOR, "page_views": [], "recorded_at": "2026-05-01T12:00:00Z"},
    ),
    "highlight locators": lambda book: book.client.get(
        f"/api/v1/books/{book.book_id}/highlight-locators"
    ),
    "highlight locator": lambda book: book.client.get(
        f"/api/v1/highlights/{book.highlight_id}/locator"
    ),
    "resume position": lambda book: book.client.get(
        f"/api/v1/readium/books/{book.book_id}/reading-position"
    ),
    "chapter content": lambda book: book.client.get(f"/api/v1/chapters/{book.chapter_id}/content"),
}

# These parse the package document rather than the book's text, so only a lost EPUB
# fails them.
PUBLICATION_REQUESTS: dict[str, Request] = {
    "manifest": lambda book: book.client.get(f"/api/v1/readium/books/{book.book_id}/manifest.json"),
    "positions": lambda book: book.client.get(
        f"/api/v1/readium/books/{book.book_id}/positions.json"
    ),
}


@pytest.fixture
async def pushed_book(
    client: AsyncClient,
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    uploaded_book_id: int,
    storage_dir: Path,
) -> PushedBook:
    pushed = await push_ereader_highlights(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )
    assert pushed.status_code == status.HTTP_200_OK, pushed.text
    sessions = await push_ereader_sessions(plugin_client, [reading_session("kobo-1")])
    assert sessions.status_code == status.HTTP_200_OK, sessions.text
    highlight_id = (await stored(db_session, PLACEABLE_TEXT)).id
    chapter_id = await db_session.scalar(
        select(models.Chapter.id).filter_by(book_id=uploaded_book_id, chapter_number=1)
    )
    book = await db_session.get_one(models.Book, uploaded_book_id)
    assert chapter_id is not None
    assert book.ebook_file is not None
    return PushedBook(
        client,
        plugin_client,
        uploaded_book_id,
        highlight_id,
        chapter_id,
        storage_dir / book.ebook_file,
    )


def assert_unavailable(response: Response) -> None:
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE, response.text
    assert response.json()["error"] == "service_unavailable"


@pytest.mark.parametrize("breakage", BREAKAGES.values(), ids=BREAKAGES.keys())
@pytest.mark.parametrize("send", TEXT_REQUESTS.values(), ids=TEXT_REQUESTS.keys())
async def test_reading_the_text_of_a_book_whose_stored_epub_is_missing_or_unreadable_answers_503(
    pushed_book: PushedBook, breakage: Callable[[Path], object], send: Request
) -> None:
    breakage(pushed_book.epub)

    assert_unavailable(await send(pushed_book))


@pytest.mark.parametrize("send", PUBLICATION_REQUESTS.values(), ids=PUBLICATION_REQUESTS.keys())
async def test_reading_the_publication_of_a_book_whose_stored_epub_is_missing_answers_503(
    pushed_book: PushedBook, send: Request
) -> None:
    pushed_book.epub.unlink()

    assert_unavailable(await send(pushed_book))


async def test_a_file_of_a_book_whose_stored_epub_is_missing_answers_503(
    pushed_book: PushedBook,
) -> None:
    manifest = await pushed_book.client.get(
        f"/api/v1/readium/books/{pushed_book.book_id}/manifest.json"
    )
    assert manifest.status_code == status.HTTP_200_OK, manifest.text
    pushed_book.epub.unlink()

    assert_unavailable(
        await pushed_book.client.get(
            f"/api/v1/readium/books/{pushed_book.book_id}/resources/OEBPS/chapter1.xhtml"
        )
    )
