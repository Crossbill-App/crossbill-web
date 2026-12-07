"""Migration 112's downgrade names each embedding's content again from its typed key.

The fill runs on a table of the shape the downgrade finds, since the current schema
has no content_type or content_id column.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("112_key_embeddings_by_typed_keys.py")

embeddings = sa.Table(
    "embeddings",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("content_type", sa.String(20)),
    sa.Column("content_id", sa.Integer),
    sa.Column("note_id", sa.Integer),
    sa.Column("highlight_id", sa.Integer),
    sa.Column("digest_id", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(embeddings) as connection:
        yield connection


def test_each_embedding_gets_the_type_and_id_of_its_set_key(connection: sa.Connection) -> None:
    connection.execute(
        embeddings.insert(),
        [
            {"id": 1, "note_id": 7, "highlight_id": None, "digest_id": None},
            {"id": 2, "note_id": None, "highlight_id": 9, "digest_id": None},
            {"id": 3, "note_id": None, "highlight_id": None, "digest_id": 4},
        ],
    )

    migration._fill_content_type_and_id(connection)

    filled = connection.execute(
        sa.select(embeddings.c.id, embeddings.c.content_type, embeddings.c.content_id).order_by(
            embeddings.c.id
        )
    )
    assert filled.all() == [(1, "note", 7), (2, "highlight", 9), (3, "digest", 4)]
