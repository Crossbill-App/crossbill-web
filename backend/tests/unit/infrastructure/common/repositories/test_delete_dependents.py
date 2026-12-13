"""The database must clean up after every row a single ``DELETE`` statement removes.

``BaseRepository.delete`` and ``TagStore`` delete that way, so the ORM unit of work
never sees the row's dependents: only a foreign key's ``ON DELETE`` rule reaches
them. These fail when a model deleted that way has dependents the database would
leave behind.
"""

import importlib
import pkgutil
from types import get_original_bases
from typing import Any, get_args, get_origin

from sqlalchemy import ForeignKey, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, RelationshipDirection, mapped_column
from sqlalchemy.orm import relationship as orm_relationship

import src.infrastructure
from src import models
from src.infrastructure.common.repositories import BaseRepository

type _Repository = type[BaseRepository[Any, Any]]


def _all_subclasses(cls: _Repository) -> list[_Repository]:
    direct = cls.__subclasses__()
    return direct + [sub for child in direct for sub in _all_subclasses(child)]


def models_deleted_through_the_base_repository() -> set[type[DeclarativeBase]]:
    """The ORM class of every repository that inherits ``BaseRepository.delete``."""
    for module in pkgutil.walk_packages(src.infrastructure.__path__, "src.infrastructure."):
        if ".repositories." in module.name:
            importlib.import_module(module.name)
    return {
        get_args(base)[1]
        for repository in _all_subclasses(BaseRepository)
        if repository.delete is BaseRepository.delete
        for base in get_original_bases(repository)
        if get_origin(base) is BaseRepository
    }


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


def test_every_model_deleted_in_one_statement_is_cleaned_up_by_the_database() -> None:
    deleted = models_deleted_through_the_base_repository() | {models.Tag, models.TagGroup}

    assert models.Bookmark in deleted
    assert {model.__name__: dependents_the_database_would_leave(model) for model in deleted} == {
        model.__name__: [] for model in deleted
    }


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
