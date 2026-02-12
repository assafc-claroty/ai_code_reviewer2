"""Tests for GitHub validation client."""

from unittest.mock import patch

import jwt
import pytest
import respx
from httpx import Response

from ai_code_reviewer.platforms.github.client import (
    GITHUB_API_BASE,
    create_app_jwt,
    validate_github_app,
    validate_github_token,
)


class TestCreateAppJwt:
    def test_jwt_returns_string_with_three_parts(self) -> None:
        with patch(
            "ai_code_reviewer.platforms.github.client.jwt.encode",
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
                "ai_code_reviewer.platforms.github.client.create_app_jwt",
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
                "ai_code_reviewer.platforms.github.client.create_app_jwt",
                return_value="mock-jwt-token",
            ),
            respx.mock,
        ):
            respx.get(f"{GITHUB_API_BASE}/app").mock(return_value=Response(401))
            ok, msg = await validate_github_app("12345", "any-pem")
        assert ok is False
        assert "401" in msg
