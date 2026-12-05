"""The client-version gate over the endpoints only the KOReader plugin calls.

Driven through the endpoints because which routes carry the gate is half of
what can go wrong. The contract values are literals rather than imports from
``client_version``: a plugin in the wild reads these strings, and a value
derived from the module under test would always match itself.
"""

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from fastapi.routing import iter_route_contexts
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.infrastructure.common.client_version import require_koreader_plugin
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.identity.services.password_service import hash_password
from src.main import app
from src.models import User
from tests.conftest import create_test_book

CLIENT_HEADER = "X-Crossbill-Client"
PLUGIN = "koreader-plugin"
MIN_VERSION = "0.17.0"
UPGRADE_REQUIRED_CODE = "client_upgrade_required"
UPDATE_URL = "https://github.com/Crossbill-App/koreader-plugin"

CLIENT_BOOK_ID = "gated-book"

# The whole plugin-only surface. The structural tests at the bottom hold this
# list against the app's routing table and its OpenAPI schema, so a gate added
# or lost anywhere fails here.
GATED_ROUTES: list[tuple[str, str]] = [
    ("POST", "/api/v1/ereader/books"),
    ("GET", f"/api/v1/ereader/books/{CLIENT_BOOK_ID}"),
    ("GET", f"/api/v1/ereader/books/{CLIENT_BOOK_ID}/digest"),
    ("GET", f"/api/v1/ereader/books/{CLIENT_BOOK_ID}/highlights"),
    ("GET", f"/api/v1/ereader/books/{CLIENT_BOOK_ID}/flashcards"),
    ("POST", "/api/v1/ereader/flashcard_reviews"),
    ("POST", "/api/v1/highlights/sync"),
    ("POST", "/api/v1/reading_sessions/sync"),
    # The deprecated aliases of the two above, gated just as they are.
    ("POST", "/api/v1/highlights/upload"),
    ("POST", "/api/v1/reading_sessions/upload"),
]

# The same surface as route templates, which is how the app describes itself.
EXPECTED_GATED_OPERATIONS = {
    (method, path.replace(CLIENT_BOOK_ID, "{client_book_id}")) for method, path in GATED_ROUTES
}

HTTP_METHODS = {"GET", "PUT", "POST", "DELETE", "OPTIONS", "HEAD", "PATCH", "TRACE"}

HIGHLIGHT_SYNC = {
    "client_book_id": CLIENT_BOOK_ID,
    "highlights": [
        {
            "start_xpoint": "/body/DocFragment[1]/body/p[1]/text().0",
            "end_xpoint": "/body/DocFragment[1]/body/p[1]/text().10",
            "text": "A sentence worth keeping",
            "datetime": "2026-01-15 14:30:22",
        }
    ],
}

SESSION_SYNC = {
    "client_book_id": CLIENT_BOOK_ID,
    "sessions": [
        {
            "start_time": "2026-01-15T10:00:00Z",
            "end_time": "2026-01-15T11:00:00Z",
            "device_id": "kobo-1",
            "page_views": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/p[1]/text().10",
                    "shown_at": "2026-01-15T10:05:00Z",
                    "duration_seconds": 30,
                }
            ],
        }
    ],
}


def expected_body(received_version: str | None) -> dict[str, Any]:
    """The entire 426 response body, not only its ``detail``.

    A plugin parses the whole document, so an extra top-level key or a bare
    string ``detail`` is a contract change too.
    """
    return {
        "detail": {
            "code": UPGRADE_REQUIRED_CODE,
            "client": PLUGIN,
            "min_supported_version": MIN_VERSION,
            "received_version": received_version,
            "update_url": UPDATE_URL,
        }
    }


@pytest.fixture
async def gated_book(db_session: AsyncSession) -> models.Book:
    """A book the plugin would address by its client_book_id."""
    return await create_test_book(
        db_session=db_session,
        user_id=1,
        title="Gated Book",
        client_book_id=CLIENT_BOOK_ID,
    )


@pytest.fixture
async def unauthenticated_client(client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    """A client with no current-user override, so authentication really runs.

    Built on ``client`` for the database and container overrides, minus the
    override that would hide the order of the gate and the login check.
    """
    app.dependency_overrides.pop(get_current_user, None)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as bare_client:
        yield bare_client


@pytest.mark.parametrize(
    ("method", "path"),
    GATED_ROUTES,
    ids=[f"{method} {path}" for method, path in GATED_ROUTES],
)
async def test_every_gated_route_rejects_a_client_that_names_none(
    client: AsyncClient, gated_book: models.Book, method: str, path: str
) -> None:
    """The gate answers before the body is read, so an empty request is enough."""
    response = await client.request(method, path)

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    assert response.json() == expected_body(received_version=None)


async def test_highlight_sync_writes_nothing_for_a_client_that_names_none(
    client: AsyncClient, db_session: AsyncSession, gated_book: models.Book
) -> None:
    response = await client.post("/api/v1/highlights/sync", json=HIGHLIGHT_SYNC)

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    stored = await db_session.execute(select(models.Highlight))
    assert stored.scalars().all() == []


async def test_reading_session_sync_writes_nothing_for_a_client_that_names_none(
    client: AsyncClient, db_session: AsyncSession, gated_book: models.Book
) -> None:
    response = await client.post("/api/v1/reading_sessions/sync", json=SESSION_SYNC)

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    stored = await db_session.execute(select(models.ReadingSession))
    assert stored.scalars().all() == []


async def test_an_outdated_plugin_is_turned_away_before_it_authenticates(
    unauthenticated_client: AsyncClient, gated_book: models.Book
) -> None:
    """A plugin too old to be served learns that, not that its token is missing.

    The 401 half is the control: without it this would pass on a route that
    answers 426 to everyone.
    """
    outdated = await unauthenticated_client.get(f"/api/v1/ereader/books/{CLIENT_BOOK_ID}")

    assert outdated.status_code == status.HTTP_426_UPGRADE_REQUIRED, outdated.text
    assert outdated.json() == expected_body(received_version=None)

    current = await unauthenticated_client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: f"{PLUGIN}/{MIN_VERSION}"},
    )

    assert current.status_code == status.HTTP_401_UNAUTHORIZED, current.text


@pytest.mark.parametrize(
    "version",
    [
        # The last plugin to send sessions without Page Views.
        "0.16.0",
        # Below the minimum numerically, above it lexicographically.
        "0.9.0",
    ],
)
async def test_version_below_the_minimum_is_rejected(
    client: AsyncClient, gated_book: models.Book, version: str
) -> None:
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: f"{PLUGIN}/{version}"},
    )

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    assert response.json() == expected_body(received_version=version)


@pytest.mark.parametrize(
    "version",
    [
        "banana",
        "v0.17.0",
        # A lenient parse would read two parts as newer than the minimum.
        "1.2",
        "0.17.0-beta.1",
        "",
    ],
)
async def test_version_we_cannot_read_is_rejected(
    client: AsyncClient, gated_book: models.Book, version: str
) -> None:
    """Fail closed: an unreadable version is not evidence of a new enough client."""
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: f"{PLUGIN}/{version}"},
    )

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    assert response.json() == expected_body(received_version=None)


async def test_an_oversized_version_number_is_rejected_not_crashed(
    client: AsyncClient, gated_book: models.Book
) -> None:
    """A version too long for ``int()`` is unreadable, not a 500 before auth."""
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: f"{PLUGIN}/1.1.{'9' * 5000}"},
    )

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    assert response.json() == expected_body(received_version=None)


@pytest.mark.parametrize("header_value", ["", "   "])
async def test_a_header_that_names_no_client_is_rejected(
    client: AsyncClient, gated_book: models.Book, header_value: str
) -> None:
    """An empty value names no client, so it cannot pass as an unknown one."""
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: header_value},
    )

    assert response.status_code == status.HTTP_426_UPGRADE_REQUIRED, response.text
    assert response.json() == expected_body(received_version=None)


@pytest.mark.parametrize("version", [MIN_VERSION, "0.17.1", "1.0.0"])
async def test_version_at_or_above_the_minimum_is_served(
    client: AsyncClient, gated_book: models.Book, version: str
) -> None:
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: f"{PLUGIN}/{version}"},
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["bookname"] == "Gated Book"


async def test_client_we_have_no_requirement_for_is_served(
    client: AsyncClient, gated_book: models.Book
) -> None:
    """The gate polices our own clients' versions, not who may call the API."""
    response = await client.get(
        f"/api/v1/ereader/books/{CLIENT_BOOK_ID}",
        headers={CLIENT_HEADER: "someones-script/0.0.1"},
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["bookname"] == "Gated Book"


async def test_ungated_endpoint_serves_a_client_that_names_none(
    client: AsyncClient, gated_book: models.Book
) -> None:
    """The web app sends no such header and must keep working."""
    response = await client.get("/api/v1/books/")

    assert response.status_code == status.HTTP_200_OK, response.text
    assert [book["title"] for book in response.json()["items"]] == ["Gated Book"]


async def test_login_serves_a_client_that_names_none(
    client: AsyncClient, db_session: AsyncSession, test_user: User
) -> None:
    """A plugin too old to be served still has to be able to authenticate."""
    password = "correct-horse-battery-staple"
    test_user.hashed_password = await hash_password(password)
    await db_session.commit()

    response = await client.post(
        "/api/v1/auth/login",
        data={"username": test_user.email, "password": password},
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["access_token"]


def test_exactly_the_named_operations_carry_the_gate() -> None:
    """Exactly these operations carry the gate -- none lost, none spread further.

    Routers are included lazily, so the dependency lists live behind
    ``iter_route_contexts`` rather than on ``app.routes``.
    """
    gated = {
        (method, context.path)
        for context in iter_route_contexts(app.routes)
        if any(
            depends.dependency is require_koreader_plugin
            for depends in getattr(context, "dependencies", None) or ()
        )
        for method in context.methods or ()
    }

    assert gated == EXPECTED_GATED_OPERATIONS


def test_426_is_documented_on_exactly_the_gated_operations() -> None:
    """The plugin identifies the gate by status code alone, so 426 must be unique."""
    documented = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method, operation in operations.items()
        if method.upper() in HTTP_METHODS
        if str(status.HTTP_426_UPGRADE_REQUIRED) in operation.get("responses", {})
    }

    assert documented == EXPECTED_GATED_OPERATIONS
