"""Tagging application protocols."""

from src.application.tagging.protocols.tag_repository import TagRepositoryProtocol
from src.application.tagging.protocols.tag_store import TagStoreProtocol

__all__ = ["TagRepositoryProtocol", "TagStoreProtocol"]
