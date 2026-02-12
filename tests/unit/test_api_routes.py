"""Tests for API routes."""

import pytest
from fastapi import BackgroundTasks

from ai_code_reviewer.api.routes import (
    ManualReviewRequest,
    health_check,
    list_prompts,
    trigger_review,
    validation_check,
)


@pytest.mark.asyncio
class TestHealthCheck:
    async def test_health_check_returns_healthy_status(self) -> None:
        response = await health_check()

        assert response.status == "healthy"
        assert response.version is not None
        assert response.timestamp is not None

    async def test_health_check_includes_version(self) -> None:
        from ai_code_reviewer import __version__

        response = await health_check()

        assert response.version == __version__

    async def test_health_check_timestamp_is_iso_format(self) -> None:
        from datetime import datetime

        response = await health_check()

        parsed = datetime.fromisoformat(response.timestamp)
        assert parsed is not None


@pytest.mark.asyncio
class TestValidationCheck:
    async def test_validation_check_returns_report(self, test_settings) -> None:
        from ai_code_reviewer.schemas.validation import (
            ValidationReport,
            ValidationStatus,
        )

        report = await validation_check(test_settings)
        assert isinstance(report, ValidationReport)
        assert report.overall_status in (
            ValidationStatus.SUCCESS,
            ValidationStatus.FAILED,
        )
        assert len(report.results) >= 1
        assert report.completed_at is not None

    async def test_validation_check_includes_gemini_result(self, test_settings) -> None:
        report = await validation_check(test_settings)
        services = [r.service for r in report.results]
        assert "Gemini" in services or any("Gemini" in s for s in services)


@pytest.mark.asyncio
class TestTriggerReview:
    async def test_trigger_review_with_valid_gitlab_request(self) -> None:
        request = ManualReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            force=False,
        )
        background_tasks = BackgroundTasks()

        response = await trigger_review(request, background_tasks)

        assert response.status == "pending"
        assert response.message == "Review scheduled"
        assert response.run_id.startswith("run_manual_")

    async def test_trigger_review_with_github_platform(self) -> None:
        request = ManualReviewRequest(
            platform="github",
            project_id=123,
            mr_iid=456,
        )
        background_tasks = BackgroundTasks()

        response = await trigger_review(request, background_tasks)

        assert response.status == "pending"

    async def test_trigger_review_with_invalid_platform_raises_http_exception(self) -> None:
        from fastapi import HTTPException

        request = ManualReviewRequest(
            platform="invalid",
            project_id=123,
            mr_iid=456,
        )
        background_tasks = BackgroundTasks()

        with pytest.raises(HTTPException) as exc_info:
            await trigger_review(request, background_tasks)

        assert exc_info.value.status_code == 400
        assert "Invalid platform" in exc_info.value.detail

    async def test_trigger_review_with_force_flag(self) -> None:
        request = ManualReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            force=True,
        )
        background_tasks = BackgroundTasks()

        response = await trigger_review(request, background_tasks)

        assert response.status == "pending"

    async def test_trigger_review_creates_review_request(self) -> None:
        request = ManualReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
        )
        background_tasks = BackgroundTasks()

        await trigger_review(request, background_tasks)

        assert len(background_tasks.tasks) == 1


@pytest.mark.asyncio
class TestGetRunStatus:
    async def test_get_run_status_returns_placeholder(self) -> None:
        from ai_code_reviewer.api.routes import get_run_status

        result = await get_run_status("test_run_id")

        assert result["run_id"] == "test_run_id"
        assert result["status"] == "unknown"
        assert "not yet implemented" in result["message"]

    async def test_get_run_status_with_different_run_ids(self) -> None:
        from ai_code_reviewer.api.routes import get_run_status

        result1 = await get_run_status("run_1")
        result2 = await get_run_status("run_2")

        assert result1["run_id"] == "run_1"
        assert result2["run_id"] == "run_2"


@pytest.mark.asyncio
class TestListPrompts:
    async def test_list_prompts_returns_empty_list_when_no_prompts(
        self, tmp_path, monkeypatch
    ) -> None:
        from pydantic import SecretStr

        from ai_code_reviewer.config import Settings

        test_settings = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            prompts_dir=tmp_path,
        )

        monkeypatch.setattr(
            "ai_code_reviewer.api.routes.get_settings",
            lambda: test_settings,
        )

        result = await list_prompts()

        assert "prompts" in result
        assert isinstance(result["prompts"], list)

    async def test_list_prompts_includes_prompt_metadata(self, tmp_path, monkeypatch) -> None:
        from pydantic import SecretStr

        from ai_code_reviewer.config import Settings

        prompts_dir = tmp_path / "prompts"
        prompts_dir.mkdir()

        global_dir = prompts_dir / "global"
        global_dir.mkdir()

        (global_dir / "base.yaml").write_text(
            """
version: "1.0"
id: "test-prompt"
type: "base"
system_prompt: "Test prompt"
"""
        )

        test_settings = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            prompts_dir=prompts_dir,
        )

        monkeypatch.setattr(
            "ai_code_reviewer.api.routes.get_settings",
            lambda: test_settings,
        )

        result = await list_prompts()

        assert len(result["prompts"]) > 0
        prompt = result["prompts"][0]
        assert "id" in prompt
        assert "version" in prompt
        assert "type" in prompt


class TestManualReviewRequest:
    def test_manual_review_request_defaults(self) -> None:
        request = ManualReviewRequest(
            project_id=123,
            mr_iid=456,
        )

        assert request.platform == "gitlab"
        assert request.force is False

    def test_manual_review_request_validation(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ManualReviewRequest()
