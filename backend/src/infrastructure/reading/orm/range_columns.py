"""The columns of a row that covers a range of its book."""

from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from src.domain.common.value_objects import CharacterOffset, Placement
from src.infrastructure.common.character_offset_type import CharacterOffsetType


class RangeColumns:
    """Where the row starts and ends, as xpoints and as the Character Offsets derived from them."""

    start_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)


def range_values(placement: Placement) -> dict[str, str | CharacterOffset]:
    """The values of the range columns, keyed by column name."""
    return {
        "start_xpoint": placement.xpoints.start.to_string(),
        "end_xpoint": placement.xpoints.end.to_string(),
        "start_offset": placement.offsets.start,
        "end_offset": placement.offsets.end,
    }
