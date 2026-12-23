"""Tests for highlights API endpoints."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from tests.conftest import (
    MINIMAL_EPUB_TEXT,
    CreateBookFunc,
    attach_minimal_epub,
    create_test_book,
    create_test_chapter,
    create_test_highlight,
    device_datetime,
    plant_highlight,
)


async def repush_edited_highlight(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    create_book: CreateBookFunc,
    ereader_book_id: str,
    first: dict[str, Any],
    edited: dict[str, Any],
) -> models.Highlight:
    """Push a highlight, then push it again as a device has since edited it.

    Returns the stored row; the second Push sends a Duplicate of it.
    """
    await create_book({"ereader_book_id": ereader_book_id, "title": ereader_book_id})

    created = await plugin_client.post(
        "/api/v1/highlights/push",
        json={"ereader_book_id": ereader_book_id, "highlights": [first]},
    )
    assert created.json()["highlights_created"] == 1

    repushed = await plugin_client.post(
        "/api/v1/highlights/push",
        json={"ereader_book_id": ereader_book_id, "highlights": [edited]},
    )
    assert repushed.json()["highlights_created"] == 0
    assert repushed.json()["highlights_duplicate"] == 1

    result = await db_session.execute(select(models.Highlight).filter_by(text=first["text"]))
    return result.scalar_one()


async def push_then_delete_highlight(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    ereader_book_id: str,
    book_id: int,
    highlight: dict[str, Any],
) -> None:
    """Push one highlight and delete it again, as a reader would."""
    pushed = await plugin_client.post(
        "/api/v1/highlights/push",
        json={"ereader_book_id": ereader_book_id, "highlights": [highlight]},
    )
    assert pushed.json()["highlights_created"] == 1

    result = await db_session.execute(select(models.Highlight).filter_by(text=highlight["text"]))
    deletion = await plugin_client.request(
        "DELETE",
        f"/api/v1/books/{book_id}/highlight",
        json={"highlight_ids": [result.scalar_one().id]},
    )
    assert deletion.json()["deleted_count"] == 1


class TestHighlightsPush:
    """Test suite for the highlights Push endpoint."""

    async def test_push_highlights_success(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Test a successful Push of highlights."""
        book = await create_book(
            {
                "ereader_book_id": "test-client-book-id",
                "title": "Test Book",
                "authors": "Test Author",
                "isbn": "1234567890",
            }
        )

        # Push highlights
        payload = {
            "ereader_book_id": "test-client-book-id",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Test highlight 1",
                    "datetime": "2024-01-15 14:30:22",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Test highlight 2",
                    "datetime": "2024-01-15 15:00:00",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "highlights_created": 2,
            "highlights_duplicate": 0,
            "highlights_withheld": 0,
            "highlights_refused": 0,
        }

        # Verify highlights were created
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        highlights = result.scalars().all()
        assert len(highlights) == 2

        # A Push creates no chapters
        result = await db_session.execute(select(models.Chapter).filter_by(book_id=book.id))
        chapters = result.scalars().all()
        assert len(chapters) == 0

        # The book has no chapter to hold them
        for highlight in highlights:
            assert highlight.chapter_id is None

    async def test_push_highlights_with_xpoints(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Test pushing highlights with start_xpoint and end_xpoint fields."""
        book = await create_book(
            {
                "ereader_book_id": "test-client-book-xpoints",
                "title": "Test Book With Xpoints",
                "authors": "Test Author",
            }
        )

        # Push highlights
        payload = {
            "ereader_book_id": "test-client-book-xpoints",
            "highlights": [
                {
                    "text": "Highlight with xpoints",
                    "start_xpoint": "/body/div[1]/p[4]/text()[1].0",
                    "end_xpoint": "/body/div[1]/p[4]/text()[1].42",
                    "datetime": "2024-01-15 14:30:22",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.json()["highlights_created"] == 1
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        stored = result.scalar_one()
        # Stored as the device spelt them
        assert stored.start_xpoint == "/body/div[1]/p[4]/text()[1].0"
        assert stored.end_xpoint == "/body/div[1]/p[4]/text()[1].42"

    @pytest.mark.parametrize(
        "page",
        [214, "/body/DocFragment[1]/body/div/p[1]/text().0"],
        ids=["page number", "xpoint"],
    )
    async def test_push_ignores_the_page_the_plugin_sends(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
        page: int | str,
    ) -> None:
        """KOReader sends its page number, or the xpoint when it has none."""
        book = await create_book({"ereader_book_id": "client-with-page", "title": "With Page"})

        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "client-with-page",
                "highlights": [
                    {
                        "text": "Highlight with a page",
                        "page": page,
                        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                        "datetime": "2024-01-15 14:30:22",
                    },
                ],
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["highlights_created"] == 1
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        assert result.scalar_one().text == "Highlight with a page"

    @pytest.mark.parametrize(
        "xpoints",
        [
            {},
            {"start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0"},
            {"start_xpoint": "", "end_xpoint": ""},
        ],
        ids=["none", "start only", "empty"],
    )
    async def test_push_without_both_xpoints_is_rejected(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
        xpoints: dict[str, str],
    ) -> None:
        """A highlight is stored only with its place in the book, so the whole Push is refused."""
        book = await create_book(
            {"ereader_book_id": "test-client-book-no-xpoints", "title": "No Xpoints"}
        )
        placed = {
            "text": "Placed",
            "datetime": "2024-01-15 14:30:22",
            "start_xpoint": "/body/DocFragment[1]/body/div/p[2]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[2]/text().6",
        }
        unplaced = {"text": "Unplaced", "datetime": "2024-01-15 15:00:00", **xpoints}

        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-no-xpoints",
                "highlights": [placed, unplaced],
            },
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        assert result.scalars().all() == []

    async def test_push_keeps_device_datetime_and_note(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """The e-reader's own datetime and note are stored, not replaced by server values."""
        await create_book(
            {
                "ereader_book_id": "test-client-book-device-fields",
                "title": "Device Fields Book",
                "authors": "Test Author",
            }
        )

        payload = {
            "ereader_book_id": "test-client-book-device-fields",
            "device_id": "Kobo Clara",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Annotated on the device",
                    "datetime": "2019-06-01 08:15:30",
                    "highlight_note": "Read this again before chapter 3",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "No note here",
                    "datetime": "2019-06-01 08:16:00",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["highlights_created"] == 2

        result = await db_session.execute(
            select(models.Highlight).order_by(models.Highlight.datetime)
        )
        highlights = result.scalars().all()
        assert [h.datetime for h in highlights] == [
            device_datetime("2019-06-01 08:15:30"),
            device_datetime("2019-06-01 08:16:00"),
        ]
        assert highlights[0].highlight_note == "Read this again before chapter 3"
        assert highlights[1].highlight_note is None
        # The device id is per Push, so every highlight in it carries the same one.
        assert [h.origin_device_id for h in highlights] == ["Kobo Clara", "Kobo Clara"]

    async def test_the_web_gets_iso_while_the_device_gets_its_own_format(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        storage_dir: Path,
    ) -> None:
        """One stored instant, rendered for each reader of it.

        The web API serves highlight timestamps in the same ISO shape as every
        other timestamp it sends, so the client needs no bespoke parser. The
        plugin pull keeps KOReader's own format, because the plugin writes what
        it receives straight into a device annotation.
        """
        ereader_book_id = "test-client-book-timestamp-shapes"
        book = await create_test_book(
            db_session=db_session,
            user_id=test_user.id,
            title="Timestamp Shapes",
            ereader_book_id=ereader_book_id,
        )
        await attach_minimal_epub(db_session, book, storage_dir)
        await create_test_chapter(
            db_session=db_session,
            book=book,
            name="Chapter One",
            chapter_number=1,
            offsets=MINIMAL_EPUB_TEXT,
        )

        pushed = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": ereader_book_id,
                "highlights": [
                    {
                        "text": "Read on a device that knows no offset",
                        "datetime": "2019-06-01 08:15:30",
                        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().20",
                    }
                ],
            },
        )
        assert pushed.status_code == status.HTTP_200_OK
        assert pushed.json()["highlights_created"] == 1

        web = await client.get(f"/api/v1/books/{book.id}")
        assert web.status_code == status.HTTP_200_OK
        on_the_web = [h for c in web.json()["chapters"] for h in c["highlights"]]
        assert [h["datetime"] for h in on_the_web] == ["2019-06-01T08:15:30"]

        pull = await plugin_client.get(f"/api/v1/ereader/books/{ereader_book_id}/highlights")
        assert pull.status_code == status.HTTP_200_OK
        assert [item["datetime"] for item in pull.json()["items"]] == ["2019-06-01 08:15:30"]

    async def test_push_without_device_id_stores_none(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Older plugins send no device_id; the highlight simply has no origin."""
        await create_book(
            {
                "ereader_book_id": "test-client-book-no-device",
                "title": "No Device Book",
                "authors": "Test Author",
            }
        )

        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-no-device",
                "highlights": [
                    {
                        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                        "text": "From an unnamed device",
                        "datetime": "2019-06-01 08:15:30",
                    }
                ],
            },
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["highlights_created"] == 1

        result = await db_session.execute(
            select(models.Highlight).filter_by(text="From an unnamed device")
        )
        assert result.scalar_one().origin_device_id is None

    async def test_push_naming_the_web_readers_device_is_refused(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Crossbill reserves that id for highlights made in the browser."""
        await create_book({"ereader_book_id": "test-client-book-web-device", "title": "Web Device"})

        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-web-device",
                "device_id": WEB_READER_DEVICE_ID,
                "highlights": [
                    {
                        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                        "text": "Claims to come from the browser",
                        "datetime": "2019-06-01 08:15:30",
                    }
                ],
            },
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        result = await db_session.execute(select(models.Highlight))
        assert result.scalars().all() == []

    async def test_repush_applies_a_newer_note_edit(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """The highlight itself is still a Duplicate, but a later device edit lands."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Same passage",
            "datetime": "2019-06-01 08:15:30",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-note-rewrite",
            {**highlight, "highlight_note": "first note"},
            {
                **highlight,
                "highlight_note": "edited note",
                "ereader_updated_at": "2019-06-02 09:00:00",
            },
        )

        assert stored.highlight_note == "edited note"
        assert stored.ereader_updated_at == device_datetime("2019-06-02 09:00:00")

    async def test_repush_ignores_an_older_note_edit(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """A device pushing its stale copy must not undo a newer edit from elsewhere."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage edited elsewhere",
            "datetime": "2019-06-01 08:15:30",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-note-stale",
            {
                **highlight,
                "highlight_note": "newer note",
                "ereader_updated_at": "2019-06-05 10:00:00",
            },
            {
                **highlight,
                "highlight_note": "stale note",
                "ereader_updated_at": "2019-06-02 09:00:00",
            },
        )

        assert stored.highlight_note == "newer note"
        assert stored.ereader_updated_at == device_datetime("2019-06-05 10:00:00")

    async def test_first_edit_is_accepted_even_when_older_than_the_stored_datetime(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """A row that never received a device edit has nothing to protect.

        Rows pushed before notes were kept carry a server-side datetime that
        a note written on the device before that Push would never beat.
        """
        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-first-edit",
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Noted before first push",
                "datetime": "2025-11-17 20:21:54",
            },
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Noted before first push",
                "datetime": "2025-11-17 20:21:54",
                "highlight_note": "written in June",
                "ereader_updated_at": "2025-06-01 09:00:00",
            },
        )

        assert stored.highlight_note == "written in June"
        assert stored.ereader_updated_at == device_datetime("2025-06-01 09:00:00")

    async def test_repush_with_the_same_edit_time_keeps_the_stored_note(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Equal timestamps are not newer, so the server's copy stands."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage edited at the same second",
            "datetime": "2019-06-01 08:15:30",
            "ereader_updated_at": "2019-06-05 10:00:00",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-note-tie",
            {**highlight, "highlight_note": "note on the server"},
            {**highlight, "highlight_note": "note from the device"},
        )

        assert stored.highlight_note == "note on the server"

    async def test_repush_without_an_edit_time_compares_creation_datetimes(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """A highlight never edited on the device carries only its creation time."""
        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-note-no-edit-time",
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Passage from an older sidecar",
                "datetime": "2019-06-01 08:15:30",
                "highlight_note": "first note",
            },
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Passage from an older sidecar",
                "datetime": "2019-06-02 08:15:30",
                "highlight_note": "note from the newer copy",
            },
        )

        assert stored.highlight_note == "note from the newer copy"
        assert stored.ereader_updated_at == device_datetime("2019-06-02 08:15:30")

    async def test_repush_applies_a_newer_style_change(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Changing the Colour of a highlight on the device redraws the stored one."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage in a new colour",
            "datetime": "2019-06-01 08:15:30",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-style-change",
            {**highlight, "color": "yellow", "drawing_style": "lighten"},
            {
                **highlight,
                "color": "red",
                "drawing_style": "underscore",
                "ereader_updated_at": "2019-06-02 09:00:00",
            },
        )

        assert (stored.color, stored.drawing_style) == ("red", "underscore")

    async def test_a_newer_edit_that_names_no_colour_keeps_the_stored_one(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """An edit from a device that sends no colour or drawing style leaves both as stored."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage annotated later",
            "datetime": "2019-06-01 08:15:30",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-colourless-edit",
            {**highlight, "color": "yellow", "drawing_style": "underscore"},
            {
                **highlight,
                "highlight_note": "added later",
                "ereader_updated_at": "2019-06-02 09:00:00",
            },
        )

        assert stored.highlight_note == "added later"
        assert (stored.color, stored.drawing_style) == ("yellow", "underscore")

    async def test_repush_without_note_clears_stored_note(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Deleting the note on the device clears it on the server too."""
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage once annotated",
            "datetime": "2019-06-01 08:15:30",
        }

        stored = await repush_edited_highlight(
            plugin_client,
            db_session,
            create_book,
            "test-client-book-note-clearing",
            {**highlight, "highlight_note": "note to be removed"},
            {**highlight, "ereader_updated_at": "2019-06-02 09:00:00"},
        )

        assert stored.highlight_note is None

    async def test_repush_leaves_deleted_duplicate_alone(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """A deleted highlight stays deleted and keeps its note; it is not revived."""
        book = await create_book(
            {
                "ereader_book_id": "test-client-book-note-deleted",
                "title": "Deleted Note Book",
                "authors": "Test Author",
            }
        )
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Deleted passage",
            "datetime": "2019-06-01 08:15:30",
        }

        await push_then_delete_highlight(
            plugin_client,
            db_session,
            "test-client-book-note-deleted",
            book.id,
            {**highlight, "highlight_note": "note on a deleted highlight"},
        )

        second = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-note-deleted",
                "highlights": [
                    {
                        **highlight,
                        "highlight_note": "edited on the device",
                        "ereader_updated_at": "2019-06-02 09:00:00",
                    }
                ],
            },
        )
        assert second.json()["highlights_created"] == 0
        assert second.json()["highlights_duplicate"] == 1

        result = await db_session.execute(
            select(models.Highlight).filter_by(text="Deleted passage")
        )
        stored = result.scalar_one()
        assert stored.deleted_at is not None
        assert stored.highlight_note == "note on a deleted highlight"

    async def test_repush_does_not_overwrite_existing_xpoints(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Xpoints already stored stay put when the device sends the same text at other xpoints."""
        await create_book(
            {
                "ereader_book_id": "test-client-book-xpoint-keeping",
                "title": "Xpoint Keeping Book",
                "authors": "Test Author",
            }
        )
        highlight = {
            "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
            "text": "Passage stored once",
            "datetime": "2019-06-01 08:15:30",
        }

        first = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-xpoint-keeping",
                "highlights": [
                    {
                        **highlight,
                        "start_xpoint": "/body/DocFragment[2]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[2]/body/div/p[1]/text().13",
                    }
                ],
            },
        )
        assert first.json()["highlights_created"] == 1

        second = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "test-client-book-xpoint-keeping",
                "highlights": [
                    {
                        **highlight,
                        "start_xpoint": "/body/DocFragment[2]/body/div/p[1]/text().4",
                        "end_xpoint": "/body/DocFragment[2]/body/div/p[1]/text().20",
                    }
                ],
            },
        )
        assert second.json()["highlights_duplicate"] == 1

        result = await db_session.execute(
            select(models.Highlight).filter_by(text="Passage stored once")
        )
        stored = result.scalar_one()
        assert stored.start_xpoint == "/body/DocFragment[2]/body/div/p[1]/text().0"
        assert stored.end_xpoint == "/body/DocFragment[2]/body/div/p[1]/text().13"

    async def test_push_duplicate_highlights(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        create_book: CreateBookFunc,
    ) -> None:
        """Test that a Duplicate highlight is stored once."""
        # Create the book
        await create_book(
            {
                "ereader_book_id": "test-client-duplicate-book",
                "title": "Duplicate Test Book",
                "authors": "Test Author",
            }
        )

        payload = {
            "ereader_book_id": "test-client-duplicate-book",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Duplicate highlight",
                    "datetime": "2024-01-15 15:00:00",
                },
            ],
        }

        # First push
        response1 = await plugin_client.post("/api/v1/highlights/push", json=payload)
        assert response1.status_code == status.HTTP_200_OK
        data1 = response1.json()
        assert data1["highlights_created"] == 1
        assert data1["highlights_duplicate"] == 0

        # Second push (a Duplicate)
        response2 = await plugin_client.post("/api/v1/highlights/push", json=payload)
        assert response2.status_code == status.HTTP_200_OK
        data2 = response2.json()
        assert data2["highlights_created"] == 0
        assert data2["highlights_duplicate"] == 1

        # Verify only one highlight exists in database
        result = await db_session.execute(
            select(models.Book).filter_by(title="Duplicate Test Book", authors="Test Author")
        )
        book = result.scalar_one_or_none()
        assert book is not None
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        highlights = result.scalars().all()
        assert len(highlights) == 1

    async def test_push_partial_duplicates(
        self, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Test pushing a mix of new and duplicate highlights."""
        # Create the book
        await create_book(
            {
                "ereader_book_id": "test-client-partial-dup",
                "title": "Partial Duplicate Test Book",
                "authors": "Test Author",
            }
        )

        # First push
        payload1 = {
            "ereader_book_id": "test-client-partial-dup",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Highlight 1",
                    "datetime": "2024-01-15 14:00:00",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Highlight 2",
                    "datetime": "2024-01-15 15:00:00",
                },
            ],
        }

        response1 = await plugin_client.post("/api/v1/highlights/push", json=payload1)
        assert response1.status_code == status.HTTP_200_OK
        assert response1.json()["highlights_created"] == 2

        # Second push with a mix of new and duplicate
        payload2 = {
            "ereader_book_id": "test-client-partial-dup",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Highlight 1",  # Duplicate
                    "datetime": "2024-01-15 14:00:00",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Highlight 3",  # New
                    "datetime": "2024-01-15 16:00:00",
                },
            ],
        }

        response2 = await plugin_client.post("/api/v1/highlights/push", json=payload2)
        assert response2.status_code == status.HTTP_200_OK
        data2 = response2.json()
        assert data2["highlights_created"] == 1
        assert data2["highlights_duplicate"] == 1

    async def test_push_empty_highlights_list(
        self, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Test pushing an empty highlights list."""
        # Create the book
        await create_book(
            {
                "ereader_book_id": "test-client-empty",
                "title": "Empty Highlights Book",
                "authors": "Test Author",
            }
        )

        payload = {
            "ereader_book_id": "test-client-empty",
            "highlights": [],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "highlights_created": 0,
            "highlights_duplicate": 0,
            "highlights_withheld": 0,
            "highlights_refused": 0,
        }

    async def test_push_same_text_different_datetime_is_duplicate(
        self, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Test that same text at different times is considered duplicate (hash-based dedup).

        With hash-based deduplication, the hash is computed from text + book_title + author.
        Datetime is NOT part of the hash, so same text in the same book is a duplicate.
        """
        # Create the book
        await create_book(
            {
                "ereader_book_id": "test-client-same-text",
                "title": "Same Text Test Book",
                "authors": "Test Author",
            }
        )

        payload = {
            "ereader_book_id": "test-client-same-text",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Same text",
                    "datetime": "2024-01-15 14:00:00",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Same text",
                    "datetime": "2024-01-15 15:00:00",  # Different datetime, same hash
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        # With hash-based dedup, only 1 is created (same text = same hash)
        assert data["highlights_created"] == 1
        assert data["highlights_duplicate"] == 1

    async def test_push_same_text_different_book_not_duplicate(
        self, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Test that same text in different books is treated as duplicate.

        NEW BEHAVIOR: The content hash is computed from text only (not book metadata).
        This means same highlight text from different books will be deduplicated.
        This is the domain-centric approach that prioritizes text content.
        """
        # Create the first book
        await create_book(
            {
                "ereader_book_id": "test-client-first-book",
                "title": "First Book",
                "authors": "Author A",
            }
        )

        # First book
        payload1 = {
            "ereader_book_id": "test-client-first-book",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Same highlight text",
                    "datetime": "2024-01-15 14:00:00",
                },
            ],
        }

        response1 = await plugin_client.post("/api/v1/highlights/push", json=payload1)
        assert response1.status_code == status.HTTP_200_OK
        assert response1.json()["highlights_created"] == 1

        # Create the second book
        await create_book(
            {
                "ereader_book_id": "test-client-second-book",
                "title": "Second Book",
                "authors": "Author B",
            }
        )

        # Second book with same text
        payload2 = {
            "ereader_book_id": "test-client-second-book",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Same highlight text",
                    "datetime": "2024-01-15 14:00:00",
                },
            ],
        }

        response2 = await plugin_client.post("/api/v1/highlights/push", json=payload2)
        assert response2.status_code == status.HTTP_200_OK
        # Same text in different book = NOT a duplicate (scoped by book)
        # Allows highlighting the same passage in multiple books
        assert response2.json()["highlights_created"] == 1
        assert response2.json()["highlights_duplicate"] == 0

    async def test_push_invalid_payload_missing_book(self, plugin_client: AsyncClient) -> None:
        """Test a Push with missing book data."""
        payload = {
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Test highlight",
                    "datetime": "2024-01-15 14:00:00",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_push_invalid_payload_missing_required_fields(
        self, plugin_client: AsyncClient
    ) -> None:
        """Test a Push with missing required fields."""
        payload = {
            "ereader_book_id": "test-client-minimal",
            "highlights": [
                {
                    "text": "Test highlight",
                    # Missing datetime
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


class TestWithheldHighlight:
    """A highlight withheld from e-readers is untouched everywhere else."""

    async def _withheld_highlight(
        self, db_session: AsyncSession, test_user: models.User
    ) -> tuple[models.Book, models.Highlight]:
        book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Web Book")
        chapter = await create_test_chapter(
            db_session=db_session, book=book, name="Chapter One", chapter_number=1
        )
        highlight = await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=test_user.id,
            text="Deleted on the e-reader, kept here",
            datetime_str="2024-01-15 14:00:00",
            chapter_id=chapter.id,
            withheld_at=datetime(2024, 3, 1, tzinfo=UTC),
        )
        return book, highlight

    async def test_withheld_highlight_still_appears_in_the_web_reads(
        self, client: AsyncClient, db_session: AsyncSession, test_user: models.User
    ) -> None:
        book, highlight = await self._withheld_highlight(db_session, test_user)

        search = await client.get(
            f"/api/v1/books/{book.id}/highlights", params={"searchText": "e-reader"}
        )
        assert search.status_code == status.HTTP_200_OK
        found = [h for c in search.json()["chapters"] for h in c["highlights"]]
        assert [h["id"] for h in found] == [highlight.id]
        assert found[0]["text"] == "Deleted on the e-reader, kept here"

        details = await client.get(f"/api/v1/books/{book.id}")
        assert details.status_code == status.HTTP_200_OK
        listed = [h["id"] for c in details.json()["chapters"] for h in c["highlights"]]
        assert listed == [highlight.id]

    async def test_web_reads_flag_only_the_withheld_highlight(
        self, client: AsyncClient, db_session: AsyncSession, test_user: models.User
    ) -> None:
        book, withheld = await self._withheld_highlight(db_session, test_user)
        kept = await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=test_user.id,
            text="Still on the e-reader",
            datetime_str="2024-01-16 14:00:00",
            chapter_id=withheld.chapter_id,
        )

        details = await client.get(f"/api/v1/books/{book.id}")
        assert details.status_code == status.HTTP_200_OK
        by_id = {
            h["id"]: h["withheld"] for c in details.json()["chapters"] for h in c["highlights"]
        }
        assert by_id == {withheld.id: True, kept.id: False}

        search = await client.get(
            f"/api/v1/books/{book.id}/highlights", params={"searchText": "e-reader"}
        )
        assert search.status_code == status.HTTP_200_OK
        searched = {
            h["id"]: h["withheld"] for c in search.json()["chapters"] for h in c["highlights"]
        }
        assert searched == {withheld.id: True, kept.id: False}

    async def test_deleting_a_withheld_highlight_still_deletes_it(
        self, client: AsyncClient, db_session: AsyncSession, test_user: models.User
    ) -> None:
        book, highlight = await self._withheld_highlight(db_session, test_user)
        before = await client.get(
            f"/api/v1/books/{book.id}/highlights", params={"searchText": "e-reader"}
        )
        assert [h["id"] for c in before.json()["chapters"] for h in c["highlights"]] == [
            highlight.id
        ]

        deletion = await client.request(
            "DELETE",
            f"/api/v1/books/{book.id}/highlight",
            json={"highlight_ids": [highlight.id]},
        )

        assert deletion.status_code == status.HTTP_200_OK
        assert deletion.json()["deleted_count"] == 1

        after = await client.get(
            f"/api/v1/books/{book.id}/highlights", params={"searchText": "e-reader"}
        )
        assert [h for c in after.json()["chapters"] for h in c["highlights"]] == []

        await db_session.refresh(highlight)
        assert highlight.deleted_at is not None
        assert highlight.withheld_at is not None


EREADER_BOOK_ID = "client-withheld"

PUSHED_HIGHLIGHTS: list[dict[str, Any]] = [
    {
        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
        "text": "Kept on the device",
        "datetime": "2024-01-15 14:00:00",
    },
    {
        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
        "text": "Deleted on the device",
        "datetime": "2024-01-15 14:01:00",
    },
]


async def push(
    plugin_client: AsyncClient,
    ids_to_withhold: list[int] | None = None,
    highlights: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Push the device's highlights, carrying its deletions in the same request."""
    payload: dict[str, Any] = {
        "ereader_book_id": EREADER_BOOK_ID,
        "highlights": PUSHED_HIGHLIGHTS if highlights is None else highlights,
    }
    if ids_to_withhold is not None:
        payload["withheld_ids"] = ids_to_withhold

    response = await plugin_client.post("/api/v1/highlights/push", json=payload)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def pulled_ids(plugin_client: AsyncClient) -> dict[str, int]:
    """What the e-reader gets back on its next pull, each text mapped to its ID."""
    response = await plugin_client.get(f"/api/v1/ereader/books/{EREADER_BOOK_ID}/highlights")
    assert response.status_code == status.HTTP_200_OK
    return {item["text"]: item["id"] for item in response.json()["items"]}


async def pulled_texts(plugin_client: AsyncClient) -> list[str]:
    """The texts the e-reader gets back on its next pull."""
    response = await plugin_client.get(f"/api/v1/ereader/books/{EREADER_BOOK_ID}/highlights")
    assert response.status_code == status.HTTP_200_OK
    return [item["text"] for item in response.json()["items"]]


def pushed_as_new(text: str, **overrides: str) -> dict[str, Any]:
    """A highlight as the device pushes it after creating it since its last pull."""
    original = next(h for h in PUSHED_HIGHLIGHTS if h["text"] == text)
    return {**original, "revive": True, **overrides}


async def another_readers_copy(
    db_session: AsyncSession,
    email: str,
    text: str,
    datetime_str: str,
    withheld_at: datetime | None = None,
) -> models.Highlight:
    """The same passage in another reader's copy of the same ereader_book_id.

    Two readers syncing the same book share its ereader_book_id, so every write
    a Push makes has to be scoped by user as well as by book.
    """
    other_user = models.User(email=email)
    db_session.add(other_user)
    await db_session.commit()
    await db_session.refresh(other_user)
    other_book = await create_test_book(
        db_session=db_session,
        user_id=other_user.id,
        title="Their Copy",
        ereader_book_id=EREADER_BOOK_ID,
    )
    return await create_test_highlight(
        db_session=db_session,
        book=other_book,
        user_id=other_user.id,
        text=text,
        datetime_str=datetime_str,
        withheld_at=withheld_at,
    )


@pytest.fixture
async def pushed_book(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
) -> tuple[models.Book, dict[str, int]]:
    """A book whose two highlights have been pushed; maps each text to its ID."""
    book = await create_test_book(
        db_session=db_session,
        user_id=test_user.id,
        title="Pushed Book",
        ereader_book_id=EREADER_BOOK_ID,
    )
    await attach_minimal_epub(db_session, book, storage_dir)
    await create_test_chapter(
        db_session, book, "Chapter One", chapter_number=1, offsets=MINIMAL_EPUB_TEXT
    )

    assert (await push(plugin_client))["highlights_created"] == 2

    return book, await pulled_ids(plugin_client)


class TestHighlightPushWithholding:
    """A highlight deleted on an e-reader rides out in the next Push."""

    async def test_withheld_highlight_leaves_the_pull_but_stays_on_the_web(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        book, ids = pushed_book

        # The device pushes its whole set again, so the Withheld highlight's own
        # text arrives alongside its ID to withhold. Withholding runs first, so that text is
        # a Duplicate of a Withheld highlight not flagged new and leaves it Withheld.
        result = await push(plugin_client, ids_to_withhold=[ids["Deleted on the device"]])

        assert result["highlights_withheld"] == 1
        assert result["highlights_created"] == 0
        assert result["highlights_duplicate"] == 2
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

        details = await plugin_client.get(f"/api/v1/books/{book.id}")
        assert details.status_code == status.HTTP_200_OK
        on_the_web = [h["text"] for c in details.json()["chapters"] for h in c["highlights"]]
        assert sorted(on_the_web) == ["Deleted on the device", "Kept on the device"]

    async def test_the_plugin_keeps_its_wire_keys(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """The KOReader plugin sends and reads these exact keys."""
        _, ids = pushed_book

        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": EREADER_BOOK_ID,
                "highlights": [],
                "withheld_ids": [ids["Deleted on the device"]],
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "highlights_created": 0,
            "highlights_duplicate": 0,
            "highlights_withheld": 1,
            "highlights_refused": 0,
        }
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

    async def test_flashcards_and_bookmarks_of_a_withheld_highlight_survive(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """The reason a device deletion cannot become a real delete."""
        book, ids = pushed_book
        withheld_id = ids["Deleted on the device"]

        flashcard = await plugin_client.post(
            f"/api/v1/highlights/{withheld_id}/flashcards",
            json={"question": "Why keep it?", "answer": "The flashcard hangs off it"},
        )
        assert flashcard.status_code == status.HTTP_201_CREATED
        bookmark = await plugin_client.post(
            f"/api/v1/books/{book.id}/bookmarks", json={"highlight_id": withheld_id}
        )
        assert bookmark.status_code == status.HTTP_201_CREATED

        assert (await push(plugin_client, ids_to_withhold=[withheld_id]))[
            "highlights_withheld"
        ] == 1

        details = await plugin_client.get(f"/api/v1/books/{book.id}")
        highlights = {h["id"]: h for c in details.json()["chapters"] for h in c["highlights"]}
        assert [f["question"] for f in highlights[withheld_id]["flashcards"]] == ["Why keep it?"]

        bookmarks = await plugin_client.get(f"/api/v1/books/{book.id}/bookmarks")
        assert [b["highlight_id"] for b in bookmarks.json()["items"]] == [withheld_id]

    async def test_resending_the_same_ids_to_withhold_changes_nothing(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """A Push interrupted after withholding is retried whole by the plugin."""
        _, ids = pushed_book
        ids_to_withhold = [ids["Deleted on the device"]]
        assert (await push(plugin_client, ids_to_withhold=ids_to_withhold))[
            "highlights_withheld"
        ] == 1

        repeat = await push(plugin_client, ids_to_withhold=ids_to_withhold)

        assert repeat["highlights_withheld"] == 0
        assert repeat["highlights_created"] == 0
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

    async def test_unknown_and_deleted_ids_are_ignored(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        book, ids = pushed_book
        deleted_id = ids["Deleted on the device"]
        deletion = await plugin_client.request(
            "DELETE",
            f"/api/v1/books/{book.id}/highlight",
            json={"highlight_ids": [deleted_id]},
        )
        assert deletion.json()["deleted_count"] == 1

        result = await push(plugin_client, ids_to_withhold=[deleted_id, 999999])

        assert result["highlights_withheld"] == 0
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

    async def test_another_users_highlight_is_left_alone(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        pushed_book: tuple[models.Book, dict[str, int]],
    ) -> None:
        """Withholding must not cross users."""
        theirs = await another_readers_copy(
            db_session, "other-withheld@test.com", "Theirs", "2024-01-15 14:00:00"
        )

        result = await push(plugin_client, ids_to_withhold=[theirs.id])

        assert result["highlights_withheld"] == 0
        await db_session.refresh(theirs)
        assert theirs.withheld_at is None

    async def test_a_highlight_of_another_book_is_left_alone(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        pushed_book: tuple[models.Book, dict[str, int]],
    ) -> None:
        """Withholding must not cross books of one user."""
        other_book = await create_test_book(
            db_session=db_session, user_id=test_user.id, title="Another Book"
        )
        elsewhere = await plant_highlight(db_session, other_book, "In another book")

        result = await push(plugin_client, ids_to_withhold=[elsewhere.id])

        assert result["highlights_withheld"] == 0
        await db_session.refresh(elsewhere)
        assert elsewhere.withheld_at is None

    async def test_ids_already_withheld_do_not_stop_the_others(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """An id the plugin resends rides along with one deleted on the e-reader since."""
        _, ids = pushed_book
        await push(plugin_client, ids_to_withhold=[ids["Deleted on the device"]])

        result = await push(plugin_client, ids_to_withhold=list(ids.values()))

        assert result["highlights_withheld"] == 1
        assert await pulled_texts(plugin_client) == []

    async def test_push_without_ids_to_withhold_withholds_nothing(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """A legacy plugin omits the field and gets today's behaviour."""
        result = await push(plugin_client)

        assert result["highlights_withheld"] == 0
        assert await pulled_texts(plugin_client) == ["Kept on the device", "Deleted on the device"]

    async def test_a_withheld_highlight_ignores_later_device_edits(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        storage_dir: Path,
    ) -> None:
        """A device that still holds the highlight cannot rewrite the web copy."""
        book = await create_test_book(
            db_session=db_session,
            user_id=test_user.id,
            title="Edited After Withholding",
            ereader_book_id="client-edited",
        )
        await attach_minimal_epub(db_session, book, storage_dir)
        noted = [
            {
                "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                "text": "Noted then deleted",
                "datetime": "2025-01-01 00:00:00",
                "ereader_updated_at": "2025-01-01 00:00:00",
                "highlight_note": "keep this",
            }
        ]
        first = await plugin_client.post(
            "/api/v1/highlights/push",
            json={"ereader_book_id": "client-edited", "highlights": noted},
        )
        assert first.json()["highlights_created"] == 1
        stored = (
            await db_session.execute(select(models.Highlight).filter_by(text="Noted then deleted"))
        ).scalar_one()

        # The same Push withholds the highlight and carries a newer, note-less edit
        # of it. Were it not Withheld, the edit would win and clear the note.
        edited = [{**noted[0], "ereader_updated_at": "2026-01-01 00:00:00", "highlight_note": ""}]
        second = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "client-edited",
                "withheld_ids": [stored.id],
                "highlights": edited,
            },
        )
        assert second.json()["highlights_withheld"] == 1

        await db_session.refresh(stored)
        assert stored.highlight_note == "keep this"
        assert stored.ereader_updated_at == device_datetime("2025-01-01 00:00:00")

    async def test_a_negative_id_to_withhold_is_rejected(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """A malformed ID is a client error, not an unhandled domain exception."""
        response = await plugin_client.post(
            "/api/v1/highlights/push",
            json={"ereader_book_id": EREADER_BOOK_ID, "highlights": [], "withheld_ids": [-1]},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await pulled_texts(plugin_client) == ["Kept on the device", "Deleted on the device"]


class TestHighlightPushRevives:
    """A passage marked again on the device brings its highlight back."""

    async def _withhold(self, plugin_client: AsyncClient, highlight_id: int) -> None:
        assert (await push(plugin_client, ids_to_withhold=[highlight_id]))[
            "highlights_withheld"
        ] == 1
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

    async def _delete_on_the_web(
        self, plugin_client: AsyncClient, book_id: int, ids: list[int]
    ) -> None:
        deletion = await plugin_client.request(
            "DELETE", f"/api/v1/books/{book_id}/highlight", json={"highlight_ids": ids}
        )
        assert deletion.status_code == status.HTTP_200_OK
        assert deletion.json()["deleted_count"] == len(ids)

    async def test_a_push_flagged_new_revives_a_withheld_highlight(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        _, ids = pushed_book
        await self._withhold(plugin_client, ids["Deleted on the device"])

        result = await push(
            plugin_client,
            highlights=[PUSHED_HIGHLIGHTS[0], pushed_as_new("Deleted on the device")],
        )

        assert result["highlights_created"] == 0
        assert result["highlights_duplicate"] == 2
        # The same row is back, not a second one beside it.
        assert await pulled_ids(plugin_client) == ids

    async def test_a_push_flagged_new_revives_a_highlight_deleted_in_crossbill(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """What the delete in Crossbill cascaded away stays gone; the highlight itself returns."""
        book, ids = pushed_book
        deleted_id = ids["Deleted on the device"]
        flashcard = await plugin_client.post(
            f"/api/v1/highlights/{deleted_id}/flashcards",
            json={"question": "Does it come back?", "answer": "The highlight does"},
        )
        assert flashcard.status_code == status.HTTP_201_CREATED
        await self._delete_on_the_web(plugin_client, book.id, [deleted_id])

        result = await push(plugin_client, highlights=[pushed_as_new("Deleted on the device")])

        assert result["highlights_created"] == 0
        assert await pulled_ids(plugin_client) == ids

        details = await plugin_client.get(f"/api/v1/books/{book.id}")
        on_the_web = {h["id"]: h for c in details.json()["chapters"] for h in c["highlights"]}
        assert deleted_id in on_the_web
        assert on_the_web[deleted_id]["flashcards"] == []

    async def test_a_revival_takes_the_note_written_with_it(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        pushed_book: tuple[models.Book, dict[str, int]],
    ) -> None:
        """Reviving happens before reconciliation, so the Push's edits land on the row."""
        _, ids = pushed_book
        await self._withhold(plugin_client, ids["Deleted on the device"])

        await push(
            plugin_client,
            highlights=[
                pushed_as_new(
                    "Deleted on the device",
                    highlight_note="Marked it again",
                    ereader_updated_at="2026-01-01 00:00:00",
                )
            ],
        )

        stored = (
            await db_session.execute(
                select(models.Highlight).filter_by(id=ids["Deleted on the device"])
            )
        ).scalar_one()
        await db_session.refresh(stored)
        assert stored.highlight_note == "Marked it again"
        assert stored.withheld_at is None

    async def test_a_push_not_flagged_new_leaves_a_withheld_highlight_withheld(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """A device that never learned the flag keeps today's behaviour."""
        _, ids = pushed_book
        await self._withhold(plugin_client, ids["Deleted on the device"])

        result = await push(plugin_client)

        assert result["highlights_created"] == 0
        assert await pulled_texts(plugin_client) == ["Kept on the device"]

    async def test_a_push_not_flagged_new_leaves_a_highlight_deleted_in_crossbill_deleted(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        book, ids = pushed_book
        await self._delete_on_the_web(plugin_client, book.id, [ids["Deleted on the device"]])

        result = await push(plugin_client)

        assert result["highlights_created"] == 0
        assert await pulled_texts(plugin_client) == ["Kept on the device"]
        details = await plugin_client.get(f"/api/v1/books/{book.id}")
        on_the_web = [h["text"] for c in details.json()["chapters"] for h in c["highlights"]]
        assert on_the_web == ["Kept on the device"]

    async def test_a_push_flagged_new_of_a_live_highlight_only_merges_its_edits(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        pushed_book: tuple[models.Book, dict[str, int]],
    ) -> None:
        """A device that lost its snapshot flags everything; nothing may double up."""
        _, ids = pushed_book

        result = await push(
            plugin_client,
            highlights=[
                pushed_as_new(
                    "Kept on the device",
                    highlight_note="Still here",
                    ereader_updated_at="2026-01-01 00:00:00",
                ),
                pushed_as_new("Deleted on the device"),
            ],
        )

        assert result["highlights_created"] == 0
        assert result["highlights_duplicate"] == 2
        assert await pulled_ids(plugin_client) == ids

        stored = (
            await db_session.execute(
                select(models.Highlight).filter_by(id=ids["Kept on the device"])
            )
        ).scalar_one()
        await db_session.refresh(stored)
        assert stored.highlight_note == "Still here"

    async def test_a_revival_outlives_withholding_in_the_same_request(
        self, plugin_client: AsyncClient, pushed_book: tuple[models.Book, dict[str, int]]
    ) -> None:
        """Withholding runs first, so the revival wins -- deterministically."""
        _, ids = pushed_book

        result = await push(
            plugin_client,
            ids_to_withhold=[ids["Deleted on the device"]],
            highlights=[PUSHED_HIGHLIGHTS[0], pushed_as_new("Deleted on the device")],
        )

        assert result["highlights_withheld"] == 1
        assert await pulled_ids(plugin_client) == ids

    async def test_another_users_withheld_highlight_is_not_revived(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        pushed_book: tuple[models.Book, dict[str, int]],
    ) -> None:
        """Two readers can delete the same passage on an e-reader; a revival must not cross users."""
        theirs = await another_readers_copy(
            db_session,
            "other-revives@test.com",
            "Deleted on the device",
            "2024-01-15 14:01:00",
            withheld_at=datetime(2024, 3, 1, tzinfo=UTC),
        )

        await push(plugin_client, highlights=[pushed_as_new("Deleted on the device")])

        await db_session.refresh(theirs)
        assert theirs.withheld_at is not None
