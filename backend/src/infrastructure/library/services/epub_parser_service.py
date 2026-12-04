"""Infrastructure service for parsing EPUB files."""

import logging
from io import BytesIO

import ebooklib
from ebooklib import epub

from src.application.web_reader.publications import ParsedPublication
from src.domain.library.entities.epub_metadata import EpubMetadata
from src.infrastructure.common.memory import trims_memory
from src.infrastructure.library.services.epub_publication_parser import (
    read_epub_metadata,
    read_publication,
)

logger = logging.getLogger(__name__)


class EpubParserService:
    """Infrastructure service for parsing EPUB files."""

    @trims_memory
    def validate_epub(self, content: bytes) -> bool:
        """
        Validate epub file using ebooklib.

        Args:
            content: The file content as bytes

        Returns:
            True if valid epub, False otherwise
        """
        try:
            epub_file = BytesIO(content)
            book = epub.read_epub(epub_file)

            if not book.get_metadata("DC", "title"):
                logger.warning("EPUB missing title metadata")

            return True

        except Exception as e:
            logger.error(f"EPUB validation failed: {e!s}")
            return False

    @trims_memory
    def parse_publication(self, epub_content: bytes) -> ParsedPublication:
        """Resolve an EPUB into its reading order, resources, TOC and metadata."""
        return read_publication(epub_content)

    @trims_memory
    def extract_metadata(self, content: bytes) -> EpubMetadata:
        """Read the title, creators and language the EPUB's package document states."""
        return read_epub_metadata(content)

    @trims_memory
    def extract_cover(self, epub_content: bytes) -> bytes | None:
        """
        Extract cover image from an EPUB file.

        Tries three strategies in order:
        1. OPF metadata via get_metadata("OPF", "cover")
        2. Items with ITEM_COVER type
        3. Scanning OPF "meta" entries for cover reference (handles namespace issues)

        Returns None if no cover found or on any error.
        """
        try:
            book = epub.read_epub(BytesIO(epub_content))

            # Strategy 1: Check OPF metadata for cover item ID
            cover_meta = book.get_metadata("OPF", "cover")
            if cover_meta:
                cover_id = cover_meta[0][1].get("content", "") if cover_meta[0][1] else ""
                if cover_id:
                    item = book.get_item_with_id(cover_id)
                    if item:
                        content = item.get_content()
                        if content:
                            logger.info("Extracted cover from OPF metadata")
                            return bytes(content)

            # Strategy 2: Fall back to ITEM_COVER type
            cover_items = list(book.get_items_of_type(ebooklib.ITEM_COVER))
            if cover_items:
                content = cover_items[0].get_content()
                if content:
                    logger.info("Extracted cover from ITEM_COVER")
                    return bytes(content)

            # Strategy 3: Scan OPF "meta" entries for cover reference
            # ebooklib sometimes stores <meta name="cover" content="..."/> under
            # ("OPF", "meta") instead of ("OPF", "cover") due to XML namespace handling.
            opf_meta_entries = book.get_metadata("OPF", "meta")
            for _text, attrs in opf_meta_entries:
                if attrs.get("name") == "cover":
                    cover_id = attrs.get("content", "")
                    if cover_id:
                        item = book.get_item_with_id(cover_id)
                        if item:
                            content = item.get_content()
                            if content:
                                logger.info("Extracted cover from OPF meta scan")
                                return bytes(content)

            logger.info("No cover image found in EPUB")
            return None

        except Exception as e:
            logger.warning(f"Failed to extract cover from EPUB: {e!s}")
            return None
