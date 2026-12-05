"""Give every reading session without Page Views one covering its stored range

The Page View spans the session's two stored ends in book order, since a session
can stop earlier in the book than it began. It was shown at the session's start
and stayed for the whole session. It carries no marker: it counts toward Chapter
Coverage like any other.

Refuses to run, changing nothing, while a session without Page Views lacks an
xpoint or an offset.

Downgrade is a no-op: nothing tells these Page Views from recorded ones.

Revision ID: 097
Revises: 096
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "097"
down_revision: str | Sequence[str] | None = "096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

reading_sessions = sa.table(
    "reading_sessions",
    sa.column("id", sa.Integer),
    sa.column("start_time", sa.DateTime(timezone=True)),
    sa.column("end_time", sa.DateTime(timezone=True)),
    sa.column("start_xpoint", sa.Text),
    sa.column("end_xpoint", sa.Text),
    sa.column("start_offset", sa.Integer),
    sa.column("end_offset", sa.Integer),
)

page_views = sa.table(
    "page_views",
    sa.column("reading_session_id", sa.Integer),
    sa.column("start_xpoint", sa.Text),
    sa.column("end_xpoint", sa.Text),
    sa.column("start_offset", sa.Integer),
    sa.column("end_offset", sa.Integer),
    sa.column("shown_at", sa.DateTime(timezone=True)),
    sa.column("duration_ms", sa.BigInteger),
)

SESSIONS_WITHOUT_PAGE_VIEWS = (
    sa.select(reading_sessions)
    .where(
        ~sa.exists().where(page_views.c.reading_session_id == reading_sessions.c.id),
    )
    .order_by(reading_sessions.c.id)
)

RANGE_COLUMNS = ("start_xpoint", "end_xpoint", "start_offset", "end_offset")


def upgrade() -> None:
    _synthesize_page_views(op.get_bind())


def downgrade() -> None:
    """No-op: nothing tells the synthesized Page Views from recorded ones."""


def _synthesize_page_views(connection: sa.Connection) -> None:
    sessions = connection.execute(SESSIONS_WITHOUT_PAGE_VIEWS).all()
    _require_ranges(sessions)
    if sessions:
        connection.execute(page_views.insert(), [_page_view(session) for session in sessions])


def _require_ranges(sessions: Sequence[sa.Row[Any]]) -> None:
    unplaced = [
        session.id
        for session in sessions
        if any(getattr(session, column) is None for column in RANGE_COLUMNS)
    ]
    if unplaced:
        raise RuntimeError(
            "Cannot give every reading session a Page View:"
            f" {len(unplaced)} session(s) without Page Views lack an xpoint or an offset:"
            f" ids {', '.join(map(str, unplaced))}. Delete those sessions or fill in"
            " their range, then deploy this release again."
        )


def _page_view(session: sa.Row[Any]) -> dict[str, object]:
    (start_offset, start_xpoint), (end_offset, end_xpoint) = sorted(
        [
            (session.start_offset, session.start_xpoint),
            (session.end_offset, session.end_xpoint),
        ],
        key=lambda end: end[0],
    )
    return {
        "reading_session_id": session.id,
        "start_xpoint": start_xpoint,
        "end_xpoint": end_xpoint,
        "start_offset": start_offset,
        "end_offset": end_offset,
        "shown_at": session.start_time,
        "duration_ms": round((session.end_time - session.start_time).total_seconds() * 1000),
    }
