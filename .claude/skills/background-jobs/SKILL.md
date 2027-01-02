---
name: background-jobs
description: How the SAQ background worker is wired and how to add a new job type. Use when adding, changing, or debugging a background job, JobBatch, or job handler.
---

# Background Worker (SAQ)

The backend runs a background job queue on [SAQ](https://github.com/tobymao/saq) with
PostgreSQL as the queue backend (no Redis required). The worker runs inside the FastAPI
process: the app lifespan in `src/main.py` connects the queue, starts the worker from
`create_embedded_worker()` in `src/worker.py`, and stops it on shutdown.

## How It Works

- **Job Queue**: SAQ manages job enqueueing, dequeuing (via Postgres LISTEN/NOTIFY), retries, and cancellation. SAQ creates its own tables (`saq_jobs`, `saq_stats`, `saq_versions`) automatically.
- **JobBatch**: A domain entity (`src/domain/jobs/entities/job_batch.py`) tracks groups of related SAQ jobs. For example, generating digests for all chapters of a book creates one `JobBatch` with N individual SAQ jobs.
- **Job functions**: Top-level async functions in `src/worker.py`. Each opens a fresh DB session, so concurrent jobs never share one. A job function resolves its use case from the DI container inside `bind_db_session(db)`, as `generate_chapter_digest` does; the container's `job_queue_service` is the app's connected queue, so follow-up enqueues work. Build by hand only what has no provider.
- **Job Handlers**: Job logic lives in `src/infrastructure/jobs/handlers/`. Each handler class receives dependencies via constructor injection.
- **Batch Progress**: Uses atomic SQL increments (not read-modify-write) to safely update batch progress from concurrent jobs.
- **Concurrency**: Controlled via `WORKER_CONCURRENCY` env var (default: 2).
- **Long jobs**: a job that can outlast a time limit is enqueued with `enqueue_long_running` and does its work inside `beating(job)`, as `index_book_text` does.
- **Health**: `/health` answers 503 once the worker task has exited.

## Adding New Job Types

1. Add a new value to `JobBatchType` enum in `src/domain/jobs/entities/job_batch.py`
2. Create a job handler in `src/infrastructure/jobs/handlers/`
3. Create a top-level async job function in `src/worker.py` and add it to the `functions` list in `create_embedded_worker()`
4. Create an enqueue use case in `src/application/jobs/commands/`
5. Wire it through the DI container (`src/containers/jobs.py`)

Tests enqueue through `FakeJobQueue` (`tests/fakes.py`), which binds each enqueue's
kwargs against the `src/worker.py` job function of the same name, so a mismatched signature
fails the test.

The chapter digest generator is the reference implementation of a batch-producing
job: `src/infrastructure/jobs/handlers/digest_job_handler.py`, with
`job_lifecycle_handler.py` alongside it for the batch bookkeeping.
