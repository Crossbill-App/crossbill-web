"""Store a missing highlight Locator as SQL NULL only

highlights.locator held a missing Locator in two forms: SQL NULL and the JSON value
null. The column now writes None as SQL NULL, and this turns the stored JSON nulls
into SQL NULL, so that ``locator IS NULL`` finds every highlight without a Locator.

Downgrade changes nothing: both forms read back as no Locator.

Revision ID: 106
Revises: 105
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "106"
down_revision: str | Sequence[str] | None = "105"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


highlights = sa.table("highlights", sa.column("locator", sa.JSON))


def _json_nulls_to_sql_null(connection: sa.Connection) -> None:
    # The text of a JSON null is 'null' in both JSONB (Postgres) and JSON (SQLite); a
    # JSON string "null" keeps its quotes and does not match.
    connection.execute(
        sa.update(highlights)
        .where(sa.cast(highlights.c.locator, sa.Text) == "null")
        .values(locator=sa.null())
    )


def upgrade() -> None:
    _json_nulls_to_sql_null(op.get_bind())


def downgrade() -> None:
    """Nothing to restore."""
