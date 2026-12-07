# Stage 1: Build frontend
# Runs on the build machine's own architecture: the output is static files, and
# an emulated Node needs several times the memory and time.
FROM --platform=$BUILDPLATFORM node:25-alpine AS frontend-builder

WORKDIR /app

# Copy workspace root package files
COPY package.json package-lock.json ./

# Copy frontend package file
COPY frontend/package.json ./frontend/

# Install dependencies (this will install the workspace)
RUN npm ci

# Change to frontend directory for build
WORKDIR /app/frontend

# Copy frontend source (including pre-generated API client)
COPY frontend/ ./

# Build frontend for production
# Skip API generation since we copy the pre-generated files
RUN npm run routes:generate && npx tsc && npx vite build

# Stage 2: Setup backend and serve everything
FROM python:3.13-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
  curl \
  gcc \
  # uv shells out to git for the crossbill-location dependency, which is pinned to a
  # tag rather than published to PyPI; without it the build fails with
  # "Git executable not found".
  git \
  libc6-dev \
  libffi-dev \
  && rm -rf /var/lib/apt/lists/*

# Copied from the uv image rather than pip-installed: the base image's pip
# bundles a certifi that still trusts the compromised eMudhra CAs.
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

# Copy backend dependency files
COPY backend/pyproject.toml backend/uv.lock ./

# Export dependencies to requirements.txt and install
# This works with package-mode = false
RUN uv export --no-dev --no-hashes --no-emit-project -o requirements.txt && \
  uv pip install --system --no-cache -r requirements.txt

# Copy backend source code
COPY backend/src ./src
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic

# Copy built frontend from frontend-builder stage
COPY --from=frontend-builder /app/frontend/dist ./static

# Create directory for book covers
RUN mkdir -p /app/book-files/book-covers
# Create directory for epub files
RUN mkdir -p /app/book-files/epubs

# Expose port
EXPOSE 8000

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

# Run database migrations and start uvicorn.
# Note: no --proxy-headers. It makes uvicorn rewrite the peer address from
# X-Forwarded-For, and the app's own resolution depends on that peer being the
# real TCP peer to decide whether any header may be believed at all — see
# src/infrastructure/common/client_ip.py. Nothing else here reads the peer, and
# the flag would honour FORWARDED_ALLOW_IPS from the environment, so leaving it
# on means a stray env var can hand callers their own rate-limit bucket.
# Configure the trusted proxy in .env instead.
CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port ${PORT}"]
