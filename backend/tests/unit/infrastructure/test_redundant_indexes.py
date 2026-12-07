"""No ORM table has a plain index that only repeats the leading columns of another index."""

import sqlalchemy as sa

from src.models import Base


def _is_partial(index: sa.Index) -> bool:
    return any(
        index.dialect_options[dialect]["where"] is not None for dialect in ("postgresql", "sqlite")
    )


def _is_plain_btree(index: sa.Index) -> bool:
    """A whole-table B-tree index over columns alone, the kind that serves its leading columns."""
    return (
        not _is_partial(index)
        and (index.dialect_options["postgresql"]["using"] or "btree") == "btree"
        and all(isinstance(expression, sa.Column) for expression in index.expressions)
    )


def _keys_other_than(index: sa.Index, table: sa.Table) -> list[list[sa.Column[object]]]:
    """The column lists of the table's key, unique constraints and other plain B-tree indexes."""
    constraints = [
        list(constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.PrimaryKeyConstraint | sa.UniqueConstraint)
    ]
    indexes = [
        list(other.columns)
        for other in table.indexes
        if other is not index and _is_plain_btree(other)
    ]
    return constraints + indexes


def test_no_plain_index_repeats_the_leading_columns_of_another_index() -> None:
    """A key, a unique constraint or a wider index already serves a lookup on its prefix."""
    redundant = []
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            if index.unique or not _is_plain_btree(index):
                continue
            columns = list(index.columns)
            if any(columns == key[: len(columns)] for key in _keys_other_than(index, table)):
                redundant.append(f"{table.name}.{index.name}")

    assert redundant == []
