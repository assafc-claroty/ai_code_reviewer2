"""GitLab API client implementation (facade over specialized clients)."""

# pylint: disable=missing-function-docstring

from typing import Any

from ai_code_reviewer.platforms.gitlab.comment_client import GitLabCommentClient
from ai_code_reviewer.platforms.gitlab.context_fetcher import GitLabContextFetcher
from ai_code_reviewer.platforms.gitlab.http_client import GitLabHTTPClient
from ai_code_reviewer.platforms.gitlab.parsers import GitLabResponseParser
from ai_code_reviewer.schemas.mr import (
    DiffPosition,
    Discussion,
    MergeRequest,
    MRChanges,
    Note,
)


class GitLabClient:
    """GitLab API client facade over specialized clients."""

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 30.0,
        parser: GitLabResponseParser | None = None,
    ) -> None:
        self._http_client = GitLabHTTPClient(base_url, token, timeout)

        if parser is None:
            parser = GitLabResponseParser()

        self._context_fetcher = GitLabContextFetcher(self._http_client, parser)
        self._comment_client = GitLabCommentClient(self._http_client, parser)

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        return await self._context_fetcher.get_merge_request(project_id, mr_iid)

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        return await self._context_fetcher.get_merge_request_changes(project_id, mr_iid)

    async def get_file_content(
        self,
        project_id: int,
        file_path: str,
        ref: str,
    ) -> str:
        return await self._context_fetcher.get_file_content(project_id, file_path, ref)

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str = "HEAD",
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        return await self._comment_client.get_repository_tree(project_id, ref, path, recursive)

    async def create_mr_note(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
    ) -> Note:
        return await self._comment_client.create_mr_note(project_id, mr_iid, body)

    async def create_mr_discussion(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
        position: DiffPosition,
    ) -> Discussion:
        return await self._comment_client.create_mr_discussion(project_id, mr_iid, body, position)

    async def list_mr_discussions(
        self,
        project_id: int,
        mr_iid: int,
    ) -> list[Discussion]:
        return await self._comment_client.list_mr_discussions(project_id, mr_iid)

    async def list_mr_notes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> list[Note]:
        return await self._comment_client.list_mr_notes(project_id, mr_iid)

    async def close(self) -> None:
        await self._http_client.close()

    async def __aenter__(self) -> "GitLabClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
