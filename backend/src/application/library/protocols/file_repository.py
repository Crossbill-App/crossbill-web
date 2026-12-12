from typing import Protocol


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
