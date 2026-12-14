"""Record the Page Views the Web Reader showed of a book."""

from datetime import datetime, timedelta
from functools import partial

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.page_view_placement import (
    PageViewLimits,
    place_received_page_views,
)
from src.application.web_reader.locator_placement import (
    LocatorPageView,
    place_locator_page_view,
)
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.application.web_reader.services.reading_session_assigner import ReadingSessionAssigner
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError

# The Page Views of a failed write are resent with the next one, so a Page View can wait
# to be sent while the reader is away, but not for days.
PAGE_VIEW_RESEND_WINDOW = timedelta(days=1)


class RecordPageViewsUseCase:
    """Place the Web Reader's Page Views and give them to Reading Sessions.

    The Page Views go to real ``reading_sessions`` rows, which is what lets Web Reader
    reading reach the progress bar, the reading statistics and resume without any of
    them knowing the Web Reader exists. Which Reading Session each is assigned to is the
    :class:`ReadingSessionAssigner`'s to decide, by the Page View's own time.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        reading_session_assigner: ReadingSessionAssigner,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
        idle_gap: timedelta,
    ) -> None:
        self.book_repository = book_repository
        self.reading_session_assigner = reading_session_assigner
        self.transaction = transaction
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service
        self.idle_gap = idle_gap

    async def record_page_views(
        self,
        book_id: int,
        user_id: int,
        now: datetime,
        page_views: list[LocatorPageView],
    ) -> None:
        """Store the Page Views the book can place, refusing the rest.

        Everything is placed before the Book is locked, so the EPUB is parsed outside
        the lock.

        Args:
            book_id: The book being read.
            user_id: Whose reading this is.
            now: The server's clock, read once at the edge.
            page_views: The Page Views shown since the last accepted write. One that
                cannot be placed, that stayed on screen longer than the idle gap, or
                that was shown before the reader's latest Reading Session began, is
                refused.

        Raises:
            BookNotFoundError: If the user has no such book.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        user = UserId(user_id)
        book = await self.book_repository.find_by_id(BookId(book_id), user)
        if book is None:
            raise BookNotFoundError(book_id)
        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )
        placed = await place_received_page_views(
            book.id,
            page_views,
            partial(place_locator_page_view, book_locations),
            PageViewLimits(
                idle_gap=self.idle_gap,
                shown_after=now - PAGE_VIEW_RESEND_WINDOW,
                shown_before=now,
            ),
        )
        await self.reading_session_assigner.assign_page_views(book.id, user, placed)
        await self.transaction.commit()
