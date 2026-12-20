from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any

from dependency_injector.providers import Provider
from fastapi import FastAPI, Request
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

from src.database import DatabaseSession, bind_db_session

if TYPE_CHECKING:
    from src.containers.root import RootContainer

type ProviderSelector[T] = Callable[[RootContainer], Provider[T]]


def _app_container(request: Request) -> "RootContainer":
    return request.app.state.container


class UseCaseDependency[T]:
    """A FastAPI dependency that builds a provider's object from the app's container.

    Binds the request-scoped database session for as long as it takes to build
    the object, which is where the container reads it. Async so it runs in the
    request's own task, whose context no other request can see.
    """

    def __init__(self, select: ProviderSelector[T]) -> None:
        self.select = select

    async def __call__(self, request: Request, db: DatabaseSession) -> T:
        provider = self.select(_app_container(request))
        with bind_db_session(db):
            return provider()


inject_use_case = UseCaseDependency


def attach_container(app: FastAPI, container: "RootContainer") -> None:
    """Serve ``app``'s routes from ``container``; call it once every router is included.

    Selects each route's providers now, so a name the container lacks fails when
    the app is built rather than on the first request that reaches it.
    """
    app.state.container = container
    for route_context in iter_route_contexts(app.routes):
        if isinstance(route_context.original_route, APIRoute):
            for dependency in _use_case_dependencies(route_context.dependant):
                dependency.select(container)


def _use_case_dependencies(dependant: Dependant) -> Iterator[UseCaseDependency[Any]]:
    for sub_dependant in dependant.dependencies:
        if isinstance(sub_dependant.call, UseCaseDependency):
            yield sub_dependant.call
        yield from _use_case_dependencies(sub_dependant)
