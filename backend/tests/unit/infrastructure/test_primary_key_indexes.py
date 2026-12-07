"""No ORM table has an index that only repeats its primary key."""

from src.models import Base


def test_no_index_repeats_the_leading_columns_of_its_primary_key() -> None:
    """The primary key's own index already serves a lookup on its leading columns."""
    redundant = []
    for table in Base.metadata.tables.values():
        key = list(table.primary_key.columns)
        for index in table.indexes:
            columns = list(index.columns)
            if columns and columns == key[: len(columns)]:
                redundant.append(f"{table.name}.{index.name}")

    assert redundant == []
