"""How Character Offsets are stored: one INTEGER each, a range of them as two columns."""

from typing import Protocol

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


class OffsetRange(Protocol):
    @property
    def start(self) -> CharacterOffset: ...

    @property
    def end(self) -> CharacterOffset: ...
