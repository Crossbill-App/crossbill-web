"""Which chapter a highlight pushed from an e-reader is stored under.

The book is ``minimal.epub``, 272 characters long: chapter one's first paragraph
starts at 11, chapter two's heading at 182 and its first paragraph at 193.
"""

from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset, CharacterRange
from tests.conftest import (
    MINIMAL_EPUB_TEXT,
    attach_minimal_epub,
    create_test_book,
    create_test_chapter,
)

EREADER_BOOK_ID = "chaptered-book"
IN_CHAPTER_ONE = "/body/DocFragment[1]/body/div/p[1]/text()"
IN_CHAPTER_TWO = "/body/DocFragment[2]/body/div/p[1]/text()"
CHAPTER_ONE_STARTS_AT = CharacterOffset(11)
CHAPTER_TWO_STARTS_AT = CharacterOffset(182)


def highlight(text: str, paragraph: str, **sent_by_older_plugins: str | int) -> dict[str, Any]:
    return {
        "text": text,
        "start_xpoint": f"{paragraph}.0",
        "end_xpoint": f"{paragraph}.10",
        "datetime": "2024-01-15 14:00:00",
        **sent_by_older_plugins,
    }


@pytest.fixture
async def chapters(
    db_session: AsyncSession, test_user: models.User, storage_dir: Path
) -> dict[str, int]:
    """The ids of a pushed book's two chapters by name; chapter one starts after the
    book's first heading, so the book has text before its first chapter."""
    book = await create_test_book(
        db_session=db_session,
        user_id=test_user.id,
        title="Chaptered",
        ereader_book_id=EREADER_BOOK_ID,
    )
    await attach_minimal_epub(db_session, book, storage_dir)
    rows = [
        await create_test_chapter(
            db_session,
            book,
            "One",
            1,
            offsets=CharacterRange(CHAPTER_ONE_STARTS_AT, CHAPTER_TWO_STARTS_AT),
        ),
        await create_test_chapter(
            db_session,
            book,
            "Two",
            2,
            offsets=CharacterRange(CHAPTER_TWO_STARTS_AT, MINIMAL_EPUB_TEXT.end),
        ),
    ]
    return {row.name: row.id for row in rows}


async def pushed(
    plugin_client: AsyncClient, db_session: AsyncSession, *highlights: dict[str, Any]
) -> dict[str, int | None]:
    """Push the highlights and answer the chapter each was stored under, by its text."""
    response = await plugin_client.post(
        "/api/v1/highlights/push",
        json={"ereader_book_id": EREADER_BOOK_ID, "highlights": list(highlights)},
    )
    assert response.status_code == 200, response.text
    assert response.json()["highlights_created"] == len(highlights)
    rows = await db_session.scalars(select(models.Highlight))
    return {row.text: row.chapter_id for row in rows}


async def test_a_pushed_highlight_is_stored_under_the_chapter_its_xpoint_falls_in(
    plugin_client: AsyncClient, db_session: AsyncSession, chapters: dict[str, int]
) -> None:
    stored = await pushed(
        plugin_client,
        db_session,
        highlight("in one", IN_CHAPTER_ONE),
        highlight("in two", IN_CHAPTER_TWO),
    )

    assert stored == {"in one": chapters["One"], "in two": chapters["Two"]}


async def test_the_web_names_the_chapter_a_pushed_highlight_is_stored_under(
    plugin_client: AsyncClient,
    client: AsyncClient,
    db_session: AsyncSession,
    chapters: dict[str, int],
) -> None:
    await pushed(plugin_client, db_session, highlight("in two", IN_CHAPTER_TWO))
    book_id = await db_session.scalar(select(models.Book.id))

    details = await client.get(f"/api/v1/books/{book_id}")

    [found] = [h for chapter in details.json()["chapters"] for h in chapter["highlights"]]
    assert (found["chapter"], found["chapter_number"]) == ("Two", 2)


async def test_the_chapter_an_older_plugin_names_decides_nothing(
    plugin_client: AsyncClient, db_session: AsyncSession, chapters: dict[str, int]
) -> None:
    stored = await pushed(
        plugin_client,
        db_session,
        highlight("another chapter's number", IN_CHAPTER_TWO, chapter="One", chapter_number=1),
        highlight("no chapter has this number", IN_CHAPTER_TWO, chapter_number=0),
        highlight("a name alone", IN_CHAPTER_TWO, chapter="One"),
    )

    assert set(stored.values()) == {chapters["Two"]}


async def test_a_highlight_before_the_first_chapter_is_stored_under_no_chapter(
    plugin_client: AsyncClient, db_session: AsyncSession, chapters: dict[str, int]
) -> None:
    before_chapter_one = "/body/DocFragment[1]/body/div/h1/text()"

    stored = await pushed(plugin_client, db_session, highlight("the title", before_chapter_one))

    assert stored == {"the title": None}
