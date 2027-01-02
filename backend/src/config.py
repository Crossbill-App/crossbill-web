"""Application configuration."""

import logging
import os
import sys
import tomllib
from collections.abc import Callable
from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network
from pathlib import Path
from typing import Any, Final, Literal

import sentry_sdk
import structlog
from pydantic import (
    AliasChoices,
    Field,
    ValidationInfo,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from structlog_sentry import SentryProcessor

# Path constants - calculated once at module load
BACKEND_ROOT = Path(__file__).parent.parent.resolve()
BOOK_FILES_DIR = BACKEND_ROOT / "book-files"
BOOK_COVERS_DIR = BOOK_FILES_DIR / "book-covers"
EPUBS_DIR = BOOK_FILES_DIR / "epubs"


def _read_project_version() -> str:
    """Read the release version from the packaged `pyproject.toml`.

    The Docker image installs dependencies without the project itself, so
    `importlib.metadata` has nothing to read there; the manifest is copied
    alongside `src/` and is the one version source both environments share.
    """
    manifest = BACKEND_ROOT / "pyproject.toml"
    try:
        with manifest.open("rb") as handle:
            return str(tomllib.load(handle)["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        logging.getLogger(__name__).warning("Could not read version from %s", manifest)
        return "unknown"


PROJECT_VERSION = _read_project_version()


def normalize_database_url(url: str) -> str:
    """Rewrite the legacy `postgres://` scheme to the `postgresql://` SQLAlchemy needs.

    Hosted Postgres providers still hand out `postgres://` URLs — Railway's pgvector
    image is one — but SQLAlchemy dropped that dialect alias in 1.4 and fails the whole
    process with `NoSuchModuleError`. Normalizing at the edge keeps every consumer
    (engine, Alembic, SAQ) working whichever spelling the provider chose.
    """
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


# Each retired setting name and the name that replaced it.
RETIRED_SETTINGS: Final = {
    "MINIMUM_READING_SESSION_DURATION": "MINIMUM_READING_TIME_SECONDS",
    "WEB_READING_SESSION_IDLE_SECONDS": "WEB_READING_SESSION_IDLE_GAP_SECONDS",
}


class Settings(BaseSettings):
    """Application settings."""

    # env_ignore_empty: docker compose passes `${VAR:-}` as an empty string, which
    # must mean "unset" (S3 off, default admin name), not an empty value.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", env_ignore_empty=True
    )

    # Database
    DATABASE_URL: str = "postgresql://crossbill:crossbill_dev_password@localhost:5432/crossbill"

    SECRET_KEY: str = ""

    # API (constants, not from env)
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "crossbill API"
    VERSION: str = PROJECT_VERSION

    # Environment
    ENVIRONMENT: Literal["development", "production", "test"] = "development"

    # Sentry error tracking; disabled when the DSN is empty
    SENTRY_DSN: str = ""

    # CORS
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8000",
    ]

    # The origin a browser reaches this API at, e.g. https://crossbill.example.com.
    # Links the app generates point at it: behind a TLS-terminating proxy a
    # request only ever knows the internal scheme and host, so a link built from
    # one would point somewhere no browser can reach. Required in production.
    PUBLIC_BASE_URL: str = ""

    # Rate limiting (per-IP, applied app-wide via slowapi)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "300/minute"

    # Number of reverse proxies in front of the app that APPEND to
    # X-Forwarded-For, as nginx and friends do. 0 means the header is ignored
    # entirely; anything else would let callers pick their own rate-limit
    # bucket. Consulted only after TRUSTED_PROXY_CIDRS fails to name a client —
    # a proxy that rewrites the header rather than appending to it cannot be
    # read with a hop count at all.
    TRUSTED_PROXY_HOPS: int = 0

    # CIDRs of the proxy that opens the connection to this app. Matched against
    # the TCP peer address, which the caller cannot influence — unlike any
    # header — so a match is proof that the request passed through that proxy
    # and the client it names in X-Real-IP is the proxy's own statement.
    #
    # On Railway the peer is its internal proxy, so set '["100.64.0.0/10"]'.
    # Railway documents X-Real-IP as the single source of truth for the
    # connecting IP and substitutes Cf-Connecting-IP when the request came from
    # trusted Cloudflare infrastructure, so trusting the peer inherits that
    # validation rather than duplicating it. Empty disables the mechanism.
    TRUSTED_PROXY_CIDRS: list[IPv4Network | IPv6Network] = []

    # Log the peer address and headers of every request, so the settings above
    # can be matched to what a deployment's proxy actually sends rather than
    # what it documents. Verbose: turn it off once confirmed.
    LOG_PROXY_CHAIN: bool = False

    # Admin setup (for first-time initialization on a fresh deployment)
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""

    # Auth
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    REFRESH_TOKEN_SECRET_KEY: str = ""
    # Signs the publication cookie. Optional: empty signs it with SECRET_KEY.
    PUBLICATION_TOKEN_SECRET_KEY: str = ""
    COOKIE_SECURE: bool = True

    # How long a just-rotated refresh token keeps working. Rotation revokes the
    # presented token before its replacement can possibly reach the client, so a
    # response lost on the way back — or a second refresh racing the first —
    # leaves the client holding a token the server considers spent. Treating
    # that as replay ends the session, which on a phone happens often enough to
    # be the main cause of unexpected logouts. Within this window the spent
    # token returns its replacement instead; past it, reuse is still read as
    # theft and revokes the whole family.
    REFRESH_TOKEN_ROTATION_GRACE_SECONDS: int = Field(default=60, ge=0)
    PASSWORD_PEPPER: str = ""

    # Size of the thread pool that runs Argon2id. Each hash costs ~64 MiB and
    # ~100 ms of CPU, so this is the ceiling on what a burst of logins can pin
    # down. Raise it only if the host has memory and cores to spare.
    PASSWORD_HASH_CONCURRENCY: int = Field(default=2, ge=1)

    # Registration. Defaults to closed: a deployment that never sets this is
    # almost always a single-user install on the public internet, and the wrong
    # default here silently hands out accounts.
    # ALLOW_USER_REGISTRATION (singular) is accepted too — .env.example shipped
    # that spelling for a while, and reading only the plural name meant anyone
    # who followed it set a variable nothing consumed.
    ALLOW_USER_REGISTRATIONS: bool = Field(
        default=False,
        validation_alias=AliasChoices("ALLOW_USER_REGISTRATIONS", "ALLOW_USER_REGISTRATION"),
    )

    # Lets each User grant Analytics Consent in the settings. Switching it off
    # stops recording and deletes nothing.
    ANALYTICS_ENABLED: bool = False

    # The least Reading Time a Reading Session pushed from KOReader needs to be kept.
    MINIMUM_READING_TIME_SECONDS: int = 120
    # A retired name of MINIMUM_READING_TIME_SECONDS. Setting it refuses to start, so a
    # deployment that sets it is not given the default unnoticed.
    MINIMUM_READING_SESSION_DURATION: str | None = None

    # A Web Reader Page View shown more than this many seconds after the latest Reading
    # Session ended begins a new one; one longer than this is refused, so a tab left open
    # all night does not stretch its Reading Session.
    WEB_READING_SESSION_IDLE_GAP_SECONDS: int = 1800
    # A retired name of WEB_READING_SESSION_IDLE_GAP_SECONDS. Setting it refuses to start,
    # so a deployment that sets it is not given the default unnoticed.
    WEB_READING_SESSION_IDLE_SECONDS: str | None = None

    # AI configuration
    AI_PROVIDER: (
        Literal["ollama"]
        | Literal["openai"]
        | Literal["anthropic"]
        | Literal["google"]
        | Literal["openrouter"]
        | None
    ) = None
    AI_MODEL_NAME: str | None = None

    # ollama
    OPENAI_BASE_URL: str | None = None
    # openai
    OPENAI_API_KEY: str | None = None
    # anthropic
    ANTHROPIC_API_KEY: str | None = None
    # google
    GEMINI_API_KEY: str | None = None
    # openrouter
    OPENROUTER_API_KEY: str | None = None

    # Embedding configuration (semantic search). Parallel to and independent of
    # the AI_* config above: embeddings and text generation often want different
    # providers. Both Ollama and OpenRouter expose OpenAI-compatible /embeddings,
    # so the provider only selects the base URL and key.
    EMBEDDING_PROVIDER: Literal["ollama"] | Literal["openrouter"] | None = None
    EMBEDDING_MODEL_NAME: str | None = None
    # Stored alongside every embedding; bumping it forces a re-embed on the next
    # backfill without a schema change.
    EMBEDDING_MODEL_VERSION: str = "1"
    # ollama: required, e.g. http://localhost:11434/v1
    # openrouter: optional, defaults to https://openrouter.ai/api/v1
    EMBEDDING_BASE_URL: str | None = None
    # Sends the whole text of every Book to the embedding provider, which the
    # operator may pay for.
    BOOK_TEXT_INDEX_ENABLED: bool = False

    # Worker
    WORKER_CONCURRENCY: int = 2

    # S3-compatible storage (optional — if set, files are stored in S3 instead of local disk)
    S3_ENDPOINT_URL: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None
    S3_BUCKET_NAME: str | None = None
    S3_REGION: str = "us-east-1"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def ai_enabled(self) -> bool:
        """Whether AI features are enabled."""
        return self.AI_PROVIDER is not None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def embeddings_enabled(self) -> bool:
        """Whether semantic-search embeddings are enabled."""
        return self.EMBEDDING_PROVIDER is not None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def s3_enabled(self) -> bool:
        """Whether S3 storage is enabled."""
        return (
            self.S3_ENDPOINT_URL is not None
            and self.S3_ACCESS_KEY_ID is not None
            and self.S3_SECRET_ACCESS_KEY is not None
            and self.S3_BUCKET_NAME is not None
        )

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def normalize_database_scheme(cls, value: str) -> str:
        """Accept a provider-issued `postgres://` URL without breaking SQLAlchemy."""
        return normalize_database_url(value)

    @field_validator("ADMIN_PASSWORD", mode="after")
    @classmethod
    def strip_admin_password(cls, value: str) -> str:
        """Strip whitespace from admin password."""
        return value.strip()

    @field_validator("TRUSTED_PROXY_HOPS", mode="after")
    @classmethod
    def validate_trusted_proxy_hops(cls, value: int) -> int:
        """Reject a negative proxy-hop count, which would index the wrong entry."""
        if value < 0:
            msg = "TRUSTED_PROXY_HOPS must be 0 or greater"
            raise ValueError(msg)
        return value

    @field_validator("PUBLIC_BASE_URL", mode="after")
    @classmethod
    def normalize_public_base_url(cls, value: str) -> str:
        """Require a bare origin, since the request's own path is appended to it.

        A value carrying a path would be doubled onto that path silently, and
        every link built from this setting would be wrong together.
        """
        normalized = value.strip().rstrip("/")
        if not normalized:
            return normalized
        if not normalized.startswith(("http://", "https://")):
            msg = "PUBLIC_BASE_URL must start with http:// or https://"
            raise ValueError(msg)
        authority = normalized.split("://", 1)[1]
        if not authority or any(character in authority for character in "/?#"):
            msg = (
                "PUBLIC_BASE_URL must be a bare origin with no path, query or "
                "fragment (e.g. https://crossbill.example.com)"
            )
            raise ValueError(msg)
        return normalized

    @field_validator(*RETIRED_SETTINGS, mode="after")
    @classmethod
    def refuse_retired_setting(cls, value: str | None, info: ValidationInfo) -> None:
        if value is not None and info.field_name is not None:
            msg = f"{info.field_name} is now {RETIRED_SETTINGS[info.field_name]}: rename it"
            raise ValueError(msg)

    @model_validator(mode="after")
    def validate_jwt_secret_keys(self) -> "Settings":
        """Require JWT signing secrets to be long enough to resist brute force.

        PUBLICATION_TOKEN_SECRET_KEY alone may be empty, which signs publication
        tokens with SECRET_KEY.
        """
        minimum_length = 32
        generate = 'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(32))"'
        for field_name in ("SECRET_KEY", "REFRESH_TOKEN_SECRET_KEY"):
            value: str = getattr(self, field_name)
            if len(value.encode("utf-8")) < minimum_length:
                msg = f"{field_name} must be set to at least {minimum_length} bytes. {generate}"
                raise ValueError(msg)
        publication_key = self.PUBLICATION_TOKEN_SECRET_KEY
        if publication_key and len(publication_key.encode("utf-8")) < minimum_length:
            msg = (
                f"PUBLICATION_TOKEN_SECRET_KEY must be at least {minimum_length} bytes "
                f"when set. {generate}"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_admin_password(self) -> "Settings":
        """Require ADMIN_PASSWORD to be set to a non-default value for first-run provisioning."""
        if not self.ADMIN_PASSWORD:
            msg = (
                "ADMIN_PASSWORD must be set (e.g. in your .env file) so the initial "
                "admin user can be provisioned on first startup."
            )
            raise ValueError(msg)
        if self.ADMIN_PASSWORD.lower() == "admin":
            msg = (
                "ADMIN_PASSWORD must not be set to the insecure default 'admin'. "
                "Choose a strong password — you can change it again from the UI after first login."
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_cors_origins_in_production(self) -> "Settings":
        """Reject wildcard or empty CORS origins in production."""
        if self.ENVIRONMENT != "production":
            return self
        if not self.CORS_ORIGINS:
            msg = "CORS_ORIGINS must be set to explicit origins in production"
            raise ValueError(msg)
        if "*" in self.CORS_ORIGINS:
            msg = "CORS_ORIGINS must not contain wildcard '*' in production"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_public_base_url_in_production(self) -> "Settings":
        """Require the public origin in production, where the request cannot supply it."""
        if self.ENVIRONMENT != "production":
            return self
        if not self.PUBLIC_BASE_URL:
            msg = (
                "PUBLIC_BASE_URL must be set in production "
                "(e.g. https://crossbill.example.com) so the links this app "
                "generates resolve to the public origin"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_ai_provider_config(self) -> "Settings":
        """Validate AI provider configuration."""
        if self.AI_PROVIDER is not None and self.AI_MODEL_NAME is None:
            msg = "AI_MODEL_NAME is required when AI_PROVIDER is 'openai'"
            raise ValueError(msg)

        if self.AI_PROVIDER == "ollama" and not self.OPENAI_BASE_URL:
            msg = "OPENAI_BASE_URL is required when AI_PROVIDER is 'ollama'"
            raise ValueError(msg)
        if self.AI_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            msg = "OPENAI_API_KEY is required when AI_PROVIDER is 'openai'"
            raise ValueError(msg)
        if self.AI_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY:
            msg = "ANTHROPIC_API_KEY is required when AI_PROVIDER is 'anthropic'"
            raise ValueError(msg)
        if self.AI_PROVIDER == "google" and not self.GEMINI_API_KEY:
            msg = "GEMINI_API_KEY is required when AI_PROVIDER is 'google'"
            raise ValueError(msg)
        if self.AI_PROVIDER == "openrouter" and not self.OPENROUTER_API_KEY:
            msg = "OPENROUTER_API_KEY is required when AI_PROVIDER is 'openrouter'"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_embedding_provider_config(self) -> "Settings":
        """Validate embedding provider configuration."""
        if self.EMBEDDING_PROVIDER is None:
            if self.BOOK_TEXT_INDEX_ENABLED:
                msg = "EMBEDDING_PROVIDER is required when BOOK_TEXT_INDEX_ENABLED is true"
                raise ValueError(msg)
            return self
        if self.EMBEDDING_MODEL_NAME is None:
            msg = "EMBEDDING_MODEL_NAME is required when EMBEDDING_PROVIDER is set"
            raise ValueError(msg)
        if self.EMBEDDING_PROVIDER == "ollama" and not self.EMBEDDING_BASE_URL:
            msg = "EMBEDDING_BASE_URL is required when EMBEDDING_PROVIDER is 'ollama'"
            raise ValueError(msg)
        if self.EMBEDDING_PROVIDER == "openrouter" and not self.OPENROUTER_API_KEY:
            msg = "OPENROUTER_API_KEY is required when EMBEDDING_PROVIDER is 'openrouter'"
            raise ValueError(msg)
        return self


def configure_logging(environment: str = "development") -> None:
    """Configure structured logging with structlog."""
    # Determine if we should use JSON output (production) or console output (dev)
    use_json = environment == "production"

    # Configure stdlib logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=logging.DEBUG if environment == "development" else logging.INFO,
    )

    # Configure structlog
    processors: list[Callable[..., Any]] = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        # Before format_exc_info, which pops exc_info from the event dict --
        # after it, Sentry events would carry the formatted string instead of
        # a real traceback. A no-op until configure_sentry() has run.
        SentryProcessor(event_level=logging.ERROR),
        structlog.processors.format_exc_info,
    ]

    if use_json:
        # Production: JSON output
        processors.append(structlog.processors.JSONRenderer())
    else:
        # Development: Console output with colors
        processors.append(structlog.dev.ConsoleRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def configure_sentry(settings: Settings) -> None:
    """Initialize Sentry when a DSN is configured; otherwise a no-op.

    Skipped under TESTING because the dev ``../.env`` leaks into pytest runs --
    without the guard, every deliberately-failing test case would file an issue.

    Error events reach Sentry through the ``SentryProcessor`` in the structlog
    chain, which groups by event name (``embedding_job_failed``). The stdlib
    integration is told ``event_level=None`` so it does not file a second,
    per-rendered-line issue for the same record; it still forwards breadcrumbs
    and the log stream itself.
    """
    if not settings.SENTRY_DSN or os.getenv("TESTING"):
        return

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=settings.VERSION,
        # Sentry collects both of these in full by default. SQL parameters hold the
        # user's own notes and highlights, and local variables hold passwords and
        # the text of books.
        data_collection={
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        traces_sample_rate=1.0,  # or lower in production
        integrations=[
            FastApiIntegration(),
            LoggingIntegration(level=logging.INFO, event_level=None),
        ],
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
