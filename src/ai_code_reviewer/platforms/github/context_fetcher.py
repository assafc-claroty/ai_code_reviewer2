"""GitHub context fetcher implementation."""

# pylint: disable=missing-function-docstring

import base64
from typing import Any
from urllib.parse import quote

import structlog

from ai_code_reviewer.platforms.github.http_client import GitHubHTTPClient
from ai_code_reviewer.platforms.github.parsers import GitHubResponseParser
from ai_code_reviewer.schemas.mr import ChangedFile, MergeRequest, MRChanges

logger = structlog.get_logger(__name__)


class GitHubContextFetcher:
    """GitHub context fetcher implementation."""

    def __init__(
        self,
        http_client: GitHubHTTPClient,
        parser: GitHubResponseParser,
        owner: str,
        repo: str,
    ) -> None:
        self._http = http_client
        self._parser = parser
        self._owner = owner
        self._repo = repo
        self._repo_path = f"/repos/{owner}/{repo}"

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/pulls/{mr_iid}",
        )
        return self._parser.parse_pull_request(data, project_id)

    async def get_merge_request_changes(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        mr_iid: int,
    ) -> MRChanges:
        data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/pulls/{mr_iid}/files",
        )
        files = data if isinstance(data, list) else []
        changes = [self._parse_changed_file(f) for f in files if isinstance(f, dict)]
        return MRChanges(changes=changes)

    @staticmethod
    def _parse_changed_file(f: dict[str, Any]) -> ChangedFile:
        new_path = str(f.get("filename", ""))
        old_path = str(f.get("previous_filename", new_path))
        status = f.get("status", "modified")
        patch = str(f.get("patch", "") or "")
        renamed = bool("previous_filename" in f and f.get("previous_filename"))
        return ChangedFile(
            old_path=old_path,
            new_path=new_path,
            a_mode="100644",
            b_mode="100644",
            new_file=status == "added",
            renamed_file=renamed,
            deleted_file=status == "removed",
            diff=patch,
        )

    async def get_file_content(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        file_path: str,
        ref: str,
    ) -> str:
        encoded_path = quote(file_path, safe="")
        data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/contents/{encoded_path}",
            params={"ref": ref},
        )
        if not isinstance(data, dict):
            return ""
        content_b64 = data.get("content")
        encoding = data.get("encoding", "base64")
        if not content_b64 or encoding != "base64":
            return ""
        try:
            decoded = base64.b64decode(content_b64.replace("\n", ""))
            return decoded.decode("utf-8", errors="replace")
        except (ValueError, TypeError) as e:
            logger.warning("Failed to decode file content", file_path=file_path, error=str(e))
            return ""

    async def get_repository_tree(
        self,
        project_id: int,  # noqa: ARG002  # pylint: disable=unused-argument
        ref: str,
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        tree_sha = await self._resolve_tree_sha(ref)
        if not tree_sha:
            return []
        result = await self._fetch_tree_entries(tree_sha, recursive)
        if path:
            result = self._filter_tree_by_path(result, path)
        return result

    async def _resolve_tree_sha(self, ref: str) -> str | None:
        commit_data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/commits/{ref}",
        )
        if not isinstance(commit_data, dict):
            return None
        commit = commit_data.get("commit")
        if not isinstance(commit, dict):
            return None
        tree = commit.get("tree")
        if not isinstance(tree, dict):
            return None
        return tree.get("sha")

    async def _fetch_tree_entries(self, tree_sha: str, recursive: bool) -> list[dict[str, Any]]:
        params: dict[str, str | bool] = {"recursive": "true" if recursive else "false"}
        tree_data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/git/trees/{tree_sha}",
            params=params,
        )
        if not isinstance(tree_data, dict):
            return []
        tree_list = tree_data.get("tree", [])
        return list(tree_list) if isinstance(tree_list, list) else []

    @staticmethod
    def _filter_tree_by_path(entries: list[dict[str, Any]], path: str) -> list[dict[str, Any]]:
        prefix = path.rstrip("/") + "/"
        return [
            t
            for t in entries
            if isinstance(t, dict)
            and (t.get("path", "") == path or t.get("path", "").startswith(prefix))
        ]

    async def close(self) -> None:
        await self._http.close()
