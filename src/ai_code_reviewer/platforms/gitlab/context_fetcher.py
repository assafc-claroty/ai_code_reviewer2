"""GitLab context fetcher implementation."""

# pylint: disable=missing-function-docstring

from typing import Any
from urllib.parse import quote

from ai_code_reviewer.platforms.gitlab.http_client import GitLabHTTPClient
from ai_code_reviewer.platforms.gitlab.parsers import GitLabResponseParser
from ai_code_reviewer.schemas.mr import ChangedFile, MergeRequest, MRChanges


class GitLabContextFetcher:
    """GitLab context fetcher implementation."""

    def __init__(
        self,
        http_client: GitLabHTTPClient,
        parser: GitLabResponseParser,
    ) -> None:
        self._http = http_client
        self._parser = parser

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        data = await self._http.request_json(
            "GET",
            f"/projects/{project_id}/merge_requests/{mr_iid}",
        )
        return self._parser.parse_merge_request(data)

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        data = await self._http.request_json(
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
        encoded_path = quote(file_path, safe="")
        return await self._http.request_text(
            "GET",
            f"/projects/{project_id}/repository/files/{encoded_path}/raw",
            params={"ref": ref},
        )

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str,
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        params: dict[str, str | bool] = {"ref": ref, "recursive": recursive}
        if path:
            params["path"] = path
        data = await self._http.request_json(
            "GET",
            f"/projects/{project_id}/repository/tree",
            params=params,
        )
        result: list[dict[str, Any]] = data if isinstance(data, list) else []
        return result
