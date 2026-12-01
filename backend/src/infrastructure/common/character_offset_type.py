"""The column type that stores a Character Offset as an INTEGER."""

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
