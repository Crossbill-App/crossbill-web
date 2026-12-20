"""Recording Analytics Events through one set of rules."""

from src.application.analytics.protocols.analytics_consent_repository import (
    AnalyticsConsentRepositoryProtocol,
)
from src.application.analytics.protocols.analytics_event_repository import (
    AnalyticsEventRepositoryProtocol,
)
from src.application.common.ownership import require_book
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.domain.analytics.entities.analytics_event import AnalyticsEvent
from src.domain.analytics.exceptions import (
    AnalyticsConsentNotGrantedError,
    AnalyticsDisabledError,
)
from src.domain.reading.exceptions import ChapterNotFoundError
from src.feature_flags import is_analytics_enabled


class AnalyticsEventRecorder:
    """The only way an Analytics Event is stored: with analytics on and the User's consent."""

    def __init__(
        self,
        analytics_consent_repository: AnalyticsConsentRepositoryProtocol,
        analytics_event_repository: AnalyticsEventRepositoryProtocol,
        book_repository: BookRepositoryProtocol,
        chapter_repository: ChapterRepositoryProtocol,
    ) -> None:
        self.analytics_consent_repository = analytics_consent_repository
        self.analytics_event_repository = analytics_event_repository
        self.book_repository = book_repository
        self.chapter_repository = chapter_repository

    async def record(self, event: AnalyticsEvent) -> None:
        """Store the event if its User may be recorded and has its Book and the Chapter in it."""
        if not is_analytics_enabled():
            raise AnalyticsDisabledError
        if await self.analytics_consent_repository.find(event.user_id) is None:
            raise AnalyticsConsentNotGrantedError
        await self._require_users_book_and_chapter(event)
        await self.analytics_event_repository.add(event)

    async def _require_users_book_and_chapter(self, event: AnalyticsEvent) -> None:
        if event.chapter_id is not None:
            chapter = await self.chapter_repository.find_by_id(event.chapter_id, event.user_id)
            if chapter is None or chapter.book_id != event.book_id:
                raise ChapterNotFoundError(event.chapter_id.value)
        elif event.book_id is not None:
            await require_book(self.book_repository, event.book_id, event.user_id)
