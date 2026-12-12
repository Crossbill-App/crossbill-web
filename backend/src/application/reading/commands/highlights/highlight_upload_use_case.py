"""
Use case for highlight upload operations.

Orchestrates highlight upload using domain entities and repositories.
No Pydantic dependencies - works with domain entities only.
"""

from dataclasses import dataclass
from datetime import datetime as dt

import structlog

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.protocols.highlight_store import DeviceEdit, HighlightStoreProtocol
from src.application.reading.services.highlight_recorder import HighlightRecorder, PlacedHighlight
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.domain.common.value_objects import (
    BookId,
    CharacterRange,
    ContentHash,
    HighlightId,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


@dataclass
class HighlightUploadData:
    """
    Simple data class for passing highlight data from API layer to use case layer.
    """

    text: str
    datetime: dt
    start_xpoint: str
    end_xpoint: str
    color: str | None = None
    drawer: str | None = None
    datetime_updated: dt | None = None
    koreader_note: str | None = None
    # Set by the device for a highlight it created after its last pull; tells a
    # deliberate re-highlight from a stale echo of one already removed or deleted.
    is_new: bool = False


@dataclass(frozen=True)
class HighlightUploadResult:
    """What one sync did: what it created, its Duplicates, what it refused and withheld."""

    created: int
    duplicates: int
    removed_from_devices: int
    # Highlights whose xpoints name no place in the book's EPUB, so none were stored.
    refused: int


class HighlightUploadUseCase:
    """Use case for highlight upload operations."""

    def __init__(
        self,
        highlight_recorder: HighlightRecorder,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        book_repository: BookRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        file_repository: FileRepositoryProtocol,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        self.highlight_recorder = highlight_recorder
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.book_repository = book_repository
        self.book_locations_service = book_locations_service
        self.file_repository = file_repository
        self._embedding_enqueuer = embedding_enqueuer

    async def upload_highlights(
        self,
        client_book_id: str,
        highlight_data_list: list[HighlightUploadData],
        user_id: int,
        device_id: str | None = None,
        removed_ids: list[int] | None = None,
    ) -> HighlightUploadResult:
        """
        Store a KOReader push of one book's highlights and withhold what it deleted.

        Args:
            client_book_id: Book identifier from client
            highlight_data_list: List of highlight data to upload
            user_id: User ID (primitive int, converted to value object)
            device_id: Device the whole batch comes from, stamped on every highlight created
            removed_ids: Highlights the reader deleted on a device, to withhold from every device

        Returns:
            HighlightUploadResult with the created, duplicate, refused and withheld counts

        Raises:
            BookNotFoundError: If book doesn't exist
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read
        """
        logger.info(
            "processing_highlight_upload",
            book_client_id=client_book_id,
            highlight_count=len(highlight_data_list),
        )

        user_id_vo = UserId(user_id)
        book = await self.book_repository.find_by_client_book_id(client_book_id, user_id_vo)

        if not book:
            logger.error(
                "book_not_found_for_highlight_upload",
                client_book_id=client_book_id,
            )
            raise BookNotFoundError(client_book_id)

        book_id = book.id
        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )

        # Before recording, so this push's edits skip what it removes and a flagged
        # re-mark of it wins.
        removed_count = await self._remove_deleted_from_devices(
            removed_ids or [], user_id_vo, book_id
        )

        placed: list[PlacedHighlight] = []
        for data in highlight_data_list:
            xpoints = XPointRange.parse(data.start_xpoint, data.end_xpoint)
            offsets = book_locations.range_of(xpoints)
            if offsets is None:
                # Xpoints the book's EPUB has no place for are wrong for this book, so
                # such a highlight is not stored at all rather than stored unplaced.
                logger.warning(
                    "refusing_unplaceable_highlight",
                    book_id=book_id.value,
                    start_xpoint=data.start_xpoint,
                    end_xpoint=data.end_xpoint,
                )
                continue
            placed.append(_placed(data, xpoints, offsets, device_id))
        refused = len(highlight_data_list) - len(placed)

        recorded = await self.highlight_recorder.record_highlights(book_id, user_id_vo, placed)
        await self._sync_device_edits_of_duplicates(placed, recorded.matched, book_id)
        await self.transaction.commit()

        # Last, so the stamp says the push landed rather than that it was attempted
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
            "upload_complete",
            book_id=book.id.value,
            book_title=book.title,
            highlights_created=len(recorded.created),
            highlights_duplicates=recorded.duplicates,
            highlights_removed=removed_count,
            highlights_revived=recorded.revived,
            highlights_refused=refused,
        )

        return HighlightUploadResult(
            created=len(recorded.created),
            duplicates=recorded.duplicates,
            removed_from_devices=removed_count,
            refused=refused,
        )

    async def _remove_deleted_from_devices(
        self,
        removed_ids: list[int],
        user_id: UserId,
        book_id: BookId,
    ) -> int:
        """
        Withhold from every e-reader the highlights deleted on one of them.

        The e-reader cannot delete a highlight outright: the reader's
        flashcards, bookmarks and notes hang off it, so a device-side deletion
        only marks the highlight withheld and leaves the web copy whole. This is
        deliberately not the web's delete cascade.

        Args:
            removed_ids: Highlight IDs the device reports as deleted, unverified
            user_id: User the upload belongs to
            book_id: Book the upload belongs to

        Returns:
            Number of highlights this call withheld
        """
        if not removed_ids:
            return 0

        # Repeats cost a bind parameter each and mark nothing extra; the list is
        # unbounded caller input, so collapse them before it reaches the query.
        unique_ids = list(dict.fromkeys(HighlightId(highlight_id) for highlight_id in removed_ids))

        removed = await self.highlight_store.mark_removed_from_devices(unique_ids, user_id, book_id)

        logger.info(
            "highlights_removed_from_devices",
            book_id=book_id.value,
            requested=len(removed_ids),
            removed=len(removed),
        )

        return len(removed)

    async def _sync_device_edits_of_duplicates(
        self,
        placed: list[PlacedHighlight],
        matched: list[Highlight],
        book_id: BookId,
    ) -> None:
        """
        Carry the e-reader's note, colour and drawer edits onto Duplicates.

        A note or highlighter changed on the device after its highlight was
        first uploaded arrives inside a duplicate, which deduplication
        otherwise drops whole. Two devices can edit the same highlight, so the
        newest edit wins, as it does in KOReader itself: the device's
        ``datetime_updated`` (its creation ``datetime`` until it is first
        edited) is compared against the one stored, and the incoming edit is
        applied only if it is strictly newer. Equal timestamps keep the
        server's copy. Both sides are offsetless device wall clocks, so the
        comparison is only as good as the devices' agreement about the time --
        the same approximation KOReader itself lives with. A stored highlight
        that has never received a device edit accepts the first one whatever
        its time: there is nothing to protect, and rows uploaded before notes
        were kept carry a server-side ``datetime`` that a device edit made
        before that upload would never beat.

        An applied edit takes the incoming note, an empty one clearing the
        stored note, and the colour and drawer the device sent; where it sent
        none, the stored one stays. A soft-deleted highlight, or one withheld
        from devices, takes no edits: what the reader deleted stays as it was.

        Args:
            placed: What the device sent, placed in the book
            matched: The stored highlights the duplicates matched, after any revival
            book_id: Book the upload belongs to
        """
        sent_by_hash: dict[ContentHash, PlacedHighlight] = {
            sent.content_hash: sent for sent in placed
        }

        edits: list[DeviceEdit] = []
        for highlight in matched:
            if not highlight.is_live():
                continue
            sent = sent_by_hash[highlight.content_hash]

            incoming_edited_at = sent.koreader_updated_at or sent.device_datetime
            if self._has_recorded_device_edit(highlight):
                stored_edited_at = highlight.koreader_updated_at or highlight.datetime
                if incoming_edited_at <= stored_edited_at:
                    continue

            edits.append(
                DeviceEdit(
                    highlight_id=highlight.id,
                    koreader_note=sent.koreader_note or None,
                    color=sent.color or highlight.color,
                    drawing_style=sent.drawing_style or highlight.drawing_style,
                    koreader_updated_at=incoming_edited_at,
                )
            )

        await self.highlight_store.apply_device_edits(edits)

        if edits:
            logger.info("highlight_device_edits_applied", book_id=book_id.value, count=len(edits))

    @staticmethod
    def _has_recorded_device_edit(highlight: Highlight) -> bool:
        return highlight.koreader_updated_at is not None or highlight.koreader_note is not None


def _placed(
    data: HighlightUploadData, xpoints: XPointRange, offsets: CharacterRange, device_id: str | None
) -> PlacedHighlight:
    return PlacedHighlight(
        text=data.text,
        xpoints=xpoints,
        offsets=offsets,
        device_datetime=data.datetime,
        origin_device_id=device_id,
        revive=data.is_new,
        color=data.color,
        drawing_style=data.drawer,
        koreader_updated_at=data.datetime_updated,
        koreader_note=data.koreader_note,
    )
