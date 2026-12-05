"""Migration 098 gives the sessions synced without Page Views after 097 ran one each."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset
from src.domain.reading.value_objects.session_offsets import SessionOffsets
from src.models import Book, PageView
from tests.conftest import create_test_reading_session
from tests.migrations import load_migration, run_on

migration = load_migration("098_synthesize_page_views_again.py")

STARTED = datetime(2026, 12, 6, 9, 30, tzinfo=UTC)
LATER = "/body/DocFragment[5]/body/p[7]/text().14"
EARLIER = "/body/DocFragment[3]/body/p[2]/text().0"


async def test_a_session_an_old_plugin_synced_without_page_views_gets_one(
    db_session: AsyncSession, test_book: Book
) -> None:
    synced_late = await create_test_reading_session(
        db_session,
        test_book,
        test_book.user_id,
        start_time=STARTED,
        minutes=30,
        start_xpoint=LATER,
        end_xpoint=EARLIER,
        offsets=SessionOffsets(CharacterOffset(5400), CharacterOffset(1200)),
    )

    await run_on(db_session, migration.synthesize_page_views)

    [view] = (
        await db_session.scalars(select(PageView).filter_by(reading_session_id=synced_late.id))
    ).all()
    assert (view.start_xpoint, view.start_offset) == (EARLIER, CharacterOffset(1200))
    assert (view.end_xpoint, view.end_offset) == (LATER, CharacterOffset(5400))
    assert view.duration_ms == 30 * 60_000
