"""Low-level HTTP client for GitHub API."""

# pylint: disable=missing-function-docstring

from typing import Any

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ai_code_reviewer.platforms.github.exceptions import GitHubAPIError, GitHubRateLimitError

logger = structlog.get_logger(__name__)

GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


class GitHubHTTPClient:
    """Low-level HTTP client for GitHub API with retry and rate limiting."""

    def __init__(
        self,
        token: str,
        base_url: str = GITHUB_API_BASE,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers={
                **GITHUB_API_HEADERS,
                "Authorization": f"Bearer {token}",
            },
            timeout=timeout,
        )
        self._logger = logger.bind(github_url=base_url)

    async def _do_request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        self._logger.debug("GitHub API request", method=method, path=path)

        response = await self._client.request(method, path, **kwargs)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            retry_after_int: int | None = None
            if retry_after and retry_after.isdigit():
                retry_after_int = int(retry_after)
            raise GitHubRateLimitError(retry_after=retry_after_int)

        if response.status_code >= 400:
            raise GitHubAPIError(
                f"GitHub API error: {response.status_code}",
                status_code=response.status_code,
                response_body=response.text,
            )

        return response

    @retry(
        retry=retry_if_exception_type(GitHubRateLimitError),
        wait=wait_exponential(multiplier=1, min=1, max=60),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    async def request_json(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Any:
        response = await self._do_request(method, path, **kwargs)

        if response.status_code == 204:
            return None

        return response.json()

    @retry(
        retry=retry_if_exception_type(GitHubRateLimitError),
        wait=wait_exponential(multiplier=1, min=1, max=60),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    async def request_text(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> str:
        response = await self._do_request(method, path, **kwargs)
        return response.text

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "GitHubHTTPClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
