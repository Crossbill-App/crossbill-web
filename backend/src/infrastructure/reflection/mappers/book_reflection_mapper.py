"""Mapper for BookReflection ORM ↔ Domain conversion."""

from collections.abc import Iterable

from src.domain.common.value_objects import BookId, BookReflectionId, NoteId, UserId
from src.domain.reflection.entities.book_reflection import BookReflection, ReflectionQuestion
from src.infrastructure.common.mappers import orm_id
from src.infrastructure.reflection.orm.book_reflection_model import (
    BookReflection as BookReflectionORM,
)

type NoteRole = tuple[int, str | None]
"""A ``book_reflection_notes`` row: the note id and the question it answers, if any."""


class BookReflectionMapper:
    """Mapper for BookReflection ORM ↔ Domain conversion."""

    def to_domain(
        self, orm_model: BookReflectionORM, note_roles: Iterable[NoteRole]
    ) -> BookReflection:
        """Convert ORM model and its note rows to a domain entity."""
        answers: dict[ReflectionQuestion, NoteId] = {}
        note_ids: list[NoteId] = []
        for note_id, question in note_roles:
            if question is None:
                note_ids.append(NoteId(note_id))
            else:
                answers[ReflectionQuestion(question)] = NoteId(note_id)
        return BookReflection.create_with_id(
            id=BookReflectionId(orm_model.id),
            user_id=UserId(orm_model.user_id),
            book_id=BookId(orm_model.book_id),
            answers=answers,
            note_ids=note_ids,
            created_at=orm_model.created_at,
            updated_at=orm_model.updated_at,
        )

    def to_orm(
        self,
        domain_entity: BookReflection,
        orm_model: BookReflectionORM | None = None,
    ) -> BookReflectionORM:
        """Convert domain entity scalar fields to ORM model.

        The note rows are synced separately by the repository.
        """
        if orm_model is None:
            orm_model = BookReflectionORM(id=orm_id(domain_entity.id))
        orm_model.user_id = domain_entity.user_id.value
        orm_model.book_id = domain_entity.book_id.value
        orm_model.updated_at = domain_entity.updated_at
        return orm_model

    def to_note_roles(self, domain_entity: BookReflection) -> set[NoteRole]:
        """The note rows a reflection's answers and linked notes are stored as."""
        answers: set[NoteRole] = {
            (note_id.value, question.value) for question, note_id in domain_entity.answers.items()
        }
        return answers | {(note_id.value, None) for note_id in domain_entity.note_ids}
