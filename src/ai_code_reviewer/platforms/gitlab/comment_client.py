"""GitLab comment operations client."""

# pylint: disable=missing-function-docstring

from typing import Any

from ai_code_reviewer.platforms.gitlab.http_client import GitLabHTTPClient
from ai_code_reviewer.platforms.gitlab.parsers import GitLabResponseParser
from ai_code_reviewer.schemas.mr import DiffPosition, Discussion, Note


class GitLabCommentClient:
    """GitLab comment operations."""

    def __init__(
        self,
        http_client: GitLabHTTPClient,
        parser: GitLabResponseParser,
    ) -> None:
        self._http = http_client
        self._parser = parser

    async def create_mr_note(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
    ) -> Note:
        data = await self._http.request_json(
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

        data = await self._http.request_json(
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
        data = await self._http.request_json(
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
        data = await self._http.request_json(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}/notes",
            params={"per_page": 100},
        )
        return [self._parser.parse_note(n) for n in data]

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str = "HEAD",
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        if path and (".." in path or path.startswith("/")):
            raise ValueError(f"Invalid path: directory traversal not allowed: {path}")

        params: dict[str, Any] = {"ref": ref, "per_page": 100}
        if path:
            params["path"] = path
        if recursive:
            params["recursive"] = "true"

        data = await self._http.request_json(
            "GET",
            f"/projects/{project_id}/repository/tree",
            params=params,
        )
        return list(data) if isinstance(data, list) else []
