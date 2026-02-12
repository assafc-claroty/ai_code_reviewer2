"""Startup validation result schemas."""

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ValidationStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class ValidationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    service: str = Field(min_length=1, description="Service name (e.g. Gemini, GitLab)")
    status: ValidationStatus = Field(description="Validation outcome")
    message: str = Field(min_length=1, description="Human-readable result message")
    error: str | None = Field(default=None, description="Error details when status is FAILED")
    tested_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="When the check was performed",
    )


class ValidationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    overall_status: ValidationStatus = Field(
        description="Aggregate status (FAILED if any required check failed)"
    )
    results: list[ValidationResult] = Field(
        default_factory=list,
        description="Per-service validation results",
    )
    completed_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="When validation completed",
    )
