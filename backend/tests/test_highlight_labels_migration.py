"""Migration 115 turns highlight styles into per-colour labels, row by row of the mapping table."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from tests.migrations import connection_to_schema, load_migration

migration = load_migration("115_highlight_labels.py")

metadata = sa.MetaData()
styles = sa.Table(
    "highlight_styles",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.Integer, nullable=False),
    sa.Column("book_id", sa.Integer),
    sa.Column("device_color", sa.String(50)),
    sa.Column("device_style", sa.String(50)),
    sa.Column("label", sa.String(255)),
    sa.Column("ui_color", sa.String(20)),
)
highlights = sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("highlight_style_id", sa.Integer),
    sa.Column("color", sa.String(50), nullable=False, server_default="gray"),
    sa.Column("drawing_style", sa.String(50), nullable=False, server_default="lighten"),
    sa.Column("deleted_at", sa.DateTime(timezone=True)),
)
# Only so that the new table's foreign keys have something to point at.
sa.Table("users", metadata, sa.Column("id", sa.Integer, primary_key=True))
sa.Table("books", metadata, sa.Column("id", sa.Integer, primary_key=True))

USER = 1
BOOK = 10


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to_schema(metadata) as connection:
        yield connection


def style(id: int, color: str | None, drawer: str | None, label: str | None, **columns: Any) -> Any:  # noqa: ANN401
    return {
        "id": id,
        "user_id": USER,
        "book_id": BOOK,
        "device_color": color,
        "device_style": drawer,
        "label": label,
        "ui_color": None,
        **columns,
    }


def highlights_under(style_id: int, count: int, first_id: int) -> list[dict[str, Any]]:
    return [
        {"id": first_id + offset, "highlight_style_id": style_id, "deleted_at": None}
        for offset in range(count)
    ]


def upgrade(connection: sa.Connection) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()


def labels(connection: sa.Connection) -> list[tuple[int, int | None, str, str]]:
    rows = connection.execute(
        sa.text(
            "SELECT user_id, book_id, color, label FROM highlight_labels"
            " ORDER BY user_id, book_id, color"
        )
    )
    return [tuple(row) for row in rows]


def test_a_labelled_style_becomes_the_label_of_its_scope_and_colour(
    connection: sa.Connection,
) -> None:
    connection.execute(
        styles.insert(),
        [
            style(1, "yellow", "lighten", "Key idea", ui_color="#ff0000"),
            style(2, "red", None, " Disagree "),
            style(3, "yellow", "lighten", "Important", book_id=None),
            style(4, "green", None, "Agree", book_id=None),
            style(5, "yellow", "lighten", "Someone else's", user_id=2, book_id=20),
        ],
    )

    upgrade(connection)

    assert labels(connection) == [
        (USER, None, "green", "Agree"),
        (USER, None, "yellow", "Important"),
        (USER, BOOK, "red", "Disagree"),
        (USER, BOOK, "yellow", "Key idea"),
        (2, 20, "yellow", "Someone else's"),
    ]


def test_of_styles_collapsing_onto_one_colour_the_colour_only_one_wins(
    connection: sa.Connection,
) -> None:
    connection.execute(
        styles.insert(),
        [
            style(1, "yellow", "lighten", "By lighten"),
            style(2, "yellow", None, "By colour"),
            style(3, "yellow", "underscore", "By underscore"),
        ],
    )
    connection.execute(highlights.insert(), highlights_under(1, 3, first_id=100))

    upgrade(connection)

    assert labels(connection) == [(USER, BOOK, "yellow", "By colour")]


def test_with_no_colour_only_style_the_one_with_the_most_live_highlights_wins(
    connection: sa.Connection,
) -> None:
    connection.execute(
        styles.insert(),
        [
            style(1, "yellow", "lighten", "Fewer"),
            style(2, "yellow", "underscore", "Most"),
            style(3, "yellow", "strikeout", "Only deleted ones"),
            style(4, "yellow", "lighten", "Global first", book_id=None),
            style(5, "yellow", "underscore", "Global second", book_id=None),
        ],
    )
    connection.execute(
        highlights.insert(),
        [
            *highlights_under(1, 1, first_id=100),
            *highlights_under(2, 2, first_id=200),
            *(
                {**row, "deleted_at": datetime(2024, 1, 1, tzinfo=UTC)}
                for row in highlights_under(3, 3, first_id=300)
            ),
        ],
    )

    upgrade(connection)

    assert labels(connection) == [
        (USER, None, "yellow", "Global first"),
        (USER, BOOK, "yellow", "Most"),
    ]


def test_a_label_on_a_drawing_style_alone_is_dropped_and_counted(
    connection: sa.Connection, caplog: pytest.LogCaptureFixture
) -> None:
    connection.execute(
        styles.insert(),
        [
            style(1, None, "underscore", "Underlined"),
            style(2, None, "strikeout", "Struck", book_id=None),
            style(3, None, None, "Nothing to hang on"),
            style(4, "yellow", "lighten", "Kept"),
        ],
    )

    with caplog.at_level("INFO"):
        upgrade(connection)

    assert labels(connection) == [(USER, BOOK, "yellow", "Kept")]
    assert "dropped 2 drawing-style-only labels" in caplog.text
    assert "1 labels on styles with neither colour nor drawing style" in caplog.text


def test_a_style_without_a_label_leaves_its_colour_and_drawing_style_on_its_highlights(
    connection: sa.Connection,
) -> None:
    connection.execute(
        styles.insert(),
        [
            style(1, "yellow", "underscore", None),
            style(2, "red", None, ""),
            style(3, None, None, None),
            style(4, "blue", "lighten", "Labelled"),
        ],
    )
    connection.execute(
        highlights.insert(),
        [
            # Drawn as the style says even where the columns had drifted from it.
            {"id": 10, "highlight_style_id": 1, "color": "gray", "drawing_style": "lighten"},
            {"id": 11, "highlight_style_id": 2, "color": "gray", "drawing_style": "strikeout"},
            {"id": 12, "highlight_style_id": 3, "color": "gray", "drawing_style": "lighten"},
            {"id": 13, "highlight_style_id": 4, "color": "gray", "drawing_style": "lighten"},
            {"id": 14, "highlight_style_id": None, "color": "olive", "drawing_style": "invert"},
        ],
    )

    upgrade(connection)

    drawn = connection.execute(
        sa.text("SELECT id, color, drawing_style FROM highlights ORDER BY id")
    )
    assert [tuple(row) for row in drawn] == [
        (10, "yellow", "underscore"),
        (11, "red", "strikeout"),
        (12, "gray", "lighten"),
        (13, "blue", "lighten"),
        (14, "olive", "invert"),
    ]
    assert labels(connection) == [(USER, BOOK, "blue", "Labelled")]


def test_one_scope_holds_one_label_per_colour_after_the_upgrade(
    connection: sa.Connection,
) -> None:
    upgrade(connection)
    insert = sa.text(
        "INSERT INTO highlight_labels (user_id, book_id, color, label)"
        " VALUES (:user_id, :book_id, 'yellow', 'x')"
    )
    connection.execute(insert, {"user_id": USER, "book_id": BOOK})
    connection.execute(insert, {"user_id": USER, "book_id": None})
    connection.execute(insert, {"user_id": 2, "book_id": None})

    for scope in (BOOK, None):
        with pytest.raises(IntegrityError):
            connection.execute(insert, {"user_id": USER, "book_id": scope})
