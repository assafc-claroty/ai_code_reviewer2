"""Tests for startup validation."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import SecretStr

from ai_code_reviewer.config import Settings
from ai_code_reviewer.schemas.validation import ValidationStatus
from ai_code_reviewer.startup.validation import StartupValidator


@pytest.fixture
def settings_nothing_configured() -> Settings:
    return Settings(
        gemini_api_key=None,
        gitlab_token=None,
        github_token=None,
        github_app_id=None,
        github_private_key=None,
        use_vertex_ai=False,
        vertex_project=None,
        prompts_dir=Path("prompts"),
    )


@pytest.fixture
def settings_gemini_only() -> Settings:
    return Settings(
        gemini_api_key=SecretStr("test-key"),
        gitlab_token=None,
        github_token=None,
        use_vertex_ai=False,
        prompts_dir=Path("prompts"),
    )


@pytest.fixture
def settings_gitlab_only() -> Settings:
    return Settings(
        gemini_api_key=None,
        gitlab_token=SecretStr("test-token"),
        gitlab_url="https://gitlab.com",
        github_token=None,
        prompts_dir=Path("prompts"),
    )


@pytest.fixture
def settings_github_token_only() -> Settings:
    return Settings(
        gemini_api_key=None,
        gitlab_token=None,
        github_token=SecretStr("ghp_test"),
        github_app_id=None,
        github_private_key=None,
        prompts_dir=Path("prompts"),
    )


@pytest.mark.asyncio
class TestStartupValidatorValidateAll:
    async def test_all_skipped_when_nothing_configured(
        self, settings_nothing_configured: Settings
    ) -> None:
        validator = StartupValidator(settings_nothing_configured)
        report = await validator.validate_all()
        assert report.overall_status == ValidationStatus.SUCCESS
        assert len(report.results) == 3
        for r in report.results:
            assert r.status == ValidationStatus.SKIPPED

    async def test_gemini_skipped_when_not_configured(
        self, settings_nothing_configured: Settings
    ) -> None:
        validator = StartupValidator(settings_nothing_configured)
        result = await validator._validate_gemini()
        assert result.service == "Gemini"
        assert result.status == ValidationStatus.SKIPPED
        assert "not configured" in result.message

    async def test_gemini_success_when_api_key_valid(self, settings_gemini_only: Settings) -> None:
        validator = StartupValidator(settings_gemini_only)
        with patch("ai_code_reviewer.llm.client.GoogleGenAIClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.validate_credentials = AsyncMock()
            mock_client_cls.return_value = mock_client

            result = await validator._validate_gemini()

        assert result.status == ValidationStatus.SUCCESS
        assert result.service == "Gemini"

    async def test_gemini_failed_when_api_raises(self, settings_gemini_only: Settings) -> None:
        validator = StartupValidator(settings_gemini_only)
        with patch("ai_code_reviewer.llm.client.GoogleGenAIClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.validate_credentials = AsyncMock(
                side_effect=Exception("401 Invalid API key")
            )
            mock_client_cls.return_value = mock_client

            result = await validator._validate_gemini()

        assert result.status == ValidationStatus.FAILED
        assert result.error is not None

    async def test_gitlab_skipped_when_not_configured(
        self, settings_nothing_configured: Settings
    ) -> None:
        validator = StartupValidator(settings_nothing_configured)
        result = await validator._validate_gitlab()
        assert result.service == "GitLab"
        assert result.status == ValidationStatus.SKIPPED

    async def test_gitlab_success_when_user_returns_200(
        self, settings_gitlab_only: Settings
    ) -> None:
        validator = StartupValidator(settings_gitlab_only)
        with patch(
            "ai_code_reviewer.platforms.gitlab.http_client.GitLabHTTPClient"
        ) as mock_http_cls:
            mock_client = AsyncMock()
            mock_client.request_json = AsyncMock(return_value={"username": "test"})
            mock_client.close = AsyncMock()
            mock_http_cls.return_value = mock_client

            result = await validator._validate_gitlab()

        assert result.status == ValidationStatus.SUCCESS
        assert result.service == "GitLab"

    async def test_gitlab_failed_on_401(self, settings_gitlab_only: Settings) -> None:
        from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError

        validator = StartupValidator(settings_gitlab_only)
        with patch(
            "ai_code_reviewer.platforms.gitlab.http_client.GitLabHTTPClient"
        ) as mock_http_cls:
            mock_client = AsyncMock()
            mock_client.request_json = AsyncMock(
                side_effect=GitLabAPIError("Unauthorized", status_code=401)
            )
            mock_client.close = AsyncMock()
            mock_http_cls.return_value = mock_client

            result = await validator._validate_gitlab()

        assert result.status == ValidationStatus.FAILED
        assert "401" in (result.error or "")

    async def test_github_skipped_when_not_configured(
        self, settings_nothing_configured: Settings
    ) -> None:
        validator = StartupValidator(settings_nothing_configured)
        result = await validator._validate_github()
        assert result.service == "GitHub"
        assert result.status == ValidationStatus.SKIPPED
        assert "not configured" in result.message

    async def test_github_token_success(self, settings_github_token_only: Settings) -> None:
        validator = StartupValidator(settings_github_token_only)
        with patch(
            "ai_code_reviewer.platforms.github.validation.validate_github_token",
            new_callable=AsyncMock,
            return_value=(True, "GITHUB_TOKEN valid (read: OK)"),
        ):
            result = await validator._validate_github()
        assert result.status == ValidationStatus.SUCCESS
        assert result.service == "GitHub"

    async def test_overall_failed_when_one_fails(self, settings_gemini_only: Settings) -> None:
        validator = StartupValidator(settings_gemini_only)
        with patch("ai_code_reviewer.llm.client.GoogleGenAIClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.validate_credentials = AsyncMock(side_effect=Exception("Invalid key"))
            mock_client_cls.return_value = mock_client

            report = await validator.validate_all()

        assert report.overall_status == ValidationStatus.FAILED

    async def test_vertex_ai_skipped_when_project_not_set(self) -> None:
        settings = Settings(
            use_vertex_ai=True,
            vertex_project=None,
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        result = await validator._validate_gemini()
        assert result.status == ValidationStatus.SKIPPED
        assert "VERTEX_PROJECT not set" in result.message

    async def test_vertex_ai_success_when_valid(self) -> None:
        settings = Settings(
            use_vertex_ai=True,
            vertex_project="test-project",
            vertex_location="us-central1",
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        with patch("ai_code_reviewer.llm.client.GoogleGenAIClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.validate_credentials = AsyncMock()
            mock_client_cls.return_value = mock_client

            result = await validator._validate_gemini()

        assert result.status == ValidationStatus.SUCCESS
        assert "Vertex AI" in result.service

    async def test_gitlab_failed_on_generic_exception(self, settings_gitlab_only: Settings) -> None:
        validator = StartupValidator(settings_gitlab_only)
        with patch(
            "ai_code_reviewer.platforms.gitlab.http_client.GitLabHTTPClient"
        ) as mock_http_cls:
            mock_client = AsyncMock()
            mock_client.request_json = AsyncMock(side_effect=Exception("Network error"))
            mock_client.close = AsyncMock()
            mock_http_cls.return_value = mock_client

            result = await validator._validate_gitlab()

        assert result.status == ValidationStatus.FAILED
        assert "Network error" in (result.error or "")

    async def test_github_app_success(self) -> None:
        settings = Settings(
            github_app_id="12345",
            github_private_key=SecretStr("test-key"),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        with patch(
            "ai_code_reviewer.platforms.github.validation.validate_github_app",
            new_callable=AsyncMock,
            return_value=(True, "GitHub App credentials valid (read: OK)"),
        ):
            result = await validator._validate_github()
        assert result.status == ValidationStatus.SUCCESS
        assert "GitHub (App)" in result.service

    async def test_github_app_failed(self) -> None:
        settings = Settings(
            github_app_id="12345",
            github_private_key=SecretStr("test-key"),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        with patch(
            "ai_code_reviewer.platforms.github.validation.validate_github_app",
            new_callable=AsyncMock,
            return_value=(False, "401 Unauthorized"),
        ):
            result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert "401" in (result.error or "")

    async def test_github_token_failed(self, settings_github_token_only: Settings) -> None:
        validator = StartupValidator(settings_github_token_only)
        with patch(
            "ai_code_reviewer.platforms.github.validation.validate_github_token",
            new_callable=AsyncMock,
            return_value=(False, "403 Forbidden"),
        ):
            result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert "403" in (result.error or "")

    async def test_github_token_empty_string_fails(self) -> None:
        settings = Settings(
            github_token=SecretStr(""),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert "empty" in (result.error or "").lower()

    async def test_github_token_whitespace_only_fails(self) -> None:
        settings = Settings(
            github_token=SecretStr("   "),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert (
            "empty" in (result.error or "").lower() or "whitespace" in (result.error or "").lower()
        )

    async def test_github_app_empty_app_id_fails(self) -> None:
        settings = Settings(
            github_app_id="",
            github_private_key=SecretStr("valid-key"),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert "App ID" in (result.error or "")

    async def test_github_app_empty_private_key_fails(self) -> None:
        settings = Settings(
            github_app_id="12345",
            github_private_key=SecretStr(""),
            prompts_dir=Path("prompts"),
        )
        validator = StartupValidator(settings)
        result = await validator._validate_github()
        assert result.status == ValidationStatus.FAILED
        assert "Private key" in (result.error or "") or "key" in (result.error or "").lower()
