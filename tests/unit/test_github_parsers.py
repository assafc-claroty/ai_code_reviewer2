"""Tests for GitHub response parsers."""

import pytest

from ai_code_reviewer.platforms.github.exceptions import GitHubAPIError
from ai_code_reviewer.platforms.github.parsers import GitHubResponseParser, create_parser


class TestGitHubResponseParser:
    @pytest.fixture
    def parser(self) -> GitHubResponseParser:
        return GitHubResponseParser()

    @pytest.fixture
    def pr_payload(self) -> dict:
        return {
            "id": 1,
            "number": 10,
            "title": "Fix bug",
            "state": "open",
            "body": "Description",
            "user": {"id": 100, "login": "dev", "name": "Developer"},
            "base": {"ref": "main", "sha": "base" * 10},
            "head": {"ref": "feature", "sha": "head" * 10},
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-02T00:00:00Z",
            "html_url": "https://github.com/org/repo/pull/10",
            "draft": False,
            "labels": [],
        }

    def test_parse_pull_request_returns_merge_request(
        self, parser: GitHubResponseParser, pr_payload: dict
    ) -> None:
        mr = parser.parse_pull_request(pr_payload, project_id=42)
        assert mr.id == 1
        assert mr.iid == 10
        assert mr.project_id == 42
        assert mr.title == "Fix bug"
        assert mr.state == "open"
        assert mr.author.username == "dev"
        assert mr.sha == "head" * 10
        assert mr.diff_refs is not None
        assert mr.diff_refs.base_sha == "base" * 10
        assert mr.diff_refs.head_sha == "head" * 10

    def test_parse_pull_request_missing_fields_raises(self, parser: GitHubResponseParser) -> None:
        with pytest.raises(GitHubAPIError) as exc_info:
            parser.parse_pull_request({"id": 1}, project_id=1)
        assert "missing fields" in str(exc_info.value).lower()

    @pytest.fixture
    def comment_payload(self) -> dict:
        return {
            "id": 200,
            "body": "LGTM",
            "user": {"id": 1, "login": "reviewer", "name": "Reviewer"},
            "created_at": "2024-01-01T12:00:00Z",
        }

    def test_parse_comment_returns_note(
        self, parser: GitHubResponseParser, comment_payload: dict
    ) -> None:
        note = parser.parse_comment(comment_payload)
        assert note.id == 200
        assert note.body == "LGTM"
        assert note.author.username == "reviewer"

    def test_parse_comment_missing_fields_raises(self, parser: GitHubResponseParser) -> None:
        with pytest.raises(GitHubAPIError):
            parser.parse_comment({"id": 1})

    def test_parse_review_thread_returns_discussion(
        self, parser: GitHubResponseParser, comment_payload: dict
    ) -> None:
        discussion = parser.parse_review_thread(comment_payload)
        assert discussion.id == "200"
        assert len(discussion.notes) == 1
        assert discussion.notes[0].body == "LGTM"

    def test_parse_pull_request_user_not_dict_raises(
        self, parser: GitHubResponseParser, pr_payload: dict
    ) -> None:
        pr_payload["user"] = "not-a-dict"
        with pytest.raises(GitHubAPIError, match="user is not a dict"):
            parser.parse_pull_request(pr_payload, project_id=1)

    def test_parse_comment_user_not_dict_raises(
        self, parser: GitHubResponseParser, comment_payload: dict
    ) -> None:
        comment_payload["user"] = 42
        with pytest.raises(GitHubAPIError, match="user is not a dict"):
            parser.parse_comment(comment_payload)


class TestCreateParser:
    def test_returns_parser_instance(self) -> None:
        parser = create_parser()
        assert isinstance(parser, GitHubResponseParser)
