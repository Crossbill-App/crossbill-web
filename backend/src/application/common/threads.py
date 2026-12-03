"""Running synchronous CPU work off the event loop."""

import asyncio
from collections.abc import Callable, Hashable, Mapping


async def each_in_thread[K: Hashable, V, R](
    items: Mapping[K, V], ask: Callable[[V], R]
) -> dict[K, R]:
    """Apply ``ask`` to every item, all on one worker thread.

    One hop rather than one per item: each answer is pure CPU with no await in it,
    and many of them add up to time the event loop would charge to every other
    request in the process.
    """
    if not items:
        return {}
    return await asyncio.to_thread(lambda: {key: ask(item) for key, item in items.items()})
