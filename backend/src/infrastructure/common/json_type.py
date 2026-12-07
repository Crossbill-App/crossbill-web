"""How JSON documents are stored: Python None is SQL NULL, never the JSON value null.

SQLAlchemy's default writes None as JSON ``null``, which satisfies NOT NULL and
is missed by ``IS NULL``. Every JSON column takes its type from here instead.
"""

from typing import Any

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON, TypeEngine


def json_type() -> JSON:
    """Plain JSON: the base of ``jsonb_type`` and of a column with its own Postgres variant."""
    return JSON(none_as_null=True)


def jsonb_type() -> TypeEngine[Any]:
    """JSONB on Postgres, JSON elsewhere."""
    return json_type().with_variant(JSONB(none_as_null=True), "postgresql")
