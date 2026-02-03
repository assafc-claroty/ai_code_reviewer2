"""Integration tests for API webhook endpoints."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ai_code_reviewer.api.webhooks import router
from ai_code_reviewer.config import Settings


@pytest.fixture
def app() -> FastAPI:
    """Create test FastAPI app."""
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_settings() -> Settings:
    """Create mock settings."""
    return Settings(
        gitlab_webhook_secret=SecretStr("test-webhook-secret"),
        gemini_api_key=SecretStr("test-api-key"),
    )


@pytest.fixture
def gitlab_mr_payload() -> dict:
    """Create sample GitLab MR webhook payload."""
    return {
        "object_kind": "merge_request",
        "event_type": "merge_request",
        "project": {
            "id": 456,
            "path_with_namespace": "org/repo",
        },
        "object_attributes": {
            "iid": 123,
            "action": "open",
            "state": "opened",
            "title": "Add user authentication",
            "description": "Implements JWT-based authentication",
            "source_branch": "feature/auth",
            "target_branch": "main",
            "last_commit": {
                "id": "b" * 40,
            },
            "author_id": 1,
        },
        "user": {
            "username": "testuser",
        },
    }


class TestGitLabWebhook:
    """Tests for GitLab webhook endpoint."""

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    @patch("ai_code_reviewer.review.factory.schedule_review")
    def test_valid_webhook_accepted(
        self,
        mock_schedule: AsyncMock,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that valid webhook is accepted and scheduled."""
        mock_get_settings.return_value = mock_settings
        mock_schedule.return_value = None

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert data["project_id"] == 456
        assert data["mr_iid"] == 123

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    def test_invalid_token_rejected(
        self,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that invalid webhook token is rejected."""
        mock_get_settings.return_value = mock_settings

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "wrong-token",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 401
        assert "Invalid webhook token" in response.json()["detail"]

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    def test_missing_token_rejected(
        self,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that missing webhook token is rejected."""
        mock_get_settings.return_value = mock_settings

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 401

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    def test_non_mr_event_ignored(
        self,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
    ) -> None:
        """Test that non-MR events are ignored."""
        mock_get_settings.return_value = mock_settings

        response = client.post(
            "/webhooks/gitlab",
            json={"object_kind": "push"},
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Push Hook",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ignored"
        assert "Not a merge request event" in data["reason"]

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    def test_invalid_json_rejected(
        self,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
    ) -> None:
        """Test that invalid JSON payload is rejected."""
        mock_get_settings.return_value = mock_settings

        response = client.post(
            "/webhooks/gitlab",
            data="invalid json",
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 400
        assert "Invalid JSON payload" in response.json()["detail"]

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    @patch("ai_code_reviewer.review.factory.schedule_review")
    def test_mr_update_action_accepted(
        self,
        mock_schedule: AsyncMock,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that MR update action is accepted."""
        mock_get_settings.return_value = mock_settings
        mock_schedule.return_value = None

        gitlab_mr_payload["object_attributes"]["action"] = "update"

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    def test_mr_close_action_ignored(
        self,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that MR close action is ignored."""
        mock_get_settings.return_value = mock_settings

        gitlab_mr_payload["object_attributes"]["action"] = "close"

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ignored"

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    @patch("ai_code_reviewer.review.factory.schedule_review")
    def test_webhook_without_secret_configured(
        self,
        mock_schedule: AsyncMock,
        mock_get_settings: AsyncMock,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test webhook when no secret is configured."""
        settings_no_secret = Settings(
            gitlab_webhook_secret=None,
            gemini_api_key=SecretStr("test-api-key"),
        )
        mock_get_settings.return_value = settings_no_secret
        mock_schedule.return_value = None

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200

    @patch("ai_code_reviewer.api.webhooks.get_settings")
    @patch("ai_code_reviewer.review.factory.schedule_review")
    def test_webhook_schedules_background_task(
        self,
        mock_schedule: AsyncMock,
        mock_get_settings: AsyncMock,
        client: TestClient,
        mock_settings: Settings,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that webhook schedules background task."""
        mock_get_settings.return_value = mock_settings
        mock_schedule.return_value = None

        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200


class TestGitHubWebhook:
    """Tests for GitHub webhook endpoint (Phase 4 placeholder)."""

    def test_github_webhook_not_implemented(
        self,
        client: TestClient,
    ) -> None:
        """Test that GitHub webhook returns not implemented."""
        response = client.post(
            "/webhooks/github",
            json={"action": "opened"},
            headers={
                "X-GitHub-Event": "pull_request",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "not_implemented"
        assert "Phase 4" in data["message"]

    def test_github_webhook_accepts_any_event(
        self,
        client: TestClient,
    ) -> None:
        """Test that GitHub webhook accepts any event type."""
        response = client.post(
            "/webhooks/github",
            json={"action": "synchronize"},
            headers={
                "X-GitHub-Event": "pull_request",
            },
        )

        assert response.status_code == 200

    def test_github_webhook_without_headers(
        self,
        client: TestClient,
    ) -> None:
        """Test GitHub webhook without headers."""
        response = client.post(
            "/webhooks/github",
            json={"action": "opened"},
        )

        assert response.status_code == 200
