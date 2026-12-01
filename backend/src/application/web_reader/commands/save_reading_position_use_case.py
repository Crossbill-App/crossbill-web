"""Record where a reader has got to in a book they are reading in the browser."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog

from src.application.library.commands.book_files.backfill_end_position import (
    backfill_end_position,
)
from src.application.library.protocols.book_offsets_service import BookOffsetsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.protocols.position_index_service import PositionIndexServiceProtocol
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.application.web_reader.anchors import (
    AnchorConfidence,
    AnchorNotFoundError,
    AnchorResolutionError,
    AnchorSource,
    Locator,
)
from src.application.web_reader.page_view_reports import PageViewReport, placed_page_views
from src.application.web_reader.protocols.position_anchor_service import (
    PositionAnchorServiceProtocol,
)
from src.application.web_reader.protocols.web_reading_position_repository import (
    WebReadingPositionRepositoryProtocol,
)
from src.application.web_reader.publications import epub_content_hash
from src.config import get_settings
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    ReadingSessionId,
    UserId,
    XPoint,
    XPointRange,
)
from src.domain.common.value_objects.position import Position
from src.domain.common.value_objects.position_index import PositionIndex
from src.domain.library.entities.book import Book
from src.domain.library.exceptions import EbookFileNotFoundError, UnreadableEpubError
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import BookNotFoundError, ReadingSessionNotFoundError
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.session_offsets import SessionOffsets
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition
from src.domain.web_reader.exceptions import BookFileUnreadableError, UnresolvablePositionError

logger = structlog.get_logger(__name__)

# The weakest match this will store a position from, one floor per kind of anchor.
#
# A quote or an element has to land in one place, and the grades below HIGHLIGHT_ONLY
# say it did not: the text is not in the book as written, or it is in several places
# and neither side of it settles which.
#
# A progression can only ever be approximate, and is taken anyway. That is the choice
# that matters: a page turn in a reflowable book arrives as an href and a fraction and
# nothing else, so refusing those would refuse to record reading at all. A conversion
# that fails outright is still refused.
MINIMUM_CONFIDENCE = {
    AnchorSource.QUOTE: AnchorConfidence.HIGHLIGHT_ONLY,
    AnchorSource.ELEMENT: AnchorConfidence.HIGHLIGHT_ONLY,
    AnchorSource.PROGRESSION: AnchorConfidence.FUZZY,
}

# How far back a reader may jump and still be in the same sitting, as a fraction of
# the book.
#
# A sitting reports the ground it covered, while its end_position says where the reader
# is. Those only agree while the reader is going forwards: somebody who starts a novel
# again half an hour after finishing it would otherwise be one sitting that claims three
# hundred pages, with the progress bar back on page one. Nobody pages back a quarter of a
# book -- they follow a link or a bookmark -- and a quarter still leaves room to re-read
# the longest chapter.
SAME_SITTING_BACKWARD_FRACTION = 0.25


@dataclass(frozen=True)
class _Reached:
    """Where a write that moved the stored position, or opened the book, says the reader is."""

    xpoint: XPoint
    locator: Locator
    position: Position | None
    offset: CharacterOffset | None
    page: int | None


def _drop(book_id: BookId, page_views: list[PageView]) -> None:
    for page_view in page_views:
        logger.warning(
            "dropping_page_view",
            book_id=book_id.value,
            reason="no_session",
            shown_at=page_view.shown_at,
        )


def _has_restarted(session: ReadingSession, book: Book, position: Position | None) -> bool:
    """Whether this position is too far behind the sitting to belong to it.

    Measured against the book's own length, so "far" means the same in a novel and in
    a pamphlet, and unknowable -- so ``False`` -- when either end of the comparison is
    missing.
    """
    if position is None or session.end_position is None or book.end_position is None:
        return False
    length = book.end_position.index
    if length <= 0:
        return False
    jumped_back = session.end_position.index - position.index
    return jumped_back > length * SAME_SITTING_BACKWARD_FRACTION


def _begun_at(book_id: BookId, user_id: UserId, now: datetime, reached: _Reached) -> ReadingSession:
    return ReadingSession.create(
        user_id=user_id,
        book_id=book_id,
        start_time=now,
        end_time=now,
        # Seeded here or never: a session that opened without a range can never be
        # given one.
        start_xpoint=XPointRange(start=reached.xpoint, end=reached.xpoint),
        offsets=SessionOffsets(start=reached.offset, end=reached.offset)
        if reached.offset is not None
        else None,
        start_position=reached.position,
        end_position=reached.position,
        start_page=reached.page,
        end_page=reached.page,
        device_id=WEB_READER_DEVICE_ID,
    )


class SaveReadingPositionUseCase:
    """Store a reading position from the browser, and keep its reading session going.

    The locator the navigator produced is resolved back to the canonical KOReader
    xpointer (ADR-0004 §2), graded against :data:`MINIMUM_CONFIDENCE`, and kept beside
    it so the browser can be put back exactly where it was.

    A real ``reading_sessions`` row is written too, which is what lets browser reading
    reach the progress bar and the reading statistics without either knowing the web
    reader exists (ADR-0004, Amendments 3 and 10). Opening the book starts a sitting,
    each write after that extends it, a gap longer than
    ``WEB_READING_SESSION_IDLE_SECONDS`` starts a new one, and a reader who closes the
    book ends theirs by saying so -- which deletes it if it fails the filters a
    KOReader session must pass to be stored.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        position_repository: WebReadingPositionRepositoryProtocol,
        session_repository: ReadingSessionRepositoryProtocol,
        position_anchor_service: PositionAnchorServiceProtocol,
        file_repository: FileRepositoryProtocol,
        position_index_service: PositionIndexServiceProtocol,
        book_offsets_service: BookOffsetsServiceProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.position_repository = position_repository
        self.session_repository = session_repository
        self.position_anchor_service = position_anchor_service
        self.file_repository = file_repository
        self.position_index_service = position_index_service
        self.book_offsets_service = book_offsets_service
        settings = get_settings()
        self.idle_seconds = settings.WEB_READING_SESSION_IDLE_SECONDS
        self.minimum_duration = timedelta(seconds=settings.MINIMUM_READING_SESSION_DURATION)

    async def save_reading_position(
        self,
        book_id: int,
        user_id: int,
        locator: Locator,
        stored_locator: Mapping[str, Any],
        recorded_at: datetime,
        now: datetime,
        page_views: list[PageViewReport],
        page: int | None = None,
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
                writes is later, and is the only clock a reading session is measured
                on, so no client can be credited with time it did not spend.
            page_views: The screens shown since the last accepted write. They go to
                the sitting this write continues or ends, or else to the one it
                begins; one that cannot be placed, or that finds no sitting, is
                dropped.
            page: The synthetic page the reader is shown, if their navigator counts
                one; what the sitting's page range is labelled with.
            opening: Whether the book has just been opened at this position. Starts a
                new sitting whether or not the position moved.
            closing: Whether the reader is leaving the book. The position is stored and
                the session extended either way; this ends the sitting, and deletes it
                if it is too short or never moved.

        Raises:
            BookNotFoundError: If the user has no such book.
            EbookFileNotFoundError: If the book has no EPUB to place a position in.
            UnresolvablePositionError: If the EPUB does not hold the place the locator
                names, or holds it too weakly.
            BookFileUnreadableError: If the stored EPUB cannot be read at all.
        """
        user = UserId(user_id)
        book = await self.book_repository.find_by_id(BookId(book_id), user)
        if book is None:
            raise BookNotFoundError(book_id)
        epub_content = await self.file_repository.get_epub(book.ebook_file)
        if not epub_content:
            raise EbookFileNotFoundError(book_id)

        source_hash = epub_content_hash(epub_content)
        xpoint = await self._canonical_position(book.id, epub_content, locator)
        # Before the first write, so a book that cannot be read leaves nothing stored.
        try:
            book_offsets = await asyncio.to_thread(self.book_offsets_service.open, epub_content)
        except UnreadableEpubError as exc:
            raise BookFileUnreadableError(exc.reason) from exc
        position_index = await self._position_index(book, epub_content)
        position = position_index.resolve(xpoint.to_string())
        offset = book_offsets.offset_of(xpoint)
        placed = await placed_page_views(
            self.position_anchor_service,
            book.id,
            epub_content,
            book_offsets,
            now,
            page_views,
        )

        recorded = await self.position_repository.record(
            WebReadingPosition.create(
                user_id=user,
                book_id=book.id,
                locator=stored_locator,
                xpoint=xpoint,
                locator_source_hash=source_hash,
                written_at=now,
                recorded_at=min(as_aware(recorded_at), now),
                position=position,
                offset=offset,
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
        # to a page another tab left an hour ago. An opening write says where its own
        # sitting begins, whichever tab is further on.
        reached = (
            _Reached(xpoint, locator, position, offset, page)
            if recorded.advanced or opening
            else None
        )
        session = await self._continue_session(
            book=book,
            user_id=user,
            was_open=None if opening else recorded.position.reading_session_id,
            now=now,
            reached=reached,
            page_views=placed,
        )
        session_id = await self._store_session(session, closing, reached, source_hash)
        await self.position_repository.attach_session(
            recorded.position, None if closing else session_id
        )
        return recorded.position

    async def _canonical_position(
        self, book_id: BookId, epub_content: bytes, locator: Locator
    ) -> XPoint:
        """Convert a browser locator to the stored position format, or refuse it.

        A reading position is a caret rather than a selection, so only the start of
        the resolved range means anything; the range is what the port speaks in
        because a highlight needs both ends.
        """
        try:
            match = await self.position_anchor_service.xpoint_range_for_locator(
                epub_content, locator
            )
        # The subclass first: one place the book does not hold is the writer's
        # problem, where an archive that cannot be read is the book's.
        except AnchorNotFoundError as exc:
            raise UnresolvablePositionError(str(exc)) from exc
        except AnchorResolutionError as exc:
            raise BookFileUnreadableError(str(exc)) from exc

        floor = MINIMUM_CONFIDENCE[match.anchored_by]
        if match.confidence < floor:
            logger.info(
                "rejected_weak_reading_position",
                book_id=book_id.value,
                href=locator.href,
                anchored_by=match.anchored_by.value,
                confidence=match.confidence.name,
                floor=floor.name,
            )
            raise UnresolvablePositionError(
                f"the {match.anchored_by.value} matched too weakly ({match.confidence.name})"
            )
        return match.xpoints.start

    async def _position_index(self, book: Book, epub_content: bytes) -> PositionIndex:
        """Index the book in document order, storing its end position when it has none.

        Progress is a fraction of that end position.
        """
        # Off the event loop: an index is lxml over every document of the book, and
        # this runs on every page turn.
        index = await asyncio.to_thread(
            self.position_index_service.build_position_index, epub_content
        )
        await backfill_end_position(book, index, self.book_repository)
        return index

    async def _continue_session(
        self,
        book: Book,
        user_id: UserId,
        was_open: ReadingSessionId | None,
        now: datetime,
        reached: _Reached | None,
        page_views: list[PageView],
    ) -> ReadingSession | None:
        """The sitting this position belongs to, extended to it or begun at it.

        A write that ends a sitting gives that sitting its Page Views, and the next
        begins with none: a jump back saves the sitting it leaves extended to the jump,
        and after an idle gap the old sitting takes them unextended. ``None`` when there
        is nothing to record: a write that moved no position and found no sitting open
        is a tab closing on a page another tab has long since left, and a sitting of
        its own would be a fiction.
        """
        last = await self._last_session(was_open, user_id)
        if last is not None and self._has_gone_idle(last, now):
            await self._add_to_stored(last, page_views)
            page_views = []
        elif last is not None:
            position = reached.position if reached else None
            if not _has_restarted(last, book, position):
                last.extend_to(
                    now,
                    xpoint=reached.xpoint if reached else None,
                    position=position,
                    page=reached.page if reached else None,
                    offset=reached.offset if reached else None,
                )
                last.record_page_views(page_views)
                return last
            # The old sitting ran until the jump, but did not reach where it landed.
            last.extend_to(now)
            last.record_page_views(page_views)
            await self._save_if_still_there(last)
            page_views = []

        if reached is None:
            _drop(book.id, page_views)
            return None
        session = _begun_at(book.id, user_id, now, reached)
        session.record_page_views(page_views)
        return session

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
        session: ReadingSession | None,
        closing: bool,
        reached: _Reached | None,
        source_hash: str,
    ) -> ReadingSessionId | None:
        """Save the sitting, or on the way out delete one not worth keeping.

        A session the store has never seen has nothing to delete, so a closing write
        that would begin one writes nothing.
        """
        if session is None:
            return None
        if closing and not session.is_worth_keeping(self.minimum_duration):
            if session.id.value != 0:
                await self.session_repository.delete(session.id, session.user_id)
            return None
        stored = await self._save_if_still_there(session)
        if stored is None:
            return None
        if reached is not None:
            await self.session_repository.record_locator(stored.id, reached.locator, source_hash)
        return stored.id

    async def _save_if_still_there(self, session: ReadingSession) -> ReadingSession | None:
        """Save the session, or ``None`` if another tab's closing write deleted it meanwhile.

        The id comes back from the save rather than being written onto what was passed
        in, so an insert saved twice would be two rows.
        """
        try:
            return await self.session_repository.save(session)
        except ReadingSessionNotFoundError:
            return None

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
        return (now - as_aware(session.end_time)).total_seconds() > self.idle_seconds
