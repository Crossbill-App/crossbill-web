"""Read an EPUB's package document and its table of contents from the open archive."""

# pyright: reportPrivateUsage=false

import logging
import posixpath
import zipfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from io import BytesIO
from typing import NamedTuple, cast
from urllib.parse import quote, unquote

from lxml import etree

from src.application.library.parsed_epub import TocEntry
from src.domain.library.exceptions import InvalidEbookError
from src.infrastructure.common.zip_members import read_member

logger = logging.getLogger(__name__)

_CONTAINER_PATH = "META-INF/container.xml"
OPF_NS = "http://www.idpf.org/2007/opf"
_CONTAINER_NS = "urn:oasis:names:tc:opendocument:xmlns:container"
_DC_NS = "http://purl.org/dc/elements/1.1/"
_NCX_NS = "http://www.daisy.org/z3986/2005/ncx/"

_NAV_PROPERTY = "nav"

_NAMES_TOC = "contains(concat(' ', normalize-space(.), ' '), ' toc ')"
# Read as HTML, ``epub:type`` keeps its prefix rather than resolving to a
# namespace; it names a list of tokens, and any other attribute only guesses.
_TOC_NAV = f"//nav[@*[name()='epub:type'][{_NAMES_TOC}]]"
_ANY_TOC_NAV = f"//nav[@*[{_NAMES_TOC}]]"


class ManifestItem(NamedTuple):
    """One ``<item>`` of the package document's manifest."""

    item_id: str
    file_name: str
    declared_media_type: str | None
    properties: tuple[str, ...]


class ItemRef(NamedTuple):
    """One ``<itemref>`` of the package document's spine."""

    idref: str
    properties: tuple[str, ...]


class EpubPackage(NamedTuple):
    """One parsed package document, where it sits in the container, its manifest and spine.

    Attributes:
        ncx_id: The manifest id the spine names as its NCX, ``None`` when it names none.
    """

    element: etree._Element
    directory: str
    items: tuple[ManifestItem, ...]
    spine: tuple[ItemRef, ...]
    ncx_id: str | None


class _NavigationSource(NamedTuple):
    """The member a table of contents is written in, and the reader for it."""

    file_name: str
    parse: Callable[[bytes, str], tuple[TocEntry, ...]]


@contextmanager
def open_epub(epub_content: bytes) -> Iterator[zipfile.ZipFile]:
    """Open the EPUB's archive, any failure to read it raising ``InvalidEbookError``."""
    try:
        with zipfile.ZipFile(BytesIO(epub_content)) as archive:
            yield archive
    except InvalidEbookError:
        raise
    except Exception as e:
        raise InvalidEbookError(f"unreadable package document: {e!s}", "epub") from e


def read_package(archive: zipfile.ZipFile) -> EpubPackage:
    """The package document ``container.xml`` names, with its manifest items.

    Raises:
        InvalidEbookError: If the container or the package document is missing.
    """
    container = etree.fromstring(_read_structural_document(archive, _CONTAINER_PATH))
    rootfile = container.find(f".//{{{_CONTAINER_NS}}}rootfile")
    opf_path = rootfile.get("full-path") if rootfile is not None else None
    if not opf_path:
        raise InvalidEbookError("container.xml names no package document", "epub")
    package = etree.fromstring(_read_structural_document(archive, opf_path))
    spine = package.find(f"{{{OPF_NS}}}spine")
    return EpubPackage(
        element=package,
        directory=posixpath.dirname(opf_path),
        items=_manifest_items(package),
        spine=tuple(
            ItemRef(idref, tuple((itemref.get("properties") or "").split()))
            for itemref in children(spine, f"{{{OPF_NS}}}itemref")
            if (idref := itemref.get("idref"))
        ),
        ncx_id=(spine.get("toc") or None) if spine is not None else None,
    )


def children(parent: etree._Element | None, tag: str) -> Iterable[etree._Element]:
    """The children of ``parent`` matching ``tag``, none when there is no parent."""
    # Matching by tag keeps a comment or a processing instruction -- whose
    # ``tag`` is not a string at all -- from being read as an element.
    return parent.iterfind(tag) if parent is not None else ()


def dc_elements(package: etree._Element) -> dict[str, list[etree._Element]]:
    """The package's Dublin Core metadata elements, by local name, in document order."""
    values: dict[str, list[etree._Element]] = {}
    for element in children(package.find(f"{{{OPF_NS}}}metadata"), f"{{{_DC_NS}}}*"):
        values.setdefault(str(element.tag).rpartition("}")[2], []).append(element)
    return values


def first_metadata(values: dict[str, list[etree._Element]], name: str) -> str | None:
    """The text of the first ``name`` element, or ``None`` when it has none."""
    entries = values.get(name)
    return entries[0].text if entries and entries[0].text else None


def container_path(opf_dir: str, file_name: str) -> str | None:
    """``file_name`` resolved against ``opf_dir``, or ``None`` when it leaves the container."""
    # A path that leaves the container names something the EPUB does not hold.
    resolved = posixpath.normpath(posixpath.join(opf_dir, file_name))
    if resolved.startswith(("/", "../")) or resolved == "..":
        return None
    return resolved


def read_toc(archive: zipfile.ZipFile, package: EpubPackage) -> tuple[TocEntry, ...]:
    """The table of contents, from the navigation document or else the NCX.

    Raises:
        InvalidEbookError: If the archive holds the navigation but will not yield it.
    """
    source = _navigation_source(package)
    if source is None:
        return ()

    member = posixpath.normpath(posixpath.join(package.directory, source.file_name))
    # Navigation the archive does not hold degrades like navigation that cannot
    # be read, rather than costing the book as a missing package document does.
    try:
        archive.getinfo(member)
    except KeyError:
        logger.warning(f"EPUB names navigation it does not hold: {member!r}")
        return ()

    # Navigation that cannot be parsed costs the table of contents alone; one the
    # archive will not yield -- corrupt, cut short -- costs the book.
    try:
        return source.parse(_read_structural_document(archive, member), posixpath.dirname(member))
    except InvalidEbookError:
        raise
    except Exception as e:
        logger.warning(f"EPUB navigation {member!r} could not be read: {e!s}")
        return ()


def _read_structural_document(archive: zipfile.ZipFile, name: str) -> bytes:
    try:
        entry = archive.getinfo(posixpath.normpath(name))
    except KeyError as e:
        raise InvalidEbookError(f"is missing {name!r}", "epub") from e
    return read_member(archive, entry)


def _manifest_items(package: etree._Element) -> tuple[ManifestItem, ...]:
    items: list[ManifestItem] = []

    for element in children(package.find(f"{{{OPF_NS}}}manifest"), f"{{{OPF_NS}}}item"):
        href = element.get("href")
        if not href:
            logger.warning(f"Dropped manifest item naming no file: {element.get('id')!r}")
            continue
        items.append(
            ManifestItem(
                item_id=element.get("id") or "",
                file_name=unquote(href),
                declared_media_type=element.get("media-type"),
                properties=tuple((element.get("properties") or "").split()),
            )
        )

    return tuple(items)


def _navigation_source(package: EpubPackage) -> _NavigationSource | None:
    # An EPUB carrying both is read from the navigation document, which is
    # the one its own version defines.
    for item in package.items:
        if _NAV_PROPERTY in item.properties:
            return _NavigationSource(item.file_name, _parse_nav)

    for item in package.items:
        if item.item_id == package.ncx_id:
            return _NavigationSource(item.file_name, _parse_ncx)

    return None


def _parse_nav(document: bytes, nav_dir: str) -> tuple[TocEntry, ...]:
    # Read as HTML rather than as XML because that is what a navigation document
    # is served as, and a book whose nav is malformed XML still navigates.
    root = etree.fromstring(document, etree.HTMLParser(encoding="utf-8"))
    navs = cast(list[etree._Element], root.xpath(_TOC_NAV) or root.xpath(_ANY_TOC_NAV))
    if not navs:
        logger.warning("Navigation document states no table of contents")
        return ()

    ordered_list = navs[0].find("ol")
    return _nav_entries(ordered_list, nav_dir) if ordered_list is not None else ()


def _nav_entries(ordered_list: etree._Element, nav_dir: str) -> tuple[TocEntry, ...]:
    entries: list[TocEntry] = []

    for item in ordered_list.findall("li"):
        sublist = item.find("ol")
        link = item.find("a")
        href = link.get("href") if link is not None else None
        if sublist is not None:
            heading = link if link is not None else item.find("span")
            entries.append(
                TocEntry(
                    _text_content(heading) if heading is not None else "",
                    _entry_href(nav_dir, href),
                    _nav_entries(sublist, nav_dir),
                )
            )
        elif link is not None and href:
            entries.append(TocEntry(_text_content(link), _entry_href(nav_dir, href), ()))

    return tuple(entries)


def _text_content(element: etree._Element) -> str:
    return "".join(cast(Iterable[str], element.itertext()))


def _parse_ncx(document: bytes, ncx_dir: str) -> tuple[TocEntry, ...]:
    nav_map = etree.fromstring(document).find(f"{{{_NCX_NS}}}navMap")
    return _ncx_entries(nav_map, ncx_dir) if nav_map is not None else ()


def _ncx_entries(parent: etree._Element, ncx_dir: str) -> tuple[TocEntry, ...]:
    entries: list[TocEntry] = []

    for point in parent.iterfind(f"{{{_NCX_NS}}}navPoint"):
        label = point.find(f"{{{_NCX_NS}}}navLabel/{{{_NCX_NS}}}text")
        content = point.find(f"{{{_NCX_NS}}}content")
        entries.append(
            TocEntry(
                title=(label.text or "") if label is not None else "",
                href=_entry_href(ncx_dir, content.get("src") if content is not None else None),
                children=_ncx_entries(point, ncx_dir),
            )
        )

    return tuple(entries)


def _entry_href(base_dir: str, href: str | None) -> str | None:
    # A link is written relative to the document that writes it, and arrives
    # still encoded, so it is decoded once here and encoded once on the way out.
    if not href:
        return None
    path, _, fragment = href.partition("#")
    # A reference naming no member -- one carrying a scheme, or a fragment alone
    # -- would otherwise resolve to the directory the navigation sits in.
    if not path or ":" in path.partition("/")[0]:
        return None
    resolved = container_path(base_dir, unquote(path))
    if resolved is None:
        # An entry whose href escapes links nowhere rather than being dropped: a
        # hostile link costs its own line and not the nesting under it.
        logger.warning(f"TOC entry pointing outside the EPUB links nowhere: {href!r}")
        return None
    encoded = quote(resolved, safe="/")
    return f"{encoded}#{quote(unquote(fragment), safe='')}" if fragment else encoded
