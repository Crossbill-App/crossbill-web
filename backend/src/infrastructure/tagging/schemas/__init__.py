"""Tagging API schemas."""

from src.infrastructure.tagging.schemas.tag_schemas import (
    Tag,
    TagAssociationRequest,
    TagCreateRequest,
    TagGroup,
    TagGroupAssignment,
    TagGroupCreateRequest,
    TagGroupInBook,
    TagInBook,
    TagUpdateRequest,
)

__all__ = [
    "Tag",
    "TagAssociationRequest",
    "TagCreateRequest",
    "TagGroup",
    "TagGroupAssignment",
    "TagGroupCreateRequest",
    "TagGroupInBook",
    "TagInBook",
    "TagUpdateRequest",
]
