"""Give every reading session without Page Views one covering its stored range

The Page View spans the session's two stored ends in book order, since a session
can stop earlier in the book than it began. It was shown at the session's start
and stayed for the whole session. It carries no marker: it counts toward Chapter
Coverage like any other.

Refuses to run, changing nothing, while a session without Page Views lacks an
xpoint or an offset, or ends before it starts or more than a day after.

Revision ID: 097
Revises: 096
"""

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "097"
down_revision: str | Sequence[str] | None = "096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LONGEST_PAGE_VIEW = timedelta(days=1)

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
    .where(~sa.exists().where(page_views.c.reading_session_id == reading_sessions.c.id))
    .order_by(reading_sessions.c.id)
)


def upgrade() -> None:
    _synthesize_page_views(op.get_bind())


def downgrade() -> None:
    """No-op: nothing tells the synthesized Page Views from recorded ones."""


def _synthesize_page_views(connection: sa.Connection) -> None:
    sessions = connection.execute(SESSIONS_WITHOUT_PAGE_VIEWS).all()
    synthesized = {session.id: _page_view(session) for session in sessions}
    views = [view for view in synthesized.values() if view is not None]
    refused = [id for id, view in synthesized.items() if view is None]
    if refused:
        raise RuntimeError(
            "Cannot give every reading session a Page View:"
            f" {len(refused)} session(s) without Page Views lack an xpoint or an offset,"
            " or end before they start or more than a day after:"
            f" ids {', '.join(map(str, refused))}."
            " Delete those sessions or correct them, then deploy this release again."
        )
    if views:
        connection.execute(page_views.insert(), views)


def _page_view(session: sa.Row[Any]) -> dict[str, object] | None:
    """The one Page View the session gets, ``None`` when it cannot have one."""
    if None in (session.start_xpoint, session.end_xpoint, session.start_offset, session.end_offset):
        return None
    duration = session.end_time - session.start_time
    if not timedelta(0) <= duration <= LONGEST_PAGE_VIEW:
        return None
    (start_offset, start_xpoint), (end_offset, end_xpoint) = sorted(
        [(session.start_offset, session.start_xpoint), (session.end_offset, session.end_xpoint)],
        key=lambda end: end[0],
    )
    return {
        "reading_session_id": session.id,
        "start_xpoint": start_xpoint,
        "end_xpoint": end_xpoint,
        "start_offset": start_offset,
        "end_offset": end_offset,
        "shown_at": session.start_time,
        "duration_ms": duration // timedelta(milliseconds=1),
    }
