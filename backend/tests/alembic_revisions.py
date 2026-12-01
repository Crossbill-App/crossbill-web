"""Loading an Alembic revision file the way Alembic does, from its path.

``alembic/versions`` is not a package, so a revision cannot be imported by name.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load_revision(file_name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(Path(file_name).stem, VERSIONS / file_name)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def names_from_the_app(module: ModuleType) -> list[str]:
    """What the module holds from ``src``, which Alembic would import building its graph."""
    return [
        name
        for name, value in vars(module).items()
        if str(getattr(value, "__module__", "") or "").startswith("src")
    ]
