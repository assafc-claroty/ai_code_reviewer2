"""Low-level HTTP client for GitLab API."""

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

from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError, GitLabRateLimitError

logger = structlog.get_logger(__name__)


class GitLabHTTPClient:
    """Low-level HTTP client for GitLab API with retry and rate limiting."""

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{self._base_url}/api/v4",
            headers={
                "PRIVATE-TOKEN": token,
                "Accept": "application/json",
            },
            timeout=timeout,
        )
        self._logger = logger.bind(gitlab_url=base_url)

    async def _do_request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        self._logger.debug("GitLab API request", method=method, path=path)

        response = await self._client.request(method, path, **kwargs)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            raise GitLabRateLimitError(retry_after=int(retry_after) if retry_after else None)

        if response.status_code >= 400:
            raise GitLabAPIError(
                f"GitLab API error: {response.status_code}",
                status_code=response.status_code,
                response_body=response.text,
            )

        return response

    @retry(
        retry=retry_if_exception_type(GitLabRateLimitError),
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
        retry=retry_if_exception_type(GitLabRateLimitError),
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

    async def __aenter__(self) -> "GitLabHTTPClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
