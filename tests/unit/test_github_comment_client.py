"""Tests for GitHub comment client."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.platforms.github.comment_client import GitHubCommentClient
from ai_code_reviewer.schemas.mr import Author, Discussion, Note

DT_NOW = datetime.now(tz=UTC)


class TestGitHubCommentClient:
    @pytest.fixture
    def mock_http(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def mock_parser(self) -> MagicMock:
        return MagicMock()

    @pytest.fixture
    def client(self, mock_http: AsyncMock, mock_parser: MagicMock) -> GitHubCommentClient:
        return GitHubCommentClient(
            http_client=mock_http,
            parser=mock_parser,
            owner="org",
            repo="repo",
        )


class TestCreateIssueComment(TestGitHubCommentClient):
    @pytest.mark.asyncio
    async def test_posts_to_correct_endpoint(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = {"id": 1, "body": "Hi"}
        expected_note = Note(
            id=1,
            body="Hi",
            author=Author(id=1, username="bot", name="Bot"),
            created_at=DT_NOW,
            system=False,
            noteable_type="MergeRequest",
        )
        mock_parser.parse_comment.return_value = expected_note

        result = await client.create_issue_comment(pr_number=5, body="Hi")

        mock_http.request_json.assert_called_once_with(
            "POST",
            "/repos/org/repo/issues/5/comments",
            json={"body": "Hi"},
        )
        mock_parser.parse_comment.assert_called_once_with({"id": 1, "body": "Hi"})
        assert result == expected_note


class TestCreateReviewComment(TestGitHubCommentClient):
    @pytest.mark.asyncio
    async def test_posts_review_comment_with_all_fields(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = {"id": 2, "body": "Fix"}
        expected_discussion = Discussion(
            id="2",
            notes=[
                Note(
                    id=2,
                    body="Fix",
                    author=Author(id=1, username="bot", name="Bot"),
                    created_at=DT_NOW,
                    system=False,
                    noteable_type="MergeRequest",
                )
            ],
        )
        mock_parser.parse_review_thread.return_value = expected_discussion

        result = await client.create_review_comment(
            pr_number=10,
            body="Fix",
            commit_id="abc123",
            path="src/main.py",
            line=42,
            side="RIGHT",
        )

        mock_http.request_json.assert_called_once_with(
            "POST",
            "/repos/org/repo/pulls/10/comments",
            json={
                "body": "Fix",
                "commit_id": "abc123",
                "path": "src/main.py",
                "line": 42,
                "side": "RIGHT",
            },
        )
        mock_parser.parse_review_thread.assert_called_once()
        assert result == expected_discussion


class TestListIssueComments(TestGitHubCommentClient):
    @pytest.mark.asyncio
    async def test_returns_parsed_notes(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = [
            {"id": 1, "body": "a"},
            {"id": 2, "body": "b"},
        ]
        note = Note(
            id=1,
            body="a",
            author=Author(id=1, username="u", name="U"),
            created_at=DT_NOW,
            system=False,
            noteable_type="MergeRequest",
        )
        mock_parser.parse_comment.return_value = note

        result = await client.list_issue_comments(pr_number=5)

        mock_http.request_json.assert_called_once_with(
            "GET",
            "/repos/org/repo/issues/5/comments",
            params={"per_page": 100},
        )
        assert len(result) == 2
        assert mock_parser.parse_comment.call_count == 2

    @pytest.mark.asyncio
    async def test_non_list_response_returns_empty(
        self, client: GitHubCommentClient, mock_http: AsyncMock
    ) -> None:
        mock_http.request_json.return_value = {"error": "not a list"}

        result = await client.list_issue_comments(pr_number=5)

        assert result == []

    @pytest.mark.asyncio
    async def test_filters_non_dict_items(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = [
            {"id": 1, "body": "valid"},
            "not a dict",
            42,
        ]
        note = Note(
            id=1,
            body="valid",
            author=Author(id=1, username="u", name="U"),
            created_at=DT_NOW,
            system=False,
            noteable_type="MergeRequest",
        )
        mock_parser.parse_comment.return_value = note

        result = await client.list_issue_comments(pr_number=5)

        assert len(result) == 1
        mock_parser.parse_comment.assert_called_once()


class TestListReviewComments(TestGitHubCommentClient):
    @pytest.mark.asyncio
    async def test_returns_parsed_discussions(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = [{"id": 10, "body": "thread"}]
        discussion = Discussion(
            id="10",
            notes=[
                Note(
                    id=10,
                    body="thread",
                    author=Author(id=1, username="u", name="U"),
                    created_at=DT_NOW,
                    system=False,
                    noteable_type="MergeRequest",
                )
            ],
        )
        mock_parser.parse_review_thread.return_value = discussion

        result = await client.list_review_comments(pr_number=7)

        mock_http.request_json.assert_called_once_with(
            "GET",
            "/repos/org/repo/pulls/7/comments",
            params={"per_page": 100},
        )
        assert len(result) == 1
        mock_parser.parse_review_thread.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_list_response_returns_empty(
        self, client: GitHubCommentClient, mock_http: AsyncMock
    ) -> None:
        mock_http.request_json.return_value = "not a list"

        result = await client.list_review_comments(pr_number=7)

        assert result == []

    @pytest.mark.asyncio
    async def test_filters_non_dict_items(
        self, client: GitHubCommentClient, mock_http: AsyncMock, mock_parser: MagicMock
    ) -> None:
        mock_http.request_json.return_value = [
            {"id": 10, "body": "valid"},
            None,
        ]
        discussion = Discussion(
            id="10",
            notes=[
                Note(
                    id=10,
                    body="valid",
                    author=Author(id=1, username="u", name="U"),
                    created_at=DT_NOW,
                    system=False,
                    noteable_type="MergeRequest",
                )
            ],
        )
        mock_parser.parse_review_thread.return_value = discussion

        result = await client.list_review_comments(pr_number=7)

        assert len(result) == 1
