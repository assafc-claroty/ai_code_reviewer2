"""Tests for GitLab HTTP client."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError, GitLabRateLimitError
from ai_code_reviewer.platforms.gitlab.http_client import GitLabHTTPClient


class TestGitLabHTTPClient:
    @pytest.fixture
    def mock_httpx_client(self) -> AsyncMock:
        client = AsyncMock(spec=httpx.AsyncClient)
        return client

    @pytest.fixture
    def http_client(self, mock_httpx_client) -> GitLabHTTPClient:
        with patch("ai_code_reviewer.platforms.gitlab.http_client.httpx.AsyncClient") as mock_class:
            mock_class.return_value = mock_httpx_client
            client = GitLabHTTPClient(
                base_url="https://gitlab.example.com",
                token="test-token",
            )
            return client

    @pytest.mark.asyncio
    async def test_init_creates_client_with_correct_headers(self) -> None:
        with patch("ai_code_reviewer.platforms.gitlab.http_client.httpx.AsyncClient") as mock_class:
            GitLabHTTPClient(
                base_url="https://gitlab.example.com",
                token="test-token",
                timeout=30.0,
            )

            mock_class.assert_called_once()
            call_kwargs = mock_class.call_args.kwargs
            assert call_kwargs["base_url"] == "https://gitlab.example.com/api/v4"
            assert call_kwargs["headers"]["PRIVATE-TOKEN"] == "test-token"
            assert call_kwargs["headers"]["Accept"] == "application/json"
            assert call_kwargs["timeout"] == 30.0

    @pytest.mark.asyncio
    async def test_init_strips_trailing_slash_from_base_url(self) -> None:
        with patch("ai_code_reviewer.platforms.gitlab.http_client.httpx.AsyncClient") as mock_class:
            GitLabHTTPClient(
                base_url="https://gitlab.example.com/",
                token="test-token",
            )

            call_kwargs = mock_class.call_args.kwargs
            assert call_kwargs["base_url"] == "https://gitlab.example.com/api/v4"

    @pytest.mark.asyncio
    async def test_request_json_success(self, http_client, mock_httpx_client) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": "test"}
        mock_httpx_client.request.return_value = mock_response

        result = await http_client.request_json("GET", "/test")

        assert result == {"data": "test"}
        mock_httpx_client.request.assert_called_once_with("GET", "/test")

    @pytest.mark.asyncio
    async def test_request_json_with_204_returns_none(self, http_client, mock_httpx_client) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 204
        mock_httpx_client.request.return_value = mock_response

        result = await http_client.request_json("DELETE", "/test")

        assert result is None

    @pytest.mark.asyncio
    async def test_request_json_raises_rate_limit_error_on_429(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {"Retry-After": "60"}
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabRateLimitError) as exc_info:
            await http_client.request_json("GET", "/test")

        assert exc_info.value.retry_after == 60

    @pytest.mark.asyncio
    async def test_request_json_raises_rate_limit_error_without_retry_after(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabRateLimitError) as exc_info:
            await http_client.request_json("GET", "/test")

        assert exc_info.value.retry_after is None

    @pytest.mark.asyncio
    async def test_request_json_raises_api_error_on_400(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Bad request"
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabAPIError) as exc_info:
            await http_client.request_json("GET", "/test")

        assert exc_info.value.status_code == 400
        assert exc_info.value.response_body == "Bad request"

    @pytest.mark.asyncio
    async def test_request_json_raises_api_error_on_500(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal server error"
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabAPIError) as exc_info:
            await http_client.request_json("GET", "/test")

        assert exc_info.value.status_code == 500

    @pytest.mark.asyncio
    async def test_request_json_with_params_and_json(self, http_client, mock_httpx_client) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"result": "ok"}
        mock_httpx_client.request.return_value = mock_response

        result = await http_client.request_json(
            "POST",
            "/test",
            params={"key": "value"},
            json={"data": "test"},
        )

        assert result == {"result": "ok"}
        mock_httpx_client.request.assert_called_once()
        call_kwargs = mock_httpx_client.request.call_args.kwargs
        assert call_kwargs["params"] == {"key": "value"}
        assert call_kwargs["json"] == {"data": "test"}

    @pytest.mark.asyncio
    async def test_request_text_success(self, http_client, mock_httpx_client) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "test content"
        mock_httpx_client.request.return_value = mock_response

        result = await http_client.request_text("GET", "/test")

        assert result == "test content"

    @pytest.mark.asyncio
    async def test_request_text_raises_api_error_on_failure(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = "Not found"
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabAPIError):
            await http_client.request_text("GET", "/test")

    @pytest.mark.asyncio
    async def test_close_calls_client_aclose(self, http_client, mock_httpx_client) -> None:
        await http_client.close()

        mock_httpx_client.aclose.assert_called_once()

    @pytest.mark.asyncio
    async def test_context_manager_closes_client(self, mock_httpx_client) -> None:
        with patch("ai_code_reviewer.platforms.gitlab.http_client.httpx.AsyncClient") as mock_class:
            mock_class.return_value = mock_httpx_client

            async with GitLabHTTPClient("https://gitlab.example.com", "token") as client:
                assert client is not None

            mock_httpx_client.aclose.assert_called_once()

    @pytest.mark.asyncio
    async def test_retry_logic_retries_on_rate_limit(self, http_client, mock_httpx_client) -> None:
        mock_response_429 = MagicMock()
        mock_response_429.status_code = 429
        mock_response_429.headers = {"Retry-After": "1"}

        mock_response_200 = MagicMock()
        mock_response_200.status_code = 200
        mock_response_200.json.return_value = {"success": True}

        mock_httpx_client.request.side_effect = [
            mock_response_429,
            mock_response_200,
        ]

        result = await http_client.request_json("GET", "/test")

        assert result == {"success": True}
        assert mock_httpx_client.request.call_count == 2

    @pytest.mark.asyncio
    async def test_retry_logic_gives_up_after_max_attempts(
        self, http_client, mock_httpx_client
    ) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(GitLabRateLimitError):
            await http_client.request_json("GET", "/test")

        assert mock_httpx_client.request.call_count == 5
