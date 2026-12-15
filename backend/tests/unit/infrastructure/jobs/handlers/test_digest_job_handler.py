"""Tests for DigestJobHandler."""

from unittest.mock import AsyncMock

import pytest
from structlog.testing import capture_logs

from src.domain.reading.exceptions import ChapterTooShortToDigestError
from src.infrastructure.jobs.handlers.digest_job_handler import DigestJobHandler


@pytest.fixture
def generate_use_case() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def handler(generate_use_case: AsyncMock) -> DigestJobHandler:
    return DigestJobHandler(generate_digest_use_case=generate_use_case)


async def _generate(handler: DigestJobHandler) -> None:
    await handler.generate({}, batch_id=1, book_id=42, chapter_id=7, user_id=1)  # pyright: ignore[reportArgumentType]  # dict used in place of Context TypedDict in tests


class TestDigestJobHandler:
    async def test_calls_use_case_with_correct_ids(
        self, handler: DigestJobHandler, generate_use_case: AsyncMock
    ) -> None:
        await _generate(handler)

        generate_use_case.generate_digest.assert_called_once()
        call_args = generate_use_case.generate_digest.call_args
        assert call_args.kwargs["chapter_id"].value == 7
        assert call_args.kwargs["user_id"].value == 1

    async def test_skips_a_chapter_too_short_to_digest_without_failing_the_job(
        self, handler: DigestJobHandler, generate_use_case: AsyncMock
    ) -> None:
        generate_use_case.generate_digest.side_effect = ChapterTooShortToDigestError(7)

        with capture_logs() as logs:
            await _generate(handler)

        assert "digest_job_skipped" in [log["event"] for log in logs]
        assert all(log["log_level"] != "error" for log in logs)

    async def test_reraises_a_failure_so_the_queue_retries_it(
        self, handler: DigestJobHandler, generate_use_case: AsyncMock
    ) -> None:
        generate_use_case.generate_digest.side_effect = RuntimeError("model unavailable")

        with capture_logs() as logs, pytest.raises(RuntimeError):
            await _generate(handler)

        assert ("digest_job_failed", "error") in [(log["event"], log["log_level"]) for log in logs]
