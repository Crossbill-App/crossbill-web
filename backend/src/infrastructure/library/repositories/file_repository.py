"""Repository for file I/O operations."""

import asyncio
import logging

from src.config import BOOK_COVERS_DIR, EPUBS_DIR  # type: ignore[attr-defined]
from src.domain.library.exceptions import StoredEpubMissingError
from src.infrastructure.library.repositories.file_names import validate_filename

logger = logging.getLogger(__name__)


class FileRepository:
    """Repository for managing book files (EPUB, covers)."""

    async def save_epub(self, filename: str, content: bytes) -> str:
        """Save an EPUB file to disk."""
        validate_filename(filename)
        await asyncio.to_thread(lambda: EPUBS_DIR.mkdir(parents=True, exist_ok=True))
        file_path = EPUBS_DIR / filename
        await asyncio.to_thread(file_path.write_bytes, content)
        logger.info(f"Saved EPUB file: {file_path}")
        return file_path.name

    async def save_cover(self, filename: str, content: bytes) -> str:
        """Save a cover image to disk."""
        validate_filename(filename)
        await asyncio.to_thread(lambda: BOOK_COVERS_DIR.mkdir(parents=True, exist_ok=True))
        file_path = BOOK_COVERS_DIR / filename
        await asyncio.to_thread(file_path.write_bytes, content)
        logger.info(f"Saved cover file: {file_path}")
        return file_path.name

    async def delete_epub(self, filename: str) -> bool:
        """
        Delete an EPUB file by filename.

        Args:
            filename: Name of the file to delete

        Returns:
            True if file was deleted, False if not found
        """
        validate_filename(filename)
        file_path = EPUBS_DIR / filename
        if not await asyncio.to_thread(file_path.exists):
            logger.info(f"No EPUB file found: {file_path}")
            return False

        try:
            await asyncio.to_thread(file_path.unlink)
            logger.info(f"Deleted EPUB file: {file_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete EPUB file {file_path}: {e!s}")
            return False

    async def delete_cover(self, filename: str | None) -> bool:
        """
        Delete a cover image by filename.

        Args:
            filename: Name of the file to delete, or None

        Returns:
            True if file was deleted, False if not found or filename is None
        """
        if filename is None:
            return False
        validate_filename(filename)
        file_path = BOOK_COVERS_DIR / filename
        if not await asyncio.to_thread(file_path.exists):
            logger.info(f"No cover file found: {file_path}")
            return False

        try:
            await asyncio.to_thread(file_path.unlink)
            logger.info(f"Deleted cover file: {file_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete cover file {file_path}: {e!s}")
            return False

    async def get_epub(self, filename: str) -> bytes:
        """
        Get EPUB file content by filename.

        Raises:
            StoredEpubMissingError: If no EPUB file has that name.
        """
        validate_filename(filename)
        file_path = EPUBS_DIR / filename
        try:
            return await asyncio.to_thread(file_path.read_bytes)
        except FileNotFoundError as e:
            raise StoredEpubMissingError(filename) from e

    async def get_cover(self, filename: str | None) -> bytes | None:
        """
        Get cover image content by filename.

        Args:
            filename: Name of the file to read

        Returns:
            Cover image content as bytes, or None if not found
        """
        if filename is None:
            return None
        validate_filename(filename)
        file_path = BOOK_COVERS_DIR / filename
        if not await asyncio.to_thread(file_path.exists):
            return None
        return await asyncio.to_thread(file_path.read_bytes)
