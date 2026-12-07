"""Check that the ORM models describe the schema the migrations build.

Tests build their schema from the ORM (``create_all``) and production builds it
from the migrations, so a model that drifts from the migrations goes unnoticed:
the tests pass against a schema production does not have. ``alembic check``
does not close the gap, since it compares neither check constraints nor server
defaults by default.

This script builds the schema both ways in two scratch databases on a Postgres
server, snapshots each from the Postgres catalog and fails on any difference in
tables, columns (type, nullability, default), constraints (primary key, foreign
key, unique, check, exclusion), indexes or enum types. Column order is not
compared: a migration appends a column where a model declares it in place.
Three spellings that mean the same are also left out: the names of primary and
foreign keys, the name of the sequence behind a serial column, and
``CURRENT_TIMESTAMP`` against ``now()``.
Triggers, functions and collations are not compared.

The server is the one ``DATABASE_URL`` points at, in the environment or ``.env``.
Only the two scratch databases are created and dropped; the database the URL
names is left alone.

Usage: ``uv run python scripts/check_schema_drift.py`` (or ``make schema-drift-check``)
"""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Importing the models constructs Settings, which refuses to start without
# these. None of the values affect the schema.
os.environ.setdefault("ADMIN_PASSWORD", "schema-check-admin-password")
os.environ.setdefault("SECRET_KEY", "schema-check-secret-key-at-least-32-bytes-long")
os.environ.setdefault(
    "REFRESH_TOKEN_SECRET_KEY",
    "schema-check-refresh-token-secret-key-at-least-32-bytes-long",
)

import sqlalchemy as sa
from alembic.config import Config

from alembic import command
from src.config import get_settings
from src.models import Base

BACKEND_DIR = Path(__file__).resolve().parent.parent

MIGRATED_DATABASE = "crossbill_schema_drift_migrated"
ORM_DATABASE = "crossbill_schema_drift_orm"

# Differences that exist on purpose or await a fix: the label the check prints,
# then the definition on each side (None where the object is missing). An entry
# excuses exactly that pair, so further drift on a listed object still fails,
# and an entry that stops differing fails too.
KNOWN_DRIFT: dict[str, tuple[str | None, str | None]] = {
    # Deliberate: SQLite cannot build an HNSW index, so the model leaves it out
    # (see the Embedding model's docstring).
    "index embeddings.ix_embeddings_embedding_hnsw": (
        "CREATE INDEX ix_embeddings_embedding_hnsw ON public.embeddings"
        " USING hnsw (embedding vector_cosine_ops)",
        None,
    ),
    # The rest predates this check and awaits a fix in the model or a migration.
    # Migration 049 gives the counters and job_keys server defaults and makes
    # job_keys json; the model has no server defaults and declares jsonb.
    "column job_batches.completed_jobs": ("integer NOT NULL DEFAULT 0", "integer NOT NULL"),
    "column job_batches.failed_jobs": ("integer NOT NULL DEFAULT 0", "integer NOT NULL"),
    "column job_batches.job_keys": ("json NOT NULL DEFAULT '[]'::json", "jsonb NOT NULL"),
    # The migrations keep a unique constraint beside the unique index the model declares.
    "constraint chapter_digests.chapter_digests_chapter_id_key": ("UNIQUE (chapter_id)", None),
    # Migration 022 names the constraint; the model's unique=True leaves the name to Postgres.
    "constraint users.uq_user_email": ("UNIQUE (email)", None),
    "constraint users.users_email_key": (None, "UNIQUE (email)"),
    # index=True on a primary key in the model, never migrated.
    "index ai_usage_records.ix_ai_usage_records_id": (
        None,
        "CREATE INDEX ix_ai_usage_records_id ON public.ai_usage_records USING btree (id)",
    ),
    "index chapter_digests.ix_chapter_digests_id": (
        None,
        "CREATE INDEX ix_chapter_digests_id ON public.chapter_digests USING btree (id)",
    ),
    "index highlight_styles.ix_highlight_styles_id": (
        None,
        "CREATE INDEX ix_highlight_styles_id ON public.highlight_styles USING btree (id)",
    ),
    # GIN in migration 005, but the model's index=True builds a btree.
    "index highlights.ix_highlights_text_search_vector": (
        "CREATE INDEX ix_highlights_text_search_vector ON public.highlights"
        " USING gin (text_search_vector)",
        "CREATE INDEX ix_highlights_text_search_vector ON public.highlights"
        " USING btree (text_search_vector)",
    ),
    # Created by migrations 031 and 024, absent from the models.
    "index highlights.ix_highlights_user_book": (
        "CREATE INDEX ix_highlights_user_book ON public.highlights USING btree (user_id, book_id)",
        None,
    ),
    "index reading_sessions.ix_reading_sessions_start_time": (
        "CREATE INDEX ix_reading_sessions_start_time ON public.reading_sessions"
        " USING btree (start_time)",
        None,
    ),
}

# A schema as a flat mapping from a labelled object ("column books.title") to
# its definition as Postgres prints it.
type Snapshot = dict[str, str]

_SNAPSHOT_QUERIES = {
    "table": """
        SELECT c.relname, '', ''
        FROM pg_class c
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
    """,
    "column": """
        SELECT c.relname, a.attname,
               concat_ws(' ',
                   format_type(a.atttypid, a.atttypmod),
                   CASE WHEN a.attnotnull THEN 'NOT NULL' END,
                   'DEFAULT ' || regexp_replace(
                       replace(pg_get_expr(d.adbin, d.adrelid), 'CURRENT_TIMESTAMP', 'now()'),
                       '^nextval\\(.*\\)$', 'nextval(<own sequence>)'),
                   CASE a.attidentity
                       WHEN 'a' THEN 'GENERATED ALWAYS AS IDENTITY'
                       WHEN 'd' THEN 'GENERATED BY DEFAULT AS IDENTITY'
                   END,
                   CASE a.attgenerated
                       WHEN 's' THEN 'GENERATED STORED'
                       WHEN 'v' THEN 'GENERATED VIRTUAL'
                   END)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
          AND a.attnum > 0 AND NOT a.attisdropped
    """,
    # Not-null constraints (contype 'n') are compared as column nullability.
    # Primary and foreign keys are labelled by their definition, since Postgres
    # names them after the table, and a renamed table keeps the old names.
    "constraint": """
        SELECT c.relname,
               CASE WHEN con.contype IN ('p', 'f')
                    THEN pg_get_constraintdef(con.oid) ELSE con.conname END,
               CASE WHEN con.contype IN ('p', 'f')
                    THEN '' ELSE pg_get_constraintdef(con.oid) END
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        WHERE c.relnamespace = 'public'::regnamespace AND con.contype <> 'n'
    """,
    # An index that backs a constraint is compared as that constraint.
    "index": """
        SELECT c.relname, i.relname, pg_get_indexdef(x.indexrelid)
        FROM pg_index x
        JOIN pg_class i ON i.oid = x.indexrelid
        JOIN pg_class c ON c.oid = x.indrelid
        WHERE c.relnamespace = 'public'::regnamespace
          AND NOT EXISTS (
              SELECT 1 FROM pg_constraint con
              WHERE con.conindid = x.indexrelid AND con.contype IN ('p', 'u', 'x')
          )
    """,
    "enum": """
        SELECT t.typname, '', string_agg(e.enumlabel, ', ' ORDER BY e.enumsortorder)
        FROM pg_type t
        JOIN pg_enum e ON e.enumtypid = t.oid
        WHERE t.typnamespace = 'public'::regnamespace
        GROUP BY t.typname
    """,
}


def snapshot(connection: sa.Connection) -> Snapshot:
    """Read the public schema of a Postgres database, leaving out Alembic's own table."""
    result: Snapshot = {}
    for kind, query in _SNAPSHOT_QUERIES.items():
        for owner, name, definition in connection.execute(sa.text(query)):
            if owner == "alembic_version":
                continue
            label = f"{kind} {owner}.{name}" if name else f"{kind} {owner}"
            if label in result:
                msg = f"two objects share the label {label!r}"
                raise RuntimeError(msg)
            result[label] = definition
    return result


def drift_problems(
    migrated: Snapshot, orm: Snapshot, known_drift: dict[str, tuple[str | None, str | None]]
) -> list[str]:
    """Describe each difference between the two snapshots that ``known_drift`` does not excuse.

    A ``known_drift`` entry for an object that does not differ is a problem too.
    """
    problems: list[str] = []
    for label in sorted(migrated.keys() | orm.keys() | known_drift.keys()):
        in_migrations, in_orm = migrated.get(label), orm.get(label)
        if in_migrations == in_orm:
            if label in known_drift:
                problems.append(f"{label}: listed in KNOWN_DRIFT but no longer differs; remove it")
            continue
        if known_drift.get(label) == (in_migrations, in_orm):
            continue
        if in_orm is None:
            what = "only in the migrations"
        elif in_migrations is None:
            what = "only in the ORM"
        else:
            what = "differs"
        if label in known_drift:
            what += ", and not in the way KNOWN_DRIFT records"
        sides = [("migrations: ", in_migrations), ("ORM:        ", in_orm)]
        problems.append(
            f"{label}: {what}"
            + "".join(
                f"\n    {side}{definition}" for side, definition in sides if definition is not None
            )
        )
    return problems


@contextmanager
def _connection(url: sa.URL, isolation_level: str | None = None) -> Iterator[sa.Connection]:
    engine = sa.create_engine(url, isolation_level=isolation_level)
    try:
        with engine.begin() as connection:
            yield connection
    finally:
        # Left open, a pooled connection would block dropping the database.
        engine.dispose()


@contextmanager
def _scratch_database(server_url: sa.URL, name: str) -> Iterator[sa.URL]:
    """Create an empty database on the server and drop it on the way out."""
    drop = sa.text(f'DROP DATABASE IF EXISTS "{name}"')
    with _connection(server_url, "AUTOCOMMIT") as admin:
        admin.execute(drop)
        admin.execute(sa.text(f'CREATE DATABASE "{name}"'))
    try:
        yield server_url.set(database=name)
    finally:
        with _connection(server_url, "AUTOCOMMIT") as admin:
            admin.execute(drop)


def _migrated_snapshot(url: sa.URL) -> Snapshot:
    # alembic/env.py takes its URL from the environment.
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    with _connection(url) as connection:
        return snapshot(connection)


def _orm_snapshot(url: sa.URL) -> Snapshot:
    with _connection(url) as connection:
        # The migrations install pgvector themselves; create_all does not.
        connection.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(connection)
        return snapshot(connection)


def main() -> None:
    server_url = sa.make_url(get_settings().DATABASE_URL)
    if server_url.get_backend_name() != "postgresql":
        sys.exit(f"DATABASE_URL must name a Postgres server, not {server_url.get_backend_name()}.")
    with (
        _scratch_database(server_url, MIGRATED_DATABASE) as migrated_url,
        _scratch_database(server_url, ORM_DATABASE) as orm_url,
    ):
        orm = _orm_snapshot(orm_url)
        migrated = _migrated_snapshot(migrated_url)

    problems = drift_problems(migrated, orm, KNOWN_DRIFT)
    if problems:
        sys.stderr.write(
            "The ORM models and the migrations build different schemas:\n\n"
            + "\n".join(f"  {problem}" for problem in problems)
            + "\n\nBring the model and the migrations back in step, or record a deliberate"
            " difference in KNOWN_DRIFT in scripts/check_schema_drift.py.\n"
        )
        sys.exit(1)
    sys.stdout.write(
        f"ORM and migrations build the same schema ({len(migrated)} objects compared, "
        f"{len(KNOWN_DRIFT)} known differences).\n"
    )


if __name__ == "__main__":
    main()
