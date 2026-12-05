from typing import Protocol


class StoredEpubMissingError(Exception):
    """Storage does not hold the EPUB a book names: storage has lost data."""

    def __init__(self, filename: str) -> None:
        super().__init__(f"Storage holds no EPUB named {filename!r}")
        self.filename = filename


class FileRepositoryProtocol(Protocol):
    async def save_epub(self, filename: str, content: bytes) -> str: ...

    async def save_cover(self, filename: str, content: bytes) -> str: ...

    async def delete_epub(self, filename: str) -> bool: ...

    async def delete_cover(self, filename: str | None) -> bool: ...

    async def get_epub(self, filename: str) -> bytes:
        """The EPUB's bytes.

        Raises:
            StoredEpubMissingError: If storage holds no EPUB by that name.
        """
        ...

    async def get_cover(self, filename: str | None) -> bytes | None: ...
