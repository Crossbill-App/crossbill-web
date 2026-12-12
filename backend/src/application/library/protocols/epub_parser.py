from typing import Protocol

from src.application.library.parsed_epub import ParsedEpub


class EpubParserProtocol(Protocol):
    def parse_epub(self, epub_content: bytes) -> ParsedEpub:
        """Read what an upload takes from an EPUB: its metadata, cover and table of contents.

        Raises:
            InvalidEbookError: If the bytes are not a readable EPUB, or its package
                document is missing or unparseable.
        """
        ...
