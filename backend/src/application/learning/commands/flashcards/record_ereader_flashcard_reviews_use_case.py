"""Use case for the ratings and suspends an e-reader sends in a Push."""

from collections.abc import Sequence
from dataclasses import dataclass

import structlog

from src.application.learning.commands.flashcards.record_flashcard_review_use_case import (
    RecordFlashcardReviewUseCase,
)
from src.application.learning.commands.flashcards.set_flashcard_status_use_case import (
    SetFlashcardStatusUseCase,
)
from src.domain.learning.exceptions import FlashcardNotFoundError, FlashcardSuspendedError
from src.domain.learning.value_objects.flashcard_review import FlashcardReview
from src.domain.learning.value_objects.flashcard_status import FlashcardStatus

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class EreaderFlashcardReview:
    flashcard_id: int
    review: FlashcardReview


@dataclass(frozen=True)
class EreaderFlashcardSuspend:
    flashcard_id: int


class RecordEreaderFlashcardReviewsUseCase:
    def __init__(
        self,
        record_review_use_case: RecordFlashcardReviewUseCase,
        set_status_use_case: SetFlashcardStatusUseCase,
    ) -> None:
        self.record_review_use_case = record_review_use_case
        self.set_status_use_case = set_status_use_case

    async def record(
        self, user_id: int, items: Sequence[EreaderFlashcardReview | EreaderFlashcardSuspend]
    ) -> int:
        """Apply each item in order and count the applied; a gone or suspended flashcard's items are refused."""
        applied = 0
        for item in items:
            try:
                await self._apply(user_id, item)
                applied += 1
            except (FlashcardNotFoundError, FlashcardSuspendedError) as e:
                logger.info(
                    "ereader_flashcard_push_item_refused",
                    flashcard_id=item.flashcard_id,
                    reason=type(e).__name__,
                )
        return applied

    async def _apply(
        self, user_id: int, item: EreaderFlashcardReview | EreaderFlashcardSuspend
    ) -> None:
        if isinstance(item, EreaderFlashcardReview):
            await self.record_review_use_case.record_review(item.flashcard_id, user_id, item.review)
        else:
            await self.set_status_use_case.set_status(
                item.flashcard_id, user_id, FlashcardStatus.SUSPENDED
            )
