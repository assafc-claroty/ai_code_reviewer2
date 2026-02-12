"""Minimal GitHub API client for startup validation."""

import logging
import time

import httpx
import jwt  # type: ignore[import-not-found]

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

JWT_CLOCK_SKEW_SECONDS = 60
JWT_EXPIRY_SECONDS = 600


def _handle_github_api_response(response: httpx.Response, success_message: str) -> tuple[bool, str]:
    if response.status_code == 200:
        return True, success_message
    if response.status_code == 401:
        return False, "401 Unauthorized"
    return False, f"{response.status_code}"


def create_app_jwt(app_id: str, private_key_pem: str) -> str:
    now = int(time.time())
    payload = {
        "iat": now - JWT_CLOCK_SKEW_SECONDS,
        "exp": now + JWT_EXPIRY_SECONDS,
        "iss": app_id,
    }
    token: str = jwt.encode(
        payload,
        private_key_pem,
        algorithm="RS256",
    )
    return token


async def validate_github_token(token: str, timeout_seconds: float = 10.0) -> tuple[bool, str]:
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/user",
            headers={
                **GITHUB_API_HEADERS,
                "Authorization": f"Bearer {token}",
            },
        )
        return _handle_github_api_response(response, "GITHUB_TOKEN valid (read: OK)")


async def validate_github_app(
    app_id: str, private_key_pem: str, timeout_seconds: float = 10.0
) -> tuple[bool, str]:
    try:
        token = create_app_jwt(app_id, private_key_pem)
    except (ValueError, TypeError) as e:
        logger.error("JWT creation failed: invalid key format app_id=%s, error=%s", app_id, str(e))
        return False, f"JWT creation failed: {e}"
    except Exception as e:  # pylint: disable=broad-except
        logger.error(
            "JWT creation failed: unexpected error app_id=%s, error=%s",
            app_id,
            str(e),
            exc_info=True,
        )
        return False, f"JWT creation failed (unexpected): {e}"
    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/app",
            headers={
                **GITHUB_API_HEADERS,
                "Authorization": f"Bearer {token}",
            },
        )
        return _handle_github_api_response(response, "GitHub App credentials valid (read: OK)")
