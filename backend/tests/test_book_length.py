"""The Character Offsets a book's chapters start at, and the book's length.

An upload measures them from the EPUB's rendered text; nothing after the upload
changes them. ``minimal.epub`` holds chapter one's 182 characters and chapter
two's 90.
"""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.epub_builders import (
    NAV_ITEM,
    UPLOADABLE_CONTAINER,
    build_epub,
    nav_document,
    xhtml_document,
)
from tests.test_locator_ingest import upload_epub


def measured(
    total: int, chapter_one: int, chapter_two: int
) -> tuple[CharacterOffset, dict[str, CharacterOffset]]:
    return CharacterOffset(total), {
        "Chapter One": CharacterOffset(chapter_one),
        "Chapter Two": CharacterOffset(chapter_two),
    }


@pytest.fixture
async def book_id(plugin_client: AsyncClient, storage_dir: Path) -> int:
    return await upload_epub(plugin_client)


def two_chapter_epub(first_body: str, second_body: str) -> bytes:
    return build_epub(
        NAV_ITEM
        + '<item id="one" href="one.xhtml" media-type="application/xhtml+xml"/>'
        + '<item id="two" href="two.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="one"/><itemref idref="two"/>',
        documents={
            "nav.xhtml": nav_document(
                '<li><a href="one.xhtml">Chapter One</a></li>'
                '<li><a href="two.xhtml">Chapter Two</a></li>'
            ),
            "one.xhtml": xhtml_document(first_body),
            "two.xhtml": xhtml_document(second_body),
        },
        container=UPLOADABLE_CONTAINER,
    )


async def measurements(
    db_session: AsyncSession, book_id: int
) -> tuple[CharacterOffset | None, dict[str, CharacterOffset | None]]:
    book = await db_session.scalar(
        select(models.Book).filter_by(id=book_id).execution_options(populate_existing=True)
    )
    assert book is not None
    chapters = await db_session.scalars(
        select(models.Chapter).filter_by(book_id=book_id).execution_options(populate_existing=True)
    )
    return book.total_characters, {chapter.name: chapter.start_offset for chapter in chapters}


async def test_an_uploaded_epub_measures_the_book_and_its_chapters(
    db_session: AsyncSession, book_id: int
) -> None:
    assert await measurements(db_session, book_id) == measured(272, 0, 182)


async def test_an_upload_counts_the_text_as_rendered(
    plugin_client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    # "Call me Ishmael." is 16 characters: the run between words collapses to one
    # space, and the whitespace at either edge of the paragraph counts zero.
    content = two_chapter_epub("<p>\n  Call  me\n  Ishmael.\n</p>", "<p>Some years ago</p>")

    book_id = await upload_epub(plugin_client, content)

    assert await measurements(db_session, book_id) == measured(30, 0, 16)
