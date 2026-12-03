"""Tests for migrations 076 and 091, which are callers and nothing else.

What it does is covered by ``test_readium_backfill``; what is left here is the
two properties each migration itself has to hold: that importing it drags in no
application code, and that it completes when the entry point it calls is gone.
"""

import logging
import sys
from types import ModuleType

import pytest

from tests.migrations import load_migration

RUNNER_MODULE = "src.infrastructure.web_reader.readium_backfill"

MIGRATIONS = [
    load_migration("076_readium_rows_for_existing_books.py"),
    load_migration("091_rederive_locators.py"),
]
by_revision = pytest.mark.parametrize("migration", MIGRATIONS, ids=lambda m: m.revision)


@by_revision
def test_no_application_code_is_imported_at_module_level(migration: ModuleType) -> None:
    # Alembic imports every file under ``versions`` to build its revision graph.
    imported_from_app = [
        name
        for name, value in vars(migration).items()
        if str(getattr(value, "__module__", "") or "").startswith("src")
    ]
    assert imported_from_app == []


@by_revision
def test_an_entry_point_that_cannot_be_imported_skips_the_run(
    migration: ModuleType, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A later refactor may delete the use case; the upgrade must still complete."""
    # A ``None`` in ``sys.modules`` is how the import system spells "not there".
    monkeypatch.setitem(sys.modules, RUNNER_MODULE, None)  # pyright: ignore[reportArgumentType]

    with caplog.at_level(logging.INFO, logger="alembic.readium_backfill"):
        migration._run()

    assert [record.message for record in caplog.records if "skipped" in record.message] != []
