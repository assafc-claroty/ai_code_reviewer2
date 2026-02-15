"""Tests for GitHub validation client and client facade."""

from unittest.mock import AsyncMock, patch

import jwt
import pytest
import respx
from httpx import Response

from ai_code_reviewer.platforms.github.client import GitHubClient, _parse_owner_repo
from ai_code_reviewer.platforms.github.http_client import GITHUB_API_BASE
from ai_code_reviewer.platforms.github.validation import (
    create_app_jwt,
    validate_github_app,
    validate_github_token,
)


class TestParseOwnerRepo:
    def test_valid_owner_repo(self) -> None:
        owner, repo = _parse_owner_repo("org/my-repo")
        assert owner == "org"
        assert repo == "my-repo"

    def test_valid_owner_repo_with_whitespace(self) -> None:
        owner, repo = _parse_owner_repo("  org/my-repo  ")
        assert owner == "org"
        assert repo == "my-repo"

    def test_no_slash_raises(self) -> None:
        with pytest.raises(ValueError, match="expected 'owner/repo' format"):
            _parse_owner_repo("no-slash")

    def test_empty_string_raises(self) -> None:
        with pytest.raises(ValueError, match="expected 'owner/repo' format"):
            _parse_owner_repo("")

    def test_empty_owner_raises(self) -> None:
        with pytest.raises(ValueError, match="expected 'owner/repo' format"):
            _parse_owner_repo("/repo")

    def test_empty_repo_raises(self) -> None:
        with pytest.raises(ValueError, match="expected 'owner/repo' format"):
            _parse_owner_repo("owner/")


class TestGitHubClientFacade:
    def test_from_project_path_creates_client(self) -> None:
        with patch("ai_code_reviewer.platforms.github.client.GitHubHTTPClient"):
            client = GitHubClient.from_project_path("token", "org/repo")
            assert client._owner == "org"
            assert client._repo == "repo"

    def test_from_project_path_invalid_raises(self) -> None:
        with pytest.raises(ValueError):
            GitHubClient.from_project_path("token", "invalid")

    def test_default_parser_created_when_none(self) -> None:
        with patch("ai_code_reviewer.platforms.github.client.GitHubHTTPClient"):
            client = GitHubClient("token", "org", "repo", parser=None)
            assert client._context_fetcher is not None
            assert client._comment_client is not None

    @pytest.mark.asyncio
    async def test_context_manager_closes_client(self) -> None:
        with patch("ai_code_reviewer.platforms.github.client.GitHubHTTPClient") as mock_http_cls:
            mock_http = AsyncMock()
            mock_http_cls.return_value = mock_http
            async with GitHubClient("token", "org", "repo") as client:
                assert client is not None
            mock_http.close.assert_called_once()


class TestGitHubClientDelegation:
    @pytest.fixture
    def client_with_mocks(self) -> tuple[GitHubClient, AsyncMock, AsyncMock]:
        with patch("ai_code_reviewer.platforms.github.client.GitHubHTTPClient"):
            client = GitHubClient("token", "org", "repo")
            mock_fetcher = AsyncMock()
            mock_comments = AsyncMock()
            client._context_fetcher = mock_fetcher
            client._comment_client = mock_comments
            return client, mock_fetcher, mock_comments

    @pytest.mark.asyncio
    async def test_get_merge_request_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, mock_fetcher, _ = client_with_mocks
        await client.get_merge_request(project_id=1, mr_iid=10)
        mock_fetcher.get_merge_request.assert_called_once_with(1, 10)

    @pytest.mark.asyncio
    async def test_get_merge_request_changes_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, mock_fetcher, _ = client_with_mocks
        await client.get_merge_request_changes(project_id=1, mr_iid=10)
        mock_fetcher.get_merge_request_changes.assert_called_once_with(1, 10)

    @pytest.mark.asyncio
    async def test_get_file_content_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, mock_fetcher, _ = client_with_mocks
        await client.get_file_content(project_id=1, file_path="a.py", ref="main")
        mock_fetcher.get_file_content.assert_called_once_with(1, "a.py", "main")

    @pytest.mark.asyncio
    async def test_get_repository_tree_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, mock_fetcher, _ = client_with_mocks
        await client.get_repository_tree(project_id=1, ref="main", path="src", recursive=True)
        mock_fetcher.get_repository_tree.assert_called_once_with(1, "main", "src", True)

    @pytest.mark.asyncio
    async def test_create_mr_note_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, _, mock_comments = client_with_mocks
        await client.create_mr_note(project_id=1, mr_iid=10, body="comment")
        mock_comments.create_issue_comment.assert_called_once_with(pr_number=10, body="comment")

    @pytest.mark.asyncio
    async def test_list_mr_discussions_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, _, mock_comments = client_with_mocks
        await client.list_mr_discussions(project_id=1, mr_iid=10)
        mock_comments.list_review_comments.assert_called_once_with(10)

    @pytest.mark.asyncio
    async def test_list_mr_notes_delegates(
        self, client_with_mocks: tuple[GitHubClient, AsyncMock, AsyncMock]
    ) -> None:
        client, _, mock_comments = client_with_mocks
        await client.list_mr_notes(project_id=1, mr_iid=10)
        mock_comments.list_issue_comments.assert_called_once_with(10)


class TestCreateAppJwt:
    def test_jwt_returns_string_with_three_parts(self) -> None:
        with patch(
            "ai_code_reviewer.platforms.github.validation.jwt.encode",
            return_value="header.payload.signature",
        ) as mock_encode:
            token = create_app_jwt("12345", "pem-key")
            assert token == "header.payload.signature"
            mock_encode.assert_called_once()
            call_args = mock_encode.call_args
            payload = call_args[0][0]
            assert payload["iss"] == "12345"
            assert "iat" in payload
            assert "exp" in payload
            assert call_args[0][1] == "pem-key"
            assert call_args[1]["algorithm"] == "RS256"

    def test_jwt_creation_with_invalid_key_raises(self) -> None:
        with pytest.raises(jwt.exceptions.InvalidKeyError):
            create_app_jwt("123", "not-a-valid-key")


@pytest.mark.asyncio
class TestValidateGitHubToken:
    async def test_valid_token_returns_success(self) -> None:
        with respx.mock:
            respx.get(f"{GITHUB_API_BASE}/user").mock(
                return_value=Response(200, json={"login": "testuser"})
            )
            ok, msg = await validate_github_token("valid-token")
        assert ok is True
        assert "valid" in msg.lower()

    async def test_401_returns_failure(self) -> None:
        with respx.mock:
            respx.get(f"{GITHUB_API_BASE}/user").mock(return_value=Response(401))
            ok, msg = await validate_github_token("bad-token")
        assert ok is False
        assert "401" in msg

    async def test_other_status_returns_failure(self) -> None:
        with respx.mock:
            respx.get(f"{GITHUB_API_BASE}/user").mock(return_value=Response(403))
            ok, msg = await validate_github_token("token")
        assert ok is False
        assert "403" in msg

    async def test_rate_limit_429_returns_failure(self) -> None:
        with respx.mock:
            respx.get(f"{GITHUB_API_BASE}/user").mock(return_value=Response(429))
            ok, msg = await validate_github_token("token")
        assert ok is False
        assert "429" in msg


@pytest.mark.asyncio
class TestValidateGitHubApp:
    async def test_valid_app_returns_success(self) -> None:
        with respx.mock:
            respx.get(f"{GITHUB_API_BASE}/app").mock(
                return_value=Response(200, json={"id": 1, "slug": "test-app"})
            )
            with patch(
                "ai_code_reviewer.platforms.github.validation.create_app_jwt",
                return_value="mock-jwt-token",
            ):
                ok, msg = await validate_github_app("12345", "any-pem")
        assert ok is True
        assert "valid" in msg.lower() or "OK" in msg

    async def test_invalid_private_key_returns_failure(self) -> None:
        ok, msg = await validate_github_app("12345", "invalid-pem")
        assert ok is False
        assert "JWT" in msg or "failed" in msg.lower()

    async def test_401_from_api_returns_failure(self) -> None:
        with (
            patch(
                "ai_code_reviewer.platforms.github.validation.create_app_jwt",
                return_value="mock-jwt-token",
            ),
            respx.mock,
        ):
            respx.get(f"{GITHUB_API_BASE}/app").mock(return_value=Response(401))
            ok, msg = await validate_github_app("12345", "any-pem")
        assert ok is False
        assert "401" in msg
