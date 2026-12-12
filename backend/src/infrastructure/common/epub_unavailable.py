"""The OpenAPI answer of every endpoint that opens a book's stored EPUB."""

from typing import Any, Final

from starlette import status

EPUB_UNAVAILABLE_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "description": "The book's stored EPUB is missing or cannot be read."
    },
}
