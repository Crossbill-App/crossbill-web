"""Port for the embedding model client."""

from dataclasses import dataclass
from typing import Protocol


class EmbeddingClientError(RuntimeError):
    """Raised when the embedding provider cannot be reached or answers with no usable vectors."""


@dataclass(frozen=True)
class Embeddings:
    """One vector per text, in the order of the texts."""

    vectors: list[list[float]]
    #: What the provider counted, or ``None`` if it did not report it.
    tokens: int | None


class EmbeddingClientProtocol(Protocol):
    """Turns text into dense vectors via an OpenAI-compatible embeddings API."""

    async def embed(self, texts: list[str]) -> Embeddings:
        """Embed each input text.

        Raises:
            EmbeddingClientError: If the provider does not give a vector for each text
        """
        ...
