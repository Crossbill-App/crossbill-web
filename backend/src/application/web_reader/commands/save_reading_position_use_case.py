"""Record where a reader has got to in a book they are reading in the browser."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from src.application.common.transaction import Transaction
from src.application.library.locations import (
    Locator,
    PlacementConfidence,
)
from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.reading.placement import Stop
from src.application.web_reader.epub_locations import place_or_refuse, read_epub_locations
from src.application.web_reader.page_view_reports import PageViewReport
from src.application.web_reader.protocols.web_reading_position_repository import (
    WebReadingPositionRepositoryProtocol,
)
from src.application.web_reader.services.open_session_tracker import (
    OpenSessionTracker,
    OpenSessionWrite,
)
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.reading.value_objects.reading_place import ReadingPlace
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition
from src.domain.web_reader.exceptions import UnresolvablePositionError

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


class SaveReadingPositionUseCase:
    """Store a reading position from the browser, and keep its reading session going.

    The locator the navigator produced is resolved back to the canonical KOReader
    xpointer (ADR-0004 §2), graded against :data:`ACCEPTED_CONFIDENCE`, and kept beside
    it so the browser can be put back exactly where it was.

    A real ``reading_sessions`` row is written too, which is what lets browser reading
    reach the progress bar and the reading statistics without either knowing the web
    reader exists. Which session a write belongs to is :class:`OpenSessionTracker`'s
    to say, which stores it through the recorder KOReader's sync uses.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        position_repository: WebReadingPositionRepositoryProtocol,
        tracker: OpenSessionTracker,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.position_repository = position_repository
        self.tracker = tracker
        self.transaction = transaction
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service

    async def save_reading_position(
        self,
        book_id: int,
        user_id: int,
        locator: Locator,
        stored_locator: Mapping[str, Any],
        recorded_at: datetime,
        now: datetime,
        page_views: list[PageViewReport],
        opening: bool = False,
        closing: bool = False,
    ) -> WebReadingPosition:
        """Record the reader's position, returning what is now stored for the book.

        The order of the writes is the whole of the concurrency story. The position
        is claimed first, in one conditional upsert, and the reading session is
        extended or begun only by the request that won that claim. The session pointer
        is attached under the same claim, so a write since overtaken changes nothing.
        Everything is committed once, at the end: a write that fails part-way leaves
        neither a position nor a session behind.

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
                race rather than freezing the position until it catches up -- which
                also bounds how much the idle-tab protection a client clock can
                defeat is worth.
            now: The server's clock, read once at the edge. Decides which of two
                writes is later, and is the clock a session's start and end are kept
                on.
            page_views: The screens shown since the last accepted write. They go to
                the session this write continues or ends, or else to the one it
                begins. One that cannot be placed, that stayed on screen longer than
                the idle gap, or that finds no Reading Session, is dropped.
            opening: Whether the book has just been opened at this position. Starts a
                new session whether or not the position moved.
            closing: Whether the reader is leaving the book. The position is stored and
                the session extended either way; this ends the session, and deletes it
                if its Page Views were on screen for less than the minimum.

        Raises:
            BookNotFoundError: If the user has no such book.
            UnresolvablePositionError: If the EPUB does not hold the place the locator
                names, or holds it too weakly.
            BookFileUnreadableError: If the stored EPUB cannot be read at all.
        """
        user = UserId(user_id)
        book = await self.book_repository.find_by_id(BookId(book_id), user)
        if book is None:
            raise BookNotFoundError(book_id)
        # Before the first write, so a book that cannot be read leaves nothing stored.
        book_locations = await read_epub_locations(
            book, self.file_repository, self.book_locations_service
        )
        placement = await place_or_refuse(book_locations, locator, ACCEPTED_CONFIDENCE, book.id)
        # A reading position is a caret rather than a selection, so only the start of the
        # placement means anything.
        xpoint, offset = placement.xpoints.start, placement.offsets.start
        placed = await self.tracker.place_page_views(
            book.id, book_locations, [report.reported_at(now) for report in page_views], now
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
        if recorded is None:
            # Overtaken, and so answered with what is stored rather than refused: the
            # write a closing tab sends and the one a page turn sends race by design.
            # Its Page Views still go to the session the stored position points at,
            # which is otherwise left alone.
            stored = await self.position_repository.find_for_book(book.id, user)
            if stored is None:
                raise UnresolvablePositionError("the position was overtaken and then removed")
            await self.tracker.take(
                OpenSessionWrite(
                    book_id=book.id,
                    user_id=user,
                    now=now,
                    open_session=stored.reading_session_id,
                    overtaken=True,
                    reached=None,
                    page_views=placed,
                    closing=closing,
                )
            )
            await self.transaction.commit()
            return stored

        # Only a write that moved the position says anything about *where* the reader
        # is; one that did not still says they are here, which is what extends the
        # session. Passing the stale position on would drag the session's progress back
        # to a page another tab left an hour ago. An opening write begins its session
        # where the book opened, whichever tab is further on.
        reached = (
            Stop(ReadingPlace(xpoint, offset), locator) if recorded.advanced or opening else None
        )
        session_id = await self.tracker.take(
            OpenSessionWrite(
                book_id=book.id,
                user_id=user,
                now=now,
                open_session=None if opening else recorded.position.reading_session_id,
                overtaken=False,
                reached=reached,
                page_views=placed,
                closing=closing,
            )
        )
        await self.position_repository.attach_session(recorded.position, session_id)
        await self.transaction.commit()
        return recorded.position
