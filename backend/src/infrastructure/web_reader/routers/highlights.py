"""Making a highlight in the Web Reader (M4.2, #751).

Outside the ``/readium`` prefix, like the highlight-locator reads it answers for:
that prefix is the publication cookie's path scope, and a credential a book's own
markup can make the browser spend must never reach a write (ADR-0004 §8). This is
Bearer-only, and not version-gated -- no plugin calls it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from starlette import status

from src.application.web_reader.commands.create_highlight_from_locator_use_case import (
    CreatedHighlight,
    CreateHighlightFromLocatorUseCase,
)
from src.domain.identity import User
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.web_reader.schemas.highlight_schemas import (
    CreatedHighlightResponse,
    SelectionHighlightCreate,
)
from src.infrastructure.web_reader.schemas.locator_builders import (
    container_locator,
    served_locator_schema,
)

router = APIRouter(tags=["highlights"])


@router.post(
    "/books/{book_id}/highlights",
    response_model=CreatedHighlightResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {
            "model": CreatedHighlightResponse,
            "description": "The book already held this passage; the stored highlight is returned.",
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "description": "The selected text is not in this book, or is in too many places."
        },
        **EPUB_UNAVAILABLE_RESPONSES,
    },
)
async def create_highlight(
    book_id: int,
    body: SelectionHighlightCreate,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateHighlightFromLocatorUseCase = Depends(
        inject_use_case(lambda c: c.web_reader.create_highlight_from_locator_use_case)
    ),
) -> CreatedHighlightResponse:
    """Store a passage the reader selected in the Web Reader.

    The selection is placed as the canonical KOReader xpoints before anything
    is stored and refused with 422 if the book does not hold the selected text, or
    holds it in so many places that which one was meant cannot be said. What is
    stored is an ordinary highlight, so it reaches the e-reader through the sync
    that already exists and shows up in every view that renders one.

    A new highlight is answered with its ``locator``, so the reader can draw it without
    a second request.

    The same passage marked twice is one highlight: a selection whose text the book
    already holds answers **200** with the stored highlight instead of 201, and one
    the reader had deleted comes back rather than being stored again. That stored
    highlight may sit at another occurrence of the same words, and is answered without
    a ``locator``, so a reader that needs to draw it should ask
    ``GET /highlights/{id}/locator`` where it is rather than assume it is where this
    selection was.

    A selection may name a ``color``, one of the nine KOReader colours, and
    is then drawn in it and wears the label that colour has in the book.

    \f
    Raises:
        BookNotFoundError: If the user has no such book (answers 404)
        ValidationError: If the locator quotes no text, or only characters that
            cover no text of the book (answers 400)
        UnplaceableLocatorError: If the book does not hold the selected text, or
            holds it in too many places (answers 422)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    result = await use_case.create_highlight(
        book_id=book_id,
        user_id=current_user.id.value,
        locator=container_locator(body.locator),
        device_datetime=body.datetime.replace(tzinfo=None),
        highlight_note=body.highlight_note,
        color=body.color,
        drawing_style=body.drawing_style,
    )
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return _created_highlight(result)


def _created_highlight(result: CreatedHighlight) -> CreatedHighlightResponse:
    """Render the stored highlight as the Web Reader gets it back."""
    highlight = result.highlight
    return CreatedHighlightResponse(
        id=highlight.id.value,
        book_id=highlight.book_id.value,
        chapter_id=highlight.chapter_id.value if highlight.chapter_id else None,
        text=highlight.text,
        highlight_note=highlight.highlight_note,
        color=highlight.color,
        start_xpoint=highlight.placement.xpoints.start.to_string(),
        end_xpoint=highlight.placement.xpoints.end.to_string(),
        datetime=highlight.datetime,
        locator=served_locator_schema(result.locator) if result.locator else None,
    )
