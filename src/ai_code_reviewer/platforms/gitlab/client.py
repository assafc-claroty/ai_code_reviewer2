"""GitLab API client implementation."""

from typing import TYPE_CHECKING, Any, cast
from urllib.parse import quote

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ai_code_reviewer.schemas.mr import (
    ChangedFile,
    DiffPosition,
    Discussion,
    MergeRequest,
    MRChanges,
    Note,
)

if TYPE_CHECKING:
    from ai_code_reviewer.platforms.gitlab.parsers import GitLabResponseParser

logger = structlog.get_logger(__name__)


class GitLabAPIError(Exception):
    """GitLab API error."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class GitLabRateLimitError(GitLabAPIError):
    """Rate limit exceeded."""

    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("GitLab rate limit exceeded", status_code=429)
        self.retry_after = retry_after


class GitLabClient:
    """GitLab API client with retry and rate limiting."""

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 30.0,
        parser: "GitLabResponseParser | None" = None,
    ) -> None:
        """Initialize GitLab client.

        Args:
            base_url: GitLab instance URL (e.g., https://gitlab.com)
            token: GitLab API token
            timeout: Request timeout in seconds
            parser: Response parser (uses default if None)
        """
        # Import here to avoid circular imports
        from ai_code_reviewer.platforms.gitlab.parsers import create_parser

        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=f"{self._base_url}/api/v4",
            headers={
                "PRIVATE-TOKEN": token,
                "Accept": "application/json",
            },
            timeout=timeout,
        )
        self._parser: GitLabResponseParser = parser or create_parser()
        self._logger = logger.bind(gitlab_url=base_url)

    async def _do_request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute HTTP request with common error handling.

        Centralizes rate limit and error handling to avoid duplication (DRY).

        Args:
            method: HTTP method
            path: API path
            **kwargs: Additional request arguments

        Returns:
            HTTP response object

        Raises:
            GitLabRateLimitError: If rate limited (429)
            GitLabAPIError: For other HTTP errors (4xx, 5xx)
        """
        self._logger.debug("GitLab API request", method=method, path=path)

        response = await self._client.request(method, path, **kwargs)

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            raise GitLabRateLimitError(
                retry_after=int(retry_after) if retry_after else None
            )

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
    )
    async def _request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Any:
        """Make an API request returning JSON with retry logic."""
        response = await self._do_request(method, path, **kwargs)

        if response.status_code == 204:
            return None

        return response.json()

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        """Get merge request details."""
        data = await self._request(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}",
        )

        return self._parser.parse_merge_request(data)

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        """Get merge request changes (diff)."""
        data = await self._request(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}/changes",
        )

        changes = [
            ChangedFile(
                old_path=change["old_path"],
                new_path=change["new_path"],
                a_mode=change.get("a_mode", "100644"),
                b_mode=change.get("b_mode", "100644"),
                new_file=change.get("new_file", False),
                renamed_file=change.get("renamed_file", False),
                deleted_file=change.get("deleted_file", False),
                diff=change.get("diff", ""),
            )
            for change in data.get("changes", [])
        ]

        return MRChanges(changes=changes)

    async def get_file_content(
        self,
        project_id: int,
        file_path: str,
        ref: str,
    ) -> str:
        """Get file content at specific ref."""
        encoded_path = quote(file_path, safe="")

        return await self._request_raw(
            "GET",
            f"/projects/{project_id}/repository/files/{encoded_path}/raw",
            params={"ref": ref},
        )

    @retry(
        retry=retry_if_exception_type(GitLabRateLimitError),
        wait=wait_exponential(multiplier=1, min=1, max=60),
        stop=stop_after_attempt(5),
    )
    async def _request_raw(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> str:
        """Make an API request returning raw text with retry logic."""
        response = await self._do_request(method, path, **kwargs)
        return response.text

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str = "HEAD",
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        """Get repository tree (file listing)."""
        params: dict[str, Any] = {"ref": ref, "per_page": 100}
        if path:
            params["path"] = path
        if recursive:
            params["recursive"] = "true"

        data = await self._request(
            "GET",
            f"/projects/{project_id}/repository/tree",
            params=params,
        )

        return cast("list[dict[str, Any]]", data)

    async def create_mr_note(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
    ) -> Note:
        """Create a note/comment on the MR."""
        data = await self._request(
            "POST",
            f"/projects/{project_id}/merge_requests/{mr_iid}/notes",
            json={"body": body},
        )

        return self._parser.parse_note(data)

    async def create_mr_discussion(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
        position: DiffPosition,
    ) -> Discussion:
        """Create an inline discussion on a specific line."""
        position_data: dict[str, str | int] = {
            "base_sha": position.base_sha,
            "start_sha": position.start_sha,
            "head_sha": position.head_sha,
            "position_type": position.position_type,
            "old_path": position.old_path,
            "new_path": position.new_path,
        }

        if position.new_line is not None:
            position_data["new_line"] = position.new_line
        if position.old_line is not None:
            position_data["old_line"] = position.old_line

        data = await self._request(
            "POST",
            f"/projects/{project_id}/merge_requests/{mr_iid}/discussions",
            json={
                "body": body,
                "position": position_data,
            },
        )

        return self._parser.parse_discussion(data)

    async def list_mr_discussions(
        self,
        project_id: int,
        mr_iid: int,
    ) -> list[Discussion]:
        """List all discussions on the MR."""
        data = await self._request(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}/discussions",
            params={"per_page": 100},
        )

        return [self._parser.parse_discussion(d) for d in data]

    async def list_mr_notes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> list[Note]:
        """List all notes on the MR."""
        data = await self._request(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}/notes",
            params={"per_page": 100},
        )

        return [self._parser.parse_note(n) for n in data]

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()

    async def __aenter__(self) -> "GitLabClient":
        """Async context manager entry."""
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Async context manager exit."""
        await self.close()
