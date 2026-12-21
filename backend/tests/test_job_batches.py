"""Tests for job batch API endpoints."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.domain.jobs.entities.job_batch import JobBatchStatus, JobBatchType
from src.infrastructure.jobs.orm.job_batch_model import JobBatchModel
from src.models import Book, Chapter, ChapterDigest, User
from tests.conftest import BAD_REQUEST_BODY, book_row, chapter_row, digest_question_rows
from tests.fakes import FakeJobQueue

DEFAULT_USER_ID = 1
OTHER_USER_ID = 2


async def _add_batch(
    db_session: AsyncSession,
    reference_id: str,
    batch_status: JobBatchStatus = JobBatchStatus.RUNNING,
    user_id: int = DEFAULT_USER_ID,
    created_at: datetime | None = None,
    job_keys: list[str] | None = None,
) -> JobBatchModel:
    stamp = created_at or datetime.now(UTC)
    batch = JobBatchModel(
        user_id=user_id,
        batch_type=JobBatchType.CHAPTER_DIGEST.value,
        reference_id=reference_id,
        total_jobs=3,
        completed_jobs=1,
        failed_jobs=0,
        status=batch_status.value,
        job_keys=job_keys or ["key-1"],
        created_at=stamp,
        updated_at=stamp,
    )
    db_session.add(batch)
    await db_session.commit()
    await db_session.refresh(batch)
    return batch


async def _add_digestible_chapter(
    db_session: AsyncSession, book: Book, name: str, chapter_number: int
) -> Chapter:
    chapter = chapter_row(
        book_id=book.id,
        name=name,
        chapter_number=chapter_number,
        start_xpoint=f"/body/chapter[{chapter_number}]",
    )
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)
    return chapter


async def _add_digest(db_session: AsyncSession, chapter: Chapter) -> ChapterDigest:
    digest = ChapterDigest(
        chapter_id=chapter.id,
        summary=f"Old summary for {chapter.name}",
        keypoints=["Old key point"],
        questions=digest_question_rows(
            {
                "question": "Old question?",
                "answer": "Old answer",
                "user_answer": "My saved answer",
            }
        ),
        generated_at=datetime.now(UTC),
        ai_model="old-model",
    )
    db_session.add(digest)
    await db_session.commit()
    await db_session.refresh(digest)
    return digest


async def _seed_book_with_existing_and_missing(
    db_session: AsyncSession, book: Book
) -> tuple[Chapter, Chapter]:
    existing = await _add_digestible_chapter(db_session, book, "Existing", 1)
    missing = await _add_digestible_chapter(db_session, book, "Missing", 2)
    await _add_digest(db_session, existing)
    return existing, missing


def enqueued_chapter_ids(job_queue: FakeJobQueue) -> list[object]:
    return [job.kwargs["chapter_id"] for job in job_queue.jobs("generate_chapter_digest")]


class TestEnqueueBookDigests:
    """POST /jobs/books/{book_id}/digests chooses which chapters to enqueue."""

    async def test_default_still_skips_existing_digests(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: Book,
        ai_enabled: None,
        job_queue: FakeJobQueue,
    ) -> None:
        _, missing = await _seed_book_with_existing_and_missing(db_session, test_book)

        response = await client.post(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json()["total_jobs"] == 1
        assert enqueued_chapter_ids(job_queue) == [missing.id]

    async def test_regenerate_existing_enqueues_existing_and_missing_digests(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: Book,
        ai_enabled: None,
        job_queue: FakeJobQueue,
    ) -> None:
        existing, missing = await _seed_book_with_existing_and_missing(db_session, test_book)

        response = await client.post(
            f"/api/v1/jobs/books/{test_book.id}/digests",
            params={"regenerate_existing": "true"},
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        batch = response.json()
        assert batch["total_jobs"] == 2
        assert set(enqueued_chapter_ids(job_queue)) == {existing.id, missing.id}

        active = await client.get(f"/api/v1/jobs/books/{test_book.id}/digests")
        assert active.status_code == status.HTTP_200_OK
        assert active.json()["id"] == batch["id"]
        assert active.json()["total_jobs"] == 2

    async def test_regenerate_existing_does_not_enqueue_another_users_book(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        ai_enabled: None,
        job_queue: FakeJobQueue,
    ) -> None:
        db_session.add(User(id=OTHER_USER_ID, email="other@test.com"))
        await db_session.commit()
        other_book = book_row(user_id=OTHER_USER_ID, title="Private Book")
        db_session.add(other_book)
        await db_session.commit()
        await db_session.refresh(other_book)
        await _add_digestible_chapter(db_session, other_book, "Private Chapter", 1)

        response = await client.post(
            f"/api/v1/jobs/books/{other_book.id}/digests",
            params={"regenerate_existing": "true"},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert job_queue.enqueued == []

    async def test_a_book_with_nothing_left_to_digest_opens_no_batch(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: Book,
        ai_enabled: None,
        job_queue: FakeJobQueue,
    ) -> None:
        digested = await _add_digestible_chapter(db_session, test_book, "Digested", 1)
        await _add_digest(db_session, digested)

        response = await client.post(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == BAD_REQUEST_BODY
        assert job_queue.enqueued == []
        active = await client.get(f"/api/v1/jobs/books/{test_book.id}/digests")
        assert active.json() is None

    async def test_a_queue_failing_partway_sizes_the_batch_to_what_it_took(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: Book,
        ai_enabled: None,
        job_queue: FakeJobQueue,
    ) -> None:
        first = await _add_digestible_chapter(db_session, test_book, "First", 1)
        await _add_digestible_chapter(db_session, test_book, "Second", 2)
        job_queue.fail_after = 1

        response = await client.post(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json()["total_jobs"] == 1
        assert enqueued_chapter_ids(job_queue) == [first.id]


class TestCancelJobBatch:
    async def test_aborts_every_job_and_cancels_the_batch(
        self, client: AsyncClient, db_session: AsyncSession, job_queue: FakeJobQueue
    ) -> None:
        batch = await _add_batch(db_session, reference_id="42", job_keys=["key-1", "key-2"])

        response = await client.delete(f"/api/v1/jobs/batches/{batch.id}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["status"] == "cancelled"
        assert job_queue.aborted == ["key-1", "key-2"]
        stored = await client.get(f"/api/v1/jobs/batches/{batch.id}")
        assert stored.json()["status"] == "cancelled"

    async def test_returns_404_for_another_users_batch(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        job_queue: FakeJobQueue,
        other_user: User,
    ) -> None:
        batch = await _add_batch(db_session, reference_id="42", user_id=other_user.id)

        response = await client.delete(f"/api/v1/jobs/batches/{batch.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert job_queue.aborted == []

    async def test_refuses_to_cancel_a_finished_batch(
        self, client: AsyncClient, db_session: AsyncSession, job_queue: FakeJobQueue
    ) -> None:
        batch = await _add_batch(
            db_session, reference_id="42", batch_status=JobBatchStatus.COMPLETED
        )

        response = await client.delete(f"/api/v1/jobs/batches/{batch.id}")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == BAD_REQUEST_BODY
        assert job_queue.aborted == []
        stored = await client.get(f"/api/v1/jobs/batches/{batch.id}")
        assert stored.json()["status"] == "completed"


class TestGetJobBatch:
    """Test suite for GET /jobs/batches/{batch_id} endpoint."""

    async def test_returns_batch_progress(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        batch = await _add_batch(db_session, reference_id="42")

        response = await client.get(f"/api/v1/jobs/batches/{batch.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["id"] == batch.id
        assert data["batch_type"] == "chapter_digest"
        assert data["reference_id"] == "42"
        assert data["total_jobs"] == 3
        assert data["completed_jobs"] == 1
        assert data["failed_jobs"] == 0
        assert data["status"] == "running"
        assert set(data) == {
            "id",
            "batch_type",
            "reference_id",
            "total_jobs",
            "completed_jobs",
            "failed_jobs",
            "status",
            "created_at",
            "updated_at",
        }

    async def test_returns_404_for_unknown_batch(self, client: AsyncClient) -> None:
        response = await client.get("/api/v1/jobs/batches/999")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_returns_404_for_another_users_batch(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        db_session.add(User(id=OTHER_USER_ID, email="other@test.com"))
        await db_session.commit()
        batch = await _add_batch(db_session, reference_id="42", user_id=OTHER_USER_ID)

        response = await client.get(f"/api/v1/jobs/batches/{batch.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestGetActiveBookDigestBatch:
    """Test suite for GET /jobs/books/{book_id}/digests endpoint."""

    async def test_returns_null_when_no_batch_exists(
        self, client: AsyncClient, test_book: Book
    ) -> None:
        response = await client.get(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() is None

    async def test_returns_the_newest_active_batch(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        now = datetime.now(UTC)
        await _add_batch(
            db_session,
            reference_id=str(test_book.id),
            batch_status=JobBatchStatus.COMPLETED,
            created_at=now,
        )
        await _add_batch(
            db_session,
            reference_id=str(test_book.id),
            batch_status=JobBatchStatus.RUNNING,
            created_at=now - timedelta(hours=2),
        )
        newest_active = await _add_batch(
            db_session,
            reference_id=str(test_book.id),
            batch_status=JobBatchStatus.PENDING,
            created_at=now - timedelta(hours=1),
        )

        response = await client.get(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["id"] == newest_active.id

    async def test_ignores_finished_batches(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await _add_batch(
            db_session,
            reference_id=str(test_book.id),
            batch_status=JobBatchStatus.CANCELLED,
        )

        response = await client.get(f"/api/v1/jobs/books/{test_book.id}/digests")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() is None
