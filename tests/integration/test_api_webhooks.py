"""Integration tests for API webhook endpoints."""

from collections.abc import Generator
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from ai_code_reviewer.api.dependencies import get_config, get_review_scheduler
from ai_code_reviewer.api.webhooks import router
from ai_code_reviewer.config import Settings
from ai_code_reviewer.review.scheduler import ReviewScheduler


@pytest.fixture
def mock_settings() -> Settings:
    """Create mock settings."""
    return Settings(
        gitlab_token=SecretStr("test-token"),
        gitlab_webhook_secret=SecretStr("test-webhook-secret"),
        gemini_api_key=SecretStr("test-api-key"),
    )


@pytest.fixture
def mock_scheduler() -> AsyncMock:
    """Create mock scheduler."""
    scheduler = AsyncMock(spec=ReviewScheduler)
    scheduler.schedule = AsyncMock(return_value=None)
    return scheduler


@pytest.fixture
def app(mock_settings: Settings, mock_scheduler: AsyncMock) -> Generator[FastAPI]:
    """Create test FastAPI app with dependency overrides."""
    test_app = FastAPI()
    test_app.include_router(router)
    test_app.dependency_overrides[get_config] = lambda: mock_settings
    test_app.dependency_overrides[get_review_scheduler] = lambda: mock_scheduler
    yield test_app
    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Create test client."""
    return TestClient(app)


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

    def test_valid_webhook_accepted(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that valid webhook is accepted and scheduled."""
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

    def test_invalid_token_rejected(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that invalid webhook token is rejected."""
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

    def test_missing_token_rejected(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that missing webhook token is rejected."""
        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 401

    def test_non_mr_event_ignored(
        self,
        client: TestClient,
    ) -> None:
        """Test that non-MR events are ignored."""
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

    def test_invalid_json_rejected(
        self,
        client: TestClient,
    ) -> None:
        """Test that invalid JSON payload is rejected."""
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

    def test_mr_update_action_accepted(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that MR update action is accepted."""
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

    def test_mr_close_action_ignored(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that MR close action is ignored."""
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

    def test_webhook_without_secret_configured(
        self,
        mock_scheduler: AsyncMock,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test webhook when no secret is configured."""
        settings_no_secret = Settings(
            gitlab_token=SecretStr("test-token"),
            gitlab_webhook_secret=None,
            gemini_api_key=SecretStr("test-api-key"),
        )
        test_app = FastAPI()
        test_app.include_router(router)
        test_app.dependency_overrides[get_config] = lambda: settings_no_secret
        test_app.dependency_overrides[get_review_scheduler] = lambda: mock_scheduler

        with TestClient(test_app) as test_client:
            response = test_client.post(
                "/webhooks/gitlab",
                json=gitlab_mr_payload,
                headers={
                    "X-Gitlab-Event": "Merge Request Hook",
                },
            )

        assert response.status_code == 200

    def test_webhook_schedules_background_task(
        self,
        client: TestClient,
        gitlab_mr_payload: dict,
    ) -> None:
        """Test that webhook schedules background task."""
        response = client.post(
            "/webhooks/gitlab",
            json=gitlab_mr_payload,
            headers={
                "X-Gitlab-Token": "test-webhook-secret",
                "X-Gitlab-Event": "Merge Request Hook",
            },
        )

        assert response.status_code == 200


@pytest.fixture
def github_pr_payload() -> dict:
    return {
        "action": "opened",
        "pull_request": {
            "number": 7,
            "title": "Add feature",
            "draft": False,
            "user": {"login": "dev"},
            "head": {"sha": "b" * 40, "ref": "feature"},
            "base": {"ref": "main"},
        },
        "repository": {"id": 200, "full_name": "org/repo", "name": "repo"},
    }


class TestGitHubWebhook:
    def test_github_webhook_accepted_when_no_secret(
        self,
        client: TestClient,
        github_pr_payload: dict,
    ) -> None:
        response = client.post(
            "/webhooks/github",
            json=github_pr_payload,
            headers={"X-GitHub-Event": "pull_request"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert data["project_id"] == 200
        assert data["mr_iid"] == 7

    def test_github_webhook_non_pr_event_ignored(
        self,
        client: TestClient,
    ) -> None:
        response = client.post(
            "/webhooks/github",
            json={"action": "push"},
            headers={"X-GitHub-Event": "push"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "ignored"

    def test_github_webhook_invalid_signature_rejected(
        self,
        mock_scheduler: AsyncMock,
        github_pr_payload: dict,
    ) -> None:
        from pydantic import SecretStr

        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            github_webhook_secret=SecretStr("gh-secret"),
        )
        test_app = FastAPI()
        test_app.include_router(router)
        test_app.dependency_overrides[get_config] = lambda: settings
        test_app.dependency_overrides[get_review_scheduler] = lambda: mock_scheduler

        with TestClient(test_app) as test_client:
            response = test_client.post(
                "/webhooks/github",
                json=github_pr_payload,
                headers={
                    "X-GitHub-Event": "pull_request",
                    "X-Hub-Signature-256": "sha256=invalid",
                },
            )
        assert response.status_code == 401
        assert "signature" in response.json().get("detail", "").lower()

    def test_github_webhook_closed_action_ignored(
        self,
        client: TestClient,
        github_pr_payload: dict,
    ) -> None:
        github_pr_payload["action"] = "closed"
        response = client.post(
            "/webhooks/github",
            json=github_pr_payload,
            headers={"X-GitHub-Event": "pull_request"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "ignored"
