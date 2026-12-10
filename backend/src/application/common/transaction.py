"""Port for the commit a use case owns when one write spans several stores."""

from typing import Protocol


class Transaction(Protocol):
    """The unit of work of the current request.

    Most repositories commit their own writes. The ones that say they do not leave
    it to the use case, which commits here once everything that belongs together
    has been written.
    """

    async def commit(self) -> None: ...
