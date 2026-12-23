"""BookReflection entity for a reader's analytical-reading answers about a book."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from src.domain.common.aggregate_root import AggregateRoot
from src.domain.common.value_objects import BookId, BookReflectionId, NoteId, UserId
from src.domain.reflection.exceptions import NoteReusedInReflectionError


class ReflectionQuestion(StrEnum):
    """Adler's four analytical-reading questions, in the order a reader answers them."""

    WHAT_IS_IT_ABOUT = "what_is_it_about"
    WHAT_DOES_IT_SAY = "what_does_it_say"
    DO_I_AGREE = "do_i_agree"
    SO_WHAT = "so_what"


@dataclass
class BookReflection(AggregateRoot[BookReflectionId]):
    """A single reflection per book: the four analytical-reading answers.

    Each answer is backed by a full Note; a question missing from ``answers`` is
    still unanswered. ``note_ids`` link the term/concept notes the reader used to
    come to terms with the author. A note serves at most one role in a
    reflection: one answer, or one link.
    """

    id: BookReflectionId
    user_id: UserId
    book_id: BookId
    answers: Mapping[ReflectionQuestion, NoteId] = field(default_factory=dict)
    note_ids: tuple[NoteId, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        _require_one_role_per_note(self.answers, self.note_ids)

    def replace_notes(
        self, answers: Mapping[ReflectionQuestion, NoteId], note_ids: Sequence[NoteId]
    ) -> None:
        """Replace every answer and linked note at once."""
        _require_one_role_per_note(answers, note_ids)
        if answers == self.answers and tuple(note_ids) == self.note_ids:
            return
        self.answers = dict(answers)
        self.note_ids = tuple(note_ids)
        self.updated_at = datetime.now(UTC)

    @classmethod
    def create(cls, user_id: UserId, book_id: BookId) -> BookReflection:
        """Create a new, unanswered reflection (ID will be 0 until persisted)."""
        return cls(id=BookReflectionId.generate(), user_id=user_id, book_id=book_id)

    @classmethod
    def create_with_id(
        cls,
        *,
        id: BookReflectionId,
        user_id: UserId,
        book_id: BookId,
        answers: Mapping[ReflectionQuestion, NoteId],
        note_ids: Sequence[NoteId],
        created_at: datetime,
        updated_at: datetime,
    ) -> BookReflection:
        """Reconstitute a reflection from persistence."""
        return cls(
            id=id,
            user_id=user_id,
            book_id=book_id,
            answers=dict(answers),
            note_ids=tuple(note_ids),
            created_at=created_at,
            updated_at=updated_at,
        )


def _require_one_role_per_note(
    answers: Mapping[ReflectionQuestion, NoteId], note_ids: Sequence[NoteId]
) -> None:
    roles = Counter([*answers.values(), *note_ids])
    for note_id, count in roles.items():
        if count > 1:
            raise NoteReusedInReflectionError(note_id.value)
