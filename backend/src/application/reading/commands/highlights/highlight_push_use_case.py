"""Use case for a Push of one book's highlights from an e-reader."""

from dataclasses import dataclass
from datetime import datetime as dt

import structlog

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_opener import VersionedBookOpener
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.protocols.highlight_store import EreaderEdit, HighlightStoreProtocol
from src.application.reading.services.highlight_recorder import HighlightRecorder, PlacedHighlight
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    HighlightId,
    Placement,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


@dataclass
class PushedHighlight:
    """A highlight as the e-reader pushed it, its xpoints not yet placed."""

    text: str
    datetime: dt
    start_xpoint: str
    end_xpoint: str
    color: str | None = None
    drawing_style: str | None = None
    ereader_updated_at: dt | None = None
    highlight_note: str | None = None
    # Set by the e-reader for a highlight it created after its last pull; tells a
    # deliberate re-highlight from a stale echo of one already Withheld or deleted.
    revive: bool = False


@dataclass(frozen=True)
class HighlightPushResult:
    """What one Push did: what it created, its Duplicates, what it refused and withheld."""

    created: int
    duplicates: int
    withheld: int
    # Highlights whose xpoints name no place in the book's EPUB, so none were stored.
    refused: int


class HighlightPushUseCase:
    """Use case for a Push of one book's highlights."""

    def __init__(
        self,
        *,
        highlight_recorder: HighlightRecorder,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        book_repository: BookRepositoryProtocol,
        book_opener: VersionedBookOpener,
        file_repository: FileRepositoryProtocol,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        self.highlight_recorder = highlight_recorder
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.book_repository = book_repository
        self.book_opener = book_opener
        self.file_repository = file_repository
        self._embedding_enqueuer = embedding_enqueuer

    async def push_highlights(
        self,
        ereader_book_id: str,
        highlights: list[PushedHighlight],
        user_id: int,
        device_id: str | None = None,
        ids_to_withhold: list[int] | None = None,
    ) -> HighlightPushResult:
        """
        Store an e-reader Push of one book's highlights and withhold what it deleted.

        Args:
            ereader_book_id: The book's E-reader Book ID
            highlights: The highlights the e-reader pushed
            user_id: User ID (primitive int, converted to value object)
            device_id: Device the whole Push comes from, stamped on every highlight created
            ids_to_withhold: Highlights the reader deleted on an e-reader, to withhold from every e-reader

        Returns:
            HighlightPushResult with the created, duplicate, refused and withheld counts

        Raises:
            BookNotFoundError: If book doesn't exist
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read
        """
        logger.info(
            "processing_highlight_push",
            ereader_book_id=ereader_book_id,
            highlight_count=len(highlights),
        )

        user_id_vo = UserId(user_id)
        book = await self.book_repository.find_by_ereader_book_id(ereader_book_id, user_id_vo)

        if not book:
            logger.error(
                "book_not_found_for_highlight_push",
                ereader_book_id=ereader_book_id,
            )
            raise BookNotFoundError(ereader_book_id)

        book_id = book.id
        opened_book = await read_stored_epub(book, self.file_repository, self.book_opener)

        # Before recording, so this Push's edits skip what it withholds and a revival
        # of it wins.
        withheld_count = await self._withhold_deleted(ids_to_withhold or [], user_id_vo, book_id)

        placed: list[PlacedHighlight] = []
        for pushed in highlights:
            xpoints = XPointRange.parse(pushed.start_xpoint, pushed.end_xpoint)
            offsets = opened_book.range_of(xpoints)
            if offsets is None:
                # Xpoints the book's EPUB has no place for are wrong for this book, so
                # such a highlight is not stored at all rather than stored unplaced.
                logger.warning(
                    "refusing_unplaceable_highlight",
                    book_id=book_id.value,
                    start_xpoint=pushed.start_xpoint,
                    end_xpoint=pushed.end_xpoint,
                )
                continue
            placed.append(_placed(pushed, Placement(xpoints, offsets), device_id))
        refused = len(highlights) - len(placed)

        recorded = await self.highlight_recorder.record(book_id, user_id_vo, placed)
        await self._apply_ereader_edits_of_duplicates(placed, recorded.matched, book_id)
        await self.transaction.commit()

        # Last, so the stamp says the Push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        if recorded.to_embed:
            await self._embedding_enqueuer.enqueue_many(
                ContentType.HIGHLIGHT,
                [highlight_id.value for highlight_id in recorded.to_embed],
                user_id,
                reference_id=str(book_id.value),
            )

        logger.info(
            "highlight_push_complete",
            book_id=book.id.value,
            book_title=book.title,
            highlights_created=len(recorded.created),
            highlights_duplicates=recorded.duplicates,
            highlights_withheld=withheld_count,
            highlights_revived=recorded.revived,
            highlights_refused=refused,
        )

        return HighlightPushResult(
            created=len(recorded.created),
            duplicates=recorded.duplicates,
            withheld=withheld_count,
            refused=refused,
        )

    async def _withhold_deleted(
        self,
        ids_to_withhold: list[int],
        user_id: UserId,
        book_id: BookId,
    ) -> int:
        """
        Withhold from every e-reader the highlights deleted on one of them.

        The e-reader cannot delete a highlight outright: the reader's
        flashcards, bookmarks and notes hang off it, so a deletion on the e-reader
        only marks the highlight withheld and leaves the web copy whole. This is
        deliberately not the web's delete cascade.

        Args:
            ids_to_withhold: Highlight IDs the e-reader sends as deleted, unverified
            user_id: User the Push belongs to
            book_id: Book the Push belongs to

        Returns:
            Number of highlights this call withheld
        """
        if not ids_to_withhold:
            return 0

        # Repeats cost a bind parameter each and mark nothing extra; the list is
        # unbounded caller input, so collapse them before it reaches the query.
        unique_ids = list(
            dict.fromkeys(HighlightId(highlight_id) for highlight_id in ids_to_withhold)
        )

        found = await self.highlight_store.find_by_ids_in_book(user_id, book_id, unique_ids)
        # An e-reader resends ids already Withheld, and one deleted in Crossbill stays as it is.
        to_withhold = [highlight for highlight in found if not highlight.is_revivable()]
        for highlight in to_withhold:
            highlight.withhold()
        withheld = await self.highlight_store.save_all(to_withhold)

        logger.info(
            "highlights_withheld",
            book_id=book_id.value,
            requested=len(ids_to_withhold),
            withheld=len(withheld),
        )

        return len(withheld)

    async def _apply_ereader_edits_of_duplicates(
        self,
        placed: list[PlacedHighlight],
        matched: list[Highlight],
        book_id: BookId,
    ) -> None:
        """
        Carry the e-reader's Highlight Note, colour and drawing style edits onto Duplicates.

        A Highlight Note, Colour or Drawing Style changed on the e-reader after its highlight
        was first pushed arrives inside a Duplicate, of which nothing else is
        stored. Two e-readers can edit the same highlight, so the newest edit wins,
        as it does in KOReader itself: the e-reader's ``ereader_updated_at`` (its
        creation ``datetime`` until it is first edited) is compared against the one
        stored, and the incoming edit is applied only if it is strictly newer.
        Equal timestamps keep the server's copy. Both sides are offsetless e-reader
        wall clocks, so the comparison is only as good as the e-readers' agreement
        about the time -- the same approximation KOReader itself lives with. A
        stored highlight that has never received a device edit accepts the first
        one whatever its time: there is nothing to protect, and rows pushed before
        Highlight Notes were kept carry a server-side ``datetime`` that an e-reader
        edit made before that Push would never beat.

        An applied edit takes the incoming Highlight Note, an empty one clearing
        the stored Highlight Note, and the colour and drawing style the e-reader
        sent; where it sent none, the stored one stays. A deleted highlight,
        or a Withheld one, takes no edits: what the reader deleted stays as it was.

        Args:
            placed: What the e-reader sent, placed in the book
            matched: The stored highlights the duplicates matched, after any revival
            book_id: Book the Push belongs to
        """
        sent_by_hash: dict[ContentHash, PlacedHighlight] = {
            sent.content_hash: sent for sent in placed
        }

        edits: list[EreaderEdit] = []
        for highlight in matched:
            if highlight.is_revivable():
                continue
            sent = sent_by_hash[highlight.content_hash]

            incoming_ereader_updated_at = sent.ereader_updated_at or sent.device_datetime
            if self._has_recorded_device_edit(highlight):
                stored_ereader_updated_at = highlight.ereader_updated_at or highlight.datetime
                if incoming_ereader_updated_at <= stored_ereader_updated_at:
                    continue

            edits.append(
                EreaderEdit(
                    highlight_id=highlight.id,
                    highlight_note=sent.highlight_note or None,
                    color=sent.color or highlight.color,
                    drawing_style=sent.drawing_style or highlight.drawing_style,
                    ereader_updated_at=incoming_ereader_updated_at,
                )
            )

        await self.highlight_store.apply_ereader_edits(edits)

        if edits:
            logger.info("highlight_ereader_edits_applied", book_id=book_id.value, count=len(edits))

    @staticmethod
    def _has_recorded_device_edit(highlight: Highlight) -> bool:
        return highlight.ereader_updated_at is not None or highlight.highlight_note is not None


def _placed(
    pushed: PushedHighlight, placement: Placement, device_id: str | None
) -> PlacedHighlight:
    return PlacedHighlight(
        text=pushed.text,
        placement=placement,
        device_datetime=pushed.datetime,
        origin_device_id=device_id,
        revive=pushed.revive,
        color=pushed.color,
        drawing_style=pushed.drawing_style,
        ereader_updated_at=pushed.ereader_updated_at,
        highlight_note=pushed.highlight_note,
    )
