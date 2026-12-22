"""Reading module domain exceptions."""

from src.domain.common.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)


class BookNotFoundError(EntityNotFoundError):
    """Raised when a book cannot be found."""

    def __init__(self, book_id: int | str) -> None:
        super().__init__("Book", book_id)


class ReadingSessionNotFoundError(EntityNotFoundError):
    """Raised when a Reading Session cannot be found."""

    def __init__(self, reading_session_id: int) -> None:
        super().__init__("ReadingSession", reading_session_id)


class HighlightNotFoundError(EntityNotFoundError):
    """Raised when a highlight cannot be found."""

    def __init__(self, highlight_id: int) -> None:
        super().__init__("Highlight", highlight_id)


class BookmarkNotFoundError(EntityNotFoundError):
    """Raised when a bookmark cannot be found."""

    def __init__(self, bookmark_id: int) -> None:
        super().__init__("Bookmark", bookmark_id)


class ChapterNotFoundError(EntityNotFoundError):
    """Raised when a chapter cannot be found."""

    def __init__(self, chapter_id: int) -> None:
        super().__init__("Chapter", chapter_id)


class ChapterTooShortToDigestError(BusinessRuleViolationError):
    """Raised when a chapter has too little text for a meaningful digest."""

    def __init__(self, chapter_id: int) -> None:
        super().__init__(
            rule="chapter_long_enough_to_digest",
            message=f"Chapter {chapter_id} is too short to generate a meaningful digest",
        )


class ChapterDigestNotFoundError(EntityNotFoundError):
    """Raised when a chapter's digest cannot be found."""

    def __init__(self, chapter_id: int) -> None:
        super().__init__("ChapterDigest", chapter_id)


class DigestQuestionNotFoundError(EntityNotFoundError):
    """Raised when a chapter's digest has no question with the given id."""

    def __init__(self, question_id: int) -> None:
        super().__init__("DigestQuestion", question_id)


class DigestQuestionUnansweredError(ConflictError):
    """Raised when something needs the user's answer to a digest question they left blank."""

    def __init__(self, question_id: int) -> None:
        super().__init__(
            f"DigestQuestion {question_id} is unanswered", {"question_id": question_id}
        )


class TagFromAnotherBookError(BusinessRuleViolationError):
    """Raised when tagging a highlight with a tag of another book."""

    def __init__(self, highlight_id: int) -> None:
        super().__init__(
            rule="tag_of_highlights_book",
            message=f"Highlight {highlight_id} cannot take a tag of another book",
        )


class DuplicateHighlightError(ConflictError):
    """Raised when attempting to create a duplicate highlight."""

    def __init__(self, content_hash: str) -> None:
        super().__init__(
            f"Duplicate highlight with hash {content_hash}",
            {"content_hash": content_hash},
        )
