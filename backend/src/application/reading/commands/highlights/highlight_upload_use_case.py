"""
Use case for highlight upload operations.

Orchestrates highlight upload using domain entities and repositories.
No Pydantic dependencies - works with domain entities only.
"""

from dataclasses import dataclass
from datetime import datetime as dt

import structlog

from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.protocols.highlight_repository import (
    DeviceEdit,
    HighlightRepositoryProtocol,
)
from src.application.reading.protocols.highlight_style_repository import (
    HighlightStyleRepositoryProtocol,
)
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.application.web_reader.locator_derivation import with_locators
from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    HighlightId,
    UserId,
    XPointRange,
)
from src.domain.library.services.chapter_offsets import chapter_at
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.reading.services.deduplication_service import HighlightDeduplicationService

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
    """What one sync did: the highlights it stored, skipped, refused and withheld."""

    created: int
    skipped: int
    removed_from_devices: int
    # Highlights whose xpoints name no place in the book's EPUB, so none were stored.
    refused: int


class HighlightUploadUseCase:
    """Use case for highlight upload operations."""

    def __init__(
        self,
        highlight_repository: HighlightRepositoryProtocol,
        book_repository: BookRepositoryProtocol,
        chapter_repository: ChapterRepositoryProtocol,
        deduplication_service: HighlightDeduplicationService,
        book_locations_service: BookLocationsServiceProtocol,
        file_repository: FileRepositoryProtocol,
        highlight_style_repository: HighlightStyleRepositoryProtocol,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        """
        Initialize use case with dependencies.

        Args:
            highlight_repository: Repository for highlight persistence
            book_repository: Repository for book lookup
            chapter_repository: Repository for chapter lookup
            deduplication_service: Domain service for deduplication logic
            book_locations_service: Service counting Character Offsets in EPUBs and
                deriving Readium Locators from xpointers
            file_repository: Repository for file operations
            highlight_style_repository: Repository for highlight style persistence
            embedding_enqueuer: Seam for enqueuing embedding jobs for new highlights
        """
        self.highlight_repository = highlight_repository
        self.book_repository = book_repository
        self.chapter_repository = chapter_repository
        self.deduplication_service = deduplication_service
        self.book_locations_service = book_locations_service
        self.file_repository = file_repository
        self.highlight_style_repository = highlight_style_repository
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
        Process highlight upload from KOReader.

        This method:
        1. Looks up the existing book by client_book_id and opens its EPUB
        2. Withholds the highlights the reader deleted on a device
        3. Fetches the ranges of the book's chapters
        4. Creates domain entities using factory methods, each under the chapter
           whose range holds its start, refusing the highlights the book's EPUB
           cannot place
        5. Deduplicates using domain service, and derives each unique highlight's
           Readium Locator
        6. Revives the highlights a duplicate flagged is_new re-creates
        7. Applies the e-reader's newer note and style edits to skipped duplicates
        8. Inserts the unique highlights, each with its Locator

        Args:
            client_book_id: Book identifier from client
            highlight_data_list: List of highlight data to upload
            user_id: User ID (primitive int, converted to value object)
            device_id: Device the whole batch comes from, stamped on every highlight created
            removed_ids: Highlights the reader deleted on a device, to withhold from every device

        Returns:
            HighlightUploadResult with the created, skipped, refused and withheld counts

        Raises:
            BookNotFoundError: If book doesn't exist
            UnreadableEpubError: If the stored EPUB's text cannot be read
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

        # Step 2: Withhold what the reader deleted on a device, before dedup sees it
        removed_count = await self._remove_deleted_from_devices(
            removed_ids or [], user_id_vo, book_id
        )

        # Step 3: Fetch the ranges of the book's chapters
        chapter_ranges = {
            chapter.id: chapter.offsets
            for chapter in await self.chapter_repository.find_all_by_book(book_id, user_id_vo)
        }

        # Step 4: Create domain entities using factory methods
        new_highlights: list[Highlight] = []
        pushed_as_new: set[ContentHash] = set()
        refused = 0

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
                refused += 1
                continue

            highlight_style = await self.highlight_style_repository.find_or_create(
                user_id=user_id_vo,
                book_id=book_id,
                device_color=data.color,
                device_style=data.drawer,
            )

            highlight = Highlight.create(
                user_id=user_id_vo,
                book_id=book_id,
                text=data.text,
                chapter_id=chapter_at(chapter_ranges, offsets.start),
                xpoints=xpoints,
                offsets=offsets,
                highlight_style_id=highlight_style.id,
                color=data.color,
                drawing_style=data.drawer,
                device_datetime=data.datetime,
                koreader_updated_at=data.datetime_updated,
                koreader_note=data.koreader_note,
                origin_device_id=device_id,
            )
            new_highlights.append(highlight)
            if data.is_new:
                pushed_as_new.add(highlight.content_hash)

        # Step 5: Deduplication using domain service
        existing_hashes = await self.highlight_repository.get_existing_hashes(
            user_id_vo, book_id, [h.content_hash for h in new_highlights]
        )

        unique, duplicates = self.deduplication_service.find_duplicates(
            new_highlights, existing_hashes
        )

        # Derived before anything below is written, so a derivation that raises
        # fails the sync with nothing of it stored
        to_insert = await with_locators(book_locations, unique)

        # Step 6: bring back what a deliberate re-highlight re-creates, before the
        # reconciliation below loads the rows -- a revived row is open to edits again
        revived_count = await self._revive_rehighlighted(
            duplicates, pushed_as_new, user_id_vo, book_id
        )

        # Step 7: reconcile the live rows the duplicates matched
        stored_duplicates = await self.highlight_repository.find_reconcilable_by_content_hashes(
            user_id_vo, book_id, [duplicate.content_hash for duplicate in duplicates]
        )
        await self._sync_device_edits_of_duplicates(duplicates, stored_duplicates, book_id)

        # Step 8: Insert the unique highlights, with their Locators
        if to_insert:
            saved = await self.highlight_repository.insert(to_insert)
            await self._embedding_enqueuer.enqueue_many(
                ContentType.HIGHLIGHT,
                [highlight.id.value for highlight in saved],
                user_id,
                reference_id=str(book_id.value),
            )

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "upload_complete",
            book_id=book.id.value,
            book_title=book.title,
            highlights_created=len(unique),
            highlights_skipped=len(duplicates),
            highlights_removed=removed_count,
            highlights_revived=revived_count,
            highlights_refused=refused,
        )

        return HighlightUploadResult(
            created=len(unique),
            skipped=len(duplicates),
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
        unique_ids = list(dict.fromkeys(removed_ids))

        removed = await self.highlight_repository.mark_removed_from_devices(
            [HighlightId(highlight_id) for highlight_id in unique_ids], user_id, book_id
        )

        logger.info(
            "highlights_removed_from_devices",
            book_id=book_id.value,
            requested=len(removed_ids),
            removed=len(removed),
        )

        return len(removed)

    async def _revive_rehighlighted(
        self,
        duplicates: list[Highlight],
        pushed_as_new: set[ContentHash],
        user_id: UserId,
        book_id: BookId,
    ) -> int:
        """
        Bring back the highlights a deliberate re-highlight re-creates.

        A push that duplicates a highlight removed from devices or deleted on
        the web is normally dropped, which is what stops a push-only device
        from resurrecting the reader's deletions. The device tells the two
        apart itself: a highlight absent from its last-pulled snapshot is new
        on this device, and the reader marked the passage again on purpose, so
        the stored highlight -- with its flashcards, bookmarks and tags --
        comes back rather than a second row appearing beside it. An unflagged
        duplicate is still dropped, so a stale device and a plugin too old to
        send the flag behave exactly as before.

        The revived row is live again before the reconciliation that follows,
        so the push's note and style edits land on it through the ordinary
        path. A row the web delete cascaded is only partly recoverable: its
        flashcards and bookmarks were really deleted then and stay gone, and
        its embedding, deleted with them, is enqueued again here.

        Args:
            duplicates: Highlights skipped by deduplication
            pushed_as_new: Content hashes the device flagged as new on it
            user_id: User the upload belongs to
            book_id: Book the upload belongs to

        Returns:
            Number of stored highlights this call brought back
        """
        hashes = list(
            dict.fromkeys(
                duplicate.content_hash
                for duplicate in duplicates
                if duplicate.content_hash in pushed_as_new
            )
        )
        if not hashes:
            return 0

        returned = await self.highlight_repository.restore_to_devices_by_content_hashes(
            hashes, user_id, book_id
        )
        undeleted = await self.highlight_repository.restore_deleted_by_content_hashes(
            hashes, user_id, book_id
        )

        if undeleted:
            await self._embedding_enqueuer.enqueue_many(
                ContentType.HIGHLIGHT,
                [highlight_id.value for highlight_id in undeleted],
                user_id.value,
                reference_id=str(book_id.value),
            )

        revived = {highlight_id.value for highlight_id in returned + undeleted}

        if revived:
            logger.info(
                "highlights_revived_by_rehighlight",
                book_id=book_id.value,
                returned_to_devices=len(returned),
                undeleted=len(undeleted),
            )

        return len(revived)

    async def _sync_device_edits_of_duplicates(
        self,
        duplicates: list[Highlight],
        stored: list[Highlight],
        book_id: BookId,
    ) -> int:
        """
        Carry the e-reader's note and style edits onto skipped duplicates.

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
        stored note, and the incoming style — but only when the incoming
        highlight resolved to one at all; without a colour or drawer to
        resolve, the stored style stays. Soft-deleted highlights are absent
        from the stored rows, so matching one must neither revive nor edit it.

        Args:
            duplicates: Highlights skipped by deduplication
            stored: The live highlights those duplicates matched
            book_id: Book the upload belongs to

        Returns:
            Number of stored highlights the device's edits were applied to
        """
        incoming_by_hash = {duplicate.content_hash: duplicate for duplicate in duplicates}

        edits: list[DeviceEdit] = []
        for highlight in stored:
            incoming = incoming_by_hash.get(highlight.content_hash)
            if incoming is None:
                continue

            incoming_edited_at = incoming.koreader_updated_at or incoming.datetime
            if self._has_recorded_device_edit(highlight):
                stored_edited_at = highlight.koreader_updated_at or highlight.datetime
                if incoming_edited_at <= stored_edited_at:
                    continue

            # The style row and the colour it stands for move together or not at all.
            drawn_as = incoming if incoming.highlight_style_id is not None else highlight
            edits.append(
                DeviceEdit(
                    highlight_id=highlight.id,
                    koreader_note=incoming.koreader_note or None,
                    highlight_style_id=drawn_as.highlight_style_id,
                    color=drawn_as.color,
                    drawing_style=drawn_as.drawing_style,
                    koreader_updated_at=incoming_edited_at,
                )
            )

        applied = await self.highlight_repository.bulk_apply_device_edits(edits)

        if applied:
            logger.info("highlight_device_edits_applied", book_id=book_id.value, count=applied)

        return applied

    @staticmethod
    def _has_recorded_device_edit(highlight: Highlight) -> bool:
        return highlight.koreader_updated_at is not None or highlight.koreader_note is not None
