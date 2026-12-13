"""Pydantic schemas for Highlight API request/response validation."""

from datetime import UTC
from datetime import datetime as dt
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.reading.value_objects.highlight_label import LabelableColor
from src.infrastructure.reading.schemas.bookmark_schemas import Bookmark
from src.infrastructure.tagging.schemas.tag_schemas import (
    TagGroupInBook,
    TagInBook,
)

if TYPE_CHECKING:
    # Import at runtime is handled below to avoid circular imports
    pass

# Import Flashcard after defining HighlightResponseBase to avoid circular imports
# This will be moved after the class definitions


def _drop_offset(value: dt) -> dt:
    """Reduce an e-reader timestamp to the offsetless wall clock we store.

    KOReader sends the e-reader's local time with no offset, so there is nothing to
    drop for the plugin. A client that does send one is converted to UTC rather
    than having its offset quietly ignored.
    """
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


EreaderDatetime = Annotated[dt, AfterValidator(_drop_offset)]

# An e-reader's name for a Colour or a Drawing Style, as wide as the column it is stored in.
EreaderName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


def _not_the_web_reader(device_id: str) -> str:
    if device_id == WEB_READER_DEVICE_ID:
        raise ValueError(f"{WEB_READER_DEVICE_ID!r} is reserved for Crossbill's web reader")
    return device_id


PushDeviceId = Annotated[
    str, StringConstraints(max_length=100), AfterValidator(_not_the_web_reader)
]


class HighlightBase(BaseModel):
    """Base schema for Highlight."""

    text: str = Field(..., min_length=1, description="Highlighted text")
    datetime: EreaderDatetime = Field(
        ...,
        description=(
            "When the highlight was made, on the clock of the device it was made on. An "
            "e-reader sends it without a UTC offset because it does not know one; KOReader's "
            "'YYYY-MM-DD HH:MM:SS' is accepted on the way in."
        ),
    )


class HighlightPushItem(HighlightBase):
    """One highlight in a Push."""

    start_xpoint: str = Field(
        ..., min_length=1, description="KOReader xpoint where the highlight starts"
    )
    end_xpoint: str = Field(..., min_length=1, description="KOReader xpoint where it ends")
    color: str | None = Field(
        None, description="Highlight color from KOReader (e.g. 'gray', 'yellow')"
    )
    drawer: str | None = Field(
        None,
        description="The Drawing Style, under KOReader's name for it (e.g. 'lighten', 'strikeout')",
    )
    highlight_note: str | None = Field(
        None, validation_alias="note", description="The Highlight Note typed in KOReader"
    )
    datetime_updated: EreaderDatetime | None = Field(
        None,
        description=(
            "When the highlight was last edited on the e-reader, on that e-reader's own "
            "clock; absent until the highlight is first edited. The newest edit wins "
            "when e-readers disagree."
        ),
    )
    is_new: bool = Field(
        False,
        description=(
            "True when the e-reader created this highlight after its last pull, so the "
            "server can tell a deliberate re-highlight from a stale echo. A flagged "
            "Duplicate of a Withheld highlight, or of one deleted on the web, brings that "
            "highlight back; an unflagged one leaves it gone."
        ),
    )


class HighlightLabel(BaseModel):
    """Resolved label info for a highlight."""

    color: str = Field(..., description="The e-reader's name for the highlight's colour")
    text: str | None = Field(None, description="Resolved label text")
    display_color: str = Field(..., description="Hex colour the app draws the highlight in")


class HighlightResponseBase(HighlightBase):
    """Base schema for Highlight response (without flashcards).

    Use this when you need highlight data but don't want nested flashcards.
    """

    id: int
    book_id: int
    chapter_id: int | None
    chapter: str | None = Field(None, description="Chapter name")
    chapter_number: int | None = Field(None, description="Chapter order number from TOC")
    label: HighlightLabel | None = Field(None, description="Resolved label for this highlight")
    withheld: bool = Field(
        default=False,
        description=(
            "Withheld: the reader deleted this highlight on an e-reader. It is kept "
            "whole on the web but withheld from every e-reader's pull."
        ),
    )
    tags: list[TagInBook] = Field(..., description="List of tags for this highlight")
    created_at: dt
    updated_at: dt

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def extract_chapter_from_relationship(cls, data: Any) -> Any:  # noqa: ANN401
        """Extract chapter name and number from Chapter relationship object before validation.

        This validator dynamically uses cls.model_fields, so it works correctly
        for both this base class and any subclasses that add additional fields.
        """
        # Handle dict input
        if isinstance(data, dict):
            chapter = data.get("chapter")
            if chapter is not None and hasattr(chapter, "name"):
                data["chapter"] = chapter.name
                if "chapter_number" not in data or data["chapter_number"] is None:
                    data["chapter_number"] = getattr(chapter, "chapter_number", None)
            return data

        # Handle ORM model object - convert to dict using cls.model_fields
        if hasattr(data, "chapter"):
            chapter = data.chapter
            result: dict[str, Any] = {}

            for field_name in cls.model_fields:
                if field_name == "chapter":
                    result["chapter"] = (
                        chapter.name if chapter and hasattr(chapter, "name") else None
                    )
                elif field_name == "chapter_number":
                    result["chapter_number"] = (
                        getattr(chapter, "chapter_number", None) if chapter else None
                    )
                elif hasattr(data, field_name):
                    value = getattr(data, field_name)
                    # Convert SQLAlchemy collections to lists
                    if hasattr(value, "__iter__") and not isinstance(value, (str, bytes)):
                        try:
                            result[field_name] = list(value)
                        except TypeError:
                            result[field_name] = value
                    else:
                        result[field_name] = value

            return result

        return data


# Import Flashcard after HighlightResponseBase is defined to avoid circular import issues
from src.infrastructure.learning.schemas.flashcard_schemas import Flashcard  # noqa: E402


class Highlight(HighlightResponseBase):
    """Schema for Highlight response with flashcards."""

    flashcards: list[Flashcard] = Field(..., description="List of flashcards for this highlight")


class HighlightPushRequest(BaseModel):
    """Schema for a Push of one book's highlights from KOReader."""

    ereader_book_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        validation_alias="client_book_id",
        description="The E-reader Book ID: the id the e-reader names the book by",
    )
    device_id: PushDeviceId | None = Field(
        None, description="Identifier of the device the highlights come from"
    )
    highlights: list[HighlightPushItem] = Field(..., description="List of highlights to push")
    ids_to_withhold: list[Annotated[int, Field(ge=0)]] = Field(
        default_factory=list,
        validation_alias="removed_ids",
        description=(
            "IDs of highlights the reader deleted on the e-reader. They are withheld "
            "from every e-reader's pull and kept whole on the web. Unknown, foreign "
            "and already withheld IDs are ignored, so a re-sent Push is harmless."
        ),
    )


class HighlightPushResponse(BaseModel):
    """Schema for the response to a Push of highlights."""

    highlights_created: int = Field(..., ge=0, description="Number of highlights created")
    highlights_skipped: int = Field(
        ...,
        ge=0,
        description="Number of Duplicates: highlights of text the book already has a highlight of",
    )
    highlights_withheld: int = Field(
        ...,
        ge=0,
        serialization_alias="highlights_removed",
        description="Number of highlights this request withheld from e-readers",
    )
    highlights_refused: int = Field(
        ...,
        ge=0,
        description=(
            "Number of highlights not stored because their xpoints name no place in the book's EPUB"
        ),
    )


class ChapterWithHighlights(BaseModel):
    """Schema for Chapter with its highlights."""

    id: int
    name: str
    chapter_number: int = Field(..., description="Chapter order number from TOC")
    parent_id: int | None = Field(None, description="Parent chapter ID for hierarchy")
    highlights: list[Highlight] = Field(..., description="List of highlights in this chapter")
    created_at: dt
    updated_at: dt

    model_config = {"from_attributes": True}


class ChapterInBook(ChapterWithHighlights):
    """A chapter on the book-details page, with whether it has been read."""

    start_offset: int = Field(
        ..., description="Character Offset where the chapter's own text starts"
    )
    read_state: Literal["read", "not_read", "unmeasurable"] = Field(
        ...,
        description="Read Chapter state; unmeasurable when the chapter has no text of its own",
    )


ReadingStageLiteral = Literal[
    "to_read", "skimming", "reading", "finished", "reflected", "did_not_finish"
]


class BookDetails(BaseModel):
    """Schema for detailed Book response with chapters and highlights."""

    id: int
    ereader_book_id: str | None = None
    title: str
    author: str | None
    isbn: str | None
    cover_file: str | None = Field(None, description="Cover image filename (UUID.jpg) or null")
    cover_blurhash: str | None = Field(None, description="Blurhash string for cover placeholder")
    description: str | None = None
    language: str | None = None
    page_count: int | None = None
    reading_stage: ReadingStageLiteral | None = Field(
        None, description="Manual reading stage set by the user"
    )
    review_at_session_start: bool = Field(
        ..., description="Whether due flashcards are reviewed when a reading session starts"
    )
    tags: list[TagInBook] = Field(..., description="List of tags for this book")
    tag_groups: list[TagGroupInBook] = Field(..., description="List of tag groups for this book")
    bookmarks: list[Bookmark] = Field(..., description="List of bookmarks for this book")
    book_flashcards: list[Flashcard] = Field(
        default_factory=list,
        description="Book-level flashcards not associated with any highlight",
    )
    chapters: list[ChapterInBook] = Field(..., description="List of chapters with highlights")
    highlight_count: int = Field(
        0,
        ge=0,
        description="Live highlights on the book, including any that sit in no chapter",
    )
    reading_offset: int | None = Field(
        None,
        description="Character Offset of the latest Reading Session's Stop, or null with none",
    )
    progress_percent: int | None = Field(
        None, description="How far through the book's text the reader has got, 0-100"
    )
    created_at: dt
    updated_at: dt
    last_viewed: dt | None = None

    model_config = {"from_attributes": True}


class HighlightLabelInBook(BaseModel):
    """One colour a book's highlights are drawn in, with what it is called there."""

    color: str = Field(..., description="The e-reader's name for the colour, such as `yellow`")
    display_color: str = Field(..., description="Hex colour the app draws this colour in")
    label: str | None = Field(None, description="The book's own label for this colour")
    global_label: str | None = Field(
        None, description="The global label this colour wears while the book has none"
    )
    highlight_count: int = Field(..., description="Number of the book's highlights in this colour")


class GlobalHighlightLabel(BaseModel):
    """One labelable colour with its global label."""

    color: str = Field(..., description="One of the nine KOReader colours, such as `yellow`")
    display_color: str = Field(..., description="Hex colour the app draws this colour in")
    label: str | None = Field(None, description="The global label for this colour")


class HighlightLabelSet(BaseModel):
    """The name to give a colour."""

    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class HighlightColorLabel(BaseModel):
    """A colour and the label it was just given."""

    color: str
    label: str


class HighlightColorChange(BaseModel):
    """The colour one highlight should be drawn in from now on."""

    color: LabelableColor = Field(..., description="One of the nine KOReader colours")
    drawing_style: EreaderName | None = Field(
        None,
        description="The drawing style to draw it with; the highlight keeps its own when omitted",
    )


class HighlightDeleteRequest(BaseModel):
    """Schema for soft deleting highlights."""

    highlight_ids: list[int] = Field(
        ..., min_length=1, description="List of highlight IDs to soft delete"
    )


class HighlightDeleteResponse(BaseModel):
    """Schema for highlight delete response."""

    success: bool = Field(..., description="Whether the deletion was successful")
    message: str = Field(..., description="Response message")
    deleted_count: int = Field(..., ge=0, description="Number of highlights deleted")


class BookHighlightSearchResponse(BaseModel):
    """Schema for book-scoped highlight search response grouped by chapter."""

    chapters: list[ChapterWithHighlights] = Field(
        ..., description="Chapters containing matching highlights"
    )
    total: int = Field(..., ge=0, description="Total number of matching highlights")
