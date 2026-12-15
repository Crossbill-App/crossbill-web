"""Tests for the ereader highlight pull endpoint."""

from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.models import Book, User
from tests.conftest import (
    MINIMAL_EPUB_TEXT,
    attach_minimal_epub,
    create_test_book,
    create_test_chapter,
    create_test_highlight,
)


async def _push(
    plugin_client: AsyncClient,
    ereader_book_id: str,
    highlights: list[dict[str, Any]],
    device_id: str | None = None,
) -> None:
    payload: dict[str, Any] = {"ereader_book_id": ereader_book_id, "highlights": highlights}
    if device_id is not None:
        payload["device_id"] = device_id
    response = await plugin_client.post("/api/v1/highlights/push", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["highlights_created"] == len(highlights)


@pytest.fixture
async def ereader_book(db_session: AsyncSession, test_user: User, storage_dir: Path) -> Book:
    """A book identified by its E-reader Book ID."""
    book = await create_test_book(
        db_session=db_session,
        user_id=test_user.id,
        title="Pullable Book",
        ereader_book_id="client-pull",
    )
    return await attach_minimal_epub(db_session, book, storage_dir)


async def test_returns_pushed_highlights_with_device_fields(
    plugin_client: AsyncClient, ereader_book: Book
) -> None:
    await _push(
        plugin_client,
        "client-pull",
        [
            {
                "text": "Edited on the device",
                "datetime": "2024-01-15 14:30:22",
                "ereader_updated_at": "2024-01-16 09:05:00",
                "start_xpoint": "/body/DocFragment[1]/body/div[1]/p[4]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div[1]/p[4]/text()[1].42",
                "color": "yellow",
                "drawing_style": "lighten",
                "highlight_note": "Come back to this",
            },
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Never edited",
                "datetime": "2024-01-15 15:00:00",
            },
        ],
        device_id="Kobo Clara",
    )

    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")

    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["text"] for i in items] == ["Never edited", "Edited on the device"]

    unedited, edited = items
    assert set(edited) == {
        "id",
        "text",
        "start_xpoint",
        "end_xpoint",
        "datetime",
        "ereader_updated_at",
        "chapter_number",
        "chapter_name",
        "color",
        "drawing_style",
        "highlight_note",
        "origin_device_id",
    }
    # The device's own spelling, which is how it recognises the highlight as its own
    assert edited["start_xpoint"] == "/body/DocFragment[1]/body/div[1]/p[4]/text().0"
    assert edited["end_xpoint"] == "/body/DocFragment[1]/body/div[1]/p[4]/text()[1].42"
    assert edited["datetime"] == "2024-01-15 14:30:22"
    assert edited["ereader_updated_at"] == "2024-01-16 09:05:00"
    assert edited["highlight_note"] == "Come back to this"
    assert edited["color"] == "yellow"
    assert edited["drawing_style"] == "lighten"
    assert edited["origin_device_id"] == "Kobo Clara"

    assert unedited["start_xpoint"] == "/body/DocFragment[1]/body/div/p[1]/text().0"
    assert unedited["highlight_note"] is None
    # Never edited on the device, so it has no edit time of its own.
    assert unedited["ereader_updated_at"] is None
    # Pushed without a colour or a drawing style, so it took the defaults.
    assert (unedited["color"], unedited["drawing_style"]) == ("gray", "lighten")


async def test_a_colour_koreader_does_not_know_comes_back_as_it_was_sent(
    plugin_client: AsyncClient, ereader_book: Book
) -> None:
    await _push(
        plugin_client,
        "client-pull",
        [
            {
                "text": "Marked by a newer KOReader",
                "datetime": "2024-01-15 14:30:22",
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "color": "fuchsia",
                "drawing_style": "sparkles",
            }
        ],
    )

    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")

    (item,) = response.json()["items"]
    assert (item["color"], item["drawing_style"]) == ("fuchsia", "sparkles")


async def test_a_web_edit_keeps_the_xpoints_the_device_sent(
    plugin_client: AsyncClient, client: AsyncClient, ereader_book: Book
) -> None:
    """Changing the Colour on the web saves the whole row, xpoints included, as the device spelt them.

    KOReader writes ``text()[1]`` and a ``.0`` offset that name the same place as
    ``text()`` and no offset at all. A rewritten spelling reads to the device as a
    highlight it has never held, so it reported its own highlights as pulled.
    """
    start = "/body/DocFragment[1]/body/div/p[4]/text()[1].0"
    end = "/body/DocFragment[1]/body/div/p[4]/text()[1].45"
    await _push(
        plugin_client,
        "client-pull",
        [
            {
                "text": "Made on the device",
                "datetime": "2024-01-15 14:30:22",
                "start_xpoint": start,
                "end_xpoint": end,
                "color": "yellow",
                "drawing_style": "lighten",
            }
        ],
    )
    pulled = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")
    (item,) = pulled.json()["items"]

    changed = await client.patch(
        f"/api/v1/books/{ereader_book.id}/highlights/{item['id']}/color",
        json={"color": "red", "drawing_style": "lighten"},
    )
    assert changed.status_code == 200, changed.text

    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")
    (item,) = response.json()["items"]
    assert (item["color"], item["drawing_style"]) == ("red", "lighten")
    assert (item["start_xpoint"], item["end_xpoint"]) == (start, end)


async def test_unknown_ereader_book_id_returns_404(plugin_client: AsyncClient) -> None:
    response = await plugin_client.get("/api/v1/ereader/books/does-not-exist/highlights")

    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


async def test_another_users_book_with_the_same_ereader_book_id_is_invisible(
    plugin_client: AsyncClient, db_session: AsyncSession, ereader_book: Book
) -> None:
    """Two devices can share an E-reader Book ID; the highlights must not cross users."""
    other_user = User(email="other-pull@test.com")
    db_session.add(other_user)
    await db_session.commit()
    await db_session.refresh(other_user)
    other_book = await create_test_book(
        db_session=db_session,
        user_id=other_user.id,
        title="Their Copy",
        ereader_book_id="client-pull",
    )
    await _push(
        plugin_client,
        "client-pull",
        [
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Mine",
                "datetime": "2024-01-15 14:00:00",
            }
        ],
    )

    await create_test_highlight(
        db_session=db_session,
        book=other_book,
        user_id=other_user.id,
        text="Theirs",
        datetime_str="2024-01-15 14:00:00",
    )

    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")

    assert response.status_code == 200
    assert [i["text"] for i in response.json()["items"]] == ["Mine"]


async def test_an_ereader_book_id_only_another_user_owns_is_a_404(
    plugin_client: AsyncClient, db_session: AsyncSession
) -> None:
    other_user = User(email="stranger-pull@test.com")
    db_session.add(other_user)
    await db_session.commit()
    await db_session.refresh(other_user)
    other_book = await create_test_book(
        db_session=db_session,
        user_id=other_user.id,
        title="Not Mine",
        ereader_book_id="client-theirs",
    )
    await create_test_highlight(
        db_session=db_session,
        book=other_book,
        user_id=other_user.id,
        text="Theirs",
        datetime_str="2024-01-15 14:00:00",
    )

    response = await plugin_client.get("/api/v1/ereader/books/client-theirs/highlights")

    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


async def test_chapter_fields_come_from_the_books_chapters(
    plugin_client: AsyncClient, db_session: AsyncSession, ereader_book: Book
) -> None:
    after_the_books_title = CharacterRange(CharacterOffset(11), MINIMAL_EPUB_TEXT.end)
    await create_test_chapter(
        db_session, ereader_book, "The Opening", chapter_number=1, offsets=after_the_books_title
    )
    await _push(
        plugin_client,
        "client-pull",
        [
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "In a chapter",
                "datetime": "2024-01-15 14:00:00",
            },
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/h1/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/h1/text().10",
                "text": "Chapterless",
                "datetime": "2024-01-15 14:01:00",
            },
        ],
    )

    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")

    assert response.status_code == 200
    chapterless, in_chapter = response.json()["items"]
    assert in_chapter["chapter_number"] == 1
    assert in_chapter["chapter_name"] == "The Opening"
    assert chapterless["chapter_number"] is None
    assert chapterless["chapter_name"] is None


async def test_book_without_highlights_returns_empty_list(
    plugin_client: AsyncClient, ereader_book: Book
) -> None:
    response = await plugin_client.get("/api/v1/ereader/books/client-pull/highlights")

    assert response.status_code == 200
    assert response.json()["items"] == []
