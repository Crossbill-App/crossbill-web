"""OpenAI-compatible embedding client (Ollama / OpenRouter by base URL)."""

import httpx

from src.application.semantic.protocols.embedding_client import (
    EmbeddingClientError,
    EmbeddingClientProtocol,
)
from src.config import Settings
from src.infrastructure.semantic.dimensions import EMBEDDING_DIMENSIONS

# OpenRouter caps a single /embeddings request at 96 inputs, so `embed` splits
# anything longer across requests.
#
# This is the client's guarantee, not a contract with its callers: they pass
# whatever a unit of work happens to contain and are entitled not to know the
# provider's limit, which is a fact about OpenRouter rather than about
# embedding. Callers that stay under it on their own do not make the split
# dead -- they make it unexercised, which is a different thing, and the one
# that stops being true the moment a caller batches more aggressively.
_MAX_INPUTS_PER_REQUEST = 96
_DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_REQUEST_TIMEOUT_SECONDS = 60.0


class OpenAIEmbeddingClient(EmbeddingClientProtocol):
    """Calls an OpenAI-compatible ``/embeddings`` endpoint over HTTP.

    Ollama and OpenRouter both expose this shape, so the provider is only a base
    URL plus an optional bearer key — nothing branches on provider here.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model_name: str,
        dimensions: int,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model_name = model_name
        self._dimensions = dimensions
        self._api_key = api_key
        self._transport = transport

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed each text, preserving input order and validating dimensions."""
        if not texts:
            return []

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        vectors: list[list[float]] = []
        async with httpx.AsyncClient(
            timeout=_REQUEST_TIMEOUT_SECONDS, transport=self._transport
        ) as client:
            for start in range(0, len(texts), _MAX_INPUTS_PER_REQUEST):
                chunk = texts[start : start + _MAX_INPUTS_PER_REQUEST]
                payload = await self._request(client, headers, chunk)
                vectors.extend(self._parse(payload, expected=len(chunk)))
        return vectors

    async def _request(
        self, client: httpx.AsyncClient, headers: dict[str, str], texts: list[str]
    ) -> object:
        try:
            response = await client.post(
                f"{self._base_url}/embeddings",
                headers=headers,
                json={"model": self._model_name, "input": texts},
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            msg = f"embeddings request failed: {error!r}"
            raise EmbeddingClientError(msg) from error
        try:
            return response.json()
        except ValueError as error:
            msg = "embeddings response was not JSON"
            raise EmbeddingClientError(msg) from error

    def _parse(self, payload: object, *, expected: int) -> list[list[float]]:
        if not isinstance(payload, dict):
            msg = "embeddings response was not a JSON object"
            raise EmbeddingClientError(msg)
        data = payload.get("data")
        if not isinstance(data, list) or len(data) != expected:
            msg = f"embeddings response returned {_count(data)} vectors, expected {expected}"
            raise EmbeddingClientError(msg)

        vectors: list[list[float]] = []
        for item in sorted(data, key=_index_of):
            embedding = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(embedding, list):
                msg = "embeddings response item was missing an 'embedding' list"
                raise EmbeddingClientError(msg)
            if len(embedding) != self._dimensions:
                msg = f"embedding had {len(embedding)} dimensions, expected {self._dimensions}"
                raise EmbeddingClientError(msg)
            try:
                vectors.append([float(value) for value in embedding])
            except (TypeError, ValueError) as error:
                msg = "embedding held a value that is not a number"
                raise EmbeddingClientError(msg) from error
        return vectors


def _index_of(item: object) -> int:
    index = item.get("index") if isinstance(item, dict) else None
    return index if isinstance(index, int) else 0


def _count(data: object) -> int:
    return len(data) if isinstance(data, list) else 0


def build_embedding_client(settings: Settings) -> EmbeddingClientProtocol:
    """Build the embedding client from settings, resolving base URL and key by provider.

    Reused by the DI container and the background worker, so it stays purely
    settings-driven. Assumes ``validate_embedding_provider_config`` has passed.
    """
    provider = settings.EMBEDDING_PROVIDER
    if provider is None:
        msg = "EMBEDDING_PROVIDER is not configured"
        raise EmbeddingClientError(msg)
    if settings.EMBEDDING_MODEL_NAME is None:
        msg = "EMBEDDING_MODEL_NAME is not configured"
        raise EmbeddingClientError(msg)

    if provider == "ollama":
        if not settings.EMBEDDING_BASE_URL:
            msg = "EMBEDDING_BASE_URL is required for the ollama provider"
            raise EmbeddingClientError(msg)
        base_url = settings.EMBEDDING_BASE_URL
        api_key = None
    else:  # openrouter
        base_url = settings.EMBEDDING_BASE_URL or _DEFAULT_OPENROUTER_BASE_URL
        api_key = settings.OPENROUTER_API_KEY

    return OpenAIEmbeddingClient(
        base_url=base_url,
        model_name=settings.EMBEDDING_MODEL_NAME,
        dimensions=EMBEDDING_DIMENSIONS,
        api_key=api_key,
    )
