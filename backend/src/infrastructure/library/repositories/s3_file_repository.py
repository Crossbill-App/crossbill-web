"""S3-compatible repository for file I/O operations."""

import asyncio
import logging
from typing import Any

import boto3

from src.application.library.protocols.file_repository import StoredEpubMissingError
from src.config import Settings

logger = logging.getLogger(__name__)


def _validate_filename(filename: str) -> None:
    """Validate that a filename does not contain path traversal sequences."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError(f"Invalid filename: {filename}")


class S3FileRepository:
    """Repository for managing book files (EPUB, covers) in S3-compatible storage."""

    def __init__(self, s3_client: Any, bucket_name: str) -> None:  # noqa: ANN401
        self._client = s3_client
        self._bucket = bucket_name

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_object(self, key: str) -> bytes:
        """Get an object from S3 by exact key, raising the client's NoSuchKey if not found."""
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()  # type: ignore[no-any-return]

    def _delete_object(self, key: str) -> bool:
        """Delete an object from S3 by exact key. Returns True if deleted."""
        try:
            # Check if exists first
            self._client.head_object(Bucket=self._bucket, Key=key)
        except Exception:
            return False
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
            logger.info(f"Deleted S3 object: {key}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete S3 object {key}: {e!s}")
            return False

    def _object_exists(self, key: str) -> bool:
        """Check if an object exists in S3."""
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Public interface (FileRepositoryProtocol)
    # ------------------------------------------------------------------

    async def save_epub(self, filename: str, content: bytes) -> str:
        """Upload an EPUB file to S3."""
        _validate_filename(filename)
        key = f"epubs/{filename}"
        await asyncio.to_thread(self._client.put_object, Bucket=self._bucket, Key=key, Body=content)
        logger.info(f"Uploaded EPUB to S3: {key}")
        return filename

    async def save_cover(self, filename: str, content: bytes) -> str:
        """Upload a cover image to S3."""
        _validate_filename(filename)
        key = f"book-covers/{filename}"
        await asyncio.to_thread(self._client.put_object, Bucket=self._bucket, Key=key, Body=content)
        logger.info(f"Uploaded cover to S3: {key}")
        return filename

    async def delete_epub(self, filename: str) -> bool:
        """
        Delete an EPUB file from S3 by filename.

        Args:
            filename: Name of the file to delete

        Returns:
            True if deleted, False if not found or on error
        """
        _validate_filename(filename)
        return await asyncio.to_thread(self._delete_object, f"epubs/{filename}")

    async def delete_cover(self, filename: str | None) -> bool:
        """
        Delete a cover image from S3 by filename.

        Args:
            filename: Name of the file to delete, or None

        Returns:
            True if deleted, False if not found, error, or filename is None
        """
        if filename is None:
            return False
        _validate_filename(filename)
        return await asyncio.to_thread(self._delete_object, f"book-covers/{filename}")

    async def get_epub(self, filename: str) -> bytes:
        """
        Retrieve EPUB file content from S3 by filename.

        Raises:
            StoredEpubMissingError: If the bucket holds no EPUB by that name.
        """
        _validate_filename(filename)
        try:
            return await asyncio.to_thread(self._get_object, f"epubs/{filename}")
        except self._client.exceptions.NoSuchKey as e:
            raise StoredEpubMissingError(filename) from e

    async def get_cover(self, filename: str | None) -> bytes | None:
        """
        Retrieve cover image content from S3 by filename.

        Args:
            filename: Name of the file to retrieve, or None

        Returns:
            Cover image bytes or None if not found or filename is None
        """
        if filename is None:
            return None
        _validate_filename(filename)
        try:
            return await asyncio.to_thread(self._get_object, f"book-covers/{filename}")
        except self._client.exceptions.NoSuchKey:
            return None


def build_s3_file_repository(settings: Settings) -> S3FileRepository:
    """Build the S3-backed store with a client for the configured bucket."""
    client: Any = boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY_ID,
        aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        region_name=settings.S3_REGION,
    )
    return S3FileRepository(s3_client=client, bucket_name=settings.S3_BUCKET_NAME)  # type: ignore[arg-type]
