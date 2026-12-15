"""Pydantic schemas for Tag API request/response validation."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.json_schema import SkipJsonSchema

TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Tag(BaseModel):
    """Schema for Tag response."""

    id: int
    book_id: int
    tag_group_id: int | None = None
    name: str = Field(..., min_length=1, max_length=100, description="Tag name")

    model_config = {"from_attributes": True}


class TagInBook(BaseModel):
    """Minimal tag schema for book responses."""

    id: int
    name: str
    tag_group_id: int | None = None

    model_config = {"from_attributes": True}


class TagCreateRequest(BaseModel):
    """Schema for creating a new tag."""

    name: TagName = Field(..., description="Tag name")


class AddTagRequest(BaseModel):
    """Schema for adding a tag to a highlight."""

    tag_id: int | None = Field(None, description="ID of existing tag to add")
    name: TagName | None = Field(
        None, description="Name of the tag to add; created if the book has none of that name"
    )


class TagGroupAssignment(BaseModel):
    """Which tag group a tag is in; null for none."""

    model_config = ConfigDict(extra="forbid")

    tag_group_id: Annotated[int, Field(ge=0)] | None = Field(
        ..., description="ID of the tag group, or null to take the tag out of its group"
    )


class TagUpdateRequest(BaseModel):
    """Schema for updating an existing tag. An omitted field is left as it is."""

    # An unknown key, such as a misspelt field, would otherwise parse as an omitted one
    # and leave the tag unchanged without an error.
    model_config = ConfigDict(extra="forbid")

    name: TagName | None = Field(None, description="New tag name")
    tag_group: TagGroupAssignment | SkipJsonSchema[None] = Field(
        None, description="Tag group to put the tag in"
    )

    @field_validator("tag_group")
    @classmethod
    def _reject_null_tag_group(cls, value: TagGroupAssignment | None) -> TagGroupAssignment:
        if value is None:
            raise ValueError("omit tag_group to keep the tag's group")
        return value


class TagGroup(BaseModel):
    """Schema for TagGroup response."""

    id: int
    book_id: int
    name: str = Field(..., min_length=1, max_length=100, description="Tag group name")

    model_config = {"from_attributes": True}


class TagGroupInBook(BaseModel):
    """Minimal tag group schema for book responses."""

    id: int
    name: str

    model_config = {"from_attributes": True}


class TagGroupCreateRequest(BaseModel):
    """Schema for creating or updating a tag group."""

    id: int | None = Field(None, description="ID of existing tag group to update (optional)")
    book_id: int = Field(..., description="ID of the book this tag group belongs to")
    name: str = Field(..., min_length=1, max_length=100, description="Tag group name")
