"""Startup API key and token validation."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog

from ai_code_reviewer.schemas.validation import (
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)
from ai_code_reviewer.schemas.validation_builder import ValidationResultBuilder

if TYPE_CHECKING:
    from ai_code_reviewer.config import Settings
    from ai_code_reviewer.llm.client import GoogleGenAIClient

logger = structlog.get_logger(__name__)
VALIDATION_TIMEOUT = 10.0


class StartupValidator:
    def __init__(self, settings: "Settings") -> None:
        self._settings = settings

    async def validate_all(self) -> ValidationReport:
        results: list[ValidationResult] = []
        results.append(await self._validate_gemini())
        results.append(await self._validate_gitlab())
        results.append(await self._validate_github())

        failed = any(r.status == ValidationStatus.FAILED for r in results)
        overall = ValidationStatus.FAILED if failed else ValidationStatus.SUCCESS
        return ValidationReport(
            overall_status=overall,
            results=results,
            completed_at=datetime.now(UTC),
        )

    async def _validate_gemini_client(
        self, client: "GoogleGenAIClient", service_label: str
    ) -> ValidationResult:
        try:
            await client.validate_credentials()
            return ValidationResultBuilder.success(
                service_label,
                f"{service_label.split('(')[0].strip()} credentials valid",
            )
        except Exception as e:  # pylint: disable=broad-except
            logger.warning(f"{service_label} validation failed", error=str(e))
            return ValidationResultBuilder.failed(
                service_label,
                f"{service_label} validation failed",
                str(e),
            )

    async def _validate_gemini(self) -> ValidationResult:
        from ai_code_reviewer.llm.client import GoogleGenAIClient

        if self._settings.use_vertex_ai:
            if not self._settings.vertex_project:
                return ValidationResultBuilder.skipped(
                    "Gemini",
                    "Vertex AI enabled but VERTEX_PROJECT not set",
                )
            client = GoogleGenAIClient(
                model_name=self._settings.gemini_model,
                vertexai=True,
                project=self._settings.vertex_project,
                location=self._settings.vertex_location,
            )
            return await self._validate_gemini_client(client, "Gemini (Vertex AI)")

        if self._settings.gemini_api_key is None:
            return ValidationResultBuilder.skipped(
                "Gemini",
                "GEMINI_API_KEY not configured",
            )
        client = GoogleGenAIClient(
            model_name=self._settings.gemini_model,
            api_key=self._settings.gemini_api_key.get_secret_value(),
        )
        return await self._validate_gemini_client(client, "Gemini")

    def _handle_validation_result(
        self,
        service_name: str,
        ok: bool,
        msg: str,
        failure_prefix: str,
    ) -> ValidationResult:
        if ok:
            return ValidationResultBuilder.success(service_name, msg)
        return ValidationResultBuilder.failed(service_name, failure_prefix, msg)

    async def _validate_gitlab(self) -> ValidationResult:
        if self._settings.gitlab_token is None:
            return ValidationResultBuilder.skipped(
                "GitLab",
                "GITLAB_TOKEN not configured",
            )
        try:
            from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError
            from ai_code_reviewer.platforms.gitlab.http_client import GitLabHTTPClient

            client = GitLabHTTPClient(
                base_url=self._settings.gitlab_url,
                token=self._settings.gitlab_token.get_secret_value(),
                timeout=VALIDATION_TIMEOUT,
            )
            try:
                await client.request_json("GET", "/user")
                write_msg = (
                    ", write: skipped (no test project)"
                    if self._settings.validation_test_write_permissions
                    else ""
                )
                return ValidationResultBuilder.success(
                    "GitLab",
                    f"GITLAB_TOKEN valid (read: OK{write_msg})",
                )
            finally:
                await client.close()
        except GitLabAPIError as e:
            msg = "401 Unauthorized" if e.status_code == 401 else f"{e.status_code}"
            return ValidationResultBuilder.failed(
                "GitLab",
                "GITLAB_TOKEN validation failed",
                msg,
            )
        except Exception as e:  # pylint: disable=broad-except
            logger.warning("GitLab validation failed", error=str(e))
            return ValidationResultBuilder.failed(
                "GitLab",
                "GITLAB_TOKEN validation failed",
                str(e),
            )

    async def _validate_github(self) -> ValidationResult:
        has_token = self._settings.github_token is not None
        has_app = (
            self._settings.github_app_id is not None
            and self._settings.github_private_key is not None
        )
        if not has_token and not has_app:
            return ValidationResultBuilder.skipped(
                "GitHub",
                "GitHub not configured (no GITHUB_TOKEN or GitHub App)",
            )
        if has_token:
            return await self._validate_github_token()
        if has_app:
            return await self._validate_github_app()
        return ValidationResultBuilder.skipped(
            "GitHub",
            "GitHub configuration incomplete",
        )

    async def _validate_github_token(self) -> ValidationResult:
        from ai_code_reviewer.platforms.github.validation import validate_github_token

        assert self._settings.github_token is not None
        token_value = self._settings.github_token.get_secret_value()
        if not token_value or not token_value.strip():
            return ValidationResultBuilder.failed(
                "GitHub",
                "GITHUB_TOKEN validation failed",
                "Token is empty or whitespace",
            )
        ok, msg = await validate_github_token(
            token_value,
            timeout_seconds=VALIDATION_TIMEOUT,
        )
        return self._handle_validation_result("GitHub", ok, msg, "GITHUB_TOKEN validation failed")

    async def _validate_github_app(self) -> ValidationResult:
        from ai_code_reviewer.platforms.github.validation import validate_github_app

        assert self._settings.github_app_id is not None
        assert self._settings.github_private_key is not None
        app_id = self._settings.github_app_id
        private_key = self._settings.github_private_key.get_secret_value()
        if not app_id or not app_id.strip():
            return ValidationResultBuilder.failed(
                "GitHub (App)",
                "GitHub App validation failed",
                "App ID is empty or whitespace",
            )
        if not private_key or not private_key.strip():
            return ValidationResultBuilder.failed(
                "GitHub (App)",
                "GitHub App validation failed",
                "Private key is empty or whitespace",
            )
        ok, msg = await validate_github_app(
            app_id,
            private_key,
            timeout_seconds=VALIDATION_TIMEOUT,
        )
        return self._handle_validation_result(
            "GitHub (App)", ok, msg, "GitHub App validation failed"
        )
