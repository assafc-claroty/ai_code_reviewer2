"""Tests for GitLab response parsers."""

import pytest

from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError
from ai_code_reviewer.platforms.gitlab.parsers import GitLabResponseParser
from ai_code_reviewer.schemas.mr import Discussion, MergeRequest, Note


@pytest.fixture
def parser() -> GitLabResponseParser:
    return GitLabResponseParser()


@pytest.fixture
def valid_mr_data() -> dict:
    return {
        "id": 12345,
        "iid": 123,
        "project_id": 456,
        "title": "Add feature X",
        "description": "This adds feature X",
        "state": "opened",
        "source_branch": "feature/x",
        "target_branch": "main",
        "author": {
            "id": 789,
            "username": "testuser",
            "name": "Test User",
            "email": "test@example.com",
        },
        "created_at": "2024-01-15T12:30:45Z",
        "updated_at": "2024-01-15T14:20:30Z",
        "web_url": "https://gitlab.com/org/repo/-/merge_requests/123",
        "sha": "a" * 40,
        "diff_refs": {
            "base_sha": "b" * 40,
            "head_sha": "a" * 40,
            "start_sha": "c" * 40,
        },
        "labels": ["enhancement", "priority:high"],
        "draft": False,
    }


class TestGitLabResponseParser:
    def test_parse_merge_request_returns_merge_request(
        self, parser: GitLabResponseParser, valid_mr_data: dict
    ) -> None:
        result = parser.parse_merge_request(valid_mr_data)
        assert isinstance(result, MergeRequest)
        assert result.id == 12345
        assert result.iid == 123
        assert result.project_id == 456
        assert result.title == "Add feature X"
        assert result.description == "This adds feature X"
        assert result.state == "opened"
        assert result.source_branch == "feature/x"
        assert result.target_branch == "main"
        assert result.author.username == "testuser"
        assert result.sha == "a" * 40
        assert result.labels == ["enhancement", "priority:high"]
        assert result.draft is False

    def test_parse_merge_request_with_wip_sets_draft(
        self, parser: GitLabResponseParser, valid_mr_data: dict
    ) -> None:
        valid_mr_data["work_in_progress"] = True
        result = parser.parse_merge_request(valid_mr_data)
        assert result.draft is True

    def test_parse_merge_request_missing_fields_raises(self, parser: GitLabResponseParser) -> None:
        data = {"id": 123, "title": "Test"}
        with pytest.raises(GitLabAPIError, match="missing fields"):
            parser.parse_merge_request(data)

    def test_parse_merge_request_invalid_author_raises(
        self, parser: GitLabResponseParser, valid_mr_data: dict
    ) -> None:
        valid_mr_data["author"] = "not a dict"
        with pytest.raises(GitLabAPIError, match="author is not a dict"):
            parser.parse_merge_request(valid_mr_data)

    def test_parse_merge_request_with_invalid_diff_refs_raises(
        self, parser: GitLabResponseParser, valid_mr_data: dict
    ) -> None:
        valid_mr_data["diff_refs"] = {"base_sha": "abc"}
        with pytest.raises(GitLabAPIError, match="Invalid diff_refs"):
            parser.parse_merge_request(valid_mr_data)

    def test_parse_merge_request_without_diff_refs(
        self, parser: GitLabResponseParser, valid_mr_data: dict
    ) -> None:
        del valid_mr_data["diff_refs"]
        result = parser.parse_merge_request(valid_mr_data)
        assert result.diff_refs is None

    def test_parse_note_returns_note(self, parser: GitLabResponseParser) -> None:
        data = {
            "id": 1,
            "body": "Test comment",
            "author": {
                "id": 2,
                "username": "reviewer",
                "name": "Reviewer",
                "email": "reviewer@example.com",
            },
            "created_at": "2024-01-15T12:00:00Z",
            "system": False,
            "noteable_type": "MergeRequest",
        }
        result = parser.parse_note(data)
        assert isinstance(result, Note)
        assert result.id == 1
        assert result.body == "Test comment"
        assert result.author.username == "reviewer"
        assert result.system is False

    def test_parse_discussion_returns_discussion(self, parser: GitLabResponseParser) -> None:
        data = {
            "id": "abc123",
            "notes": [
                {
                    "id": 1,
                    "body": "Comment 1",
                    "author": {
                        "id": 2,
                        "username": "user1",
                        "name": "User 1",
                    },
                    "created_at": "2024-01-15T12:00:00Z",
                },
                {
                    "id": 2,
                    "body": "Comment 2",
                    "author": {
                        "id": 3,
                        "username": "user2",
                        "name": "User 2",
                    },
                    "created_at": "2024-01-15T12:01:00Z",
                },
            ],
        }
        result = parser.parse_discussion(data)
        assert isinstance(result, Discussion)
        assert result.id == "abc123"
        assert len(result.notes) == 2
        assert result.notes[0].body == "Comment 1"
        assert result.notes[1].body == "Comment 2"
