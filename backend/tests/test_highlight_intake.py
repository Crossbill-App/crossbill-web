"""Taking in the highlights both readers make: deduplication and revival.

The revival rules are pinned on the intake both readers share, driven with its real
adapters; one API test pins that a passage re-made on the e-reader and one re-made
in the Web Reader come back the same way.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.application.reading.services.highlight_intake import HighlightIntake, PlacedHighlight
from src.domain.common.value_objects import BookId, UserId, XPointRange
from src.infrastructure.library.repositories.chapter_repository import ChapterRepository
from src.infrastructure.reading.repositories.highlight_store import HighlightStore
from tests.conftest import (
    FIRST_TEN_CHARACTERS,
    FIRST_TEN_CHARACTERS_END_XPOINT,
    FIRST_TEN_CHARACTERS_START_XPOINT,
    attach_minimal_epub,
    create_test_book,
    create_test_highlight,
    device_datetime,
)
from tests.fakes import FakeJobQueue
from tests.semantic_helpers import EMBEDDING_TASK, embeddings_enabled

PASSAGE = "A passage marked twice"
GONE_AT = datetime(2026, 2, 1, tzinfo=UTC)


def made(text: str = PASSAGE, *, revive: bool, note: str | None = None) -> PlacedHighlight:
    return PlacedHighlight(
        text=text,
        xpoints=XPointRange.parse(
            FIRST_TEN_CHARACTERS_START_XPOINT, FIRST_TEN_CHARACTERS_END_XPOINT
        ),
        offsets=FIRST_TEN_CHARACTERS,
        device_datetime=device_datetime("2026-03-01 09:00:00"),
        origin_device_id="device",
        revive=revive,
        koreader_note=note,
    )


@pytest.fixture
def intake(db_session: AsyncSession) -> HighlightIntake:
    return HighlightIntake(HighlightStore(db_session), ChapterRepository(db_session))


async def stored_copy(
    db_session: AsyncSession, book: models.Book, *, deleted: bool, withheld: bool
) -> models.Highlight:
    return await create_test_highlight(
        db_session,
        book=book,
        user_id=book.user_id,
        text=PASSAGE,
        datetime_str="2026-01-01 10:00:00",
        deleted_at=GONE_AT if deleted else None,
        removed_from_devices_at=GONE_AT if withheld else None,
    )


async def reread(db_session: AsyncSession, row: models.Highlight) -> models.Highlight:
    result = await db_session.execute(
        select(models.Highlight).filter_by(id=row.id).execution_options(populate_existing=True)
    )
    return result.scalar_one()


def ids_of(book: models.Book) -> tuple[UserId, BookId]:
    return UserId(book.user_id), BookId(book.id)


@pytest.fixture(
    params=[(True, False), (False, True), (True, True)],
    ids=["deleted", "withheld", "deleted-and-withheld"],
)
async def gone(
    request: pytest.FixtureRequest, db_session: AsyncSession, test_book: models.Book
) -> tuple[models.Highlight, bool, bool]:
    """A stored copy gone in each way it can be, with whether it is deleted and withheld."""
    deleted, withheld = request.param
    row = await stored_copy(db_session, test_book, deleted=deleted, withheld=withheld)
    return row, deleted, withheld


async def test_a_passage_marked_again_on_purpose_brings_its_stored_copy_back(
    db_session: AsyncSession,
    intake: HighlightIntake,
    test_book: models.Book,
    gone: tuple[models.Highlight, bool, bool],
) -> None:
    row, deleted, _ = gone

    taken = await intake.take_in(*ids_of(test_book), [made(revive=True)])

    assert (taken.inserted, taken.skipped, taken.revived) == ([], 1, 1)
    [matched] = taken.matched
    assert matched.id.value == row.id
    assert (matched.is_deleted(), matched.is_removed_from_devices()) == (False, False)
    # Only a web delete took the embedding with it.
    assert [highlight_id.value for highlight_id in taken.to_embed] == ([row.id] if deleted else [])
    stored = await reread(db_session, row)
    assert (stored.deleted_at, stored.removed_from_devices_at) == (None, None)


async def test_a_passage_sent_again_without_intent_leaves_its_stored_copy_gone(
    db_session: AsyncSession,
    intake: HighlightIntake,
    test_book: models.Book,
    gone: tuple[models.Highlight, bool, bool],
) -> None:
    row, deleted, withheld = gone

    taken = await intake.take_in(*ids_of(test_book), [made(revive=False)])

    assert (taken.inserted, taken.skipped, taken.revived, taken.to_embed) == ([], 1, 0, [])
    [matched] = taken.matched
    assert (matched.is_deleted(), matched.is_removed_from_devices()) == (deleted, withheld)
    stored = await reread(db_session, row)
    assert (stored.deleted_at is not None, stored.removed_from_devices_at is not None) == (
        deleted,
        withheld,
    )


async def test_a_live_copy_marked_again_is_matched_as_it_is(
    db_session: AsyncSession, intake: HighlightIntake, test_book: models.Book
) -> None:
    live = await stored_copy(db_session, test_book, deleted=False, withheld=False)

    taken = await intake.take_in(*ids_of(test_book), [made(revive=True)])

    assert (taken.inserted, taken.skipped, taken.revived, taken.to_embed) == ([], 1, 0, [])
    assert [highlight.id.value for highlight in taken.matched] == [live.id]


async def test_one_deliberate_copy_in_a_batch_is_enough_to_revive_the_passage(
    db_session: AsyncSession, intake: HighlightIntake, test_book: models.Book
) -> None:
    gone = await stored_copy(db_session, test_book, deleted=True, withheld=True)

    taken = await intake.take_in(*ids_of(test_book), [made(revive=False), made(revive=True)])

    assert (taken.skipped, taken.revived) == (2, 1)
    assert [highlight_id.value for highlight_id in taken.to_embed] == [gone.id]


async def test_of_one_new_passage_in_a_batch_the_first_is_stored_and_embedded(
    db_session: AsyncSession, intake: HighlightIntake, test_book: models.Book
) -> None:
    taken = await intake.take_in(
        *ids_of(test_book),
        [
            made(revive=False, note="first"),
            made("Another passage", revive=False),
            made(revive=True, note="second"),
        ],
    )

    assert [(h.text, h.koreader_note) for h in taken.inserted] == [
        (PASSAGE, "first"),
        ("Another passage", None),
    ]
    assert (taken.matched, taken.skipped, taken.revived) == ([], 1, 0)
    assert taken.to_embed == [highlight.id for highlight in taken.inserted]


async def test_taking_back_a_passage_the_book_does_not_hold_finds_nothing(
    db_session: AsyncSession, intake: HighlightIntake, test_book: models.Book
) -> None:
    await stored_copy(db_session, test_book, deleted=False, withheld=False)

    assert await intake.take_back(*ids_of(test_book), "Never marked") is None


@pytest.mark.parametrize(("deleted", "withheld"), [(True, True), (False, False)])
async def test_taking_back_a_stored_passage_answers_with_it_revived(
    db_session: AsyncSession,
    intake: HighlightIntake,
    test_book: models.Book,
    deleted: bool,
    withheld: bool,
) -> None:
    stored = await stored_copy(db_session, test_book, deleted=deleted, withheld=withheld)

    taken = await intake.take_back(*ids_of(test_book), PASSAGE)

    assert taken is not None
    [matched] = taken.matched
    assert matched.id.value == stored.id
    assert (matched.is_deleted(), matched.is_removed_from_devices()) == (False, False)
    assert (taken.revived, [i.value for i in taken.to_embed]) == (
        (1, [stored.id]) if deleted else (0, [])
    )
    row = await reread(db_session, stored)
    assert (row.deleted_at, row.removed_from_devices_at) == (None, None)


# chapter one's fourth paragraph of minimal.epub, which holds this sentence once.
QUOTE = "Nothing else in the house moved"
QUOTE_START = "/body/DocFragment[1]/body/div/p[4]/text().0"
QUOTE_END = "/body/DocFragment[1]/body/div/p[4]/text().31"
CLIENT_BOOK_ID = "client-remade"


async def remade_on_the_e_reader(
    _: AsyncClient, plugin_client: AsyncClient, book: models.Book
) -> None:
    response = await plugin_client.post(
        "/api/v1/highlights/sync",
        json={
            "client_book_id": CLIENT_BOOK_ID,
            "highlights": [
                {
                    "start_xpoint": QUOTE_START,
                    "end_xpoint": QUOTE_END,
                    "text": QUOTE,
                    "datetime": "2026-03-01 09:00:00",
                    "is_new": True,
                }
            ],
        },
    )
    assert response.status_code == status.HTTP_200_OK, response.text


async def remade_in_the_web_reader(client: AsyncClient, _: AsyncClient, book: models.Book) -> None:
    response = await client.post(
        f"/api/v1/books/{book.id}/highlights",
        json={
            "locator": {
                "href": "resources/OEBPS/chapter1.xhtml",
                "type": "application/xhtml+xml",
                "locations": {},
                "text": {"highlight": QUOTE},
            },
            "datetime": "2026-03-01T09:00:00+02:00",
        },
    )
    assert response.status_code == status.HTTP_200_OK, response.text


Remake = Callable[[AsyncClient, AsyncClient, models.Book], Awaitable[None]]


@pytest.mark.parametrize("deleted", [True, False], ids=["deleted", "withheld"])
@pytest.mark.parametrize("remake", [remade_on_the_e_reader, remade_in_the_web_reader])
async def test_a_passage_remade_in_either_reader_comes_back_the_same_way(
    client: AsyncClient,
    plugin_client: AsyncClient,
    job_queue: FakeJobQueue,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
    remake: Remake,
    deleted: bool,
) -> None:
    book = await create_test_book(
        db_session, user_id=test_user.id, title="Remade", client_book_id=CLIENT_BOOK_ID
    )
    await attach_minimal_epub(db_session, book, storage_dir)
    gone = await create_test_highlight(
        db_session,
        book=book,
        user_id=test_user.id,
        text=QUOTE,
        datetime_str="2026-01-01 10:00:00",
        deleted_at=GONE_AT if deleted else None,
        removed_from_devices_at=GONE_AT,
        start_xpoint=QUOTE_START,
        end_xpoint=QUOTE_END,
    )

    with embeddings_enabled():
        await remake(client, plugin_client, book)

    row = await reread(db_session, gone)
    assert (row.deleted_at, row.removed_from_devices_at) == (None, None)
    embedded = [job.kwargs["content_ids"] for job in job_queue.jobs(EMBEDDING_TASK)]
    assert embedded == ([[gone.id]] if deleted else [])
