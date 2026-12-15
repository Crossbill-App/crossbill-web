"""Pydantic schemas for the ereader highlight-pull API."""

from datetime import datetime as dt
from typing import Final

from pydantic import BaseModel, field_serializer

# KOReader's own timestamp format. The plugin writes what we send here straight
# into a device annotation, so this response keeps the annotation's shape while the
# web API serves the same instants as ISO.
KOREADER_DATETIME_FORMAT: Final = "%Y-%m-%d %H:%M:%S"


class EreaderHighlightItem(BaseModel):
    """A single highlight as the e-reader receives it back.

    ``ereader_updated_at`` is when it was last edited on an e-reader, null until it
    has been.
    """

    id: int
    text: str
    start_xpoint: str
    end_xpoint: str
    datetime: dt
    ereader_updated_at: dt | None
    chapter_number: int | None
    chapter_name: str | None
    color: str | None
    drawing_style: str | None
    highlight_note: str | None
    origin_device_id: str | None

    @field_serializer("datetime")
    def _created_as_koreader_datetime(self, value: dt) -> str:
        """Render the creation time the way KOReader writes it."""
        return value.strftime(KOREADER_DATETIME_FORMAT)

    @field_serializer("ereader_updated_at")
    def _edited_as_koreader_datetime(self, value: dt | None) -> str | None:
        """Render the last e-reader edit the way KOReader writes it, if there is one."""
        return value.strftime(KOREADER_DATETIME_FORMAT) if value is not None else None
