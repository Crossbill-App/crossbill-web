"""Placing what a reader reports in a book, shared by every reader that reports it."""

from dataclasses import dataclass

from src.application.library.locations import Locator
from src.domain.reading.value_objects.reading_place import ReadingPlace


@dataclass(frozen=True)
class Stop:
    """Where a reader stopped, and the Locator of that place."""

    place: ReadingPlace
    locator: Locator
