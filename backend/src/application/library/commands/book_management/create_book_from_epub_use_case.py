"""Use case for creating a book from an uploaded EPUB."""

import asyncio
from dataclasses import dataclass

import structlog

from src.application.library.parsed_epub import ParsedEpub
from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.cover_image_service import CoverImageServiceProtocol
from src.application.library.protocols.epub_parser import EpubParserProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.toc_chapters import chapters_from_toc
from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import Book
from src.domain.library.entities.chapter import TocChapter
from src.domain.library.exceptions import (
    BookAlreadyExistsError,
    InvalidEbookError,
    UnreadableEpubError,
)
from src.domain.library.services.book_identity import book_title_for, ereader_book_id_for

# The width of the books.language column.
_MAX_LANGUAGE_LENGTH = 10

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _Cover:
    image: bytes
    blurhash: str


@dataclass(frozen=True)
class _DerivedEpub:
    cover: _Cover | None
    locations: BookLocations
    toc_chapters: list[TocChapter]


class CreateBookFromEpubUseCase:
    """Create a book from an uploaded EPUB, under the id the KOReader plugin gives it."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        chapter_repository: ChapterRepositoryProtocol,
        epub_parser: EpubParserProtocol,
        file_repository: FileRepositoryProtocol,
        cover_image_service: CoverImageServiceProtocol,
        book_locations_service: BookLocationsServiceProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.chapter_repository = chapter_repository
        self.epub_parser = epub_parser
        self.file_repository = file_repository
        self.cover_image_service = cover_image_service
        self.book_locations_service = book_locations_service

    async def create_book_from_epub(
        self,
        content: bytes,
        file_name: str | None,
        user_id: UserId,
        *,
        ereader_book_id: str | None = None,
        page_count: int | None = None,
    ) -> Book:
        """Create the book with its EPUB and everything derived from it.

        Every parse the book depends on runs before the first write, so an EPUB
        that fails one leaves nothing stored.
        """
        # Off the event loop: each parse drives zipfile and lxml over the whole book.
        parsed = await asyncio.to_thread(self.epub_parser.parse_epub, content)
        metadata = parsed.metadata
        title = book_title_for(metadata.title, file_name)
        ereader_book_id = self._resolve_ereader_book_id(
            ereader_book_id, ereader_book_id_for(title, metadata.authors)
        )

        if await self.book_repository.find_by_ereader_book_id(ereader_book_id, user_id) is not None:
            raise BookAlreadyExistsError(ereader_book_id)
        derived = await asyncio.to_thread(self._derive, content, parsed)

        language = metadata.language
        book = Book.create(
            user_id=user_id,
            title=title,
            total_characters=derived.locations.length,
            offsets_version=self.book_locations_service.rule_version,
            ereader_book_id=ereader_book_id,
            author="\n".join(metadata.authors) or None,
            language=language if language and len(language) <= _MAX_LANGUAGE_LENGTH else None,
            page_count=page_count,
            cover_blurhash=derived.cover.blurhash if derived.cover else None,
        )

        # Saves commit at once, with no unit of work: failures are compensated, not rolled back.
        try:
            await self._store_files(book, content, derived)
            book = await self.book_repository.save(book)
        except Exception:
            await self._delete_files(book)
            raise
        try:
            await self.chapter_repository.add_chapters(book.id, derived.toc_chapters)
        except Exception:
            # Row first, so a failed delete leaves a whole book, not a row naming a lost file.
            await self.book_repository.delete(book)
            await self._delete_files(book)
            raise
        return book

    def _derive(self, content: bytes, parsed: ParsedEpub) -> _DerivedEpub:
        try:
            book_locations = self.book_locations_service.open(content)
        except UnreadableEpubError as exc:
            raise InvalidEbookError(exc.reason, ebook_type="EPUB") from exc

        cover = None
        if parsed.cover:
            # A cover is decoration and the EPUB is the book: a corrupt cover image
            # (as in nested_toc.epub) would otherwise fail the whole upload in Pillow.
            try:
                cover = _Cover(*self.cover_image_service.process_cover(parsed.cover))
            except Exception:
                logger.exception("cover_derivation_failed")

        toc_chapters = chapters_from_toc(parsed.toc, book_locations)
        if not toc_chapters:
            raise InvalidEbookError(
                "its table of contents names no chapter in the book", ebook_type="EPUB"
            )
        return _DerivedEpub(cover, book_locations, toc_chapters)

    async def _store_files(self, book: Book, content: bytes, derived: _DerivedEpub) -> None:
        await self.file_repository.save_epub(book.ebook_file, content)
        if book.cover_file is not None and derived.cover is not None:
            await self.file_repository.save_cover(book.cover_file, derived.cover.image)

    async def _delete_files(self, book: Book) -> None:
        await self.file_repository.delete_epub(book.ebook_file)
        await self.file_repository.delete_cover(book.cover_file)

    @staticmethod
    def _resolve_ereader_book_id(sent: str | None, from_metadata: str) -> str:
        if sent is None:
            return from_metadata
        if sent != from_metadata:
            logger.warning(
                "ereader_book_id_mismatch",
                sent_ereader_book_id=sent,
                metadata_ereader_book_id=from_metadata,
            )
        return sent
