"""The unit of work a use case commits once, over every adapter it wrote through."""

from typing import Protocol


class Transaction(Protocol):
    """Only adapters that do not commit themselves write inside a transaction a use case
    commits: a self-committing one would commit the half-finished work with its own."""

    async def commit(self) -> None: ...

    async def rollback(self) -> None:
        """Undo what was written since the last commit, also after a failed write."""
        ...
