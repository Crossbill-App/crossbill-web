"""Loading an Alembic migration module in a test, and the connections to run its steps on."""

import importlib.util
from collections.abc import Callable, Iterator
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
def connection_to(table: sa.Table) -> Iterator[sa.Connection]:
    """A connection to an empty in-memory database holding only ``table``."""
    engine = sa.create_engine("sqlite://")
    table.metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection


async def run_on[T](db_session: AsyncSession, step: Callable[[sa.Connection], T]) -> T:
    """Run a migration step on the connection of the test's database session."""
    return await db_session.run_sync(lambda session: step(session.connection()))
