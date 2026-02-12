"""Builder for ValidationResult with sensible defaults."""

from datetime import UTC, datetime

from ai_code_reviewer.schemas.validation import ValidationResult, ValidationStatus


class ValidationResultBuilder:
    @staticmethod
    def success(service: str, message: str) -> ValidationResult:
        return ValidationResult(
            service=service,
            status=ValidationStatus.SUCCESS,
            message=message,
            tested_at=datetime.now(UTC),
        )

    @staticmethod
    def failed(service: str, message: str, error: str) -> ValidationResult:
        return ValidationResult(
            service=service,
            status=ValidationStatus.FAILED,
            message=message,
            error=error,
            tested_at=datetime.now(UTC),
        )

    @staticmethod
    def skipped(service: str, message: str) -> ValidationResult:
        return ValidationResult(
            service=service,
            status=ValidationStatus.SKIPPED,
            message=message,
            tested_at=datetime.now(UTC),
        )
