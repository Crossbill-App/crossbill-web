"""No ORM table indexes its primary key a second time."""

from src.models import Base


def test_no_table_has_an_index_on_exactly_its_primary_key() -> None:
    doubled = [
        f"{table.name}.{index.name}"
        for table in Base.metadata.tables.values()
        for index in table.indexes
        if list(index.columns) == list(table.primary_key.columns)
    ]

    assert doubled == []
