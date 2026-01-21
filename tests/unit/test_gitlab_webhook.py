"""Tests for GitLab webhook parsing."""

import pytest

from ai_code_reviewer.platforms.gitlab.webhook import (
    REVIEWABLE_ACTIONS,
    TERMINAL_ACTIONS,
    GitLabWebhookParser,
)


class TestGitLabWebhookParser:
    """Tests for GitLab webhook parser."""

    @pytest.fixture
    def parser(self) -> GitLabWebhookParser:
        return GitLabWebhookParser()

    @pytest.fixture
    def base_webhook_payload(self) -> dict:
        return {
            "object_kind": "merge_request",
            "event_type": "merge_request",
            "user": {"username": "testuser"},
            "project": {
                "id": 123,
                "name": "test-project",
                "path_with_namespace": "org/test-project",
            },
            "object_attributes": {
                "iid": 456,
                "title": "Test MR",
                "state": "opened",
                "action": "open",
                "source_branch": "feature/test",
                "target_branch": "main",
                "draft": False,
                "last_commit": {"id": "a" * 40},
            },
        }

    def test_parse_open_action_returns_request(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = "open"

        result = parser.parse(base_webhook_payload)

        assert result is not None
        assert result.action == "open"
        assert result.mr_iid == 456
        assert result.project_id == 123

    def test_parse_reopen_action_returns_request(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = "reopen"

        result = parser.parse(base_webhook_payload)

        assert result is not None
        assert result.action == "reopen"

    def test_parse_update_action_returns_request(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = "update"

        result = parser.parse(base_webhook_payload)

        assert result is not None
        assert result.action == "update"

    def test_parse_close_action_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = "close"

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_merge_action_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = "merge"

        result = parser.parse(base_webhook_payload)

        assert result is None

    @pytest.mark.parametrize("action", ["approved", "unapproved", "approval"])
    def test_parse_other_actions_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict, action: str
    ) -> None:
        base_webhook_payload["object_attributes"]["action"] = action

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_draft_mr_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["draft"] = True

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_wip_mr_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["draft"] = False
        base_webhook_payload["object_attributes"]["work_in_progress"] = True

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_bot_author_returns_none(self, base_webhook_payload: dict) -> None:
        parser = GitLabWebhookParser(bot_username="bot-user")
        base_webhook_payload["user"]["username"] = "bot-user"

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_missing_commit_sha_returns_none(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["object_attributes"]["last_commit"] = None

        result = parser.parse(base_webhook_payload)

        assert result is None

    def test_parse_non_mr_payload_returns_none(self, parser: GitLabWebhookParser) -> None:
        payload = {"object_kind": "push", "ref": "refs/heads/main"}

        result = parser.parse(payload)

        assert result is None

    def test_can_handle_valid_mr_payload(
        self, parser: GitLabWebhookParser, base_webhook_payload: dict
    ) -> None:
        assert parser.can_handle(base_webhook_payload) is True

    def test_can_handle_non_mr_payload(self, parser: GitLabWebhookParser) -> None:
        payload = {"object_kind": "push"}

        assert parser.can_handle(payload) is False

    def test_can_handle_missing_object_attributes(self, parser: GitLabWebhookParser) -> None:
        payload = {"object_kind": "merge_request", "project": {"id": 1}}

        assert parser.can_handle(payload) is False


class TestWebhookConstants:
    """Tests for webhook module constants."""

    def test_reviewable_actions_contains_expected_values(self) -> None:
        assert "open" in REVIEWABLE_ACTIONS
        assert "reopen" in REVIEWABLE_ACTIONS
        assert "update" in REVIEWABLE_ACTIONS

    def test_reviewable_actions_does_not_contain_terminal_actions(self) -> None:
        assert "close" not in REVIEWABLE_ACTIONS
        assert "merge" not in REVIEWABLE_ACTIONS

    def test_terminal_actions_contains_close_and_merge(self) -> None:
        assert "close" in TERMINAL_ACTIONS
        assert "merge" in TERMINAL_ACTIONS

    def test_terminal_and_reviewable_are_disjoint(self) -> None:
        assert REVIEWABLE_ACTIONS.isdisjoint(TERMINAL_ACTIONS)
