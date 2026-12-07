"""No ORM table has a plain index that only repeats the leading columns of a unique index."""

import sqlalchemy as sa

from src.models import Base


def _is_partial(index: sa.Index) -> bool:
    return any(
        index.dialect_options[dialect]["where"] is not None for dialect in ("postgresql", "sqlite")
    )


def _unique_keys(table: sa.Table) -> list[list[sa.Column[object]]]:
    """The column lists of the primary key, unique constraints and whole-table unique indexes.

    A partial unique index is left out: it holds only some rows, so it cannot stand in
    for a plain index on its leading columns.
    """
    constraints = [
        list(constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.PrimaryKeyConstraint | sa.UniqueConstraint)
    ]
    indexes = [
        list(index.columns) for index in table.indexes if index.unique and not _is_partial(index)
    ]
    return constraints + indexes


def test_no_plain_index_repeats_the_leading_columns_of_a_unique_index() -> None:
    """The index behind a key or unique constraint already serves a lookup on its prefix."""
    redundant = []
    for table in Base.metadata.tables.values():
        keys = _unique_keys(table)
        for index in table.indexes:
            columns = list(index.columns)
            if index.unique or _is_partial(index) or len(columns) != len(index.expressions):
                continue
            if any(columns == key[: len(columns)] for key in keys):
                redundant.append(f"{table.name}.{index.name}")

    assert redundant == []
