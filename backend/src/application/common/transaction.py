"""The unit of work a use case commits once, over every adapter it wrote through."""

from typing import Protocol


class Transaction(Protocol):
    """Only adapters that do not commit themselves write inside a transaction a use case
    commits: a self-committing one would commit the half-finished work with its own."""

    async def commit(self) -> None: ...
