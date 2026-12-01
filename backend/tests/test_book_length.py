"""The Character Offsets a book's chapters start at, and the book's length.

An upload measures them from the EPUB's rendered text; nothing after the upload
changes them. ``minimal.epub`` holds chapter one's 182 characters and chapter
two's 90.
"""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.epub_builders import NAV_ITEM, build_epub, container_xml, nav_document
from tests.test_locator_ingest import reading_session, sync_sessions, upload_epub

MEASURED = (272, {"Chapter One": 0, "Chapter Two": 182})


@pytest.fixture
async def book_id(plugin_client: AsyncClient, storage_dir: Path) -> int:
    return await upload_epub(plugin_client)


def two_chapter_epub(first_body: str, second_body: str) -> bytes:
    def chapter(body: str) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>'
        )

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
            "one.xhtml": chapter(first_body),
            "two.xhtml": chapter(second_body),
        },
        # ebooklib only finds a package document whose rootfile states its media type.
        container=container_xml(
            '<rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>'
        ),
    )


async def measurements(
    db_session: AsyncSession, book_id: int
) -> tuple[int | None, dict[str, int | None]]:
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
    assert await measurements(db_session, book_id) == MEASURED


async def test_an_upload_counts_the_text_as_rendered(
    plugin_client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    # "Call me Ishmael." is 16 characters: the run between words collapses to one
    # space, and the whitespace at either edge of the paragraph counts zero.
    content = two_chapter_epub("<p>\n  Call  me\n  Ishmael.\n</p>", "<p>Some years ago</p>")

    book_id = await upload_epub(plugin_client, content)

    assert await measurements(db_session, book_id) == (30, {"Chapter One": 0, "Chapter Two": 16})


async def test_a_later_sync_leaves_a_measured_book_alone(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    await db_session.execute(update(models.Book).filter_by(id=book_id).values(total_characters=1))
    await db_session.execute(
        update(models.Chapter).filter_by(book_id=book_id).values(start_offset=7)
    )
    await db_session.commit()

    response = await sync_sessions(plugin_client, [reading_session("kobo-1")])

    assert response.status_code == 200, response.text
    assert await measurements(db_session, book_id) == (1, {"Chapter One": 7, "Chapter Two": 7})
