"""Use case for attaching an EPUB to a book."""

import asyncio
import logging
from dataclasses import dataclass

from src.application.library.parsed_epub import ParsedEpub
from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.cover_image_service import CoverImageServiceProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.toc_chapters import chapters_from_toc
from src.application.web_reader.commands.backfill_book_locators_use_case import (
    BackfillBookLocatorsUseCase,
)
from src.application.web_reader.protocols.publication_repository import (
    PublicationRepositoryProtocol,
)
from src.application.web_reader.publications import ParsedPublication
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.library.entities.book import Book
from src.domain.library.entities.chapter import TocChapter
from src.domain.library.exceptions import InvalidEbookError, UnreadableEpubError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _DerivedEpub:
    cover: tuple[bytes, str] | None
    locations: BookLocations
    toc_chapters: list[TocChapter]
    publication: ParsedPublication


class AttachEpubUseCase:
    """Store an EPUB on a book along with everything derived from it."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        chapter_repository: ChapterRepositoryProtocol,
        file_repository: FileRepositoryProtocol,
        cover_image_service: CoverImageServiceProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        publication_repository: PublicationRepositoryProtocol,
        backfill_book_locators_use_case: BackfillBookLocatorsUseCase,
    ) -> None:
        self.book_repository = book_repository
        self.chapter_repository = chapter_repository
        self.file_repository = file_repository
        self.cover_image_service = cover_image_service
        self.book_locations_service = book_locations_service
        self.publication_repository = publication_repository
        self._backfill_book_locators_use_case = backfill_book_locators_use_case

    async def attach_epub(
        self, book: Book, content: bytes, parsed: ParsedEpub, user_id: UserId
    ) -> Book:
        """Attach the EPUB to the book and return the saved book. ``parsed`` is what the
        EPUB parser read from ``content``.

        Every parse the upload depends on runs before the first write, so an EPUB
        that fails one leaves nothing stored.
        """
        # Off the event loop: the parses drive zipfile and lxml over the whole
        # book several times, and one thread hop covers them all.
        derived = await asyncio.to_thread(
            self._derive, content, parsed, book.id, wants_cover=book.cover_file is None
        )

        epub_filename = book.set_file("epub")
        await self.file_repository.save_epub(epub_filename, content)
        if derived.cover is not None:
            processed_bytes, blurhash = derived.cover
            cover_filename = book.set_cover_file()
            book.set_cover_blurhash(blurhash)
            await self.file_repository.save_cover(cover_filename, processed_bytes)
        book.update_total_characters(
            derived.locations.length, self.book_locations_service.rule_version
        )
        book = await self.book_repository.save(book)

        await self._store_publication(book.id, epub_filename, derived.publication)
        await self.chapter_repository.sync_chapters_from_toc(book.id, user_id, derived.toc_chapters)
        # The file is what a locator was derived against, so a new one restates
        # every derived locator of the book -- whether or not the publication index
        # took. A Web Reader row's is the browser's, though none exists before a file.
        await self._backfill_book_locators_use_case.backfill_book_locators(
            book.id, user_id, derived.locations
        )
        return book

    def _derive(
        self, content: bytes, parsed: ParsedEpub, book_id: BookId, *, wants_cover: bool
    ) -> _DerivedEpub:
        try:
            book_locations = self.book_locations_service.open(content)
        except UnreadableEpubError as exc:
            raise InvalidEbookError(exc.reason, ebook_type="EPUB") from exc

        cover = None
        if wants_cover and parsed.cover:
            # A cover is decoration and the EPUB is the book: a corrupt cover image
            # (as in nested_toc.epub) would otherwise fail the whole upload in Pillow.
            try:
                cover = self.cover_image_service.process_cover(parsed.cover)
            except Exception:
                logger.exception("Failed to derive a cover for book %s", book_id.value)

        toc_chapters = chapters_from_toc(parsed.publication.toc, book_locations)
        if not toc_chapters:
            raise InvalidEbookError(
                "its table of contents names no chapter in the book", ebook_type="EPUB"
            )
        return _DerivedEpub(cover, book_locations, toc_chapters, parsed.publication)

    async def _store_publication(
        self, book_id: BookId, file_name: str, publication: ParsedPublication
    ) -> None:
        """Store the web reader's index, or drop a stale one when it cannot be stored.

        The index is a cache: a missing one is derived again by the first read that
        needs it, so its failure must not fail the upload.
        """
        try:
            await self.publication_repository.save(book_id, file_name, publication)
        except Exception:
            logger.exception("Failed to store a publication index for book %s", book_id.value)
            await self.publication_repository.delete(book_id)
