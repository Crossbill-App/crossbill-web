"""Record where a reader has got to in a book they are reading in the browser."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import partial
from typing import Any

import structlog

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.page_view_placement import (
    PageViewLimits,
    place_reported_page_views,
)
from src.application.web_reader.epub_locations import (
    LocatorPageView,
    place_locator_page_view,
    place_or_refuse,
)
from src.application.web_reader.locators import Locator, PlacementConfidence
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.application.web_reader.protocols.web_reading_position_repository import (
    WebReadingPositionRepositoryProtocol,
)
from src.application.web_reader.services.session_assigner import SessionAssigner
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition
from src.domain.web_reader.exceptions import UnresolvablePositionError

logger = structlog.get_logger(__name__)

# The placements this will store a position from.
#
# A quote has to land in one place: ``AMBIGUOUS`` says it is in several and neither
# side of it settles which.
#
# A progression can only ever be approximate, and is taken anyway. That is the choice
# that matters: a page turn in a reflowable book arrives as an href and a fraction and
# nothing else, so refusing those would refuse to record reading at all. A Locator the
# book cannot place at all is still refused.
ACCEPTED_CONFIDENCE = frozenset({PlacementConfidence.EXACT, PlacementConfidence.APPROXIMATE})

# A failed batch is resent with the next write, so a screen can wait to be sent
# while the reader is away, but not for days.
PAGE_VIEW_RESEND_WINDOW = timedelta(days=1)


class SaveReadingPositionUseCase:
    """Store a reading position from the browser, and give its Page Views to sessions.

    The locator the navigator produced is resolved back to the canonical KOReader
    xpointer (ADR-0004 §2), graded against :data:`ACCEPTED_CONFIDENCE`, and kept beside
    it so the browser can be put back exactly where it was.

    The Page Views go to real ``reading_sessions`` rows, which is what lets browser
    reading reach the progress bar and the reading statistics without either knowing
    the web reader exists. Which session each joins is the :class:`SessionAssigner`'s
    to decide, by the Page View's own time.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        position_repository: WebReadingPositionRepositoryProtocol,
        session_assigner: SessionAssigner,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
        idle_gap: timedelta,
    ) -> None:
        self.book_repository = book_repository
        self.position_repository = position_repository
        self.session_assigner = session_assigner
        self.transaction = transaction
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service
        self.idle_gap = idle_gap

    async def save_reading_position(
        self,
        book_id: int,
        user_id: int,
        locator: Locator,
        stored_locator: Mapping[str, Any],
        recorded_at: datetime,
        now: datetime,
        page_views: list[LocatorPageView],
    ) -> WebReadingPosition:
        """Record the reader's position, returning what is now stored for the book.

        Everything is placed before the position is claimed, so a book that cannot be
        read stores nothing and the EPUB is parsed outside the claim. The Page Views
        are assigned whether or not this write wins the claim: a Page View is a fact
        about the past, so the order writes arrive in does not change where it goes.

        Args:
            book_id: The book being read.
            user_id: Whose reading this is.
            locator: The position, with hrefs already read back into the paths the
                publication uses internally.
            stored_locator: The same position as the browser sent it, kept verbatim so
                that handing it back needs no second translation.
            recorded_at: When the reader was at this position, by their own clock.
                Decides whether the write *moves* the stored position and nothing
                else. Clamped to ``now``, so a clock running fast wins the current
                race rather than freezing the position until it catches up.
            now: The server's clock, read once at the edge. Decides which of two
                writes is later.
            page_views: The screens shown since the last accepted write. One that
                cannot be placed, that stayed on screen longer than the idle gap, or
                that was shown before the reader's latest session began, is dropped.

        Raises:
            BookNotFoundError: If the user has no such book.
            UnresolvablePositionError: If the EPUB does not hold the place the locator
                names, or holds it too weakly.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        user = UserId(user_id)
        book = await self.book_repository.find_by_id(BookId(book_id), user)
        if book is None:
            raise BookNotFoundError(book_id)
        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )
        placement = await place_or_refuse(book_locations, locator, ACCEPTED_CONFIDENCE, book.id)
        # A reading position is a caret rather than a selection, so only the start of the
        # placement means anything.
        xpoint, offset = placement.xpoints.start, placement.offsets.start
        placed = await place_reported_page_views(
            book.id,
            page_views,
            partial(place_locator_page_view, book_locations),
            PageViewLimits(
                longest=self.idle_gap,
                shown_after=now - PAGE_VIEW_RESEND_WINDOW,
                shown_before=now,
            ),
        )

        recorded = await self.position_repository.record(
            WebReadingPosition.create(
                user_id=user,
                book_id=book.id,
                locator=stored_locator,
                xpoint=xpoint,
                offset=offset,
                written_at=now,
                recorded_at=min(as_aware(recorded_at), now),
            )
        )
        await self.session_assigner.assign_page_views(book.id, user, placed)
        await self.transaction.commit()

        if recorded is not None:
            return recorded
        # Overtaken, and so answered with what is stored rather than refused: the write
        # a closing tab sends and the one a page turn sends race by design.
        stored = await self.position_repository.find_for_book(book.id, user)
        if stored is None:
            raise UnresolvablePositionError("the position was overtaken and then removed")
        return stored
