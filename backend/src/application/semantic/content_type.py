"""Content types embeddable for semantic search.

Shared across all layers: each value names a source module's content unit, and the
``embeddings`` table keys a row by that content unit's own foreign key column.
"""

from enum import StrEnum


class ContentType(StrEnum):
    """A type of natural-language content unit that can be embedded."""

    NOTE = "note"
    HIGHLIGHT = "highlight"
    DIGEST = "digest"
