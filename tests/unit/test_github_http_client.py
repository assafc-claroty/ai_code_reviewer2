"""Tests for GitHub HTTP client."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from ai_code_reviewer.platforms.github.exceptions import GitHubAPIError, GitHubRateLimitError
from ai_code_reviewer.platforms.github.http_client import (
    GITHUB_API_BASE,
    GitHubHTTPClient,
)


class TestGitHubHTTPClient:
    @pytest.fixture
    def mock_httpx_client(self) -> AsyncMock:
        return AsyncMock(spec=httpx.AsyncClient)

    @pytest.fixture
    def http_client(self, mock_httpx_client: AsyncMock) -> GitHubHTTPClient:
        with patch("ai_code_reviewer.platforms.github.http_client.httpx.AsyncClient") as mock_class:
            mock_class.return_value = mock_httpx_client
            return GitHubHTTPClient(token="test-token")

    @pytest.mark.asyncio
    async def test_init_creates_client_with_correct_headers(self) -> None:
        with patch("ai_code_reviewer.platforms.github.http_client.httpx.AsyncClient") as mock_class:
            GitHubHTTPClient(token="test-token", timeout=30.0)
            mock_class.assert_called_once()
            call_kwargs = mock_class.call_args.kwargs
            assert call_kwargs["base_url"] == GITHUB_API_BASE
            assert "Authorization" in call_kwargs["headers"]
            assert "Bearer test-token" in call_kwargs["headers"]["Authorization"]
            assert "application/vnd.github+json" in call_kwargs["headers"]["Accept"]
            assert call_kwargs["timeout"] == 30.0

    @pytest.mark.asyncio
    async def test_request_json_success(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": "test"}
        mock_httpx_client.request.return_value = mock_response

        result = await http_client.request_json("GET", "/test")
        assert result == {"data": "test"}

    @pytest.mark.asyncio
    async def test_request_json_204_returns_none(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 204
        mock_httpx_client.request.return_value = mock_response
        result = await http_client.request_json("DELETE", "/test")
        assert result is None

    @pytest.mark.asyncio
    async def test_request_json_429_raises_rate_limit(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {"Retry-After": "60"}
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitHubRateLimitError) as exc_info:
            await http_client.request_json("GET", "/test")
        assert exc_info.value.retry_after == 60

    @pytest.mark.asyncio
    async def test_request_json_429_without_retry_after(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitHubRateLimitError) as exc_info:
            await http_client.request_json("GET", "/test")
        assert exc_info.value.retry_after is None

    @pytest.mark.asyncio
    async def test_request_json_400_raises_api_error(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Bad request"
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitHubAPIError) as exc_info:
            await http_client.request_json("GET", "/test")
        assert exc_info.value.status_code == 400
        assert exc_info.value.response_body == "Bad request"

    @pytest.mark.asyncio
    async def test_request_text_success(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "raw content"
        mock_httpx_client.request.return_value = mock_response
        result = await http_client.request_text("GET", "/test")
        assert result == "raw content"

    @pytest.mark.asyncio
    async def test_close_calls_aclose(
        self, http_client: GitHubHTTPClient, mock_httpx_client: AsyncMock
    ) -> None:
        await http_client.close()
        mock_httpx_client.aclose.assert_called_once()

    @pytest.mark.asyncio
    async def test_context_manager_closes_client(self, mock_httpx_client: AsyncMock) -> None:
        with patch("ai_code_reviewer.platforms.github.http_client.httpx.AsyncClient") as mock_class:
            mock_class.return_value = mock_httpx_client
            async with GitHubHTTPClient("token") as client:
                assert client is not None
            mock_httpx_client.aclose.assert_called_once()
