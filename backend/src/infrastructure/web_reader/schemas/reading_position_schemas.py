"""Pydantic shapes for the Page Views the Web Reader sends and its Reading Position.

The Locator here is the navigator's own document rather than the derived one
``locator_schemas`` serves, so every field is optional and the JSON keys are Readium's
camelCase. The Reading Position goes out in the same shape, which is why the aliases work
in both directions.
"""

from datetime import datetime as dt
from math import isfinite

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from src.application.web_reader.queries.reading_position import ReadingPositionSource


class WebReaderLocatorTextSchema(BaseModel):
    """A Locator's ``text``: what is at the position, and what surrounds it."""

    before: str | None = None
    highlight: str | None = None
    after: str | None = None


class WebReaderLocatorLocationsSchema(BaseModel):
    """A Locator's ``locations``: the same place said in several ways.

    Every field is optional, because a navigator fills in only what its current view
    can supply. The progression is bounded here rather than defended downstream,
    because it is multiplied by a resource's length. Readium's ``position`` is not
    declared: sending it is not refused, and the field is dropped.
    """

    model_config = ConfigDict(populate_by_name=True)

    progression: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="How far into this resource the position sits, 0..1",
    )
    total_progression: float | None = Field(
        default=None,
        validation_alias=AliasChoices("totalProgression", "total_progression"),
        serialization_alias="totalProgression",
        description="How far into the whole publication the position sits, 0..1",
    )
    fragments: list[str] | None = None
    css_selector: str | None = Field(
        default=None,
        validation_alias=AliasChoices("cssSelector", "css_selector"),
        serialization_alias="cssSelector",
        description="A querySelector-resolvable selector for the enclosing element",
    )

    @field_validator("progression", mode="before")
    @classmethod
    def drop_non_finite(cls, value: object) -> object:
        """Read ``NaN`` and ``Infinity`` as no progression at all.

        Degraded rather than refused because a refusal would not survive: FastAPI
        quotes the offending value back, and a body quoting ``NaN`` cannot be
        serialised as JSON, so the 422 becomes a 500 and the caller learns nothing.
        """
        return None if isinstance(value, float) and not isfinite(value) else value


class WebReaderLocatorSchema(BaseModel):
    """A Readium Locator Object as a navigator produces and consumes one."""

    model_config = ConfigDict(populate_by_name=True)

    href: str = Field(..., description="The resource, as the manifest names it")
    type: str = Field(..., description="The resource's media type")
    title: str | None = None
    locations: WebReaderLocatorLocationsSchema = WebReaderLocatorLocationsSchema()
    text: WebReaderLocatorTextSchema = WebReaderLocatorTextSchema()


# Far past any real client, and short of where the time it gives overflows a datetime.
SHOWN_MS_BEFORE_SEND_BOUND = 10 * 365 * 24 * 60 * 60 * 1000


class PageViewUpdate(BaseModel):
    """One Page View the reader saw since the last accepted Push (ADR-0004 §11)."""

    start: WebReaderLocatorSchema = Field(
        ..., description="A quote of the first words on screen, with their cssSelector"
    )
    end: WebReaderLocatorSchema = Field(
        ..., description="A quote of the last words on screen, with their cssSelector"
    )
    shown_ms_before_send: int = Field(
        ...,
        ge=-SHOWN_MS_BEFORE_SEND_BOUND,
        le=SHOWN_MS_BEFORE_SEND_BOUND,
        description="How long before this request was sent the Page View appeared",
    )
    duration_ms: int = Field(..., description="Time on screen, not counting time hidden")


class PageViewPush(BaseModel):
    """The Page Views the Web Reader showed since its last accepted Push."""

    page_views: list[PageViewUpdate] = Field(
        ...,
        min_length=1,
        description=(
            "Each extends the reader's latest Reading Session when shown within the Idle "
            "Gap after it ended, and otherwise begins one. One that cannot be placed, that "
            "stayed on screen longer than the Idle Gap, or that was shown before the latest "
            "Reading Session began, is refused."
        ),
    )


class ReadingPositionResponse(BaseModel):
    """Where the Web Reader should open a book, whichever device was there last.

    Read it as: navigate to ``locator`` if there is one; otherwise start at the
    beginning.
    """

    locator: WebReaderLocatorSchema | None = Field(
        None,
        description=(
            "Where to open the book, in the coordinates the manifest publishes, "
            "or null when there is nowhere to resume to"
        ),
    )
    source: ReadingPositionSource | None = Field(
        None,
        description=(
            "Which reader recorded the Reading Session resumed from -- 'web' for the Web "
            "Reader, 'ereader' for an e-reader. Null when the book has been read nowhere."
        ),
    )
    recorded_at: dt | None = Field(None, description="When that Reading Session ended")
