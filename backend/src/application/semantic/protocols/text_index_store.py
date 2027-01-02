"""Port for the Text Indexes of Books, and for what one is made from."""

from dataclasses import dataclass
from typing import Protocol

from src.application.library.stored_epub import BookFile
from src.application.semantic.chunking import Chunk


@dataclass(frozen=True)
class TextIndexVersions:
    """What a Text Index was made with. A Book needs indexing once any of them changes."""

    chunking_version: int
    offsets_version: int
    model_name: str
    model_version: str


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk: Chunk
    vector: list[float]


class TextIndexStoreProtocol(Protocol):
    """Writes inside a transaction the calling use case commits; no method commits."""

    async def books_needing_index(self, versions: TextIndexVersions) -> list[BookFile]:
        """Every Book without a Text Index made with exactly these versions, oldest first.

        A Book without Chapters is left out: its upload has not finished.
        """
        ...

    async def replace(
        self, book: BookFile, versions: TextIndexVersions, chunks: list[EmbeddedChunk]
    ) -> None:
        """Store the Book's Text Index in place of the one it has, if any."""
        ...
