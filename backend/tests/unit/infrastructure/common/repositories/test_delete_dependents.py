"""The database must clean up after any row a single ``DELETE`` statement removes.

Repositories and stores delete that way, so the ORM unit of work never sees the
row's dependents: only a foreign key's ``ON DELETE`` rule reaches them. These fail
when a model has dependents the database would leave behind.
"""

from sqlalchemy import ForeignKey, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, RelationshipDirection, mapped_column
from sqlalchemy.orm import relationship as orm_relationship

from src import models
from src.database import Base


def dependents_the_database_would_leave(orm_class: type[DeclarativeBase]) -> list[str]:
    """What a single ``DELETE`` of an ``orm_class`` row would leave behind."""
    left = [
        f"{foreign_key.parent.table.name}.{foreign_key.parent.name} has no ON DELETE rule"
        for other in orm_class.metadata.tables.values()
        for foreign_key in other.foreign_keys
        if foreign_key.column.table is orm_class.__table__ and foreign_key.ondelete is None
    ]
    for relation in inspect(orm_class).relationships:
        if not relation.cascade.delete:
            continue
        child_keys = [fk for _, column in relation.synchronize_pairs for fk in column.foreign_keys]
        cascades_in_the_database = (
            relation.direction is RelationshipDirection.ONETOMANY
            and bool(child_keys)
            and all((fk.ondelete or "").upper() == "CASCADE" for fk in child_keys)
        )
        if not cascades_in_the_database:
            left.append(f"{orm_class.__name__}.{relation.key} cascades deletes only in the ORM")
    return sorted(left)


def test_every_model_is_cleaned_up_after_by_the_database() -> None:
    every_model = {mapper.class_ for mapper in Base.registry.mappers}

    assert {models.Tag, models.TagGroup, models.Highlight} <= every_model
    assert {
        model.__name__: dependents_the_database_would_leave(model) for model in every_model
    } == {model.__name__: [] for model in every_model}


class _Sketch(DeclarativeBase):
    pass


class _Shelf(_Sketch):
    __tablename__ = "shelves"
    id: Mapped[int] = mapped_column(primary_key=True)
    loose_books: Mapped[list["_LooseBook"]] = orm_relationship(cascade="all, delete-orphan")
    tied_books: Mapped[list["_TiedBook"]] = orm_relationship(cascade="all, delete-orphan")


class _LooseBook(_Sketch):
    __tablename__ = "loose_books"
    id: Mapped[int] = mapped_column(primary_key=True)
    shelf_id: Mapped[int] = mapped_column(ForeignKey("shelves.id"))


class _TiedBook(_Sketch):
    __tablename__ = "tied_books"
    id: Mapped[int] = mapped_column(primary_key=True)
    shelf_id: Mapped[int] = mapped_column(ForeignKey("shelves.id", ondelete="CASCADE"))
    lender_id: Mapped[int | None] = mapped_column(ForeignKey("lenders.id", ondelete="SET NULL"))


class _Lender(_Sketch):
    __tablename__ = "lenders"
    id: Mapped[int] = mapped_column(primary_key=True)
    lent: Mapped[list[_TiedBook]] = orm_relationship(cascade="all, delete-orphan")


def test_a_foreign_key_without_on_delete_and_an_orm_only_cascade_are_both_reported() -> None:
    assert dependents_the_database_would_leave(_Shelf) == [
        "_Shelf.loose_books cascades deletes only in the ORM",
        "loose_books.shelf_id has no ON DELETE rule",
    ]


def test_an_orm_cascade_over_a_set_null_foreign_key_is_reported() -> None:
    assert dependents_the_database_would_leave(_Lender) == [
        "_Lender.lent cascades deletes only in the ORM"
    ]
