"""Application configuration using pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):  # type: ignore[misc,unused-ignore]
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application settings
    app_name: str = Field(default="ai-code-reviewer", description="Application name")
    app_env: Literal["development", "staging", "production"] = Field(
        default="development", description="Application environment"
    )
    debug: bool = Field(default=False, description="Debug mode")
    log_level: str = Field(default="INFO", description="Logging level")

    # Server settings
    host: str = Field(default="0.0.0.0", description="Server host")  # nosec B104
    port: int = Field(default=8000, description="Server port")
    workers: int = Field(default=1, description="Number of workers")

    # GitLab settings
    gitlab_url: str = Field(default="https://gitlab.com", description="GitLab instance URL")
    gitlab_token: SecretStr | None = Field(default=None, description="GitLab API token")
    gitlab_webhook_secret: SecretStr | None = Field(
        default=None, description="GitLab webhook secret for verification"
    )

    # GitHub settings (Phase 4)
    github_token: SecretStr | None = Field(default=None, description="GitHub personal access token")
    github_app_id: str | None = Field(default=None, description="GitHub App ID")
    github_private_key: SecretStr | None = Field(default=None, description="GitHub App private key")
    github_webhook_secret: SecretStr | None = Field(
        default=None, description="GitHub webhook secret"
    )

    # Gemini settings
    gemini_api_key: SecretStr | None = Field(default=None, description="Google AI Studio API key")
    gemini_model: str = Field(default="gemini-2.5-flash", description="Gemini model to use")
    gemini_model_thorough: str = Field(
        default="gemini-2.5-pro", description="Gemini model for thorough reviews"
    )

    # Vertex AI settings (optional)
    vertex_project: str | None = Field(default=None, description="GCP project for Vertex AI")
    vertex_location: str = Field(default="us-central1", description="GCP location for Vertex AI")
    use_vertex_ai: bool = Field(
        default=False, description="Use Vertex AI instead of Google AI Studio"
    )

    # Database settings
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/ai_code_reviewer",
        description="Database connection URL",
    )

    # Redis settings
    redis_url: str = Field(default="redis://localhost:6379/0", description="Redis connection URL")

    # Prompts settings
    prompts_dir: Path = Field(
        default=Path("prompts"), description="Directory containing prompt configs"
    )

    # Context settings
    max_context_tokens: int = Field(default=150000, description="Maximum tokens for context")
    max_related_files: int = Field(default=20, description="Maximum related files to include")

    # Review settings
    review_timeout_seconds: int = Field(default=300, description="Timeout for review operations")
    max_retries: int = Field(default=3, description="Maximum retries for API calls")
    rate_limit_requests_per_minute: int = Field(
        default=100, description="Rate limit for incoming requests"
    )

    # Cache settings
    cache_enabled: bool = Field(default=True, description="Enable file content caching")
    cache_file_ttl_sha: int = Field(
        default=86400, description="TTL for SHA-based file cache in seconds (24 hours)"
    )
    cache_file_ttl_branch: int = Field(
        default=3600, description="TTL for branch-based file cache in seconds (1 hour)"
    )

    # Observability
    enable_metrics: bool = Field(default=True, description="Enable Prometheus metrics")
    enable_tracing: bool = Field(default=False, description="Enable OpenTelemetry tracing")
    otlp_endpoint: str | None = Field(default=None, description="OTLP exporter endpoint")

    # Startup validation
    validate_on_startup: bool = Field(
        default=True, description="Run API key validation on service startup"
    )
    fail_on_validation_error: bool = Field(
        default=False,
        description="Exit on validation failure (if false, log and continue)",
    )
    validation_test_write_permissions: bool = Field(
        default=False,
        description="Test write permissions for GitLab/GitHub (requires test project)",
    )

    # Security
    secret_patterns: list[str] = Field(
        default_factory=lambda: [
            r"(?i)(api[_-]?key|apikey)",
            r"(?i)(secret|password|passwd|pwd)",
            r"(?i)(token|auth)",
            r"(?i)(private[_-]?key)",
            r"Bearer\s+[A-Za-z0-9\-._~+/]+=*",
        ],
        description="Regex patterns for secret detection",
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
