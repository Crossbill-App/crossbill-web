"""Drop where a reading session began and its pages, and require where it stopped

A Reading Session is its Page Views and the place the reader stopped. The start
xpoint, offset and Locator and both pages go. The stop's xpoint, offset and
Locator, and the device, become required.

Refuses to run, changing nothing, while a session lacks any of those four. A Locator
stored as the JSON value null counts as lacking.

Downgrade restores the dropped columns empty and makes the four optional again.

Revision ID: 100
Revises: 099
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "100"
down_revision: str | Sequence[str] | None = "099"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCATOR_JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

REQUIRED = {
    "end_xpoint": sa.Text(),
    "end_offset": sa.Integer(),
    "end_locator": _LOCATOR_JSON,
    "device_id": sa.String(100),
}

DROPPED = {
    "start_xpoint": sa.Text(),
    "start_offset": sa.Integer(),
    "start_locator": _LOCATOR_JSON,
    "start_page": sa.Integer(),
    "end_page": sa.Integer(),
}


def upgrade() -> None:
    """Refuse unless every session has its stop and device, then reshape the table."""
    _require_stops(op.get_bind())
    for name in DROPPED:
        op.drop_column("reading_sessions", name)
    for name, type_ in REQUIRED.items():
        op.alter_column("reading_sessions", name, existing_type=type_, nullable=False)


def downgrade() -> None:
    """Make the stop and device optional again and restore the dropped columns, empty."""
    for name, type_ in REQUIRED.items():
        op.alter_column("reading_sessions", name, existing_type=type_, nullable=True)
    for name, type_ in DROPPED.items():
        op.add_column("reading_sessions", sa.Column(name, type_, nullable=True))


def _require_stops(connection: sa.Connection) -> None:
    sessions = sa.table("reading_sessions", sa.column("id"), *map(sa.column, REQUIRED))
    missing: dict[str, sa.ColumnElement[bool]] = {
        name: sessions.c[name].is_(None) for name in REQUIRED
    }
    missing["end_locator"] |= sa.cast(sessions.c.end_locator, sa.Text) == "null"
    lacking = {
        name: connection.execute(sa.select(sessions.c.id).where(condition).order_by(sessions.c.id))
        .scalars()
        .all()
        for name, condition in missing.items()
    }
    found = [f"{name}: ids {', '.join(map(str, ids))}" for name, ids in lacking.items() if ids]
    if found:
        raise RuntimeError(
            "Cannot require where every reading session stopped and its device."
            f" Sessions lacking {'; '.join(found)}."
            " Delete those sessions, then deploy this release again."
        )
