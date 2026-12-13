"""Learning domain exceptions."""

from src.domain.common.exceptions import ConflictError, EntityNotFoundError


class AIChatSessionNotFoundError(EntityNotFoundError):
    """Raised when an AI Chat Session cannot be found."""

    def __init__(self, ai_chat_session_id: int) -> None:
        super().__init__("AIChatSession", ai_chat_session_id)


class FlashcardNotFoundError(EntityNotFoundError):
    """Raised when a flashcard cannot be found."""

    def __init__(self, flashcard_id: int) -> None:
        super().__init__("Flashcard", flashcard_id)
        self.flashcard_id = flashcard_id


class FlashcardSuspendedError(ConflictError):
    """Raised when a review is recorded on a suspended flashcard."""

    def __init__(self, flashcard_id: int) -> None:
        super().__init__(f"Flashcard {flashcard_id} is suspended", {"flashcard_id": flashcard_id})
        self.flashcard_id = flashcard_id
