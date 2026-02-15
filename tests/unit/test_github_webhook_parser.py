"""Tests for GitHub webhook parsing."""

import hashlib
import hmac

import pytest

from ai_code_reviewer.platforms.github.webhook import (
    REVIEWABLE_ACTIONS,
    TERMINAL_ACTIONS,
    GitHubWebhookParser,
    create_webhook_parser,
)


class TestGitHubWebhookParser:
    @pytest.fixture
    def parser(self) -> GitHubWebhookParser:
        return GitHubWebhookParser()

    @pytest.fixture
    def base_webhook_payload(self) -> dict:
        return {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "title": "Test PR",
                "draft": False,
                "user": {"login": "testuser"},
                "head": {"sha": "a" * 40, "ref": "feature/test"},
                "base": {"ref": "main"},
            },
            "repository": {
                "id": 100,
                "full_name": "org/repo",
                "name": "repo",
            },
        }

    def test_parse_opened_returns_request(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["action"] = "opened"
        result = parser.parse(base_webhook_payload)
        assert result is not None
        assert result.platform == "github"
        assert result.action == "opened"
        assert result.mr_iid == 42
        assert result.project_id == 100
        assert result.project_path == "org/repo"
        assert result.sha == "a" * 40
        assert result.author_username == "testuser"

    def test_parse_synchronize_returns_request(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["action"] = "synchronize"
        result = parser.parse(base_webhook_payload)
        assert result is not None
        assert result.action == "synchronize"

    def test_parse_reopened_returns_request(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["action"] = "reopened"
        result = parser.parse(base_webhook_payload)
        assert result is not None
        assert result.action == "reopened"

    def test_parse_closed_returns_none(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["action"] = "closed"
        result = parser.parse(base_webhook_payload)
        assert result is None

    @pytest.mark.parametrize("action", ["labeled", "assigned"])
    def test_parse_non_reviewable_returns_none(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict, action: str
    ) -> None:
        base_webhook_payload["action"] = action
        result = parser.parse(base_webhook_payload)
        assert result is None

    def test_parse_draft_pr_returns_none(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["pull_request"]["draft"] = True
        result = parser.parse(base_webhook_payload)
        assert result is None

    def test_parse_bot_author_returns_none(self, base_webhook_payload: dict) -> None:
        parser = GitHubWebhookParser(bot_username="bot-user")
        base_webhook_payload["pull_request"]["user"] = {"login": "bot-user"}
        result = parser.parse(base_webhook_payload)
        assert result is None

    def test_parse_missing_sha_returns_none(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        base_webhook_payload["pull_request"]["head"] = {}
        result = parser.parse(base_webhook_payload)
        assert result is None

    def test_parse_non_pr_payload_returns_none(self, parser: GitHubWebhookParser) -> None:
        result = parser.parse({"action": "push", "ref": "refs/heads/main"})
        assert result is None

    def test_can_handle_valid_pr_payload(
        self, parser: GitHubWebhookParser, base_webhook_payload: dict
    ) -> None:
        assert parser.can_handle(base_webhook_payload) is True

    def test_can_handle_missing_pull_request(self, parser: GitHubWebhookParser) -> None:
        assert parser.can_handle({"action": "opened"}) is False

    def test_can_handle_missing_action(self, parser: GitHubWebhookParser) -> None:
        assert parser.can_handle({"pull_request": {}}) is False

    def test_verify_signature_valid(self, parser: GitHubWebhookParser) -> None:
        secret = "my-secret"
        payload = b'{"action":"opened"}'
        sig = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        assert parser.verify_signature(payload, sig, secret) is True

    def test_verify_signature_invalid(self, parser: GitHubWebhookParser) -> None:
        payload = b'{"action":"opened"}'
        assert parser.verify_signature(payload, "sha256=wrong", "secret") is False

    def test_verify_signature_wrong_prefix(self, parser: GitHubWebhookParser) -> None:
        payload = b"body"
        assert parser.verify_signature(payload, "invalid", "secret") is False

    def test_verify_signature_tampered_body(self, parser: GitHubWebhookParser) -> None:
        secret = "my-secret"
        payload = b'{"action":"opened"}'
        sig = "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        assert parser.verify_signature(b'{"action":"closed"}', sig, secret) is False


class TestWebhookConstants:
    def test_reviewable_actions_contains_expected(self) -> None:
        assert "opened" in REVIEWABLE_ACTIONS
        assert "synchronize" in REVIEWABLE_ACTIONS
        assert "reopened" in REVIEWABLE_ACTIONS

    def test_terminal_actions_contains_closed(self) -> None:
        assert "closed" in TERMINAL_ACTIONS

    def test_terminal_and_reviewable_disjoint(self) -> None:
        assert REVIEWABLE_ACTIONS.isdisjoint(TERMINAL_ACTIONS)


class TestGitHubWebhookInvalidPayload:
    @pytest.fixture
    def parser(self) -> GitHubWebhookParser:
        return GitHubWebhookParser()

    def test_parse_pr_not_dict_returns_none(self, parser: GitHubWebhookParser) -> None:
        payload = {
            "action": "opened",
            "pull_request": "not-a-dict",
            "repository": {"id": 1, "full_name": "org/repo"},
        }
        assert parser.parse(payload) is None

    def test_parse_repo_not_dict_returns_none(self, parser: GitHubWebhookParser) -> None:
        payload = {
            "action": "opened",
            "pull_request": {
                "number": 1,
                "draft": False,
                "user": {"login": "u"},
                "head": {"sha": "a" * 40, "ref": "f"},
                "base": {"ref": "main"},
            },
            "repository": "not-a-dict",
        }
        assert parser.parse(payload) is None

    def test_parse_missing_number_returns_none(self, parser: GitHubWebhookParser) -> None:
        payload = {
            "action": "opened",
            "pull_request": {
                "draft": False,
                "user": {"login": "u"},
                "head": {"sha": "a" * 40, "ref": "f"},
                "base": {"ref": "main"},
            },
            "repository": {"id": 1, "full_name": "org/repo"},
        }
        assert parser.parse(payload) is None

    def test_parse_user_not_dict_still_works(self, parser: GitHubWebhookParser) -> None:
        payload = {
            "action": "opened",
            "pull_request": {
                "number": 42,
                "draft": False,
                "user": "not-a-dict",
                "head": {"sha": "a" * 40, "ref": "feature"},
                "base": {"ref": "main"},
            },
            "repository": {"id": 100, "full_name": "org/repo"},
        }
        result = parser.parse(payload)
        assert result is not None
        assert result.author_username == ""


class TestCreateWebhookParser:
    def test_returns_parser_instance(self) -> None:
        parser = create_webhook_parser()
        assert isinstance(parser, GitHubWebhookParser)

    def test_with_bot_username(self) -> None:
        parser = create_webhook_parser(bot_username="my-bot")
        assert isinstance(parser, GitHubWebhookParser)
        assert parser._bot_username == "my-bot"
