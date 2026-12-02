"""The columns of a row that spans a stretch of its book."""

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from src.domain.common.value_objects.character_offset import CharacterOffset
from src.infrastructure.common.character_offset_type import CharacterOffsetType


class SpanColumns:
    """Where the row starts and ends, as xpoints and as the Character Offsets derived from them."""

    start_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
