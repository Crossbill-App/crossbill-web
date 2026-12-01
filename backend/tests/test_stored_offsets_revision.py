"""Tests for migration 087, which runs the stored-offsets recomputation and nothing else.

What the run does is covered by ``test_stored_offsets_migration``; what is left here
is what the revision itself has to hold. The entry point is replaced by a recorder,
and the revision runs inside a real Alembic context over a SQLite file.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import pytest
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from tests.alembic_revisions import VERSIONS, load_revision, names_from_the_app

RUNNER_MODULE = "src.infrastructure.library.migrations.stored_offsets_migration"

migration = load_revision("087_recompute_character_offsets.py")


class RecordingRunner:
    """Stands in for the entry point, recording the database URL of every run."""

    def __init__(self) -> None:
        self.database_urls: list[str] = []
        self.failure: Exception | None = None

    async def run_stored_offsets_migration(self, database_url: str) -> str:
        self.database_urls.append(database_url)
        if self.failure is not None:
            raise self.failure
        return "report"


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> RecordingRunner:
    recorder = RecordingRunner()
    entry_point = ModuleType(RUNNER_MODULE)
    setattr(entry_point, "run_stored_offsets_migration", recorder.run_stored_offsets_migration)  # noqa: B010
    monkeypatch.setitem(sys.modules, RUNNER_MODULE, entry_point)
    return recorder


@contextmanager
def alembic_upgrade(url: str, offline: bool = False) -> Iterator[None]:
    """The context Alembic runs a revision's ``upgrade`` in, online or writing SQL."""
    config = Config()
    config.set_main_option("script_location", str(VERSIONS.parent))
    with EnvironmentContext(config, ScriptDirectory.from_config(config)) as environment:
        if offline:
            environment.configure(url=url, as_sql=True)
            with Operations.context(environment.get_context()):
                yield
            return
        engine = create_engine(url)
        try:
            with engine.connect() as connection:
                environment.configure(connection=connection)
                with Operations.context(environment.get_context()):
                    yield
        finally:
            engine.dispose()


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'alembic.db'}"


def test_no_application_code_is_imported_at_module_level() -> None:
    assert names_from_the_app(migration) == []


def test_the_run_recomputes_the_database_alembic_is_connected_to(
    runner: RecordingRunner, database_url: str
) -> None:
    with alembic_upgrade(database_url):
        migration.upgrade()

    assert runner.database_urls == [database_url]


def test_offline_mode_skips_the_run(runner: RecordingRunner, database_url: str) -> None:
    with alembic_upgrade(database_url, offline=True):
        migration.upgrade()

    assert runner.database_urls == []


def test_a_failed_run_fails_the_upgrade(runner: RecordingRunner, database_url: str) -> None:
    runner.failure = RuntimeError("an unreadable EPUB")

    with alembic_upgrade(database_url), pytest.raises(RuntimeError, match="an unreadable EPUB"):
        migration.upgrade()

    assert runner.database_urls == [database_url]
