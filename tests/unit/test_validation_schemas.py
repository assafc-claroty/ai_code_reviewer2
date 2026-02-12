"""Tests for startup validation schemas."""

from datetime import UTC, datetime

from ai_code_reviewer.schemas.validation import (
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)


class TestValidationStatus:
    def test_status_values(self) -> None:
        assert ValidationStatus.SUCCESS.value == "success"
        assert ValidationStatus.FAILED.value == "failed"
        assert ValidationStatus.SKIPPED.value == "skipped"


class TestValidationResult:
    def test_success_result(self) -> None:
        now = datetime.now(UTC)
        r = ValidationResult(
            service="Gemini",
            status=ValidationStatus.SUCCESS,
            message="OK",
            tested_at=now,
        )
        assert r.service == "Gemini"
        assert r.status == ValidationStatus.SUCCESS
        assert r.message == "OK"
        assert r.error is None
        assert r.tested_at == now

    def test_failed_result_with_error(self) -> None:
        r = ValidationResult(
            service="GitLab",
            status=ValidationStatus.FAILED,
            message="Validation failed",
            error="401 Unauthorized",
            tested_at=datetime.now(UTC),
        )
        assert r.error == "401 Unauthorized"

    def test_default_tested_at(self) -> None:
        before = datetime.now(UTC)
        r = ValidationResult(
            service="Test",
            status=ValidationStatus.SKIPPED,
            message="Skipped",
        )
        after = datetime.now(UTC)
        assert before <= r.tested_at <= after


class TestValidationReport:
    def test_report_aggregation(self) -> None:
        results = [
            ValidationResult(
                service="A",
                status=ValidationStatus.SUCCESS,
                message="OK",
                tested_at=datetime.now(UTC),
            ),
            ValidationResult(
                service="B",
                status=ValidationStatus.SKIPPED,
                message="Not configured",
                tested_at=datetime.now(UTC),
            ),
        ]
        report = ValidationReport(
            overall_status=ValidationStatus.SUCCESS,
            results=results,
            completed_at=datetime.now(UTC),
        )
        assert report.overall_status == ValidationStatus.SUCCESS
        assert len(report.results) == 2
        assert report.results[0].service == "A"
        assert report.results[1].service == "B"

    def test_report_with_failure(self) -> None:
        results = [
            ValidationResult(
                service="A",
                status=ValidationStatus.FAILED,
                message="Failed",
                error="401",
                tested_at=datetime.now(UTC),
            ),
        ]
        report = ValidationReport(
            overall_status=ValidationStatus.FAILED,
            results=results,
            completed_at=datetime.now(UTC),
        )
        assert report.overall_status == ValidationStatus.FAILED
