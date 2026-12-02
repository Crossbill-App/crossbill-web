"""The columns of a row that spans a stretch of its book."""

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from src.domain.common.value_objects import XPointRange
from src.domain.common.value_objects.character_offset import CharacterOffset, CharacterRange
from src.infrastructure.common.character_offset_type import CharacterOffsetType


class SpanColumns:
    """Where the row starts and ends, as xpoints and as the Character Offsets derived from them."""

    start_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)


def span_values(xpoints: XPointRange, offsets: CharacterRange) -> dict[str, str | CharacterOffset]:
    """The values of the span columns, keyed by column name."""
    return {
        "start_xpoint": xpoints.start.to_string(),
        "end_xpoint": xpoints.end.to_string(),
        "start_offset": offsets.start,
        "end_offset": offsets.end,
    }
