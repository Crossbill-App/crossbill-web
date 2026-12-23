"""Read an EPUB into the index a Readium Web Publication Manifest is rendered from.

The module is the adapter wired as the web reader's publication parser.
"""

# pyright: reportPrivateUsage=false

import logging
import mimetypes
from collections.abc import Iterable, Mapping
from urllib.parse import quote

from lxml import etree

from src.application.web_reader.publications import (
    FALLBACK_MEDIA_TYPE,
    ParsedPublication,
    PublicationLayout,
    PublicationMetadata,
    PublicationResource,
    epub_content_hash,
    plain_media_type,
)
from src.domain.library.exceptions import InvalidEpubError
from src.infrastructure.common.memory import trims_memory
from src.infrastructure.library.services.epub_package import (
    OPF_NS,
    ItemRef,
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

# EPUB states the same two layouts twice over: once for the publication as a
# metadata value, and per spine document as an itemref property, spelled differently.
_LAYOUT_BY_RENDITION_VALUE = {
    "pre-paginated": PublicationLayout.FIXED,
    "reflowable": PublicationLayout.REFLOWABLE,
}
_LAYOUT_BY_ITEMREF_PROPERTY = {
    "rendition:layout-pre-paginated": PublicationLayout.FIXED,
    "rendition:layout-reflowable": PublicationLayout.REFLOWABLE,
}

# Publishers write this one often enough that every reader corrects it.
_MEDIA_TYPE_CORRECTIONS = {"image/jpg": "image/jpeg"}


@trims_memory
def parse_publication(epub_content: bytes) -> ParsedPublication:
    """Resolve an EPUB into its reading order, resources, table of contents and metadata.

    Raises:
        InvalidEpubError: If the bytes are not a readable EPUB, its package
            document is missing or unparseable, or its spine names nothing the
            publication contains.
    """
    with open_epub(epub_content) as archive:
        package = read_package(archive)
        toc = read_toc(archive, package)
        sizes = {entry.filename: entry.file_size for entry in archive.infolist()}

    items_by_id = {item.item_id: item for item in package.items}
    in_manifest = [ref.idref for ref in package.spine if ref.idref in items_by_id]
    if dangling := len(package.spine) - len(in_manifest):
        logger.warning(f"Dropped {dangling} spine documents the manifest does not name")
    reading_order = _resources(
        (items_by_id[idref] for idref in in_manifest),
        package.directory,
        sizes,
        layouts=_spine_layouts(package.spine, _default_layout(package.element)),
    )
    if not reading_order:
        raise InvalidEpubError("has no readable spine documents")

    in_spine = set(in_manifest)
    # Layout is a property of a reading-order item, so what is merely served
    # alongside carries none even where the publication states one.
    resources = _resources(
        (item for item in package.items if item.item_id not in in_spine),
        package.directory,
        sizes,
        layouts={},
    )

    logger.info(
        f"Parsed publication: {len(reading_order)} reading-order items, {len(resources)} resources"
    )
    return ParsedPublication(
        metadata=_metadata(package.element),
        reading_order=reading_order,
        resources=resources,
        toc=toc,
        content_hash=epub_content_hash(epub_content),
    )


def _metadata(package: etree._Element) -> PublicationMetadata:
    values = dc_elements(package)
    return PublicationMetadata(
        title=first_metadata(values, "title"),
        author=first_metadata(values, "creator"),
        language=first_metadata(values, "language"),
        identifier=_identifier(package.get("unique-identifier"), values.get("identifier", [])),
    )


def _identifier(unique_id: str | None, identifiers: list[etree._Element]) -> str | None:
    # The package says which of a book's several identifiers it *is*, so position
    # says nothing; a stand-in invented here would rename the book on every parse.
    designated = next(
        (
            element.text
            for element in identifiers
            if element.get("id") == unique_id and element.text
        ),
        None,
    )
    if designated is not None:
        return designated
    return identifiers[0].text if identifiers and identifiers[0].text else None


def _default_layout(package: etree._Element) -> PublicationLayout | None:
    for meta in children(package.find(f"{{{OPF_NS}}}metadata"), f"{{{OPF_NS}}}meta"):
        # A meta carrying `refines` describes the one resource it names, not the
        # publication, so reading it here would let a chapter set the book's layout.
        if meta.get("property") == "rendition:layout" and meta.get("refines") is None:
            return _LAYOUT_BY_RENDITION_VALUE.get((meta.text or "").strip())
    return None


def _spine_layouts(
    spine: Iterable[ItemRef], default: PublicationLayout | None
) -> dict[str, PublicationLayout | None]:
    layouts: dict[str, PublicationLayout | None] = {}

    for itemref in spine:
        layouts[itemref.idref] = default
        for prop in itemref.properties:
            if layout := _LAYOUT_BY_ITEMREF_PROPERTY.get(prop):
                layouts[itemref.idref] = layout

    return layouts


def _media_type(declared: str | None, file_name: str) -> str:
    if declared:
        media_type = plain_media_type(declared)
        return _MEDIA_TYPE_CORRECTIONS.get(media_type, media_type)
    return plain_media_type(mimetypes.guess_type(file_name.lower())[0] or FALLBACK_MEDIA_TYPE)


def _resources(
    items: Iterable[ManifestItem],
    opf_dir: str,
    sizes: dict[str, int],
    layouts: Mapping[str, PublicationLayout | None],
) -> tuple[PublicationResource, ...]:
    resources: list[PublicationResource] = []

    for item in items:
        path = container_path(opf_dir, item.file_name)
        if path is None:
            logger.warning(
                f"Dropped manifest item pointing outside the publication: {item.item_id!r}"
            )
            continue
        # A manifest is a promise: an entry whose size nobody knows would put a
        # 404 in the reading order, so it is dropped rather than published.
        size = sizes.get(path)
        if size is None:
            logger.warning(f"Dropped manifest item the archive does not hold: {path!r}")
            continue
        # Encoded exactly once, from the same resolved name the size was looked
        # up under, so it is byte-identical to a derived locator's href.
        resources.append(
            PublicationResource(
                href=quote(path, safe="/"),
                media_type=_media_type(item.declared_media_type, item.file_name),
                size=size,
                layout=layouts.get(item.item_id),
            )
        )

    return tuple(resources)
