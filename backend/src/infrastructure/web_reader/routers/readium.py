"""API router for a book's Readium manifest, position list, files and reading position."""

import re
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from starlette import status

from src.application.library.parsed_epub import TocEntry
from src.application.web_reader.commands.save_reading_position_use_case import (
    SaveReadingPositionUseCase,
)
from src.application.web_reader.commands.start_readium_session_use_case import (
    StartReadiumSessionUseCase,
)
from src.application.web_reader.dtos import PublicationToken
from src.application.web_reader.locator_placement import LocatorPageView
from src.application.web_reader.publications import (
    ParsedPublication,
    PublicationResource,
)
from src.application.web_reader.queries.get_publication_positions_use_case import (
    GetPublicationPositionsUseCase,
)
from src.application.web_reader.queries.get_publication_resource_use_case import (
    GetPublicationResourceUseCase,
)
from src.application.web_reader.queries.get_publication_use_case import GetPublicationUseCase
from src.application.web_reader.queries.get_resume_position_use_case import (
    GetResumePositionUseCase,
)
from src.application.web_reader.queries.publication_positions import PublicationPosition
from src.application.web_reader.queries.resume_position import (
    BrowserPosition,
    EreaderPosition,
    ResumeSource,
)
from src.config import get_settings
from src.core import container
from src.domain.common.exceptions import AuthenticationError
from src.domain.common.value_objects.ids import BookId
from src.domain.identity import User
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity import AuthenticatedCaller, get_authenticated_caller
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.routers.reader_clock import reader_now
from src.infrastructure.web_reader.dependencies import PublicationReader
from src.infrastructure.web_reader.schemas.locator_builders import container_locator, served_href
from src.infrastructure.web_reader.schemas.reading_position_schemas import (
    ReadingPosition,
    ReadingPositionUpdate,
    ResumePositionResponse,
    WebReaderLocatorSchema,
)
from src.infrastructure.web_reader.schemas.readium_schemas import (
    POSITION_LIST_MEDIA_TYPE,
    POSITION_LIST_REL,
    WEBPUB_MEDIA_TYPE,
    PositionList,
    ReadiumLink,
    ReadiumLocations,
    ReadiumLocator,
    ReadiumMetadata,
    ReadiumProperties,
    WebPublicationManifest,
)
from src.infrastructure.web_reader.schemas.readium_session_schemas import ReadiumSession
from src.infrastructure.web_reader.services.publication_token_service import (
    PUBLICATION_COOKIE_NAME,
)

router = APIRouter(prefix="/readium", tags=["readium"])

# Every href in the manifest is relative to the manifest's own URL, so a reader
# that has resolved `/readium/books/7/manifest.json` reaches the position list at
# `/readium/books/7/positions.json` with no base URL to configure.
POSITION_LIST_HREF = "positions.json"

# A table-of-contents entry that links nowhere. A Readium Link must have an
# href, so the entry keeps its title and points at the manifest itself.
UNLINKED_TOC_HREF = "#"

# A publication is one user's book, so a shared cache must not hold it.
RESOURCE_CACHE_CONTROL = "private"

# Readium reads a resource with `fetch()` and frames a blob it builds from the
# text, so this header never reaches the path the reader takes. A browser
# navigating straight at the URL gets same-origin markup the user uploaded, and
# `sandbox` with no tokens leaves that document an opaque origin with no
# scripts, no forms and no top-level navigation.
RESOURCE_CONTENT_SECURITY_POLICY = "sandbox"

# A plain `type/subtype`, no parameters, and deliberately narrower than RFC 9110
# §8.3.1's `token` -- which an EPUB's package document has no use for.
_MEDIA_TYPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]*/[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]*")
FALLBACK_MEDIA_TYPE = "application/octet-stream"

# An entity-tag as RFC 9110 §8.8.3 spells one: an optionally `W/`-prefixed
# quoted string, whose content is any visible character but the quote itself.
# The comparison for a GET is weak, so the prefix is read and discarded.
_ENTITY_TAG = re.compile(r'(?:W/)?"(?P<version>[\x21\x23-\x7e]*)"')


class WebpubJSONResponse(JSONResponse):
    """JSON served as ``application/webpub+json``, which is what a navigator looks for."""

    media_type = WEBPUB_MEDIA_TYPE


class PositionListJSONResponse(JSONResponse):
    """A position list served as the media type Readium registers for one."""

    media_type = POSITION_LIST_MEDIA_TYPE


def set_publication_cookie(response: Response, book_id: int, token: PublicationToken) -> None:
    """Set a book's publication token as an httpOnly cookie, dying with the token."""
    settings = get_settings()
    response.set_cookie(
        key=PUBLICATION_COOKIE_NAME,
        value=token.value,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=_publication_cookie_samesite(settings.COOKIE_SECURE),
        # The path is the scoping: a browser sends this cookie only to the routes
        # under it, so one book's credential never reaches another's.
        path=f"{settings.API_V1_PREFIX}/readium/books/{book_id}/",
        max_age=token.expires_in,
    )


def _publication_cookie_samesite(cookie_secure: bool) -> Literal["none", "lax"]:
    """Pick the widest ``SameSite`` the deployment's scheme allows (#838).

    ``none`` is not a relaxation of same-site policy here, it is the only value
    that works at all: the requests this cookie exists for are a chapter's own
    images, stylesheets and fonts, asked for by a ``blob:`` document Readium
    builds, and WebKit treats that document as cross-site. Under ``strict`` --
    and under ``lax``, which is no better -- Safari sends no cookie, the book's
    own cover 401s, and the reader draws a broken image where the page should
    be. Chromium counts the same document same-site, which is why nothing but
    Safari ever showed it.

    Every route the cookie authenticates is a GET of one book's files, scoped by
    path and expiring with the access token that minted it, so a cookie a
    cross-site embed can spend buys a response it cannot read for want of CORS.
    The write, ``PUT .../reading-position``, is Bearer-only and stays that way.

    ``none`` requires ``Secure`` (RFC 6265bis §5.5), so a plain-http development
    server would have the cookie rejected outright rather than merely withheld.
    There it falls back to ``lax``, which is what it can have: Safari cannot read
    an illustrated book against plain http, and every other browser can.
    """
    return "none" if cookie_secure else "lax"


@router.post(
    "/books/{book_id}/session",
    response_model=ReadiumSession,
    status_code=status.HTTP_200_OK,
)
async def start_readium_session(
    book_id: int,
    response: Response,
    caller: Annotated[AuthenticatedCaller, Depends(get_authenticated_caller)],
    use_case: StartReadiumSessionUseCase = Depends(
        inject_use_case(container.web_reader.start_readium_session_use_case)
    ),
) -> ReadiumSession:
    """Hand the browser a cookie that lets it load this book's resources.

    Bearer-only by design: a publication cookie can never extend itself. The 200
    body says when to re-mint, which the httpOnly cookie cannot.
    """
    token = await use_case.start_readium_session(
        book_id=book_id,
        user_id=caller.user.id.value,
        not_after=caller.access_token_expires_at,
    )
    # `Max-Age=0` would delete the cookie the browser still holds, so a spent
    # access token is refused rather than answered.
    if token.expires_in <= 0:
        raise AuthenticationError("Access token too close to expiry to start a Readium session")
    set_publication_cookie(response, book_id, token)
    return ReadiumSession(expires_in=token.expires_in)


@router.get(
    "/books/{book_id}/manifest.json",
    response_model=WebPublicationManifest,
    response_class=WebpubJSONResponse,
    status_code=status.HTTP_200_OK,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
async def get_readium_manifest(
    book_id: int,
    request: Request,
    reader: PublicationReader,
    use_case: GetPublicationUseCase = Depends(
        inject_use_case(container.web_reader.get_publication_use_case)
    ),
) -> WebpubJSONResponse:
    """Get the Readium Web Publication Manifest for a book's EPUB.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        StoredEpubMissingError: If the book's stored EPUB is missing (answers 503)
        InvalidEbookError: If the EPUB cannot be parsed (answers 400)
    """
    publication = await use_case.get_publication(
        book_id=book_id,
        user_id=reader.id.value,
    )
    manifest = _manifest(publication, self_href=_self_href(request))
    return WebpubJSONResponse(
        content=manifest.model_dump(mode="json", by_alias=True, exclude_none=True)
    )


@router.get(
    "/books/{book_id}/positions.json",
    response_model=PositionList,
    response_class=PositionListJSONResponse,
    status_code=status.HTTP_200_OK,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
async def get_readium_positions(
    book_id: int,
    reader: PublicationReader,
    use_case: GetPublicationPositionsUseCase = Depends(
        inject_use_case(container.web_reader.get_publication_positions_use_case)
    ),
) -> PositionListJSONResponse:
    """Get the Readium position list for a book's EPUB.

    This is what the manifest's ``position-list`` link resolves to: one Locator
    per synthetic page of the publication, which is how a reader turns "where am
    I" into a number it can show and store.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        StoredEpubMissingError: If the book's stored EPUB is missing (answers 503)
        InvalidEbookError: If the EPUB cannot be parsed, or declares more positions than a
            publication may hold (answers 400)
    """
    positions = await use_case.get_publication_positions(
        book_id=book_id,
        user_id=reader.id.value,
    )
    document = PositionList(
        total=len(positions),
        positions=[_locator(position) for position in positions],
    )
    return PositionListJSONResponse(
        content=document.model_dump(mode="json", by_alias=True, exclude_none=True)
    )


@router.get(
    "/books/{book_id}/reading-position",
    response_model=ResumePositionResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_200_OK,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
async def get_reading_position(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetResumePositionUseCase = Depends(
        inject_use_case(container.web_reader.get_resume_position_use_case)
    ),
) -> ResumePositionResponse:
    """Get where the Web Reader should open this book, whichever device was there last.

    Not merely what the Web Reader itself last stored: a reader who left off on their
    e-reader is answered with that place instead, if they were there later. The
    Web Reader's place is answered as it stored it; an e-reader's is derived from the
    book's EPUB.

    Always an object, never null: a book nobody has opened is an ordinary state.
    A book that does not exist, or belongs to another user, answers 404.

    Bearer-only, like the write: the publication cookie is a credential for a
    book's files and stays one.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    resume = await use_case.get_resume_position(BookId(book_id), current_user.id)
    return _resume_position(resume)


def _resume_position(resume: BrowserPosition | EreaderPosition | None) -> ResumePositionResponse:
    """Render where to open a book, in the coordinates a navigator speaks.

    The Web Reader's own locator already speaks them and goes back as
    ``WebReaderLocatorSchema`` models it; a device's Stop has its href pointed at the serving URL.
    """
    match resume:
        case None:
            return ResumePositionResponse(locator=None, source=None, recorded_at=None)
        case BrowserPosition(locator, recorded_at):
            return ResumePositionResponse(
                locator=WebReaderLocatorSchema.model_validate(locator),
                source=ResumeSource.WEB,
                recorded_at=recorded_at,
            )
        case EreaderPosition(locator, ended_at):
            return ResumePositionResponse(
                locator=WebReaderLocatorSchema.model_validate(
                    locator.to_dict() | {"href": served_href(locator.href)}
                ),
                source=ResumeSource.EREADER,
                recorded_at=ended_at,
            )


@router.put(
    "/books/{book_id}/reading-position",
    response_model=ReadingPosition,
    response_model_exclude_none=True,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "The locator names no place this book can be shown to have."
        },
        **EPUB_UNAVAILABLE_RESPONSES,
    },
)
async def put_reading_position(
    book_id: int,
    update: ReadingPositionUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    now: Annotated[datetime, Depends(reader_now)],
    use_case: SaveReadingPositionUseCase = Depends(
        inject_use_case(container.web_reader.save_reading_position_use_case)
    ),
) -> ReadingPosition:
    """Record where the reader has got to, and the Page Views they saw on the way.

    Bearer-only, though the publication cookie's path scope contains this route: the
    cookie is a read credential and stays one. The position is placed as the
    canonical KOReader xpoint before anything is stored and refused if the
    placement is too weak to say where it is. The Page Views go to real reading
    sessions, which is how Web Reader reading reaches the progress bar and the reading
    statistics.

    A write saying nothing newer than what is stored is answered with what is stored
    rather than refused: the write a closing tab sends and the one a page turn sends
    race by design.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        UnplaceableLocatorError: If the book does not hold the place the Locator
            names, or holds it too weakly (answers 422)
        OvertakenReadingPositionError: If the write was overtaken by another whose
            position was then removed (answers 422)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    stored = await use_case.save_reading_position(
        book_id=book_id,
        user_id=current_user.id.value,
        locator=container_locator(update.locator),
        stored_locator=update.locator.model_dump(mode="json", by_alias=True, exclude_none=True),
        recorded_at=update.recorded_at,
        now=now,
        page_views=[
            LocatorPageView(
                start=container_locator(page_view.start),
                end=container_locator(page_view.end),
                shown_at=now - timedelta(milliseconds=page_view.shown_ms_before_send),
                duration_ms=page_view.duration_ms,
            )
            for page_view in update.page_views
        ],
    )
    return _reading_position(stored)


def _reading_position(stored: WebReadingPosition) -> ReadingPosition:
    """Render a stored position as the Web Reader gets it back."""
    return ReadingPosition(
        locator=WebReaderLocatorSchema.model_validate(stored.locator),
        xpoint=stored.caret.xpoint.to_string(),
        updated_at=stored.updated_at,
    )


@router.get(
    "/books/{book_id}/resources/{path:path}",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {
            "content": {"*/*": {"schema": {"type": "string", "format": "binary"}}},
            "description": "The file, under the media type the publication declares for it.",
        },
        status.HTTP_304_NOT_MODIFIED: {"description": "The caller already holds this version."},
        **EPUB_UNAVAILABLE_RESPONSES,
    },
)
async def get_readium_resource(
    book_id: int,
    path: str,
    request: Request,
    reader: PublicationReader,
    use_case: GetPublicationResourceUseCase = Depends(
        inject_use_case(container.web_reader.get_publication_resource_use_case)
    ),
) -> Response:
    """Get one file of a book's publication, unchanged.

    ``path`` is a manifest href with the ``resources/`` prefix stripped and
    decoded once by ASGI, which is the archive member's own name. Only the files
    the manifest names are reachable.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        PublicationResourceNotFoundError: If the publication lists no such file (answers 404)
        StoredEpubMissingError: If the book's stored EPUB is missing (answers 503)
        InvalidEbookError: If the EPUB or the file cannot be read (answers 400)
        PublicationIndexUnavailableError: If the book's index could not be stored (answers 500)
    """
    resource = await use_case.get_publication_resource(
        book_id=book_id,
        user_id=reader.id.value,
        path=path,
        known_versions=_known_versions(request.headers.get("if-none-match")),
    )
    # A 304 updates the headers of the copy a cache already holds (RFC 9111
    # §4.3.4), so a policy left off one is a policy revalidation strips from a
    # stored response.
    headers = {
        "ETag": f'"{resource.version}"',
        "Cache-Control": RESOURCE_CACHE_CONTROL,
        "Content-Security-Policy": RESOURCE_CONTENT_SECURITY_POLICY,
    }
    if resource.content is None:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    # Content-Type is a raw header rather than `media_type`, which would append
    # `; charset=utf-8` to every `text/*` type. The bytes go out unchanged and an
    # EPUB's documents declare their own encoding.
    content_type = _servable_media_type(resource.media_type)
    return Response(content=resource.content, headers=headers | {"Content-Type": content_type})


def _known_versions(if_none_match: str | None) -> frozenset[str] | None:
    """Read the versions a caller says it already holds out of ``If-None-Match``.

    ``None`` is the wildcard, and is deliberately not a version: ``*`` is a
    legal entity-tag character, so a sentinel inside the set would make the
    quoted tag ``"*"`` indistinguishable from it.

    Anything that is not an entity-tag (RFC 9110 §8.8.3) is dropped rather than
    repaired: answering 304 to a validator the standard does not define tells a
    reader its copy is current on no authority, where serving the file does not.
    """
    if not if_none_match:
        return frozenset()
    # `*` stands for any current representation (RFC 9110 §13.1.2), and only on
    # its own -- mixed with tags it is not a header the grammar defines.
    if if_none_match.strip() == "*":
        return None
    parsed = (_ENTITY_TAG.fullmatch(tag.strip()) for tag in if_none_match.split(","))
    return frozenset(tag.group("version") for tag in parsed if tag is not None)


def _servable_media_type(declared: str) -> str:
    """Keep a package document's media type out of the response unless it is one.

    The value is copied from a file the user uploaded: one carrying a newline
    would smuggle a second header, one outside Latin-1 would fail to encode.
    """
    return declared if _MEDIA_TYPE.fullmatch(declared) else FALLBACK_MEDIA_TYPE


def _self_href(request: Request) -> str:
    """Where this manifest says it lives -- the URL everything else resolves against.

    ``PUBLIC_BASE_URL`` is required in production, where ``request.url`` names
    only the hop that reached this process. It is empty everywhere else, and
    there the request's own URL is the honest answer.
    """
    base = get_settings().PUBLIC_BASE_URL
    return f"{base}{request.url.path}" if base else str(request.url)


def _manifest(publication: ParsedPublication, self_href: str) -> WebPublicationManifest:
    """Render a parsed publication as a manifest served from ``self_href``."""
    metadata = publication.metadata
    return WebPublicationManifest(
        metadata=ReadiumMetadata(
            identifier=metadata.identifier,
            # Unreachable: the use case has already substituted the book's title
            # for a publication that states none, and a Book cannot have an empty
            # one. The `or` is what carries `str | None` into a required `str`.
            title=metadata.title or "",
            author=metadata.author,
            language=metadata.language,
        ),
        links=[
            ReadiumLink(href=self_href, rel="self", type=WEBPUB_MEDIA_TYPE),
            ReadiumLink(
                href=POSITION_LIST_HREF,
                rel=POSITION_LIST_REL,
                type=POSITION_LIST_MEDIA_TYPE,
            ),
        ],
        reading_order=[_resource_link(item) for item in publication.reading_order],
        resources=[_resource_link(item) for item in publication.resources],
        toc=[_toc_link(entry) for entry in publication.toc],
    )


def _locator(position: PublicationPosition) -> ReadiumLocator:
    """Render one computed position as a Locator pointing at the resource endpoint."""
    return ReadiumLocator(
        href=served_href(position.href),
        type=position.media_type,
        locations=ReadiumLocations(
            position=position.position,
            progression=position.progression,
            total_progression=position.total_progression,
        ),
    )


def _resource_link(resource: PublicationResource) -> ReadiumLink:
    """Render one publication file as a Link pointing at the resource endpoint."""
    layout = resource.layout
    return ReadiumLink(
        href=served_href(resource.href),
        type=resource.media_type,
        properties=ReadiumProperties(layout=layout.value) if layout else None,
    )


def _toc_link(entry: TocEntry) -> ReadiumLink:
    """Render one table-of-contents entry, and everything nested under it."""
    children = [_toc_link(child) for child in entry.children]
    return ReadiumLink(
        href=served_href(entry.href) if entry.href else UNLINKED_TOC_HREF,
        title=entry.title,
        children=children or None,
    )
