"""GitHub API client implementation (facade over specialized clients)."""

# pylint: disable=missing-function-docstring

from typing import Any

from ai_code_reviewer.platforms.github.comment_client import GitHubCommentClient
from ai_code_reviewer.platforms.github.context_fetcher import GitHubContextFetcher
from ai_code_reviewer.platforms.github.http_client import GitHubHTTPClient
from ai_code_reviewer.platforms.github.parsers import GitHubResponseParser
from ai_code_reviewer.schemas.mr import Discussion, MergeRequest, MRChanges, Note


def _parse_owner_repo(project_path: str) -> tuple[str, str]:
    parts = project_path.strip().split("/", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValueError(
            f"Invalid GitHub project path '{project_path}': expected 'owner/repo' format"
        )
    return parts[0], parts[1]


class GitHubClient:
    """GitHub API client facade over specialized clients."""

    def __init__(
        self,
        token: str,
        owner: str,
        repo: str,
        timeout: float = 30.0,
        parser: GitHubResponseParser | None = None,
    ) -> None:
        self._http_client = GitHubHTTPClient(token=token, timeout=timeout)
        if parser is None:
            parser = GitHubResponseParser()
        self._context_fetcher = GitHubContextFetcher(
            self._http_client, parser, owner=owner, repo=repo
        )
        self._comment_client = GitHubCommentClient(
            self._http_client, parser, owner=owner, repo=repo
        )
        self._owner = owner
        self._repo = repo

    @classmethod
    def from_project_path(
        cls, token: str, project_path: str, timeout: float = 30.0
    ) -> "GitHubClient":
        owner, repo = _parse_owner_repo(project_path)
        return cls(token=token, owner=owner, repo=repo, timeout=timeout)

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
        return await self._context_fetcher.get_repository_tree(project_id, ref, path, recursive)

    async def create_mr_note(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        mr_iid: int,
        body: str,
    ) -> Note:
        return await self._comment_client.create_issue_comment(pr_number=mr_iid, body=body)

    async def list_mr_discussions(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        mr_iid: int,
    ) -> list[Discussion]:
        return await self._comment_client.list_review_comments(mr_iid)

    async def list_mr_notes(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        mr_iid: int,
    ) -> list[Note]:
        return await self._comment_client.list_issue_comments(mr_iid)

    async def close(self) -> None:
        await self._http_client.close()

    async def __aenter__(self) -> "GitHubClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
