"""Routes resolve what they need from the container of the app serving them."""

from collections.abc import AsyncGenerator
from typing import Annotated

import pytest
from dependency_injector import providers
from fastapi import APIRouter, Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.containers.root import RootContainer
from src.database import get_db
from src.infrastructure.common.di import attach_container, inject_use_case
from src.infrastructure.library.routers import covers
from tests.fakes import StubFileRepository

COVER_FILENAME = "0f8fad5b-d9cb-469f-a165-70867728950e.jpg"
COVER_BYTES = b"\xff\xd8 a cover"


class OneCover(StubFileRepository):
    async def get_cover(self, filename: str | None) -> bytes | None:
        return COVER_BYTES if filename == COVER_FILENAME else None


async def _no_db() -> AsyncGenerator[AsyncSession, None]:
    yield AsyncSession()


def _app(router: APIRouter, container: RootContainer) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = _no_db
    attach_container(app, container)
    return app


async def _get(app: FastAPI, path: str) -> tuple[int, bytes]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(path)
    return response.status_code, response.content


async def test_a_cover_is_served_from_the_container_of_the_app_serving_it() -> None:
    container = RootContainer()
    container.shared.file_repository.override(OneCover())

    status_code, content = await _get(_app(covers.router, container), f"/covers/{COVER_FILENAME}")

    assert status_code == status.HTTP_200_OK
    assert content == COVER_BYTES


async def test_a_use_case_is_built_from_the_container_of_the_app_serving_it() -> None:
    router = APIRouter()

    @router.get("/use-case")
    async def use_case_name(  # pyright: ignore[reportUnusedFunction]
        use_case: Annotated[str, Depends(inject_use_case(lambda c: c.notes.create_note_use_case))],
    ) -> str:
        return use_case

    container = RootContainer()
    container.notes.create_note_use_case.override(providers.Object("the app's own"))

    status_code, content = await _get(_app(router, container), "/use-case")

    assert status_code == status.HTTP_200_OK
    assert content == b'"the app\'s own"'


def test_attaching_a_container_that_lacks_a_provider_a_route_depends_on_fails() -> None:
    async def needs_a_misnamed_use_case(
        use_case: Annotated[object, Depends(inject_use_case(lambda c: c.notes.no_such_use_case))],
    ) -> None:
        return None

    router = APIRouter()

    @router.get("/misnamed")
    async def misnamed() -> None:  # pyright: ignore[reportUnusedFunction]
        return None

    app = FastAPI()
    app.include_router(router, dependencies=[Depends(needs_a_misnamed_use_case)])

    with pytest.raises(AttributeError, match="no_such_use_case"):
        attach_container(app, RootContainer())
