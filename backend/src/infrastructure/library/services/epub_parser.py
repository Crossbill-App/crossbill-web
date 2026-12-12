"""Read what an upload takes from an EPUB: its metadata, its cover and its table of contents.

The module is the adapter wired as the upload's EPUB parser.
"""

# pyright: reportPrivateUsage=false

import logging
import zipfile

from lxml import etree

from src.application.library.parsed_epub import ParsedEpub
from src.domain.library.entities.epub_metadata import EpubMetadata
from src.domain.library.exceptions import InvalidEbookError
from src.infrastructure.common.memory import trims_memory
from src.infrastructure.common.zip_members import read_member
from src.infrastructure.library.services.epub_package import (
    OPF_NS,
    EpubPackage,
    ManifestItem,
    children,
    container_path,
    dc_elements,
    first_metadata,
    open_epub,
    read_package,
    read_toc,
)

logger = logging.getLogger(__name__)

_COVER_PROPERTY = "cover-image"


@trims_memory
def parse_epub(epub_content: bytes) -> ParsedEpub:
    """Read what an upload takes from an EPUB, opening the archive once.

    Raises:
        InvalidEbookError: If the bytes are not a readable EPUB, or its package
            document is missing or unparseable.
    """
    with open_epub(epub_content) as archive:
        package = read_package(archive)
        cover = _read_cover(archive, package)
        toc = read_toc(archive, package)
    return ParsedEpub(_epub_metadata(package.element), cover, toc)


def _epub_metadata(package: etree._Element) -> EpubMetadata:
    values = dc_elements(package)
    return EpubMetadata(
        title=first_metadata(values, "title"),
        authors=tuple(
            author
            for element in values.get("creator", [])
            if (author := (element.text or "").strip())
        ),
        language=first_metadata(values, "language"),
    )


def _read_cover(archive: zipfile.ZipFile, package: EpubPackage) -> bytes | None:
    """The cover image the package document names, or ``None`` when it names none or
    the archive does not yield the one it names: a cover is decoration, and never
    costs the book.

    EPUB 3 marks the manifest item with the ``cover-image`` property; EPUB 2 names
    the item's id in ``<meta name="cover">``.
    """
    item = _cover_item(package)
    path = container_path(package.directory, item.file_name) if item else None
    if path is None or path not in archive.namelist():
        return None
    try:
        return read_member(archive, archive.getinfo(path))
    except InvalidEbookError as e:
        logger.warning(f"Cover {path!r} cannot be read: {e!s}")
        return None


def _cover_item(package: EpubPackage) -> ManifestItem | None:
    marked = next((item for item in package.items if _COVER_PROPERTY in item.properties), None)
    if marked is not None:
        return marked
    # Matched by local name: publishers write this EPUB 2 meta with and without
    # the package namespace.
    cover_id = next(
        (
            meta.get("content")
            for meta in children(package.element.find(f"{{{OPF_NS}}}metadata"), "{*}meta")
            if meta.get("name") == "cover"
        ),
        None,
    )
    return next((item for item in package.items if cover_id and item.item_id == cover_id), None)
