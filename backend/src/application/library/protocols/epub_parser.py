from typing import Protocol

from src.domain.library.entities.epub_metadata import EpubMetadata


class EpubParserProtocol(Protocol):
    def extract_cover(self, epub_content: bytes) -> bytes | None: ...

    def extract_metadata(self, epub_content: bytes) -> EpubMetadata: ...
