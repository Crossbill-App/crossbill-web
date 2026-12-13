"""Migration 097 gives every Reading Session without Page Views one covering its stored range.

The migration runs on tables of the shape it finds, since the current schema stores no
range for a session.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("097_synthesize_page_views.py")

type Place = tuple[str, int]

metadata = sa.MetaData()
reading_sessions = sa.Table(
    "reading_sessions",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
    sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
    sa.Column("start_xpoint", sa.Text),
    sa.Column("end_xpoint", sa.Text),
    sa.Column("start_offset", sa.Integer),
    sa.Column("end_offset", sa.Integer),
)
page_views = sa.Table(
    "page_views",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("reading_session_id", sa.ForeignKey("reading_sessions.id"), nullable=False),
    sa.Column("start_xpoint", sa.Text, nullable=False),
    sa.Column("end_xpoint", sa.Text, nullable=False),
    sa.Column("start_offset", sa.Integer, nullable=False),
    sa.Column("end_offset", sa.Integer, nullable=False),
    sa.Column("shown_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("duration_ms", sa.BigInteger, nullable=False),
)

STARTED = datetime(2025, 3, 4, 9, 30, tzinfo=UTC)
EARLIER: Place = ("/body/DocFragment[3]/body/p[2]/text().0", 1200)
LATER: Place = ("/body/DocFragment[5]/body/p[7]/text().14", 5400)
FURTHER: Place = ("/body/DocFragment[6]/body/p[1]/text().0", 7100)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(reading_sessions) as connection:
        yield connection


def session_from(
    connection: sa.Connection, id: int, start: Place | None, end: Place | None, minutes: int = 25
) -> int:
    """A session from ``start`` to ``end``, or one without that stored end when ``None``."""
    connection.execute(
        reading_sessions.insert().values(
            id=id,
            start_time=STARTED,
            end_time=STARTED + timedelta(minutes=minutes),
            start_xpoint=start[0] if start else None,
            start_offset=start[1] if start else None,
            end_xpoint=end[0] if end else None,
            end_offset=end[1] if end else None,
        )
    )
    return id


def page_views_of(connection: sa.Connection, session_id: int) -> list[sa.Row[tuple[object, ...]]]:
    return list(
        connection.execute(
            sa.select(page_views)
            .where(page_views.c.reading_session_id == session_id)
            .order_by(page_views.c.id)
        )
    )


def ends_of(view: sa.Row[tuple[object, ...]]) -> tuple[Place, Place]:
    return (view.start_xpoint, view.start_offset), (view.end_xpoint, view.end_offset)


def test_a_reading_session_without_page_views_gets_one_spanning_its_range_for_its_whole_duration(
    connection: sa.Connection,
) -> None:
    session = session_from(connection, 1, EARLIER, LATER, minutes=25)

    migration._synthesize_page_views(connection)

    [view] = page_views_of(connection, session)
    assert ends_of(view) == (EARLIER, LATER)
    # SQLite hands a stored moment back without its zone.
    assert view.shown_at.replace(tzinfo=UTC) == STARTED
    assert view.duration_ms == 25 * 60_000


def test_a_reading_session_that_stopped_earlier_in_the_book_than_it_began_gets_its_ends_in_book_order(
    connection: sa.Connection,
) -> None:
    backward = session_from(connection, 1, LATER, EARLIER, minutes=40)
    forward = session_from(connection, 2, LATER, FURTHER)

    migration._synthesize_page_views(connection)

    [backward_view] = page_views_of(connection, backward)
    [forward_view] = page_views_of(connection, forward)
    assert (ends_of(backward_view), backward_view.duration_ms) == ((EARLIER, LATER), 40 * 60_000)
    assert (ends_of(forward_view), forward_view.duration_ms) == ((LATER, FURTHER), 25 * 60_000)


def test_a_reading_session_that_already_has_page_views_is_left_as_it_is(
    connection: sa.Connection,
) -> None:
    session = session_from(connection, 1, EARLIER, LATER)
    connection.execute(
        page_views.insert().values(
            id=7,
            reading_session_id=session,
            start_xpoint=LATER[0],
            end_xpoint=LATER[0],
            start_offset=LATER[1],
            end_offset=LATER[1],
            shown_at=STARTED,
            duration_ms=4000,
        )
    )

    migration._synthesize_page_views(connection)

    assert [view.id for view in page_views_of(connection, session)] == [7]


def test_a_reading_session_without_page_views_or_a_stored_range_stops_the_migration(
    connection: sa.Connection,
) -> None:
    placed = session_from(connection, 1, EARLIER, LATER)
    session_from(connection, 2, None, None)

    with pytest.raises(RuntimeError, match=r"ids 2\."):
        migration._synthesize_page_views(connection)
    assert page_views_of(connection, placed) == []


def test_a_reading_session_without_page_views_lasting_longer_than_a_day_stops_the_migration(
    connection: sa.Connection,
) -> None:
    left_open = session_from(connection, 1, EARLIER, LATER, minutes=24 * 60 + 1)

    with pytest.raises(RuntimeError, match=r"ids 1\."):
        migration._synthesize_page_views(connection)
    assert page_views_of(connection, left_open) == []
