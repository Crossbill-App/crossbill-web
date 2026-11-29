"""Use case for the ratings and suspends a reading device queued since its last sync."""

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
class DeviceRating:
    flashcard_id: int
    review: FlashcardReview


@dataclass(frozen=True)
class DeviceSuspend:
    flashcard_id: int


@dataclass(frozen=True)
class DeviceReviewOutcome:
    applied: int
    ignored: int


class RecordDeviceFlashcardReviewsUseCase:
    def __init__(
        self,
        record_review_use_case: RecordFlashcardReviewUseCase,
        set_status_use_case: SetFlashcardStatusUseCase,
    ) -> None:
        self.record_review_use_case = record_review_use_case
        self.set_status_use_case = set_status_use_case

    async def record(
        self, user_id: int, entries: Sequence[DeviceRating | DeviceSuspend]
    ) -> DeviceReviewOutcome:
        """Apply each entry in order, ignoring those for a card that is gone or suspended."""
        applied = 0
        for entry in entries:
            try:
                await self._apply(user_id, entry)
            except (FlashcardNotFoundError, FlashcardSuspendedError) as e:
                logger.info(
                    "device_flashcard_entry_ignored",
                    flashcard_id=entry.flashcard_id,
                    reason=type(e).__name__,
                )
                continue
            applied += 1
        return DeviceReviewOutcome(applied=applied, ignored=len(entries) - applied)

    async def _apply(self, user_id: int, entry: DeviceRating | DeviceSuspend) -> None:
        if isinstance(entry, DeviceRating):
            await self.record_review_use_case.record_review(
                entry.flashcard_id, user_id, entry.review
            )
        else:
            await self.set_status_use_case.set_status(
                entry.flashcard_id, user_id, FlashcardStatus.SUSPENDED
            )
