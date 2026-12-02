"""Loading an Alembic migration module in a test."""

import importlib.util
from pathlib import Path
from types import ModuleType

VERSIONS_DIR = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load_migration(filename: str) -> ModuleType:
    """Load a migration from its path, since ``alembic/versions`` is not a package."""
    spec = importlib.util.spec_from_file_location(Path(filename).stem, VERSIONS_DIR / filename)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
