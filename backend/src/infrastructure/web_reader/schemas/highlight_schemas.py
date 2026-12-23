"""Pydantic shapes for a highlight the reader makes in the Web Reader.

The request carries the same Readium Locator Object a Page View's ends do, with the
one field a selection cannot do without: ``text.highlight`` is the selected text, so
it is both what gets placed in the book and what gets stored as the highlight, and
there is no second copy of it to disagree.
"""

from datetime import datetime as dt

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from src.domain.reading.entities.highlight import DEFAULT_COLOR, DEFAULT_DRAWING_STYLE
from src.domain.reading.value_objects.highlight_label import LabelableColor
from src.infrastructure.reading.schemas.highlight_schemas import EreaderName
from src.infrastructure.web_reader.schemas.locator_schemas import LocatorSchema
from src.infrastructure.web_reader.schemas.reading_position_schemas import WebReaderLocatorSchema


class SelectionHighlightCreate(BaseModel):
    """What the reader sends when they have highlighted a passage."""

    locator: WebReaderLocatorSchema = Field(
        ...,
        description=(
            "What the reader selected. Like a Page View's ends this locator "
            "must quote its `text.highlight`: that is the selected text, and it is both "
            "what gets placed in the book and what gets stored as the highlight."
        ),
    )

    datetime: AwareDatetime = Field(
        ...,
        description=(
            "When the reader made the highlight, on the browser's clock and with its "
            "UTC offset. Stored as that local wall clock without the offset, the "
            "convention an e-reader's own timestamp arrives in."
        ),
    )
    highlight_note: str | None = Field(
        None,
        description=(
            "What the reader wrote about the passage: the Highlight Note, which an "
            "e-reader shows and edits too."
        ),
    )
    color: LabelableColor | None = Field(
        None,
        description=(
            "The colour to draw the highlight in: one of the nine KOReader colours. "
            f"It wears the label that colour has in the book. Defaults to `{DEFAULT_COLOR}`."
        ),
    )
    drawing_style: EreaderName | None = Field(
        None,
        description=(
            "The drawing style the colour is drawn with. Sent alongside `color`, and "
            f"defaults to KOReader's `{DEFAULT_DRAWING_STYLE}` when it is omitted."
        ),
    )

    @model_validator(mode="after")
    def require_a_colour_for_a_drawing_style(self) -> "SelectionHighlightCreate":
        """Refuse a drawing style that arrives with no colour to draw."""
        if self.drawing_style is not None and self.color is None:
            raise ValueError("drawing_style needs the color it draws")
        return self

    @model_validator(mode="after")
    def require_selected_text(self) -> "SelectionHighlightCreate":
        """Refuse a selection that quotes nothing, or nothing but whitespace.

        The one field a selection cannot do without, checked here rather than left
        to the use case so that the Web Reader sending an empty range is answered by the
        same 422 as any other malformed body.
        """
        if not (self.locator.text.highlight or "").strip():
            raise ValueError("locator.text.highlight is required: a highlight needs its text")
        return self


class CreatedHighlightResponse(BaseModel):
    """The highlight that is now stored for the selected passage."""

    id: int = Field(description="The highlight, for drawing it and for editing it later")
    book_id: int
    chapter_id: int | None = Field(
        None, description="The chapter whose range holds it, if the book's chapters are placed"
    )
    text: str = Field(description="The selected text, as it is stored")
    highlight_note: str | None = None
    color: str = Field(description="The colour the stored highlight is drawn in")
    start_xpoint: str = Field(
        description="Where the passage starts, in the format both readers agree on"
    )
    end_xpoint: str = Field(description="Where it ends, on the same terms")
    datetime: dt = Field(
        description=(
            "When the highlight was made, as a wall clock with no offset -- the same "
            "convention an e-reader's own timestamp arrives in."
        )
    )
    locator: LocatorSchema | None = Field(
        None,
        description=(
            "Where a highlight this request created is in the EPUB, derived from its "
            "xpoints: what `GET /highlights/{id}/locator` answers for it. Null when the "
            "book already held the passage, and that endpoint is then the one to ask. Null "
            "too when the highlight's range has no single locator."
        ),
    )
