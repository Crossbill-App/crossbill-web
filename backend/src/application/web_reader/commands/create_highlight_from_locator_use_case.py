"""Store a highlight a reader made by selecting text in the Web Reader."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.common.ownership import require_book
from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.highlight_recorder import (
    HighlightRecorder,
    PlacedHighlight,
    RecordedHighlight,
)
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.application.web_reader.locator_placement import ACCEPTED_FOR_HIGHLIGHT, place_or_refuse
from src.application.web_reader.locators import Locator
from src.application.web_reader.protocols.readium_book_opener import (
    ReadiumBookOpener,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.exceptions import ValidationError
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.value_objects.highlight_label import LabelableColor

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class CreatedHighlight:
    """A stored highlight, and whether this call is what stored it.

    ``created`` is false when the book already held the selected text: the same
    passage marked twice is one highlight, so the stored one is the answer.

    ``locator`` is where a highlight this call stored is in the EPUB, in *container*
    coordinates. It is ``None`` for one the book already held, whose Locator was not
    derived, and for one whose range has no single Locator.
    """

    highlight: Highlight
    created: bool
    locator: Locator | None


class CreateHighlightFromLocatorUseCase:
    """Turn a Web Reader selection into a highlight both readers can see.

    The Locator the Web Reader sent is placed as the canonical KOReader xpoints
    (ADR-0004 §1, §5), and the placement's confidence is checked against
    :data:`ACCEPTED_FOR_HIGHLIGHT`, so a selection that cannot be placed in the
    book is refused rather than stored somewhere approximate. What is stored is an ordinary highlight -- the same row
    an e-reader Push writes, wearing the web reader's device id -- which is what
    lets it reach the e-reader through the pull that already exists.

    The locator only places the selection and is not stored: the one a new highlight
    is answered with is derived from its xpoints, as every highlight's is.
    """

    def __init__(
        self,
        *,
        book_repository: BookRepositoryProtocol,
        highlight_recorder: HighlightRecorder,
        transaction: Transaction,
        file_repository: FileRepositoryProtocol,
        book_opener: ReadiumBookOpener,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.highlight_recorder = highlight_recorder
        self.transaction = transaction
        self.file_repository = file_repository
        self.book_opener = book_opener
        self.embedding_enqueuer = embedding_enqueuer

    async def create_highlight(
        self,
        *,
        book_id: int,
        user_id: int,
        locator: Locator,
        device_datetime: datetime,
        highlight_note: str | None = None,
        color: LabelableColor | None = None,
        drawing_style: str | None = None,
    ) -> CreatedHighlight:
        """Store what the reader selected, or hand back the highlight already there.

        The passage is looked up by its text before the EPUB is read, so marking one
        the book already holds costs two queries rather than a parse -- and answers
        with the stored highlight wherever this selection would have been placed. A
        Highlight Note or colour sent with such a selection is ignored: this creates a
        highlight, and changing one that exists is an edit (M4.4).

        Args:
            book_id: The book being read.
            user_id: Whose highlight this is.
            locator: The selection, with hrefs already read back into the paths the
                publication uses internally. Its ``text.highlight`` is the selected
                text and becomes the highlight's own.
            device_datetime: When the reader made it, as a wall clock on their own
                clock with no offset -- what an e-reader sends.
            highlight_note: What the reader wrote about the passage, if anything. It is
                the Highlight Note an e-reader shows.
            color: The colour to draw the highlight in, the default colour
                when it is omitted.
            drawing_style: The drawing style that colour is drawn with, KOReader's own default
                when a colour arrives without one.

        Raises:
            BookNotFoundError: If the user has no such book.
            ValidationError: If the locator quotes no text, or only characters that
                cover no text of the book, so there is nothing to highlight.
            UnplaceableLocatorError: If the EPUB does not hold the selected text,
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

        stored = await self.highlight_recorder.revive_stored_highlight_of(book_id_vo, user, text)
        if stored is not None:
            return await self._finish(stored, user_id)

        opened_book = await read_stored_epub(book, self.file_repository, self.book_opener)
        placement = await place_or_refuse(opened_book, locator, ACCEPTED_FOR_HIGHLIGHT, book_id_vo)
        if placement.offsets.start == placement.offsets.end:
            # A quote of only invisible characters places as a caret, by its context:
            # the Locator did place, so this is bad input, like a quote of nothing.
            raise ValidationError(
                "The selection covers no text of the book", field="locator.text.highlight"
            )

        recorded = await self.highlight_recorder.create_or_revive(
            book_id_vo,
            user,
            PlacedHighlight(
                text=text,
                placement=placement,
                device_datetime=device_datetime,
                origin_device_id=WEB_READER_DEVICE_ID,
                # Selecting a passage is as deliberate as an e-reader Push flagged new.
                revive=True,
                color=color,
                drawing_style=drawing_style,
                highlight_note=highlight_note or None,
            ),
        )
        derived: Locator | None = None
        if recorded.created:
            # Before the commit, so that a derivation that raises leaves no highlight behind.
            derived = await asyncio.to_thread(
                opened_book.locator_of, recorded.highlight.placement.xpoints
            )
        return await self._finish(recorded, user_id, derived)

    async def _finish(
        self, recorded: RecordedHighlight, user_id: int, locator: Locator | None = None
    ) -> CreatedHighlight:
        """Commit what the Recorder wrote, enqueue the embeddings it calls for, and answer."""
        await self.transaction.commit()
        for highlight_id in recorded.to_embed:
            await self.embedding_enqueuer.enqueue_for(
                ContentType.HIGHLIGHT, highlight_id.value, user_id
            )
        highlight = recorded.highlight
        if recorded.created:
            logger.info(
                "web_highlight_created",
                book_id=highlight.book_id.value,
                highlight_id=highlight.id.value,
                chapter_id=highlight.chapter_id.value if highlight.chapter_id else None,
            )
        return CreatedHighlight(highlight, recorded.created, locator)
