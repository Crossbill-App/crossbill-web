"""Derive a book's Readium Locators from an EPUB, one pass over each kind of row."""

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.protocols.highlight_repository import HighlightRepositoryProtocol
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.application.web_reader.locator_derivation import (
    store_highlight_locators,
    store_session_locators,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.value_objects import BookId, UserId

# The session repository pages rather than listing, and a whole book is what has
# to be rewritten; no reader has approached this many sessions for one book.
EVERY_SESSION = 10000


class BackfillBookLocatorsUseCase:
    """Place every stored highlight and reading session of one book against an EPUB.

    A row the Web Reader wrote is left alone: its Locator is the one the browser
    produced, the input its xpointers were resolved from rather than something
    derived from them (ADR-0004, *Amendment 6*).
    """

    def __init__(
        self,
        highlight_repository: HighlightRepositoryProtocol,
        session_repository: ReadingSessionRepositoryProtocol,
    ) -> None:
        self.highlight_repository = highlight_repository
        self.session_repository = session_repository

    async def backfill_book_locators(
        self, book_id: BookId, user_id: UserId, book_locations: BookLocations
    ) -> bool:
        """Derive and store a Locator for each of this book's xpointed rows, against the
        EPUB the caller has already opened; ``False`` if the highlights' or the sessions'
        could not be stored."""
        highlights = await self.highlight_repository.find_by_book_id(book_id, user_id)
        highlights_stored = await store_highlight_locators(
            self.highlight_repository,
            book_locations,
            {
                highlight.id: highlight.xpoints
                for highlight in highlights
                if highlight.origin_device_id != WEB_READER_DEVICE_ID
            },
            book_id,
        )
        sessions = await self.session_repository.find_by_book_id(
            book_id, user_id, limit=EVERY_SESSION, offset=0
        )
        sessions_stored = await store_session_locators(
            self.session_repository,
            book_locations,
            [session for session in sessions if session.device_id != WEB_READER_DEVICE_ID],
            book_id,
        )
        return highlights_stored and sessions_stored
