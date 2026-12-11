"""Record where a reader has got to in a book they are reading in the browser."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog

from src.application.library.locations import (
    Locator,
    PlacementConfidence,
)
from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.reading.placement import Stop
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.application.reading.services.page_view_placement import (
    LocatorPageView,
    PageViewLimits,
    place_reported_page_views,
)
from src.application.web_reader.epub_locations import place_or_refuse, read_epub_locations
from src.application.web_reader.protocols.web_reading_position_repository import (
    WebReadingPositionRepositoryProtocol,
)
from src.config import get_settings
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import BookNotFoundError, ReadingSessionNotFoundError
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace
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


def _drop(book_id: BookId, page_views: list[PageView]) -> None:
    for page_view in page_views:
        logger.warning(
            "dropping_page_view",
            book_id=book_id.value,
            reason="no_session",
            shown_at=page_view.shown_at,
        )


@dataclass(frozen=True)
class _Begun:
    """A sitting this write begins, which the store has not seen, and where it stopped."""

    session: ReadingSession
    stop: Stop


@dataclass(frozen=True)
class _Continued:
    """A stored sitting this write extends, and where it now stops if that moved."""

    session: ReadingSession
    stop: Stop | None


def _begun_at(
    book_id: BookId,
    user_id: UserId,
    now: datetime,
    place: ReadingPlace,
    page_views: list[PageView],
) -> ReadingSession:
    session = ReadingSession.create(
        user_id=user_id,
        book_id=book_id,
        start_time=now,
        end_time=now,
        device_id=WEB_READER_DEVICE_ID,
        page_views=page_views,
    )
    session.stopped_at = place
    return session


class SaveReadingPositionUseCase:
    """Store a reading position from the browser, and keep its reading session going.

    The locator the navigator produced is resolved back to the canonical KOReader
    xpointer (ADR-0004 §2), graded against :data:`ACCEPTED_CONFIDENCE`, and kept beside
    it so the browser can be put back exactly where it was.

    A real ``reading_sessions`` row is written too, which is what lets browser reading
    reach the progress bar and the reading statistics without either knowing the web
    reader exists (ADR-0004, Amendments 3, 10, 15 and 19). Opening the book starts a sitting,
    each write after that extends it wherever in the book it lands, a gap longer than
    ``WEB_READING_SESSION_IDLE_SECONDS`` starts a new one, and a reader who closes the
    book ends theirs by saying so -- which deletes it if it fails the filters a
    KOReader session must pass to be stored.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        position_repository: WebReadingPositionRepositoryProtocol,
        session_repository: ReadingSessionRepositoryProtocol,
        file_repository: FileRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.position_repository = position_repository
        self.session_repository = session_repository
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service
        settings = get_settings()
        self.idle_gap = timedelta(seconds=settings.WEB_READING_SESSION_IDLE_SECONDS)
        self.minimum_reading_time = timedelta(seconds=settings.MINIMUM_READING_SESSION_DURATION)

    async def save_reading_position(
        self,
        book_id: int,
        user_id: int,
        locator: Locator,
        stored_locator: Mapping[str, Any],
        recorded_at: datetime,
        now: datetime,
        page_views: list[LocatorPageView],
        opening: bool = False,
        closing: bool = False,
    ) -> WebReadingPosition:
        """Record the reader's position, returning what is now stored for the book.

        The order of the two writes is the whole of the concurrency story. The
        position is claimed first, in one conditional upsert, and the reading session
        is written only by the request that won that claim -- so no session row can be
        left behind by a position write that did not happen. The session pointer is
        attached under the same claim, so a write since overtaken changes nothing.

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
                the sitting this write continues or ends, or else to the one it
                begins. One that cannot be placed, that stayed on screen longer than
                the idle gap, or that finds no Reading Session, is dropped.
            opening: Whether the book has just been opened at this position. Starts a
                new sitting whether or not the position moved.
            closing: Whether the reader is leaving the book. The position is stored and
                the session extended either way; this ends the sitting, and deletes it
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
        placed = await place_reported_page_views(
            book_locations,
            book.id,
            page_views,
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
        if recorded is None:
            # Overtaken, and so answered with what is stored rather than refused: the
            # write a closing tab sends and the one a page turn sends race by design.
            # Its Page Views still go to the session the stored position points at,
            # which is otherwise left alone.
            stored = await self.position_repository.find_for_book(book.id, user)
            if stored is None:
                raise UnresolvablePositionError("the position was overtaken and then removed")
            await self._give_to_stored_session(book.id, user, stored.reading_session_id, placed)
            return stored

        # Only a write that moved the position says anything about *where* the reader
        # is; one that did not still says they are here, which is what extends the
        # sitting. Passing the stale position on would drag the session's progress back
        # to a page another tab left an hour ago. An opening write begins its sitting
        # where the book opened, whichever tab is further on.
        reached = (
            Stop(ReadingPlace(xpoint, offset), locator) if recorded.advanced or opening else None
        )
        sitting = await self._continue_session(
            book_id=book.id,
            user_id=user,
            was_open=None if opening else recorded.position.reading_session_id,
            now=now,
            reached=reached,
            page_views=placed,
        )
        session_id = await self._store_session(sitting, closing)
        await self.position_repository.attach_session(
            recorded.position, None if closing else session_id
        )
        return recorded.position

    async def _continue_session(
        self,
        book_id: BookId,
        user_id: UserId,
        was_open: ReadingSessionId | None,
        now: datetime,
        reached: Stop | None,
        page_views: list[PageView],
    ) -> _Continued | _Begun | None:
        """The sitting this position belongs to, extended to it or begun at it.

        After an idle gap the old sitting takes the write's Page Views unextended, and
        the next begins with none. ``None`` when there is nothing to record: a write
        that moved no position and found no sitting open is a tab closing on a page
        another tab has long since left, and a sitting of its own would be a fiction.
        """
        last = await self._last_session(was_open, user_id)
        if last is not None and not self._has_gone_idle(last, now):
            last.extend_to(now, place=reached.place if reached else None)
            last.record_page_views(page_views)
            return _Continued(last, reached)
        if last is not None:
            await self._add_to_stored(last, page_views)
            page_views = []

        if reached is None:
            _drop(book_id, page_views)
            return None
        session = _begun_at(book_id, user_id, now, reached.place, page_views)
        return _Begun(session, reached)

    async def _give_to_stored_session(
        self,
        book_id: BookId,
        user_id: UserId,
        session_id: ReadingSessionId | None,
        page_views: list[PageView],
    ) -> None:
        if not page_views:
            return
        session = await self._last_session(session_id, user_id)
        if session is None:
            _drop(book_id, page_views)
        else:
            # The write that overtook this one may be updating the session row.
            await self._add_to_stored(session, page_views)

    async def _add_to_stored(self, session: ReadingSession, page_views: list[PageView]) -> None:
        """Store Page Views on a stored session without rewriting its row."""
        session.record_page_views(page_views)
        await self.session_repository.add_page_views(session)

    async def _store_session(
        self,
        sitting: _Continued | _Begun | None,
        closing: bool,
    ) -> ReadingSessionId | None:
        """Save the sitting, or on the way out delete one not worth keeping.

        A session the store has never seen has nothing to delete, so a closing write
        that would begin one not worth keeping writes nothing.
        """
        match sitting:
            case None:
                return None
            case _Begun(session, stop):
                if closing and not session.reading_time_reaches(
                    self.minimum_reading_time, stored_reading_time=timedelta()
                ):
                    return None
                return (await self.session_repository.add(session, stop.locator)).id
            case _Continued(session, stop):
                if closing and not session.reading_time_reaches(
                    self.minimum_reading_time,
                    stored_reading_time=await self.session_repository.stored_reading_time(
                        session.id
                    ),
                ):
                    await self.session_repository.delete(session.id, session.user_id)
                    return None
                return await self._save_if_still_there(session, stop)

    async def _save_if_still_there(
        self, session: ReadingSession, stop: Stop | None
    ) -> ReadingSessionId | None:
        """Save the session, or ``None`` if another tab's closing write deleted it meanwhile."""
        try:
            await self.session_repository.save(session, stop.locator if stop else None)
        except ReadingSessionNotFoundError:
            return None
        return session.id

    async def _last_session(
        self, was_open: ReadingSessionId | None, user_id: UserId
    ) -> ReadingSession | None:
        """The session the stored position still points at, if it has not been deleted.

        ``None`` when the reader has never read this book here, or closed it last time.
        """
        if was_open is None:
            return None
        return await self.session_repository.find_by_id(was_open, user_id)

    def _has_gone_idle(self, session: ReadingSession, now: datetime) -> bool:
        """Whether nothing has been heard for long enough that this is a new sitting.

        Measured from the session's own end rather than from the stored position, so a
        session is judged on when it was really last extended.
        """
        return now - as_aware(session.end_time) > self.idle_gap
