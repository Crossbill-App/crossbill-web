"""Public endpoint for serving book cover images."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status
from starlette.responses import Response

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.domain.library.exceptions import CoverNotFoundError
from src.infrastructure.common.di import inject_use_case

router = APIRouter(prefix="/covers", tags=["covers"])

# UUID filename pattern: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx.jpg
_UUID_FILENAME_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg$"
)


@router.get("/{filename}", status_code=status.HTTP_200_OK, response_class=Response)
async def get_cover(
    filename: str,
    file_repository: Annotated[
        FileRepositoryProtocol, Depends(inject_use_case(lambda c: c.shared.file_repository))
    ],
) -> Response:
    """
    Get a book cover image by filename.

    This is a public endpoint - no authentication required.
    Cover filenames are UUIDs, making enumeration infeasible.
    """
    if not _UUID_FILENAME_RE.match(filename):
        raise CoverNotFoundError(filename)

    cover_bytes = await file_repository.get_cover(filename)

    if cover_bytes is None:
        raise CoverNotFoundError(filename)

    return Response(
        content=cover_bytes,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
