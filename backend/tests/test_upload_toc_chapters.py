"""The chapters an uploaded EPUB's table of contents becomes, and where each starts."""

from pathlib import Path

from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.epub_builders import (
    NAV_ITEM,
    UPLOADABLE_CONTAINER,
    build_epub,
    nav_document,
    xhtml_document,
)

# Part one counts 21 characters and part two 27, so part two starts at offset 21.
PART_ONE = '<h1>Part I</h1><p>aaaa</p><h2 id="s1">Summary</h2><p>bbbb</p>'
PART_TWO = '<h1>Part II</h1><p>cccc</p><h2 id="s2">Summary</h2><p>dd</p><p id="end">The end</p>'
TOC = (
    '<li><a href="part1.xhtml">Part I</a><ol>'
    '<li><a href="part1.xhtml#s1">Summary</a></li>'
    '<li><a href="part1.xhtml#gone">Lost anchor</a></li>'
    "</ol></li>"
    "<li><span>Appendix</span><ol>"
    '<li><a href="loose.xhtml">Loose</a></li>'
    "</ol></li>"
    '<li><a href="part2.xhtml">Part II</a><ol>'
    '<li><a href="part2.xhtml#s2">Summary</a></li>'
    "</ol></li>"
    '<li><span> </span><ol><li><a href="part2.xhtml#end">Epilogue</a></li></ol></li>'
)
FIRST, SECOND = "/body/DocFragment[1]/body", "/body/DocFragment[2]/body"


def epub_with_toc(toc: str = TOC) -> bytes:
    return build_epub(
        NAV_ITEM + '<item id="p1" href="part1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="p2" href="part2.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="loose" href="loose.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="p1"/><itemref idref="p2"/>',
        container=UPLOADABLE_CONTAINER,
        documents={
            "nav.xhtml": nav_document(toc),
            "part1.xhtml": xhtml_document(PART_ONE),
            "part2.xhtml": xhtml_document(PART_TWO),
            "loose.xhtml": xhtml_document("<p>Not in the reading order</p>"),
        },
    )


async def uploaded_book_id(client: AsyncClient, content: bytes) -> int:
    response = await client.post(
        "/api/v1/books/", files={"epub": ("book.epub", content, "application/epub+zip")}
    )
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


async def test_each_titled_entry_becomes_a_chapter_under_the_entry_above_it(
    client: AsyncClient, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, epub_with_toc())

    details = await client.get(f"/api/v1/books/{book_id}")
    chapters = details.json()["chapters"]
    names = {chapter["id"]: chapter["name"] for chapter in chapters}
    assert [
        (chapter["chapter_number"], chapter["name"], names.get(chapter["parent_id"]))
        for chapter in chapters
    ] == [
        (1, "Part I", None),
        (2, "Summary", "Part I"),
        (3, "Lost anchor", "Part I"),
        (4, "Appendix", None),
        (5, "Loose", "Appendix"),
        (6, "Part II", None),
        (7, "Summary", "Part II"),
        (8, "Epilogue", None),
    ]
    assert [chapter["start_offset"] for chapter in chapters] == [0, 10, 0, None, None, 21, 32, 41]


async def test_a_chapter_is_placed_where_its_entry_links_and_ends_where_the_next_starts(
    client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, epub_with_toc())

    rows = await db_session.execute(
        select(models.Chapter).filter_by(book_id=book_id).order_by(models.Chapter.chapter_number)
    )
    assert [
        (
            row.name,
            row.start_xpoint,
            row.end_xpoint,
            row.start_offset and row.start_offset.value,
            row.end_offset and row.end_offset.value,
        )
        for row in rows.scalars()
    ] == [
        ("Part I", FIRST, f"{FIRST}/h2", 0, 0),
        ("Summary", f"{FIRST}/h2", FIRST, 10, 21),
        ("Lost anchor", FIRST, SECOND, 0, 10),
        ("Appendix", None, SECOND, None, None),
        ("Loose", None, SECOND, None, None),
        ("Part II", SECOND, f"{SECOND}/h2", 21, 32),
        ("Summary", f"{SECOND}/h2", f"{SECOND}/p[3]", 32, 41),
        ("Epilogue", f"{SECOND}/p[3]", None, 41, 48),
    ]


async def test_a_book_without_a_table_of_contents_has_no_chapters(
    client: AsyncClient, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, epub_with_toc(toc=""))

    details = await client.get(f"/api/v1/books/{book_id}")
    assert details.json()["chapters"] == []
