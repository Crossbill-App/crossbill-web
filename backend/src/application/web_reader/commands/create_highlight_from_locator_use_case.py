"""Store a highlight a reader made by selecting text in the browser."""

from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.common.ownership import require_book
from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.highlight_intake import (
    HighlightIntake,
    PlacedHighlight,
    TakenHighlights,
)
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.application.web_reader.epub_locations import place_or_refuse
from src.application.web_reader.locators import Locator, PlacementConfidence
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.exceptions import ValidationError
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.value_objects.highlight_label import LabelableColor
from src.domain.web_reader.exceptions import UnresolvablePositionError

logger = structlog.get_logger(__name__)

# The only placement a selection may be stored from.
#
# A highlight is a quote that names *one* place. ``AMBIGUOUS`` means the quote occurs
# several times and neither context settled which, and would anchor the highlight over
# words the reader may never have selected -- the failure ADR-0004 §5 exists to
# prevent. A selection always carries its quote, so it is never placed by progression
# alone. A selection made against this same EPUB moments earlier normally comes back
# exact.
ACCEPTED_CONFIDENCE = frozenset({PlacementConfidence.EXACT})


@dataclass(frozen=True)
class CreatedHighlight:
    """A stored highlight, and whether this call is what stored it.

    ``created`` is false when the book already held the selected text: the same
    passage marked twice is one highlight, so the stored one is the answer.
    """

    highlight: Highlight
    created: bool


class CreateHighlightFromLocatorUseCase:
    """Turn a browser selection into a highlight both readers can see.

    The locator the navigator produced is resolved back to the canonical KOReader
    xpointers (ADR-0004 §2) and graded against :data:`ACCEPTED_CONFIDENCE`, so a
    selection that cannot be placed in the book is refused rather than stored
    somewhere approximate. What is stored is an ordinary highlight -- the same row
    the KOReader sync writes, wearing the web reader's device id -- which is what
    lets it reach the e-reader through the pull that already exists.

    The locator only places the selection and is not stored: the one the reader is
    served is derived from the stored xpointers, as every highlight's is.
    """

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        highlight_intake: HighlightIntake,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.highlight_intake = highlight_intake
        self.transaction = transaction
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service
        self.embedding_enqueuer = embedding_enqueuer

    async def create_highlight(
        self,
        book_id: int,
        user_id: int,
        locator: Locator,
        device_datetime: datetime,
        note: str | None = None,
        device_color: LabelableColor | None = None,
        device_style: str | None = None,
    ) -> CreatedHighlight:
        """Store what the reader selected, or hand back the highlight already there.

        The passage is looked up by its text before the EPUB is read, so marking one
        the book already holds costs two queries rather than a parse -- and answers
        with the stored highlight whatever this selection would have resolved to. A
        note or colour sent with such a selection is dropped: this creates a
        highlight, and changing one that exists is an edit (M4.4).

        Args:
            book_id: The book being read.
            user_id: Whose highlight this is.
            locator: The selection, with hrefs already read back into the paths the
                publication uses internally. Its ``text.highlight`` is the selected
                text and becomes the highlight's own.
            device_datetime: When the reader made it, as a wall clock on their own
                clock with no offset -- what an e-reader sends.
            note: What the reader wrote about the passage, if anything. Stored as the
                highlight's device-side note, which is the one an e-reader shows.
            device_color: The colour to draw the highlight in, the default colour
                when it is omitted.
            device_style: The drawer that colour is drawn with, KOReader's own default
                when a colour arrives without one.

        Raises:
            BookNotFoundError: If the user has no such book.
            ValidationError: If the locator quotes no text, so there is nothing to
                highlight.
            UnresolvablePositionError: If the EPUB does not hold the selected text,
                or holds it in too many places to say which was meant.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        user = UserId(user_id)
        book_id_vo = BookId(book_id)
        book = await require_book(self.book_repository, book_id_vo, user)

        text = (locator.text.highlight or "").strip()
        if not text:
            raise ValidationError(
                "A highlight needs the text it was made from", field="locator.text.highlight"
            )

        stored = await self.highlight_intake.take_back(user, book_id_vo, text)
        if stored is not None:
            return await self._committed(stored, user_id)

        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )
        placement = await place_or_refuse(book_locations, locator, ACCEPTED_CONFIDENCE, book_id_vo)
        if placement.offsets.start == placement.offsets.end:
            # A quote of only invisible characters places as a caret, by its context.
            raise UnresolvablePositionError("The selection covers no text of the book")

        taken = await self.highlight_intake.take_in(
            user,
            book_id_vo,
            [
                PlacedHighlight(
                    text=text,
                    xpoints=placement.xpoints,
                    offsets=placement.offsets,
                    device_datetime=device_datetime,
                    origin_device_id=WEB_READER_DEVICE_ID,
                    # Selecting a passage is as deliberate as a KOReader push flagged new.
                    revive=True,
                    color=device_color,
                    drawing_style=device_style,
                    koreader_note=note or None,
                )
            ],
        )
        return await self._committed(taken, user_id)

    async def _committed(self, taken: TakenHighlights, user_id: int) -> CreatedHighlight:
        """Commit what the intake wrote, then enqueue the embeddings it calls for."""
        await self.transaction.commit()
        for highlight_id in taken.to_embed:
            await self.embedding_enqueuer.enqueue_for(
                ContentType.HIGHLIGHT, highlight_id.value, user_id
            )

        if taken.inserted:
            [highlight] = taken.inserted
            logger.info(
                "web_highlight_created",
                book_id=highlight.book_id.value,
                highlight_id=highlight.id.value,
                chapter_id=highlight.chapter_id.value if highlight.chapter_id else None,
            )
            return CreatedHighlight(highlight, created=True)
        [highlight] = taken.matched
        return CreatedHighlight(highlight, created=False)
