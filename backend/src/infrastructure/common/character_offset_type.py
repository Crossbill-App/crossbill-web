"""How Character Offsets are stored: one INTEGER each, a pair of them as two columns."""

from collections.abc import Callable
from typing import NamedTuple, Protocol

from sqlalchemy import Dialect, Integer
from sqlalchemy.types import TypeDecorator

from src.domain.common.value_objects.character_offset import CharacterOffset


class CharacterOffsetType(TypeDecorator[CharacterOffset]):
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value: CharacterOffset | None, dialect: Dialect) -> int | None:
        return value.value if value is not None else None

    def process_result_value(self, value: int | None, dialect: Dialect) -> CharacterOffset | None:
        return CharacterOffset(value) if value is not None else None


class OffsetPair(Protocol):
    @property
    def start(self) -> CharacterOffset: ...

    @property
    def end(self) -> CharacterOffset: ...


class OffsetColumns(NamedTuple):
    """The ``start_offset`` and ``end_offset`` columns of one row, both set or both ``NULL``."""

    start_offset: CharacterOffset | None
    end_offset: CharacterOffset | None


def offset_columns(offsets: OffsetPair | None) -> OffsetColumns:
    if offsets is None:
        return OffsetColumns(None, None)
    return OffsetColumns(offsets.start, offsets.end)


def paired_offsets[P: OffsetPair](
    pair: Callable[[CharacterOffset, CharacterOffset], P],
    start_offset: CharacterOffset | None,
    end_offset: CharacterOffset | None,
) -> P | None:
    if start_offset is None or end_offset is None:
        return None
    return pair(start_offset, end_offset)
