"""Unit tests for the OpenAI-compatible embedding client."""

import json
from collections.abc import Callable

import httpx
import pytest

from src.application.semantic.protocols.embedding_client import EmbeddingClientError
from src.infrastructure.semantic.clients.openai_embedding_client import OpenAIEmbeddingClient

DIMENSIONS = 4


def _vector(seed: int) -> list[float]:
    return [float(seed)] * DIMENSIONS


class _Recorder:
    """Captures requests and replies with dimension-correct embeddings."""

    def __init__(self, usages: list[dict[str, int] | None] | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self._usages = iter(usages or [])

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)

        inputs = json.loads(request.content)["input"]
        # Return items out of order to prove the client re-sorts by index.
        data = [{"index": i, "embedding": _vector(i)} for i in range(len(inputs))]
        return httpx.Response(
            200, json={"data": list(reversed(data)), "usage": next(self._usages, None)}
        )


def _client(
    handler: Callable[[httpx.Request], httpx.Response], *, api_key: str | None = None
) -> OpenAIEmbeddingClient:
    return OpenAIEmbeddingClient(
        base_url="http://embeddings.test/v1",
        model_name="bge-m3",
        dimensions=DIMENSIONS,
        api_key=api_key,
        transport=httpx.MockTransport(handler),
    )


class TestEmbedRequestShape:
    async def test_posts_model_and_input_to_embeddings_path(self) -> None:
        recorder = _Recorder()
        await _client(recorder.handler).embed(["hello", "world"])

        request = recorder.requests[0]
        assert request.url.path == "/v1/embeddings"

        body = json.loads(request.content)
        assert body["model"] == "bge-m3"
        assert body["input"] == ["hello", "world"]

    async def test_sends_bearer_header_only_when_key_is_set(self) -> None:
        with_key = _Recorder()
        await _client(with_key.handler, api_key="secret").embed(["x"])
        assert with_key.requests[0].headers["Authorization"] == "Bearer secret"

        without_key = _Recorder()
        await _client(without_key.handler).embed(["x"])
        assert "Authorization" not in without_key.requests[0].headers


class TestEmbedSplitting:
    async def test_splits_inputs_at_32_per_request(self) -> None:
        recorder = _Recorder()
        vectors = (await _client(recorder.handler).embed([f"t{i}" for i in range(70)])).vectors

        assert len(recorder.requests) == 3

        sizes = [len(json.loads(r.content)["input"]) for r in recorder.requests]
        assert sizes == [32, 32, 6]
        assert len(vectors) == 70


class TestEmbedOrdering:
    async def test_preserves_input_order_despite_shuffled_response(self) -> None:
        recorder = _Recorder()
        vectors = (await _client(recorder.handler).embed(["a", "b", "c"])).vectors

        assert vectors == [_vector(0), _vector(1), _vector(2)]


class TestEmbedValidation:
    async def test_rejects_vector_with_wrong_dimensions(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 2.0]}]})

        with pytest.raises(EmbeddingClientError, match="dimensions"):
            await _client(handler).embed(["oops"])

    async def test_rejects_response_with_missing_vectors(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": []})

        with pytest.raises(EmbeddingClientError, match="expected"):
            await _client(handler).embed(["a", "b"])

    async def test_empty_input_makes_no_request(self) -> None:
        recorder = _Recorder()
        embeddings = await _client(recorder.handler).embed([])
        assert embeddings.vectors == []
        assert recorder.requests == []


class TestTokens:
    async def test_adds_up_the_tokens_of_every_request(self) -> None:
        recorder = _Recorder([{"total_tokens": 400}, {"total_tokens": 9}])

        assert (await _client(recorder.handler).embed(["x"] * 40)).tokens == 409

    async def test_gives_no_count_when_one_request_reported_none(self) -> None:
        recorder = _Recorder([{"total_tokens": 400}, None])

        assert (await _client(recorder.handler).embed(["x"] * 40)).tokens is None


class TestProviderFailure:
    @pytest.mark.parametrize(
        ("failure", "message"),
        [
            pytest.param(httpx.ConnectError("refused"), "request failed", id="unreachable"),
            pytest.param(httpx.Response(503), "request failed", id="error status"),
            pytest.param(httpx.Response(200, text="<html>"), "not JSON", id="no JSON"),
            pytest.param(
                httpx.Response(
                    200, json={"data": [{"index": 0, "embedding": [None] * DIMENSIONS}]}
                ),
                "not a number",
                id="no numbers",
            ),
        ],
    )
    async def test_every_provider_failure_is_an_embedding_client_error(
        self, failure: httpx.Response | httpx.HTTPError, message: str
    ) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if isinstance(failure, httpx.HTTPError):
                raise failure
            return failure

        with pytest.raises(EmbeddingClientError, match=message):
            await _client(handler).embed(["a"])
