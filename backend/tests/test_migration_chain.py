"""Guards on the Alembic revision chain."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def test_migrations_form_a_single_chain() -> None:
    """``alembic upgrade head`` refuses to run when two revisions share a parent."""
    heads = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_heads()

    assert len(heads) == 1, (
        f"Alembic has {len(heads)} heads: {sorted(heads)}. Point the later "
        "migration's down_revision at the earlier one."
    )
