"""Reflection domain exceptions."""

from src.domain.common.exceptions import EntityNotFoundError, InvariantViolationError


class BookReflectionNotFoundError(EntityNotFoundError):
    """Raised when a book reflection cannot be found."""

    def __init__(self, book_reflection_id: int) -> None:
        super().__init__("BookReflection", book_reflection_id)
        self.book_reflection_id = book_reflection_id


class NoteReusedInReflectionError(InvariantViolationError):
    """Raised when one note would serve as two answers, or as an answer and a link."""

    def __init__(self, note_id: int) -> None:
        super().__init__("BookReflection", f"note {note_id} serves more than one role")
        self.note_id = note_id
