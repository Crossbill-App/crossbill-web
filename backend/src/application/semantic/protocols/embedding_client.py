"""Port for the embedding model client."""

from typing import Protocol


class EmbeddingClientError(RuntimeError):
    """Raised when the embedding provider cannot be reached or answers with no usable vectors."""


class EmbeddingClientProtocol(Protocol):
    """Turns text into dense vectors via an OpenAI-compatible embeddings API."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed each input text, returning vectors in the same order.

        Raises:
            EmbeddingClientError: If the provider does not give a vector for each text
        """
        ...
