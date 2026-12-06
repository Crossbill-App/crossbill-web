"""The chapters an uploaded EPUB's table of contents becomes, and where each starts."""

from collections.abc import Sequence
from pathlib import Path

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.conftest import stored_files
from tests.epub_builders import (
    NAV_ITEM,
    UPLOADABLE_CONTAINER,
    build_epub,
    nav_document,
    xhtml_document,
)

# Part one counts 21 characters and part two 27, so part two starts at offset 21.
PART_ONE = '<h1>Part I</h1><p>aaaa</p><h2 id="s1">Summary</h2><p>bbbb</p>'
PART_TWO = (
    '<h1 id="t2">Part II</h1><p>cccc</p><h2 id="s2">Summary</h2><p>dd</p><p id="end">The end</p>'
)
LOOSE = '<li><a href="loose.xhtml">Loose</a></li>'
TOC = (
    '<li><a href="part1.xhtml">Part I</a><ol>'
    '<li><a href="part1.xhtml#s1">Summary</a></li>'
    '<li><a href="part1.xhtml#gone">Lost anchor</a></li>'
    "</ol></li>"
    f"<li><span>Appendix</span><ol>{LOOSE}</ol></li>"
    "<li><span>Second half</span><ol>"
    f"{LOOSE}"
    '<li><a href="part2.xhtml">Part II</a><ol>'
    '<li><a href="part2.xhtml#t2">Opening</a></li>'
    '<li><a href="part2.xhtml#s2">Summary</a></li>'
    "</ol></li>"
    '<li><a href="part2.xhtml#end">Coda</a></li>'
    "</ol></li>"
    '<li><a href="missing.xhtml">Missing</a><ol>'
    '<li><span> </span><ol><li><a href="part2.xhtml#end">Epilogue</a></li></ol></li>'
    "</ol></li>"
)
FIRST, SECOND = "/body/DocFragment[1]/body", "/body/DocFragment[2]/body"

# Each entry links to its own 10-character paragraph, so entry n starts at 10 * (n - 1).
DESIGNING = (
    ("designing", "Designing", None),
    ("rooms", "Rooms", "designing"),
    ("rooms-try", "Try this . . .", "designing"),
    ("rooms-or", "Or this . . .", "designing"),
    ("rooms-tips", "Tips on designing rooms", "rooms-or"),
    ("doors", "Doors", "designing"),
    ("doors-try", "Try this . . .", "designing"),
    ("doors-or", "Or this . . .", "designing"),
    ("doors-tips", "Tips on designing doors", "doors-or"),
    ("windows", "Windows", "designing"),
    ("windows-try", "Try this . . .", "designing"),
)


def epub_with_toc(toc: str | None = TOC) -> bytes:
    """The two-part book with ``toc`` as its nav list, or with no nav document at all."""
    return build_epub(
        (NAV_ITEM if toc is not None else "")
        + '<item id="p1" href="part1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="p2" href="part2.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="loose" href="loose.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="p1"/><itemref idref="p2"/>',
        container=UPLOADABLE_CONTAINER,
        documents={
            **({"nav.xhtml": nav_document(toc)} if toc is not None else {}),
            "part1.xhtml": xhtml_document(PART_ONE),
            "part2.xhtml": xhtml_document(PART_TWO),
            "loose.xhtml": xhtml_document("<p>Not in the reading order</p>"),
        },
    )


def designing_epub() -> bytes:
    """A one-document book whose table of contents is ``DESIGNING``, nested by parent."""
    return build_epub(
        NAV_ITEM + '<item id="d" href="d.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="d"/>',
        container=UPLOADABLE_CONTAINER,
        documents={
            "nav.xhtml": nav_document(designing_entries(None)),
            "d.xhtml": xhtml_document(
                "".join(f'<p id="{anchor}">0123456789</p>' for anchor, _, _ in DESIGNING)
            ),
        },
    )


def designing_entries(parent: str | None) -> str:
    """The nav list items of the ``DESIGNING`` entries under ``parent``."""
    return "".join(
        f'<li><a href="d.xhtml#{anchor}">{title}</a>'
        + (f"<ol>{children}</ol>" if (children := designing_entries(anchor)) else "")
        + "</li>"
        for anchor, title, under in DESIGNING
        if under == parent
    )


async def upload(client: AsyncClient, content: bytes) -> Response:
    return await client.post(
        "/api/v1/books/", files={"epub": ("book.epub", content, "application/epub+zip")}
    )


async def uploaded_book_id(client: AsyncClient, content: bytes) -> int:
    response = await upload(client, content)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


async def stored_chapters(db_session: AsyncSession, book_id: int) -> Sequence[models.Chapter]:
    rows = await db_session.execute(
        select(models.Chapter).filter_by(book_id=book_id).order_by(models.Chapter.chapter_number)
    )
    return rows.scalars().all()


async def test_each_entry_with_a_title_and_a_place_becomes_a_chapter(
    client: AsyncClient, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, epub_with_toc())

    details = await client.get(f"/api/v1/books/{book_id}")
    chapters = details.json()["chapters"]
    names = {chapter["id"]: chapter["name"] for chapter in chapters}
    # "Appendix" heads nothing the book can place, "Loose" and "Missing" link outside
    # the reading order and one heading has no title: none of them is a chapter, and
    # "Epilogue" hangs off no chapter because none of those above it is one.
    assert [
        (chapter["chapter_number"], chapter["name"], names.get(chapter["parent_id"]))
        for chapter in chapters
    ] == [
        (1, "Part I", None),
        (2, "Summary", "Part I"),
        (3, "Lost anchor", "Part I"),
        (4, "Second half", None),
        (5, "Part II", "Second half"),
        (6, "Opening", "Part II"),
        (7, "Summary", "Part II"),
        (8, "Coda", "Second half"),
        (9, "Epilogue", None),
    ]
    assert [chapter["start_offset"] for chapter in chapters] == [0, 10, 0, 21, 21, 21, 32, 41, 41]


async def test_a_chapter_is_placed_where_its_entry_links_and_ends_where_its_text_ends(
    client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, epub_with_toc())

    rows = await stored_chapters(db_session, book_id)
    # A fragment the document lacks leads to the document's start, and a heading
    # without a link starts where the first chapter under it does. The end xpoint is
    # the start of the chapter at the end offset, which need not be the next entry:
    # "Lost anchor" ends where the "Summary" before it starts. Of the three chapters
    # that start part two, the first in reading order lends its xpoint.
    assert [
        (
            row.name,
            row.start_xpoint,
            row.end_xpoint,
            row.start_offset and row.start_offset.value,
            row.end_offset and row.end_offset.value,
        )
        for row in rows
    ] == [
        ("Part I", FIRST, FIRST, 0, 0),
        ("Summary", f"{FIRST}/h2", SECOND, 10, 21),
        ("Lost anchor", FIRST, f"{FIRST}/h2", 0, 10),
        ("Second half", SECOND, SECOND, 21, 21),
        ("Part II", SECOND, SECOND, 21, 21),
        ("Opening", f"{SECOND}/h1", f"{SECOND}/h2", 21, 32),
        ("Summary", f"{SECOND}/h2", f"{SECOND}/p[3]", 32, 41),
        ("Coda", f"{SECOND}/p[3]", f"{SECOND}/p[3]", 41, 41),
        ("Epilogue", f"{SECOND}/p[3]", None, 41, 48),
    ]


async def test_entries_repeating_a_name_under_one_parent_each_become_a_chapter(
    client: AsyncClient, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, designing_epub())

    chapters = (await client.get(f"/api/v1/books/{book_id}")).json()["chapters"]

    assert [(chapter["chapter_number"], chapter["name"]) for chapter in chapters] == [
        (number, title) for number, (_, title, _) in enumerate(DESIGNING, start=1)
    ]
    assert [chapter["start_offset"] for chapter in chapters] == list(range(0, 110, 10))


async def test_a_chapter_under_a_repeated_name_hangs_off_its_own_parent(
    client: AsyncClient, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, designing_epub())

    chapters = (await client.get(f"/api/v1/books/{book_id}")).json()["chapters"]

    number_of = {chapter["id"]: chapter["chapter_number"] for chapter in chapters}
    anchors = [anchor for anchor, _, _ in DESIGNING]
    assert [(chapter["name"], number_of.get(chapter["parent_id"])) for chapter in chapters] == [
        (title, anchors.index(under) + 1 if under else None) for _, title, under in DESIGNING
    ]


async def test_a_chapter_ends_where_the_next_entry_starts_though_its_name_repeats(
    client: AsyncClient, db_session: AsyncSession, storage_dir: Path
) -> None:
    book_id = await uploaded_book_id(client, designing_epub())

    rows = await stored_chapters(db_session, book_id)

    paragraph = "/body/DocFragment/body/p[{}]".format
    assert [
        (row.name, row.start_xpoint, row.end_xpoint, row.start_offset.value, row.end_offset.value)
        for row in rows
    ] == [
        (title, paragraph(n), paragraph(n + 1) if n < len(DESIGNING) else None, 10 * n - 10, 10 * n)
        for n, (_, title, _) in enumerate(DESIGNING, start=1)
    ]


@pytest.mark.parametrize(
    "toc",
    [
        pytest.param(None, id="no table of contents"),
        pytest.param("", id="a table of contents without entries"),
        pytest.param(LOOSE, id="no entry the book can place"),
    ],
)
async def test_an_epub_whose_table_of_contents_gives_no_chapter_is_refused(
    client: AsyncClient, storage_dir: Path, toc: str | None
) -> None:
    response = await upload(client, epub_with_toc(toc))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert (await client.get("/api/v1/books/")).json()["total"] == 0
    assert stored_files(storage_dir) == []
