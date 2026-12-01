"""Tests for migration 076, which is a caller and nothing else.

What it does is covered by ``test_readium_backfill``; what is left here is the
two properties the migration itself has to hold: that importing it drags in no
application code, and that it completes when the entry point it calls is gone.
"""

import logging
import sys

import pytest

from tests.alembic_revisions import load_revision, names_from_the_app

RUNNER_MODULE = "src.infrastructure.web_reader.readium_backfill"

migration = load_revision("076_readium_rows_for_existing_books.py")


def test_no_application_code_is_imported_at_module_level() -> None:
    assert names_from_the_app(migration) == []


def test_an_entry_point_that_cannot_be_imported_skips_the_run(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A later refactor may delete the use case; the upgrade must still complete."""
    # A ``None`` in ``sys.modules`` is how the import system spells "not there".
    monkeypatch.setitem(sys.modules, RUNNER_MODULE, None)  # pyright: ignore[reportArgumentType]

    with caplog.at_level(logging.INFO, logger="alembic.readium_backfill"):
        migration._run()

    assert [record.message for record in caplog.records if "skipped" in record.message] != []
