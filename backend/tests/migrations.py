"""Loading an Alembic migration module in a test, and the connections to run its steps on."""

import importlib.util
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

VERSIONS_DIR = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load_migration(filename: str) -> ModuleType:
    """Load a migration from its path, since ``alembic/versions`` is not a package."""
    spec = importlib.util.spec_from_file_location(Path(filename).stem, VERSIONS_DIR / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def connection_to_schema(metadata: sa.MetaData) -> Generator[sa.Connection]:
    """A connection to an empty in-memory database holding every table of ``metadata``."""
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection


@contextmanager
def connection_to(table: sa.Table) -> Generator[sa.Connection]:
    """A connection to an empty in-memory database holding only ``table``."""
    with connection_to_schema(table.metadata) as connection:
        yield connection


def index_columns(connection: sa.Connection) -> dict[str | None, list[str | None]]:
    """The columns of every index in the database, by index name."""
    inspector = sa.inspect(connection)
    return {
        index["name"]: index["column_names"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
    }


async def run_on[T](db_session: AsyncSession, step: Callable[[sa.Connection], T]) -> T:
    """Run a migration step on the connection of the test's database session."""
    return await db_session.run_sync(lambda session: step(session.connection()))
