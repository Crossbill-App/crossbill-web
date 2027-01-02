"""Port for asking that Books without a current Text Index are indexed."""

from typing import Protocol


class TextIndexEnqueuerProtocol(Protocol):
    async def enqueue(self) -> None:
        """Enqueue the job that indexes every Book that needs it.

        Does nothing while the book text index is off, and never raises: a Book is
        created whether or not it can be indexed.
        """
        ...
