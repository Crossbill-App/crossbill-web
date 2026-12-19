.PHONY: help test mutation-test duplication-check dev-app migrate schema-drift-check migrate-new lint format api-client release-nightly empty-s3-bucket reset-db clone-production-db backup-production flashcard-eval-freeze flashcard-eval-run flashcard-eval-report

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# Backend commands (run from repo root)

test: ## Run backend tests
	cd backend && uv run pytest

mutation-test: ## Run mutation-testing audit on the backend domain layer (slow, ~5-10 min)
	cd backend && ./scripts/patch-mutmut.sh
	cd backend && rm -rf mutants && uv run mutmut run
	cd backend && uv run mutmut results

# Copy/paste detector (jscpd v5, the Rust engine). It is a devDependency of the
# frontend workspace, so `npm ci` at the repo root hoists the binary into
# ./node_modules/.bin and npx finds it from anywhere in the tree.
# Config lives in backend/.jscpd.json; it fails once duplication passes the
# threshold recorded there, which is a ratchet: lower it as duplication drops,
# never raise it. The frontend equivalent is `npm run duplication-check`.
# Output is the compact `ai` reporter; add `--reporters console` for the
# detailed view with columns and token counts.
duplication-check: ## Report copy-paste duplication in the backend (jscpd)
	cd backend && npx jscpd --no-tips

api-client: ## Export the OpenAPI schema and regenerate the frontend API client (no running backend needed)
	cd backend && uv run python scripts/export_openapi.py
	cd frontend && npm run api:generate

dev-app: ## Run the backend dev server
	cd backend && uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

migrate: ## Run database migrations (alembic upgrade head)
	cd backend && uv run alembic upgrade head

# Builds the schema twice in scratch databases on the Postgres server that
# DATABASE_URL names (the dev one by default) and drops them afterwards.
schema-drift-check: ## Check that the ORM models and the migrations build the same schema (needs Postgres)
	cd backend && uv run python scripts/check_schema_drift.py

migrate-new: ## Create a new migration (usage: make migrate-new msg="description")
	cd backend && uv run alembic revision --autogenerate -m "$(msg)"

lint: ## Run ruff linter and pyright type checker on backend
	cd backend && uv run ruff check .
	cd backend && uv run pyright
	cd backend && uv run --no-sync lint-imports

lint-fix: ## Run ruff linter and pyright type checker on backend
	cd backend && uv run ruff check --fix .
	cd backend && uv run pyright
	cd backend && uv run --no-sync lint-imports
	cd backend && uv run ruff format .

format: ## Format backend code with ruff
	cd backend && uv run ruff format .

release-nightly: ## Build and push nightly Docker image to Docker Hub
	./scripts/build-for-docker-hub.sh

empty-s3-bucket: ## Remove all objects from the local S3 bucket
	aws --endpoint-url http://localhost:3900 s3 rm s3://crossbill-files --recursive

# Clones both the database and the book files, since either alone leaves rows
# pointing at objects that are not there.
# Production comes from PRODUCTION_DATABASE_URL and PRODUCTION_S3_* in the
# environment (see scripts/lib/production.sh). DESTRUCTIVE: drops the local
# database and mirrors local book storage onto production's. Pass flags with
# ARGS, e.g.
# `make clone-production-db ARGS="--yes --no-files"` (see --help).
clone-production-db: ## Replace the local dev database and book files with a clone of production (destructive)
	./scripts/clone-production-db.sh $(ARGS)

# Read-only: dumps the production database and downloads the book files into one
# zip under backups/. Reads production from the same variables as
# `clone-production-db`. EPUBs are excluded by default because they dominate the
# size and can be re-uploaded; pass flags with ARGS, e.g.
# `make backup-production ARGS="--with-epubs -o /mnt/backups"` (see --help).
backup-production: ## Back up the production database and book files into a local zip archive
	./scripts/backup-production.sh $(ARGS)

# The chapter flashcard eval (backend/evals/flashcards). Its chapters and
# generated cards stay under backend/evals/flashcards/data/, which git ignores.
# The run uses the model AI_PROVIDER and AI_MODEL_NAME name, e.g.
# `AI_PROVIDER=openrouter AI_MODEL_NAME=anthropic/claude-haiku-5.5 make flashcard-eval-run ARGS="--variant baseline"`.
flashcard-eval-freeze: ## Freeze chapters for the flashcard eval (usage: make flashcard-eval-freeze ARGS="2522 695")
	cd backend && uv run python -m evals.flashcards.freeze $(ARGS)

flashcard-eval-run: ## Generate flashcards for the frozen chapters (ARGS="--variant NAME --generations N")
	cd backend && uv run python -m evals.flashcards.run $(ARGS)

flashcard-eval-report: ## Write the cards of the eval runs into a report to annotate (usage: make flashcard-eval-report ARGS="NAME")
	cd backend && uv run python -m evals.flashcards.report $(ARGS)

reset-db: ## Reset the database (removes volume and re-runs migrations)
	docker compose -f docker-compose.dev.yml down -v postgres
	docker compose -f docker-compose.dev.yml up -d postgres
	@echo "Waiting for PostgreSQL to accept connections..."
	@until docker compose -f docker-compose.dev.yml exec postgres psql -U crossbill -d crossbill -c "SELECT 1" > /dev/null 2>&1; do sleep 1; done
	$(MAKE) migrate
